"""Archive official Japan Heritage story, basic-information and component-list HTML.

The source plan is derived only from the official 104-story index and each
story's actual navigation links. No linked media or external sites are fetched.
Contributor/food/accommodation/spot pages remain follow-up candidates.
"""
import argparse,collections,concurrent.futures,json,pathlib,re,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
BASE='https://japan-heritage.bunka.go.jp/ja/'
INDEX=BASE+'stories/'
STORY=re.compile(re.escape(INDEX)+r'story(\d{3})/\Z')
CULTURAL=re.compile(re.escape(BASE)+r'culturalproperties/result/(\d+)/\Z')
POLICIES=[('policy.html',BASE+'kiyaku/'),('mext_policy.html','https://www.mext.go.jp/b_menu/1351168.htm')]
RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得|コピーライト[:：]|©|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by',re.I)
MOBILE=re.compile(r'(?<!\d)0[789]0[\s-]?\d{4}[\s-]?\d{4}(?!\d)')
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def cls(h,c):return h.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," '+c+' ")]')
def get(u,p,limiter):
    if not p.exists():
        if not (u.startswith(BASE) or u==POLICIES[1][1]):raise ValueError('unexpected URL')
        for attempt in range(2):
            limiter.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=30) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response: '+f.url)
                    b=f.read(4_000_001)
                    if not b or len(b)>4_000_000:raise ValueError('empty or oversized response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code==429:limiter.stop.set();raise
                if e.code in {500,502,503,504} and attempt==0:limiter.pause(8);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if attempt==0:limiter.pause(5);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def story_index(b):
    h=doc(b);rows={}
    for a in h.xpath('//a[@href]'):
        u=urljoin(INDEX,a.get('href'));m=STORY.fullmatch(u)
        if m and text(a):rows[m[1]]=dict(story_id=m[1],resource_url=u,index_label=text(a),series='story',cache_key='story'+m[1]+'.html')
    if len(rows)!=104 or set(rows)!={f'{n:03d}' for n in range(1,106) if n!=16}:raise ValueError('source story set changed; review index')
    return [rows[i] for i in sorted(rows)]
def story_links(b,r):
    h=doc(b);u=r['resource_url'];out={}
    for a in h.xpath('//main//a[@href]'):
        q=urljoin(u,a.get('href'))
        if not q.startswith(u):continue
        k=q[len(u):]
        if k in ('info/','culturalproperties/','spot/','accommodations/','souvenir/','speciality/','column/','news/','furusato/'):
            out[k]=dict(story_id=r['story_id'],resource_url=q,source_index=u,index_label=text(a),series=k.rstrip('/'),cache_key='story'+r['story_id']+'-'+k.rstrip('/')+'.html')
    return out
def validate(b,r):
    h=doc(b);titles=h.xpath('//title/text()');title=' '.join(titles).strip();s=text(h);main=h.xpath('//main[@id="contents"]');series=r['series'];sid=r['story_id']
    if not title or '404' in title or '日本遺産ポータルサイト' not in title or len(main)!=1:raise ValueError('unexpected page title or main content')
    mh=main[0];headers=' '.join(text(x) for x in mh.xpath('.//h2'));body=text(mh)
    if not re.search(r'STORY\s*#'+sid+r'\b',headers):raise ValueError('story ID mismatch')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded raster/SVG')
    visible=re.sub(r'©\s*Agency for Cultural Affairs\.\s*All Rights Reserved\.','',s,flags=re.I)
    if m:=RESTRICT.search(visible):raise PermissionError('third-party rights/attribution signal: '+m[0])
    info=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if series=='story':
        boxes=cls(mh,'box_sto')
        intro=cls(mh,'box_int')
        if not boxes or len(text(boxes[0]))<200 or not intro:raise ValueError('story narrative absent')
        info.update(story_body_chars=len(text(boxes[0])),story_intro_chars=len(text(intro[0])),story_navigation=sorted(story_links(b,r)))
    elif series=='info':
        location=cls(mh,'con_location');access=cls(mh,'box_access');contact=cls(mh,'box_contact');
        if not location or not access or not contact:raise ValueError('basic information sections absent')
        if MOBILE.search(text(contact[0])):raise PermissionError('possible personal/mobile contact; hold for review')
        info.update(location_section=True,access_section=True,contact_section=True,location_text_chars=len(text(location[0])),access_text_chars=len(text(access[0])))
    elif series=='culturalproperties':
        c=cls(mh,'con_cultural')
        if not c:raise ValueError('component list section absent')
        ids={m[1] for a in c[0].xpath('.//a[@href]') if (m:=CULTURAL.fullmatch(urljoin(r['resource_url'],a.get('href'))))}
        if not ids:raise ValueError('component IDs absent')
        # Record any pagination explicitly rather than treating first-page records as the full story.
        more={urljoin(r['resource_url'],a.get('href')) for a in c[0].xpath('.//a[@href]') if '?page=' in a.get('href','')}
        info.update(component_ids=sorted(ids,key=int),component_listings=len(ids),pagination_links=sorted(more))
    return info

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache',type=pathlib.Path);a=p.parse_args();root=a.root;cache=a.cache or root/'.heritage-story-cache';cache.mkdir(parents=True,exist_ok=True);m=root/'data/manifests';sf=m/'heritage_stories.json'
    if sf.exists():raise RuntimeError('round already finalized')
    limiter=RateLimiter(.7);ev=[]
    for f,u in POLICIES:
        b,t=get(u,cache/f,limiter);s=text(doc(b))
        if f=='policy.html' and not ('文部科学省ウェブサイト利用規約' in s and '著作権' in s):raise ValueError('portal policy changed')
        if f=='mext_policy.html' and not ('公共データ利用規約' in s and '第三者の権利' in s):raise ValueError('MEXT policy changed')
        ev.append((dict(url=u,archive_member='evidence/'+f,bytes=len(b),sha256=sha(b),retrieved_at=t),b))
    ib,it=get(INDEX,cache/'index.html',limiter);stories=story_index(ib);old=prior_hashes([root]);records=[];saved=[];child=[];held=[];idx_evidence=dict(url=INDEX,sha256=sha(ib),bytes=len(ib),retrieved_at=it,note='既存の索引原本を再保存せず、取得時のURL集合のみ再照合')
    def one(src):
        r=dict(src);r.update(publisher='文化庁',format='HTML',license_id='文部科学省ウェブサイト利用規約（PDL1.0準拠）',license_url=POLICIES[1][1],license_evidence_url=POLICIES[0][1],evidence=[x[0] for x in ev],attribution=f'出典：日本遺産ポータルサイト（文化庁）（{r["resource_url"]}）');b=None
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],limiter);r.update(retrieved_at=t,bytes=len(b),sha256=sha(b));r.update(validate(b,r));return r,b,True
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
        return r,b,False
    def process(plans,discover=False):
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            for r,b,ok in pool.map(one,plans):
                records.append(r)
                if ok:
                    if r['sha256'] in old:r['status']='prior_exact_bytes'
                    else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
                if discover and b is not None:
                    # Discover navigation only; rights-held narrative bytes are not archived.
                    try:
                        for k,v in story_links(b,r).items():
                            if k in ('info/','culturalproperties/'):child.append(v)
                            else:held.append(dict(v,status='scope_deferred',reason='観光事業者等の提供情報・個別条件確認待ち、今回の収集範囲外'))
                    except Exception:pass
                print(len(records),r['story_id'],r['series'],r['status'],r.get('reason',''),flush=True)
    process(stories,True)
    child=sorted({r['resource_url']:r for r in child}.values(),key=lambda r:(r['series'],r['story_id']))
    plan=dict(scope='日本遺産の公式ストーリー104件と原典から得た基本情報・構成文化財一覧',index_evidence=idx_evidence,policies=[e for e,b in ev],story_resources=stories,child_resources=child,held_candidates=held)
    write(root/'catalog/heritage_stories_sources.json',plan)
    process(child)
    target=root/'data/archives/heritage_stories';target.mkdir(parents=True,exist_ok=True);parts=[];size=0;part=[]
    for r,b in saved:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            for e,b in ev:zwrite(z,e['archive_member'],b)
            for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip()
            for e,b in ev:assert sha(z.read(e['archive_member']))==e['sha256']
            for r,b in part:assert b==z.read(r['archive_member']) and sha(b)==r['sha256']
    ok=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];by={series:{r['story_id'] for r in ok if r['series']==series} for series in ('story','info','culturalproperties')};total={r['story_id'] for r in stories};components={i for r in ok if r['series']=='culturalproperties' for i in r.get('component_ids',[])}
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),indexed_stories=len(stories),story_details_saved=len(by['story']),basic_information_saved=len(by['info']),component_list_pages_saved=len(by['culturalproperties']),complete_story_sets=len(by['story']&by['info']&by['culturalproperties']),story_missing_ids=sorted(total-by['story']),info_missing_ids=sorted(total-by['info']),component_list_missing_ids=sorted(total-by['culturalproperties']),component_listing_occurrences=sum(r.get('component_listings',0) for r in ok),component_unique_ids=len(components),component_paginated_story_ids=sorted(r['story_id'] for r in ok if r.get('pagination_links')),held_candidate_urls=len({r['resource_url'] for r in held}))
    with zipfile.ZipFile(m/'heritage_stories_records.zip','w') as z:zwrite(z,'heritage_stories_records.json',json.dumps(dict(summary=summary,resources=records+held),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

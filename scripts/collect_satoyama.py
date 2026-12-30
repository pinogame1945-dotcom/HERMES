"""Collect Environment Ministry's 500 designated satoyama HTML originals.
Only actual links in the official index are followed. Linked maps/photo/PDF
and sensitive coordinates are not downloaded or extracted. No normalization.
"""
import argparse,collections,concurrent.futures as cf,json,pathlib,re,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
BASE='https://www.env.go.jp/nature/satoyama/'
POL='https://www.env.go.jp/mail.html'
INDEX=BASE+'senteichi_ichiran.html'
PAT=re.compile(re.escape(BASE)+r'(\d{2})_[a-z]+/no(\d+)-(\d+)\.html\Z')
PREF=re.compile(re.escape(BASE)+r'(\d{2})_[a-z]+/[a-z]+\.html\Z')
REG={'tohoku','kanto','chubu','kinki','chugoku','shikoku','kyushu_okinawa'}
RIGHTS=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真\s*[:：]|資料提供|出典\s*[:：]|撮影\s*[:：]|第三者の著作権|許諾を得|コピーライト[:：]|写真協力|文責\s*[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©',re.I)
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
CACHE_ONLY=False
def get(u,p,lim):
    if not p.exists():
        if CACHE_ONLY:raise FileNotFoundError("not available in download cache; no request attempted")
        for n in range(2):
            lim.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=30) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response '+f.url)
                    b=f.read(3_000_001)
                    if not b or len(b)>3_000_000:raise ValueError('empty or oversized response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code in (403,429):lim.stop.set();raise
                if e.code in (500,502,503,504) and not n:lim.pause(7);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if not n:lim.pause(4);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def source(series,u,key,**extra):return dict(series=series,resource_url=u,cache_key=key+'.html',**extra)
def index_sources(b):
    regs={};prefs={}
    for a in doc(b).xpath('//a[@href]'):
        u=urljoin(INDEX,a.get('href'));label=text(a)
        if not label:continue
        f=u.rsplit('/',1)[-1]
        if u==BASE+'hokkaido.html':prefs[1]=source('prefecture_index',u,'hokkaido',prefecture_code=1,index_label=label)
        elif (m:=PREF.fullmatch(u)):prefs[int(m[1])]=source('prefecture_index',u,f[:-5],prefecture_code=int(m[1]),index_label=label)
        elif f[:-5] in REG and u==BASE+f:regs[f]=source('region_index',u,f[:-5],index_label=label)
    if set(prefs)!=set(range(1,48)) or len(regs)!=7:raise ValueError('prefecture or region index set changed')
    return [prefs[i] for i in sorted(prefs)]+list(regs.values())
def detail_sources(b,r):
    rows={}
    for a in doc(b).xpath('//a[@href]'):
        u=urljoin(r['resource_url'],a.get('href'));label=text(a)
        if label and (m:=PAT.fullmatch(u)):
            if int(m[1])!=int(m[2]) or int(m[1])!=r['prefecture_code']:raise ValueError('prefecture mismatch '+u)
            id=f'{int(m[2])}-{int(m[3])}'
            rows[id]=source('site_detail',u,'detail-no'+id,site_id=id,index_label=label,source_index=r['resource_url'],prefecture_code=r['prefecture_code'])
    if not rows:raise ValueError('no site detail links')
    return [rows[k] for k in sorted(rows,key=lambda x:int(x.split('-')[1]))]
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip()
    if not title or '環境省' not in title or ('里地里山' not in title and r['series']!='press'):raise ValueError('unexpected title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    visible=re.sub(r'Copyright\s*©\s*Ministry of the Environment, Japan\.\s*All Rights Reserved\.', '',s,flags=re.I)
    if m:=RIGHTS.search(visible):raise PermissionError('specific third-party rights/credit signal: '+m[0])
    out=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if r['series']=='site_detail':
        tbl={}
        for tr in h.xpath('//tr'):
            cells=[text(x) for x in tr.xpath('./th|./td')]
            if len(cells)==2:tbl[cells[0]]=cells[1]
        id=tbl.get('No.','').replace(' ','');ids=set(re.findall(r'\d+-\d+',id));group=set(r.get('index_group_site_ids',[r['site_id']]))
        if not re.fullmatch(r'\d+-\d+(?:[、,，/・]\d+-\d+)*',id) or r['site_id'] not in ids or not ids<=group or '詳細情報' not in title or not tbl.get('名称') or not tbl.get('所在地') or not tbl.get('選定理由'):raise ValueError('invalid detail ID/name/location/reason')
        out.update(displayed_site_ids=sorted(ids),detail_name_present=True,location_present=True,selection_reason_present=True,conservation_activity_present=bool(tbl.get('保全活用状況（取組状況）')),activity_organization_present=bool(tbl.get('活動主体')),selection_criteria_fields=sum(k in tbl for k in ('選定基準１','選定基準２','選定基準３')),map_image_referenced=any('位置図' in i.get('alt','') for i in h.xpath('//img')))
    elif r['series']=='prefecture_index':out['linked_site_count']=len(detail_sources(b,r))
    elif r['series']=='national_index':out['prefecture_index_count']=47;out['regional_index_count']=7
    return out
def main():
    global CACHE_ONLY
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache-only',action='store_true');a=p.parse_args();CACHE_ONLY=a.cache_only
    root=a.root;cache=root/'.satoyama-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';summary_path=m/'satoyama.json'
    if summary_path.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(.65);pb,pt=get(POL,cache/'env_policy.html',lim);ps=text(doc(pb))
    if '公共データ利用規約' not in ps or '権利表記の記載がない限り' not in ps or not doc(pb).xpath('//a[@href="https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"]'):raise ValueError('policy missing or changed')
    ev=dict(url=POL,sha256=sha(pb),bytes=len(pb),retrieved_at=pt,archive_member='evidence/env_policy.html')
    ib,it=get(INDEX,cache/'index.html',lim);indexes=index_sources(ib);old=prior_hashes([root]);saved=[];records=[];details=[];held=[]
    seed=[source('national_index',INDEX,'index'),source('overview',BASE+'jyuuyousatoyama.html','top'),source('criteria',BASE+'sentei.html','criteria'),source('press','https://www.env.go.jp/press/101784.html','press')]
    # Keep image/PDF references as candidates only.
    for a in doc(ib).xpath('//a[@href]'):
        u=urljoin(INDEX,a.get('href'))
        if u.startswith(BASE) and u.lower().endswith('.pdf'):held.append(dict(resource_url=u,index_label=text(a),status='scope_deferred',reason='PDFの画像混在・個別権利確認待ち。原本未取得'))
    def one(r):
        r=dict(r);r.update(publisher='環境省',format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=POL,evidence=[ev],attribution=f'出典：環境省「重要里地里山」（{r["resource_url"]}）')
        b=None
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],lim);r.update(bytes=len(b),sha256=sha(b),retrieved_at=t);r.update(validate(b,r));return r,b,True
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
        return r,b,False
    def process(plans,discovery=False):
        with cf.ThreadPoolExecutor(max_workers=6) as pool:
            for r,b,ok in pool.map(one,plans):
                records.append(r)
                if ok:
                    if r['sha256'] in old:r['status']='prior_exact_bytes'
                    else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
                if discovery and r['series']=='prefecture_index' and b is not None:
                    try:details.extend(detail_sources(b,r))
                    except ValueError:pass
                if len(records)%25==0 or r['status'] not in ('downloaded','prior_exact_bytes'):
                    print(len(records),r.get('site_id',r.get('index_label',r['series'])),r['status'],r.get('reason',''),flush=True)
    process(seed+indexes,True)
    details=sorted({r['resource_url']:r for r in details}.values(),key=lambda r:tuple(map(int,r['site_id'].split('-'))))
    assert len({r['site_id'] for r in details})==len(details)
    groups=collections.defaultdict(list)
    for r in details:groups[r['index_label']].append(r['site_id'])
    for r in details:r['index_group_site_ids']=groups[r['index_label']]
    repeated={label:ids for label,ids in groups.items() if len(ids)>1}
    print('DETAIL PLAN',len(details),'of official 500',flush=True)
    plan=dict(scope='環境省 2015年選定の重要里地里山500',official_index=INDEX,official_selected_count=500,indexed_unique_labels=len(groups),cross_prefecture_labels=repeated,index_sha256=sha(ib),index_retrieved_at=it,policy=ev,index_resources=seed+indexes,detail_resources=details,held_candidates=held)
    write(root/'catalog/satoyama_sources.json',plan)
    process(details)
    target=root/'data/archives/satoyama';target.mkdir(parents=True,exist_ok=True);parts=[];part=[];size=0
    for r,b in saved:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,ev['archive_member'],pb)
            for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip() and sha(z.read(ev['archive_member']))==ev['sha256']
            for r,b in part:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
    ok=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];sites=[r for r in ok if r['series']=='site_detail']
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),official_selected_sites=500,indexed_site_urls=len(details),indexed_unique_labels=len(groups),cross_prefecture_labels=len(repeated),cross_prefecture_extra_urls=len(details)-len(groups),saved_unique_index_labels=len({r['index_label'] for r in sites}),prefecture_indexes_saved=sum(r['series']=='prefecture_index' for r in ok),region_indexes_saved=sum(r['series']=='region_index' for r in ok),site_detail_urls_saved=len(sites),location_fields=sum(r.get('location_present',False) for r in sites),selection_reason_fields=sum(r.get('selection_reason_present',False) for r in sites),conservation_activity_fields=sum(r.get('conservation_activity_present',False) for r in sites),activity_organization_fields=sum(r.get('activity_organization_present',False) for r in sites),map_image_reference_fields=sum(r.get('map_image_referenced',False) for r in sites),missing_site_ids=sorted({r['site_id'] for r in details}-{r['site_id'] for r in sites}),deferred_pdf_urls=len({r['resource_url'] for r in held}))
    with zipfile.ZipFile(m/'satoyama_records.zip','w') as z:zwrite(z,'satoyama_records.json',json.dumps(dict(summary=summary,resources=records+held),ensure_ascii=False,indent=2).encode())
    write(summary_path,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

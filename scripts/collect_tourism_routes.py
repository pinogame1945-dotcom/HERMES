"""Collect official scenic road, cycle route and long-distance trail originals.

Use reviewed catalog/tourism_routes_sources.json. No linked images, scripts,
photo JSON, maps or videos are downloaded by this collector. PDL1.0 source
terms and Hokkaido per-page CC BY marks are verified before archiving bytes.
"""
import argparse,collections,datetime as dt,json,pathlib,re,time,urllib.request,zipfile
from urllib.parse import urlsplit, urljoin
import fitz
from lxml import html
from collect_industry_supplement import sha, stamp, zwrite, write, prior_hashes

RESTRICT=re.compile('無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得')
MAP_CREDIT='出典：地理院地図を加工して作成'
PHOTO_CREDITS=('写真提供：一般社団法人 日本ウオーキング協会','写真提供：九州自然歩道フォーラム')

def html_doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def byclass(h,cl):return h.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," '+cl+' ")]')

def get(url,cache,key):
    f=cache/key
    if not f.exists():
        if not url.startswith('https://'):raise ValueError('HTTPS required')
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=30) as r:
            if r.url!=url:raise ValueError('unexpected redirect '+r.url)
            b=r.read(4_000_001)
            if not b or len(b)>4_000_000:raise ValueError('empty or oversized')
        f.write_bytes(b);time.sleep(.8)
    return f.read_bytes(),stamp(f.stat().st_mtime)

def validate(b,r):
    series=r['series'];info={}
    if r['format']=='JSON':
        j=json.loads(b)
        if not isinstance(j,dict):raise ValueError('unexpected JSON')
        if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image data')
        s=' '.join(str(x) for v in j.values() for x in v) if all(isinstance(v,list) for v in j.values()) else ''
        if not s:raise ValueError('missing route data')
        if RESTRICT.search(s):raise PermissionError('third-party credit or restriction: '+RESTRICT.search(s)[0])
        if series=='scenic_master':
            count=r['record_id_count'];ja=r['language']=='ja';length=12 if ja else 10
            if len(j)!=count or any(len(v)!=length or v[1]!=k or not v[2] for k,v in j.items()):raise ValueError('master route count/identity mismatch')
            coords=0
            for v in j.values():
                try:
                    x,y=map(float,v[-2:] if ja else v[-1].split(','));coords+=int(20<x<46 and 122<y<154)
                except (ValueError,TypeError):continue
            if coords!=count:raise ValueError('coordinate validity count mismatch')
            return dict(route_records=count,coordinate_records=coords,record_ids=sorted(j),language=r['language'])
        if series=='scenic_detail':
            k=r['record_id']
            if set(j)!={k} or len(j[k])<15 or j[k][1]!=k or not j[k][2]:raise ValueError('detail route identity mismatch')
            return dict(route_records=1,official_route_name=j[k][2],master_name_matches=j[k][2]==r['expected_name'],record_id=k)
        raise ValueError('unknown JSON series')
    if r['format']=='PDF':
        with fitz.open(stream=b,filetype='pdf') as d:
            if d.is_encrypted or d.embfile_count() or any(x.get_image_info() for x in d):raise PermissionError('embedded raster images or attachments; public original held')
            s=' '.join(x.get_text() for x in d)
            if RESTRICT.search(s):raise PermissionError('third party credit or restriction')
            return dict(pdf_pages=len(d))
    if r['format']!='HTML':raise ValueError('unknown format')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    h=html_doc(b);title=' '.join(h.xpath('//title/text()')).strip();s=text(h)
    if not title or '404' in title or 'ページが見つかりません' in title:raise ValueError('unexpected HTML')
    if r['policy']=='hokkaido' and not h.xpath('//img[@alt="cc-by" and contains(@src,"cc-by.png")]'):raise PermissionError('Hokkaido per-page CC BY mark absent')
    if r['policy']=='env' and series in ('trail_region','trail_index'):
        # These exact credits belong only to external map/photo references,
        # not reproduced images. Any other rights signals remain held.
        s=s.replace(MAP_CREDIT,'')
        for v in PHOTO_CREDITS:s=s.replace(v,'')
        info['linked_map_and_photo_credits_retained']=True
    m=RESTRICT.search(s)
    if m:raise PermissionError('third-party credit or restriction: '+m[0])
    info['page_title']=title
    if series=='trail_region':
        items=byclass(h,'c-trailSlider__item');count=len(items)
        if count<1:raise ValueError('course list absent')
        info.update(course_listings=count,prefecture_sections=len(byclass(h,'p-trailDetailPrefInfo__title')))
    if series=='trail_index':
        n=len(byclass(h,'p-trailIndexJapan__trailBox__title'))
        if n!=10:raise ValueError('unexpected route index count')
        info['major_trails']=n
    if series=='hokkaido_status':
        t=h.xpath('//table');rows=t[0].xpath('.//tr')[1:];info['planned_route_listings']=len(rows)
        if len(rows)!=23:raise ValueError('Hokkaido route count mismatch')
        reported={}
        for tr in rows:
            cells=[text(x) for x in tr.xpath('./td|./th')];link=tr.xpath('.//a[@href]')[0];k=link.get('href').rsplit('/',1)[-1].split('.')[0];name=text(link);i=next(i for i,v in enumerate(cells) if name in v);reported[k]=int(cells[i+1])
        info.update(reported_course_counts=reported,reported_course_total=sum(reported.values()))
    if series=='hokkaido_detail':
        t=h.xpath('//table');rows=t[0].xpath('.//tr')[1:];ids=[]
        for tr in rows:
            cells=tr.xpath('./td|./th')
            if cells and re.fullmatch(r'(?:\d+|[a-zA-Z]+)',text(cells[0])):ids.append(text(cells[0]))
        if not ids or len(ids)!=len(set(ids)) or len(ids)!=len(rows):raise ValueError('Hokkaido route course list absent or ID mismatch')
        info.update(course_listings=len(ids),course_ids=ids,numbered_course_listings=sum(x.isdigit() for x in ids),lettered_course_listings=sum(not x.isdigit() for x in ids))
    if series=='cycle_index':
        prefix='https://www.mlit.go.jp/road/bicycleuse/good-cycle-japan/national_cycle_route/'
        links={urljoin(r['resource_url'],a.get('href')).rsplit('/',1)[-1] for a in h.xpath('//a[@href]') if urljoin(r['resource_url'],a.get('href')).startswith(prefix)}
        # Source has six existing route cards; distinguish later designation notice.
        ids={'tokapuchi.html','tsukuba.html','pacific.html','toyama-bay.html','biwaichi.html','shimanami.html'}
        if not ids<=links:raise ValueError('cycle route cards missing')
        info['existing_cycle_routes']=len(ids)
    if r['key']=='cycle_designated':
        names=['ふくしま浜通りサイクルルート','フジイチ','雪国魚沼Golden Cycle Route','いしかわ里山里海サイクリングルート','鳥取うみなみロード','あまいち']
        if not all(n in s for n in names):raise ValueError('new route list missing')
        info['newly_designated_cycle_routes']=len(names)
    return info

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache',type=pathlib.Path);p.add_argument('--prior',type=pathlib.Path,action='append',default=[]);p.add_argument('--cache-only',action='store_true');a=p.parse_args();root=a.root;cache=a.cache or root/'.tourism-routes-cache';cache.mkdir(parents=True,exist_ok=True)
    m=root/'data/manifests';m.mkdir(parents=True,exist_ok=True)
    if (m/'tourism_routes.json').exists():raise RuntimeError('already finalized; refusing to overwrite archive')
    plan=json.loads((root/'catalog/tourism_routes_sources.json').read_bytes());old=prior_hashes([*a.prior,root]);policies={};records=[];saved=[]
    def retrieve(u,k):
        if a.cache_only and not (cache/k).exists():raise FileNotFoundError(k)
        return get(u,cache,k)
    for key,policy in plan['policies'].items():
        b,dt0=retrieve(policy['url'],policy['file']);s=text(html_doc(b))
        if policy['license_id']=='PDL1.0' and '公共データ利用規約' not in s:raise ValueError('policy evidence missing')
        if policy['license_id']=='CC BY 4.0' and 'CC-BY4.0' not in s:raise ValueError('CC BY evidence missing')
        data=[(policy['file'],policy['url'],b,dt0)]
        if policy.get('annex_file'):
            b2,t2=retrieve(policy['annex_url'],policy['annex_file']);data.append((policy['annex_file'],policy['annex_url'],b2,t2))
        policies[key]=data
    for src in plan['resources']:
        r=dict(src);records.append(r);policy=plan['policies'][r['policy']];ev=policies[r['policy']];r.update(publisher=policy['publisher'],license_id=policy['license_id'],license_url=policy['license_url'],attribution=f'出典：{policy["publisher"]} ウェブサイト（{r["source_url"]}） 原本URL：{r["resource_url"]}',evidence=[dict(file=k,url=u,retrieved_at=t,bytes=len(b),sha256=sha(b),archive_member='evidence/'+k) for k,u,b,t in ev])
        try:
            b,t=retrieve(r['resource_url'],r['cache_key']);r.update(retrieved_at=t,sha256=sha(b),bytes=len(b));r.update(validate(b,r));r['original_response_unmodified']=True
            if r['sha256'] in old:r['status']='prior_exact_bytes';continue
            old.add(r['sha256']);r['status']='downloaded';saved.append((r,b))
        except PermissionError as e:r.update(status='scope_deferred' if r['format']=='PDF' else 'license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
    target=root/'data/archives/tourism_routes';target.mkdir(parents=True,exist_ok=True);parts=[];part=[];size=0
    for r,b in saved:
        if part and size+len(b)>4_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            for key in sorted({r['policy'] for r,b in part}):
                for k,u,b,t in policies[key]:zwrite(z,'evidence/'+k,b)
            for r,b in part:
                r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert z.testzip() is None
            for r,b in part:
                assert b==z.read(r['archive_member']) and sha(b)==r['sha256']
                for e in r['evidence']:assert sha(z.read(e['archive_member']))==e['sha256']
    valid=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')]
    masters=[r for r in valid if r['series']=='scenic_master'];ids_match=len(masters)==2 and masters[0]['record_ids']==masters[1]['record_ids'];details=[r for r in valid if r['series']=='scenic_detail'];index=next((r for r in masters if r['language']=='ja'),None); missing=sorted(set(index['record_ids'])-{r['record_id'] for r in details}) if index else []
    def metric(series,k):return sum(r.get(k,0) for r in valid if r['series']==series)
    hindex=next((r for r in valid if r['series']=='hokkaido_status'),None); hd={r['key'].replace('hokkaido_',''):r['course_listings'] for r in valid if r['series']=='hokkaido_detail'}; hmatch=bool(hindex and hd==hindex['reported_course_counts'])
    s=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,formats=dict(collections.Counter(r['format'] for r,b in saved)),status_counts=dict(collections.Counter(r['status'] for r in records)),series_counts=dict(collections.Counter(r['series'] for r,b in saved)),scenic_master_records=index['route_records'] if index else 0,scenic_master_coordinate_records=index['coordinate_records'] if index else 0,scenic_japanese_english_ids_match=ids_match,scenic_detail_routes=len(details),scenic_detail_missing_ids=missing,scenic_detail_name_mismatches=sum(not r['master_name_matches'] for r in details),major_trails=metric('trail_index','major_trails'),regional_trail_pages=sum(r['series']=='trail_region' for r in valid),regional_trail_course_listings=metric('trail_region','course_listings'),hokkaido_planned_route_listings=metric('hokkaido_status','planned_route_listings'),hokkaido_detail_pages=sum(r['series']=='hokkaido_detail' for r in valid),hokkaido_course_listings=metric('hokkaido_detail','course_listings'),hokkaido_source_reported_course_total=hindex['reported_course_total'] if hindex else 0,hokkaido_course_count_matches=hmatch,hokkaido_numbered_course_listings=metric('hokkaido_detail','numbered_course_listings'),hokkaido_lettered_course_listings=metric('hokkaido_detail','lettered_course_listings'),cycle_existing_routes=metric('cycle_index','existing_cycle_routes'),cycle_2026_new_routes=metric('cycle_2026_notice','newly_designated_cycle_routes'),archive_parts=len(parts))
    with zipfile.ZipFile(m/'tourism_routes_records.zip','w') as z:zwrite(z,'tourism_routes_records.json',json.dumps(dict(summary=s,resources=records),ensure_ascii=False,indent=2).encode())
    write(m/'tourism_routes.json',s);print(json.dumps(s,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

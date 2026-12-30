"""Archive the GSI typical landform textual HTML tables and source metadata.
No maps, tiles, photographs, PDFs, or geospatial survey products are fetched.
"""
import argparse,collections,concurrent.futures as cf,json,pathlib,re,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
BASE='https://www.gsi.go.jp/kikaku/'
INDEX=BASE+'tenkei_top.html';LINKPOL='https://www.gsi.go.jp/GSI/chosaku.htm';POL='https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html'
REGIONS=set('hokkai tohoku kanto hokuriku chubu kinki chugoku shikoku kyushu okinawa'.split())
CATEGORIES=set('chikaku kazan chishitsu kasen umi hyoga sonota'.split())
OTHER={'chosa':'survey','daichikei':'wide_landform','kasho':'classification_index'}
ID=re.compile(r'\d{2}-\d{1,2}-\d{2}-\d{1,3}\Z')
MAP=re.compile(r'https://maps\.gsi\.go\.jp/#\d+/[-\d.]+/[-\d.]+/')
RIGHTS=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|資料提供|出典\s*[:：]|撮影\s*[:：]|写真協力|第三者の著作権|許諾を得|コピーライト[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©',re.I)
def doc(b):return html.fromstring(b)
def text(h):return ' '.join(h.text_content().split())
def get(u,p,lim):
    if not p.exists():
        for n in range(2):
            lim.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.9'}),timeout=30) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response '+f.url)
                    b=f.read(8_000_001)
                    if not b or len(b)>8_000_000:raise ValueError('empty/oversize response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code in (403,429):lim.stop.set();raise
                if e.code in (500,502,503,504) and not n:lim.pause(7);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if not n:lim.pause(4);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def plan_sources(b):
    sources={}
    for a in doc(b).xpath('//a[@href]'):
        u=urljoin(INDEX,a.get('href'));label=text(a);m=re.fullmatch(re.escape(BASE)+r'tenkei_([a-z]+)\.html',u)
        if not label or not m or m[1]=='top':continue
        k=m[1];series='region' if k in REGIONS else 'category' if k in CATEGORIES else OTHER.get(k)
        if series:sources[k]=dict(series=series,resource_url=u,cache_key=('survey' if k=='chosa' else k)+'.html',index_label=label,source_index=INDEX)
    if set(sources)!=REGIONS|CATEGORIES|set(OTHER):raise ValueError('index set mismatch')
    return [dict(series='index',resource_url=INDEX,cache_key='index.html')]+list(sources.values())
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip()
    if not title or '国土地理院' not in title:raise ValueError('unexpected title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    if m:=RIGHTS.search(s):raise PermissionError('specific rights/credit signal: '+m[0])
    out=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if r['series']=='region':
        rows=[]
        for tr in h.xpath('//tr'):
            c=[text(x) for x in tr.xpath('./td|./th')]
            if len(c)==5 and ID.fullmatch(c[-1]):
                rows.append((c[-1],bool(c[1]),bool(c[2]),any(MAP.match(urljoin(r['resource_url'],a.get('href'))) for a in tr.xpath('.//a[@href]'))))
        if not rows:raise ValueError('missing official regional landform rows')
        out.update(landform_rows=len(rows),landform_ids=[x[0] for x in rows],prefecture_row_counts=dict(collections.Counter(x[0][:2] for x in rows)),name_fields=sum(x[1] for x in rows),location_fields=sum(x[2] for x in rows),coordinate_link_fields=sum(x[3] for x in rows))
    elif r['series']=='category':
        out['map_coordinate_links']=len({urljoin(r['resource_url'],a.get('href')) for a in h.xpath('//a[@href]') if MAP.match(urljoin(r['resource_url'],a.get('href')))})
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=p.parse_args();root=a.root;cache=root/'.landform-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';sf=m/'gsi_landforms.json'
    if sf.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(.8);pol=[]
    for u,f in [(LINKPOL,'linked-policy.html'),(POL,'policy.html')]:
        b,t=get(u,cache/f,lim);pol.append((dict(url=u,retrieved_at=t,sha256=sha(b),bytes=len(b),archive_member='evidence/'+f),b))
    if not doc(pol[0][1]).xpath('//a[contains(@href,"kikakuchousei40182.html")]') or '公共データ利用規約' not in text(doc(pol[1][1])) or '測量法' not in text(doc(pol[1][1])):raise ValueError('policy missing')
    ib,it=get(INDEX,cache/'index.html',lim);plans=plan_sources(ib);old=prior_hashes([root]);records=[];saved=[];held={}
    def one(r):
        r=dict(r);r.update(publisher='国土地理院',format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=POL,evidence=[x[0] for x in pol],attribution=f'出典：国土地理院「日本の典型地形」（{r["resource_url"]}）');b=None
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],lim);r.update(bytes=len(b),sha256=sha(b),retrieved_at=t);r.update(validate(b,r));return r,b,True
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
        return r,b,False
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        for r,b,ok in pool.map(one,plans):
            records.append(r)
            if ok:
                if r['sha256'] in old:r['status']='prior_exact_bytes'
                else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
            if b:
                for a in doc(b).xpath('//a[@href]'):
                    u=urljoin(r['resource_url'],a.get('href'))
                    if u.startswith('https://www.gsi.go.jp/') and u.lower().endswith(('.pdf','.zip','.geojson','.csv','.xlsx')):
                        held[u]=dict(resource_url=u,source_index=r['resource_url'],index_label=text(a),status='scope_deferred',reason='survey-product/image/individual rights review; not retrieved')
            print(r['series'],r.get('index_label',''),r['status'],r.get('landform_rows',''),r.get('reason',''),flush=True)
    plan=dict(scope='国土地理院 日本の典型地形、都道府県別一覧',index_url=INDEX,index_sha256=sha(ib),index_retrieved_at=it,policy=[x[0] for x in pol],resources=plans,held_candidates=list(held.values()))
    write(root/'catalog/gsi_landforms_sources.json',plan)
    target=root/'data/archives/gsi_landforms';target.mkdir(parents=True,exist_ok=True);parts=[];part=[];size=0
    for r,b in saved:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            for e,b in pol:zwrite(z,e['archive_member'],b)
            for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip()
            for e,b in pol:assert sha(z.read(e['archive_member']))==e['sha256']
            for r,b in part:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
    ok=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];reg=[r for r in ok if r['series']=='region'];ids=[x for r in reg for x in r['landform_ids']];pref=collections.Counter(x[:2] for x in ids);dubs={k:v for k,v in collections.Counter(ids).items() if v>1}
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),region_pages_saved=len(reg),category_pages_saved=sum(r['series']=='category' for r in ok),prefectures_with_id_rows=len(pref),regional_landform_rows=len(ids),regional_unique_landform_ids=len(set(ids)),duplicate_landform_ids=dubs,prefecture_row_counts=dict(sorted(pref.items())),name_fields=sum(r['name_fields'] for r in reg),location_fields=sum(r['location_fields'] for r in reg),coordinate_link_fields=sum(r['coordinate_link_fields'] for r in reg),deferred_document_urls=len(held))
    with zipfile.ZipFile(m/'gsi_landforms_records.zip','w') as z:zwrite(z,'gsi_landforms_records.json',json.dumps(dict(summary=summary,resources=records+list(held.values())),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

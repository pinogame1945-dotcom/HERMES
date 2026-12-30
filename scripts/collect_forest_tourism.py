"""Collect Forestry Agency Japanese and English recreation-forest HTML.

Archive the original HTTP response without downloading linked photos, maps,
iframes, videos or PDFs. The source plan is grounded in both official indexes.
"""
import argparse,collections,concurrent.futures,json,pathlib,re,time,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter

RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得|コピーライト[:：]|©|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by',re.I)
BASE={'ja':'https://www.rinya.maff.go.jp/j/kokuyu_rinya/kokumin_mori/katuyo/reku/rekumori/','en':'https://www.rinya.maff.go.jp/e/national_forest/recreation_forest/'}
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def get(url,path,limiter):
    if not path.exists():
        if not url.startswith(('https://www.rinya.maff.go.jp/','https://www.maff.go.jp/')):raise ValueError('unexpected URL host')
        for attempt in range(2):
            limiter.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=25) as f:
                    if f.url!=url or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response: '+f.url)
                    b=f.read(3_000_001)
                    if len(b)>3_000_000 or not b:raise ValueError('empty or oversized response')
                path.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code==429:limiter.stop.set();raise
                if e.code in {500,502,503,504} and attempt==0:limiter.pause(8);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if attempt==0:limiter.pause(5);continue
                raise
    return path.read_bytes(),stamp(path.stat().st_mtime)
def parse_index(h,url):
    cards=h.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," photo_block ")]');out=[];seen=set();urls=set()
    for x in cards:
        i=x.get('id');a=x.xpath('.//a[@href]');names=x.xpath('.//p[@class="facility_name"]');regions=x.xpath('.//p[@class="area_name"]')
        if not i or i in seen or len(a)!=1 or len(names)!=1 or len(regions)!=1:raise ValueError('invalid index card')
        u=urljoin(url,a[0].get('href'));n=text(names[0]);reg=text(regions[0]);
        if not n or not reg or u in urls or not u.startswith(url.rsplit('/',1)[0]+'/'):raise ValueError('invalid index URL or name')
        seen.add(i);urls.add(u);out.append(dict(id=i,url=u,name=n,region=reg))
    if len(out)!=94:raise ValueError('unexpected index card count; review updated plan')
    return out
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip();lang=r['language'];series=r['series']
    if not title or re.search('404|ページが見つかりません|Access Denied',title,re.I):raise ValueError('unexpected page title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded raster or SVG')
    visible=re.sub(r'Copyright\s*©?\s*[:：]?\s*Ministry of Agriculture, Forestry and Fisheries(?:[,.\s]*All Rights Reserved\.?)?','',s,flags=re.I)
    if m:=RESTRICT.search(visible):raise PermissionError('third-party credit/restriction signal: '+m[0])
    info=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if series=='forest_index':
        items=parse_index(h,r['resource_url']);info.update(index_items=items,listing_count=len(items),region_counts=dict(collections.Counter(x['region'] for x in items)))
    elif series=='forest_detail':
        if lang=='ja':labels={'location_label':'所在地','activity_label':'アクティビティ','overview_label':'概要','access_label':'アクセス','facility_label':'施設'}
        else:labels={'location_label':'Location','activity_label':'Activities','overview_label':'Overview','access_label':'Access','facility_label':'Facility'}
        sections={k:v.lower() in s.lower() for k,v in labels.items()}
        if not all(sections.values()) or len(s)<800:raise ValueError('detail sections absent')
        cs={urljoin(r['resource_url'],a.get('href')) for a in h.xpath('//a[@href]') if text(a).upper() in ('ENGLISH','JAPANESE')}
        # Only verify the cross-language link if provided; IDs were matched at both indexes.
        counterpart=r['counterpart_url'];info.update(**sections,links_to_counterpart=counterpart in cs,external_map_iframe_count=sum('google.com/maps' in u for u in h.xpath('//iframe/@src')),linked_pdf_count=len({urljoin(r['resource_url'],u) for u in h.xpath('//a/@href') if u.lower().endswith('.pdf')}))
    return info

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--cache',type=pathlib.Path);a=ap.parse_args();root=a.root;cache=a.cache or root/'.forest-tourism-cache';cache.mkdir(parents=True,exist_ok=True)
    m=root/'data/manifests';sfile=m/'forest_tourism.json'
    if sfile.exists():raise RuntimeError('round already finalized')
    plan=json.loads((root/'catalog/forest_tourism_sources.json').read_bytes());limiter=RateLimiter(.65);p=plan['policy'];pb,pt=get(p['url'],cache/p['cache_key'],limiter)
    if '公共データ利用規約' not in text(doc(pb)):raise ValueError('source policy changed')
    evidence=dict(url=p['url'],sha256=sha(pb),bytes=len(pb),retrieved_at=pt,archive_member='evidence/policy.html')
    # Confirm the plan exactly follows both official indexes before contacting details.
    for lang in ('ja','en'):
        r=next(r for r in plan['resources'] if r['series']=='forest_index' and r['language']==lang);b,_=get(r['resource_url'],cache/r['cache_key'],limiter);actual={i['id']:i['url'] for i in parse_index(doc(b),r['resource_url'])};expected={r['index_id']:r['resource_url'] for r in plan['resources'] if r['series']=='forest_detail' and r['language']==lang};assert actual==expected
    old=prior_hashes([root]);records=[];saved=[]
    def one(src):
        r=dict(src);r.update(publisher='林野庁',format='HTML',license_id=p['license_id'],license_url=p['license_url'],license_evidence_url=p['url'],evidence=[evidence],attribution=f'出典：林野庁ウェブサイト（{r["resource_url"]}）')
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],limiter);r.update(retrieved_at=t,sha256=sha(b),bytes=len(b));r.update(validate(b,r));return r,b
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
        return r,None
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for r,b in pool.map(one,plan['resources']):
            records.append(r)
            if b is not None:
                if r['sha256'] in old:r['status']='prior_exact_bytes'
                else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
            print(len(records),r['language'],r['series'],r['status'],r.get('index_id',''),r.get('reason',''),flush=True)
    target=root/'data/archives/forest_tourism';target.mkdir(parents=True,exist_ok=True);parts=[];size=0;part=[]
    for r,b in saved:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,evidence['archive_member'],pb)
            for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip() and sha(z.read(evidence['archive_member']))==evidence['sha256']
            for r,b in part:assert b==z.read(r['archive_member']) and sha(b)==r['sha256']
    good=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];idx={r['language']:r for r in good if r['series']=='forest_index'};by={l:{r['index_id'] for r in good if r['series']=='forest_detail' and r['language']==l} for l in BASE};total={r['index_id'] for r in plan['resources'] if r['series']=='forest_detail'}
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),resource_status_counts=dict(collections.Counter(r['status'] for r in records)),japanese_index_listings=idx.get('ja',{}).get('listing_count'),english_index_listings=idx.get('en',{}).get('listing_count'),japanese_detail_saved=len(by['ja']),english_detail_saved=len(by['en']),paired_details=len(by['ja']&by['en']),japanese_missing_ids=sorted(total-by['ja']),english_missing_ids=sorted(total-by['en']),japanese_region_counts=idx.get('ja',{}).get('region_counts'),details_with_location_label=sum(r.get('location_label',False) for r in good),details_with_language_link=sum(r.get('links_to_counterpart',False) for r in good),details_with_external_map_iframe=sum(r.get('external_map_iframe_count',0)>0 for r in good))
    with zipfile.ZipFile(m/'forest_tourism_records.zip','w') as z:zwrite(z,'forest_tourism_records.json',json.dumps(dict(summary=summary,resources=records),ensure_ascii=False,indent=2).encode())
    write(sfile,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

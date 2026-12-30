"""Archive official designated nature/heritage tourism HTML, not linked media.

The reviewed URL plan is in catalog/designated_nature_sources.json. Raw
responses are checkpointed, validated for format and rights, and deduplicated
against all existing manifests and archives. No image/PDF is retrieved.
"""
import argparse, collections, concurrent.futures, json, pathlib, re, threading, time, urllib.error, urllib.request, zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha, stamp, zwrite, write, prior_hashes
from collect_tagengo_details import RateLimiter

LICENSE='公共データ利用規約（第1.0版）'
LICENSE_URL='https://www.digital.go.jp/resources/open_data/public_data_license_v1.0'
RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得|コピーライト[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©',re.I)
BASE_ECO='https://www.env.go.jp/nature/ecotourism/try-ecotourism/certification/'
BASE_FOWL='https://www.env.go.jp/nature/ramsar/conv/waterfowl/'
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def get(url,path,limiter):
    if not path.exists():
        limiter.wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=35) as f:
                if f.url.rstrip('/')!=url.rstrip('/') or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response: '+f.url)
                b=f.read(3_000_001)
                if not b or len(b)>3_000_000:raise ValueError('empty or oversized response')
        except urllib.error.HTTPError as e:
            if e.code==429:limiter.stop.set()
            raise
        path.write_bytes(b)
    return path.read_bytes(),stamp(path.stat().st_mtime)
def links(h,base,regex):
    return sorted({u for a in h.xpath('//a[@href]') if text(a) and (u:=urljoin(base,a.get('href'))) and re.fullmatch(regex,u)})
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip();series=r['series'];u=r['resource_url']
    if not title or re.search('404|ページが見つかりません|Access Denied',title,re.I):raise ValueError('unexpected title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    # Only the standard official footer copyright is exempt from the credit scan.
    visible=re.sub(r'Copyright\s*©\s*(?:Ministry of the Environment(?:, Japan| Government of Japan)?|Agency for Cultural Affairs(?:, Government of Japan)?)[,.\s]*(?:All rights reserved\.?)?', '', s, flags=re.I)
    visible=re.sub(r'©\s*(?:Agency for Cultural Affairs|文化庁)(?:[,.\s]*All Rights Reserved\.?)?', '',visible,flags=re.I)
    if m:=RESTRICT.search(visible):raise PermissionError('third-party credit/restriction signal: '+m[0])
    info=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if series=='world_heritage_list':
        rows=[]
        for tr in h.xpath('//table//tr'):
            c=[text(x) for x in tr.xpath('./td|./th')]
            if len(c)==5 and c[0].isdigit():rows.append(c)
        if not rows or [int(x[0]) for x in rows]!=list(range(1,len(rows)+1)):raise ValueError('world heritage list missing ID')
        info.update(world_heritage_count=len(rows),world_heritage_categories=dict(collections.Counter(x[-1] for x in rows)))
    elif series=='world_natural_heritage_index':
        jp=[text(a) for a in h.xpath('//a[@href]') if '世界遺産地域の紹介' in text(a)]
        en=[text(a) for a in h.xpath('//a[@href]') if '(World Heritage property)' in text(a)]
        if len(jp)!=5 or len(en)!=5:raise ValueError('unexpected natural heritage count')
        info.update(natural_heritage_japanese_listed_properties=len(jp),natural_heritage_english_listed_properties=len(en))
    elif series=='geopark_list':
        rows=re.findall(r'\{\s*idx:\s*(\d+),\s*areaName:\s*"([^"]*)",\s*unescoDate:\s*"([^"]*)",\s*geoJpDate:\s*"([^"]*)",\s*geoName:\s*"([^"]*)",\s*npName:\s*"([^"]*)"\s*\}',b.decode('utf-8'))
        if [int(x[0]) for x in rows]!=list(range(1,49)) or len({x[4] for x in rows})!=48:raise ValueError('geopark data malformed or incomplete')
        info.update(geopark_regions=len(rows),geopark_unesco_regions=sum(bool(x[2]) for x in rows),geopark_national_park_overlap=sum(bool(x[5]) for x in rows))
    elif series=='biosphere_env_whitepaper':
        m=re.search(r'国内においては、(.+?)の(\d+)地域が認定',s)
        if not m or int(m[2])!=10 or '甲武信' not in m[1]:raise ValueError('biosphere count not verified')
        info['biosphere_regions']=int(m[2])
    elif series=='ramsar_list':
        ids={int(m[1]) for a in h.xpath('//a[@href]') if (m:=re.search(r'/ramsarleaflet/(\d+)_.*\.pdf$',urljoin(u,a.get('href'))))}
        if ids!=set(range(1,55)):raise ValueError('Ramsar leaflet ID set mismatch')
        info['ramsar_listed_sites']=len(ids)
    elif series=='waterfowl_index':
        ids=links(h,u,re.escape(BASE_FOWL)+r'(?!index\.html)[\w-]+\.html')
        if len(ids)!=12:raise ValueError('waterfowl index link count mismatch')
        info['waterfowl_detail_urls']=ids
    elif series=='ecotourism_certification':
        ids=links(h,u,re.escape(BASE_ECO)+r'[a-z]+/')
        if len(ids)!=31:raise ValueError('ecotourism certification link count mismatch')
        info['ecotourism_detail_urls']=ids
    elif series=='waterfowl_detail':
        if '水鳥' not in title and '湿地' not in title and 'ビジターセンター' not in title and '鳥獣' not in title:raise ValueError('unexpected waterfowl detail title')
        if len(s)<250:raise ValueError('detail content absent')
    elif series=='ecotourism_certified_detail':
        if 'エコツーリズム' not in title or '全体構想' not in s:raise ValueError('unexpected certification detail')
        if len(s)<250:raise ValueError('detail content absent')
    return info

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--cache',type=pathlib.Path);a=ap.parse_args();root=a.root;cache=a.cache or root/'.world-heritage-cache';cache.mkdir(parents=True,exist_ok=True)
    out=root/'data/manifests';summaryfile=out/'designated_nature.json'
    if summaryfile.exists():raise RuntimeError('round already finalized')
    plan=json.loads((root/'catalog/designated_nature_sources.json').read_bytes());limiter=RateLimiter(.65);policies={}
    for pub,p in plan['policies'].items():
        b,t=get(p['url'],cache/p['cache_file'],limiter)
        if '公共データ利用規約' not in text(doc(b)):raise ValueError('policy wording changed')
        policies[pub]=(dict(url=p['url'],archive_member='evidence/'+p['cache_file'],bytes=len(b),sha256=sha(b),retrieved_at=t),b)
    old=prior_hashes([root]);records=[];saved=[]
    def one(src):
        r=dict(src);e,_=policies[r['publisher']];r.update(license_id=LICENSE,license_url=e['url'],license_standard_url=LICENSE_URL,evidence=[e],attribution=f'出典：{r["publisher"]}ウェブサイト（{r["resource_url"]}）')
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],limiter);r.update(retrieved_at=t,bytes=len(b),sha256=sha(b));r.update(validate(b,r));return r,b
        except PermissionError as exc:r.update(status='license_review',reason=str(exc))
        except Exception as exc:r.update(status='failed',reason=str(exc))
        return r,None
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for r,b in pool.map(one,plan['resources']):
            records.append(r)
            if b is not None:
                if r['sha256'] in old:r['status']='prior_exact_bytes'
                else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
            print(r['series'],r['status'],r.get('page_title',r.get('reason','')),flush=True)
    # Keep candidates separate from eligible resources, without saving payloads.
    seen=set()
    for r in plan['held_candidates']:
        if r['resource_url'] not in seen:records.append(r);seen.add(r['resource_url'])
    target=root/'data/archives/designated_nature';target.mkdir(parents=True,exist_ok=True)
    fp=target/'originals-01.zip'
    if saved:
        with zipfile.ZipFile(fp,'w') as z:
            evidence={e['archive_member']:(e,b) for e,b in policies.values()}
            for n,(e,b) in evidence.items():zwrite(z,n,b)
            for r,b in saved:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip()
            for r,b in saved:assert sha(z.read(r['archive_member']))==r['sha256'] and b==z.read(r['archive_member'])
    good=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')]
    def item(series):return next((r for r in good if r['series']==series),{})
    eco_plan=item('ecotourism_certification').get('ecotourism_detail_urls',[]);fowl_plan=item('waterfowl_index').get('waterfowl_detail_urls',[])
    eco_ok={r['resource_url'] for r in good if r['series']=='ecotourism_certified_detail'};fowl_ok={r['resource_url'] for r in good if r['series']=='waterfowl_detail'}
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=int(bool(saved)),resource_status_counts=dict(collections.Counter(r['status'] for r in records[:len(plan['resources'])])),deferred_candidates=len(seen),world_heritage_count=item('world_heritage_list').get('world_heritage_count'),world_heritage_categories=item('world_heritage_list').get('world_heritage_categories'),natural_heritage_japanese_listed_properties=item('world_natural_heritage_index').get('natural_heritage_japanese_listed_properties'),natural_heritage_english_listed_properties=item('world_natural_heritage_index').get('natural_heritage_english_listed_properties'),geopark_regions=item('geopark_list').get('geopark_regions'),geopark_unesco_regions=item('geopark_list').get('geopark_unesco_regions'),geopark_national_park_overlap=item('geopark_list').get('geopark_national_park_overlap'),biosphere_regions=item('biosphere_env_whitepaper').get('biosphere_regions'),ramsar_listed_sites=item('ramsar_list').get('ramsar_listed_sites'),ecotourism_certified_councils=len(eco_plan),ecotourism_detail_urls_saved=len(eco_ok),ecotourism_detail_missing_urls=sorted(set(eco_plan)-eco_ok),waterfowl_indexed_centers=len(fowl_plan),waterfowl_detail_urls_saved=len(fowl_ok),waterfowl_detail_missing_urls=sorted(set(fowl_plan)-fowl_ok))
    with zipfile.ZipFile(out/'designated_nature_records.zip','w') as z:zwrite(z,'designated_nature_records.json',json.dumps(dict(summary=summary,resources=records),ensure_ascii=False,indent=2).encode())
    write(summaryfile,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

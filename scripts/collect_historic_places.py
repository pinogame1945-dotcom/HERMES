"""Archive original official historic places and multilingual catalog sources.
Requires lxml, PyMuPDF, openpyxl, xlrd. Run from repository root.
--cache selects already retrieved originals; --prior adds earlier repository snapshots.
"""
import argparse, collections, csv, hashlib, io, json, pathlib, re, struct, urllib.request, zipfile
import fitz, openpyxl, xlrd
from lxml import html
from collect_industry_supplement import sha, stamp, write, zwrite, prior_hashes
from collect_local_experience import validate as validate_local
RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]')
def fetch(name,url,cache):
    if cache:
        p=cache/name
        return p.read_bytes(),stamp(p.stat().st_mtime),url
    if not url.startswith('https://'): raise ValueError('non-HTTPS source')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.5'}),timeout=45) as f:
        b=f.read(20_000_001)
        if len(b)>20_000_000 or not f.url.startswith('https://'): raise ValueError('size or redirect')
        return b,stamp(),f.url
def validate(b,r):
    typ=r['format']; key=r['key']; v={}
    if typ=='HTML':
        h=html.fromstring(b); s=' '.join(h.text_content().split()); title=' '.join(h.xpath('//title/text()')).strip()
        if not title or re.search('404|ページが見つかりません|Access Denied',title,re.I):raise ValueError('unexpected HTML')
        # Only image-specific notices are ignored because the linked binary assets are never retrieved.
        restriction_text=s.replace('以下の画像の無断転載を禁じます。','')
        if RESTRICT.search(restriction_text):raise PermissionError('specific attribution/restriction: '+RESTRICT.search(restriction_text)[0])
        if re.search(rb'data:image/',b,re.I):raise PermissionError('embedded image')
        v.update(page_title=title,linked_assets_not_copied=True)
        tables=h.xpath('//table')
        if key=='road_bunka':
            rows=tables[0].xpath('.//tr')
            ids=[]
            for tr in rows:
                cells=tr.xpath('./td|./th')
                if not cells:continue
                label=' '.join(cells[0].text_content().split()).lstrip('＊*')
                if label.isdigit():ids.append(int(label))
            if sorted(ids)!=list(range(1,115)):raise ValueError('historical road index mismatch')
            v['verified_road_ids']=len(ids)
        elif key=='bunka_district':
            rows=[tr.xpath('./td') for tr in tables[0].xpath('.//tr') if len(tr.xpath('./td'))==7]
            names=[' '.join(x[2].text_content().split()) for x in rows];ids=[int(' '.join(x[0].text_content().split())) for x in rows]
            if len(rows)!=131 or len(set(names))!=131:raise ValueError('district rows mismatch')
            v.update(district_rows=len(rows),source_duplicate_numbers=sorted(n for n,c in collections.Counter(ids).items() if c>1),source_missing_numbers=sorted(set(range(1,132))-set(ids)))
        elif key=='nilim_city':
            links={a.get('href') for a in h.xpath('//table//a[@href]') if re.fullmatch(r'city_\d+\.html',a.get('href'))}
            v['city_detail_links']=len(links)
        elif key in ('nilim_search_city','nilim_search_fuuchi','nilim_juuten','nilim_kenzou','nilim_jigyou','nilim_shien','mlit_history'):
            rows=tables[0].xpath('.//tr')
            v['table_rows']=len(rows)-(2 if key in ('nilim_search_city','nilim_search_fuuchi') else 1)
            if key in ('nilim_kenzou','nilim_jigyou'):
                ids=[' '.join(tr.xpath('./td')[1].text_content().split()) for tr in rows[1:] if len(tr.xpath('./td'))>1]
                v['distinct_record_ids']=len(set(ids))
        elif key.startswith('tagengo_index_'):
            from urllib.parse import urljoin
            m=re.search(r'([\d,]+)件\s*([\d,]+)[～〜]\s*([\d,]+)件を表示',s)
            if not m:raise ValueError('search counts missing')
            total,start,end=(int(x.replace(',','')) for x in m.groups())
            links=sorted({urljoin(r['resource_url'],a.get('href')) for a in h.xpath('//a[@href]') if re.search(r'/tagengo-db/(?:H|R)\d+-\d+\.html$',a.get('href'))})
            if (total,start,end)!=(r['reported_total'],r['start'],r['end']) or links!=r['detail_urls']:raise ValueError('index counts or links mismatch')
            if (0 if total==0 else end-start+1)!=len(links):raise ValueError('page coverage mismatch')
            v['listing_occurrences']=len(links)
        elif key.startswith('tagengo_detail_'):
            if '検索詳細' not in title or not h.xpath('//div[contains(@class,"section__detail")]'):raise ValueError('detail content missing')
            v['english_commentary']=b'commentary_en' in b
            v['language_sections']=len(h.xpath('//div[contains(@class,"section__detail")]'))
            if not v['english_commentary']:raise ValueError('English text marker missing')
        elif re.fullmatch(r'nilim_city_\d+',key):
            if '認定都市の基本情報' not in title:raise ValueError('city detail missing')
        return v
    if typ=='PDF':
        with fitz.open(stream=b,filetype='pdf') as d:
            if any(p.get_images() for p in d):raise PermissionError('embedded raster image')
            s='\n'.join(p.get_text() for p in d)
            if RESTRICT.search(s):raise PermissionError('specific attribution/restriction: '+RESTRICT.search(s)[0])
            v['pages']=len(d)
            if key=='bunka_landscape_list':
                if '74件（30都道府県69市区町村）' not in s:raise ValueError('unexpected list total')
                v['landscape_count']=74
            if key=='bunka_road_addlist':v['source_note']='Additional 2019 selection list; do not add to the 114 current index IDs.'
        return v
    return validate_local(b,r)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache',type=pathlib.Path);p.add_argument('--prior',type=pathlib.Path,action='append',default=[]);a=p.parse_args()
    root=a.root; cache=a.cache
    plan=json.loads((root/'catalog/historic_places_sources.json').read_text())['resources']
    old=prior_hashes([*a.prior,root]); new=set(); records=[]; archived=[]; evidence_cache={}
    print('prior hashes',len(old),flush=True)
    for src in plan:
        r=dict(src);records.append(r)
        if 'status' in r:continue
        try:
            b,t,u=fetch(r['cache_key'],r['resource_url'],cache)
            if cache:u=r.get('resolved_url') or u
            digest=sha(b);r.update(sha256=digest,bytes=len(b),retrieved_at=t,resolved_url=u)
            if digest in old or digest in new:
                r.update(status='prior_exact_bytes' if digest in old else 'duplicate_exact_bytes')
                # Record verified counts for important previously archived source indexes.
                if r.get('key')=='bunka_district':r.update(validate(b,r),prior_original_path='data/raw/national/bunka/judenken_ichiran.html')
                continue
            r.update(validate(b,r))
            if not r.get('license_id') or not r.get('license_url') or not r.get('evidence'):raise PermissionError('missing license evidence')
            evs=[]
            for ev in r['evidence']:
                k=(ev['file'],ev['url'])
                if k not in evidence_cache:evidence_cache[k]=fetch(*k,cache)
                eb,et,eu=evidence_cache[k]
                if not eb:raise ValueError('empty evidence')
                evs.append((dict(ev,sha256=sha(eb),bytes=len(eb),retrieved_at=et,resolved_url=eu,archive_member='evidence/'+sha(eb)[:16]+'-'+pathlib.Path(ev['file']).name),eb))
            r['evidence']=[e for e,_ in evs];r['status']='downloaded';new.add(digest);archived.append((r,b,evs))
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
    archive_dir=root/'data/archives/historic_places';archive_dir.mkdir(parents=True,exist_ok=True)
    # Split originals by size, preserving byte-for-byte source contents. Evidence is separate.
    parts=[];cur=[];sz=0;seen=set()
    for item in archived:
        n=len(item[1])+sum(len(b) for e,b in item[2] if e['archive_member'] not in seen)
        if cur and sz+n>1_500_000:
            parts.append(cur);cur=[];sz=0;seen=set();n=len(item[1])+sum(len(b) for e,b in item[2])
        cur.append(item);sz+=n;seen.update(e['archive_member'] for e,b in item[2])
    if cur:parts.append(cur)
    for idx,part in enumerate(parts,1):
        path=archive_dir/f'originals-{idx:02d}.zip';seen=set()
        with zipfile.ZipFile(path,'w') as z:
            for r,b,evs in part:
                r['archive']=str(path.relative_to(root));r['archive_member']='originals/'+str(r['key'])+'-'+pathlib.Path(r['cache_key']).name
                zwrite(z,r['archive_member'],b)
                for e,eb in evs:
                    if e['archive_member'] not in seen:zwrite(z,e['archive_member'],eb);seen.add(e['archive_member'])
    saved=[r for r in records if r.get('status')=='downloaded']
    by={r.get('key'):r for r in records if r.get('status') in ('downloaded','prior_exact_bytes')}
    indexes=[r for r in saved if r['key'].startswith('tagengo_index_')]
    detail=[r for r in saved if r['key'].startswith('tagengo_detail_')]
    index_links={u for r in indexes for u in r['detail_urls']}
    pref={r['prefecture']:r['reported_total'] for r in indexes if r['result_page']==1}
    by_pref={}
    for r in indexes:by_pref.setdefault(r['prefecture'],[]).append(r)
    complete=[]
    for k,rs in by_pref.items():
        n=pref.get(k)
        if n is not None and sum(len(r['detail_urls']) for r in rs)==n and len({u for r in rs for u in r['detail_urls']})==n:complete.append(k)
    summary=dict(original_files=len(saved),original_bytes=sum(r['bytes'] for r in saved),csv_rows=sum(r.get('csv_rows',0) for r in saved),status_counts=dict(collections.Counter(r.get('status') for r in records)),format_counts=dict(collections.Counter(r['format'] for r in saved)),series_counts=dict(collections.Counter(r['series'] for r in saved)),historic_road_ids=by.get('road_bunka',{}).get('verified_road_ids'),preservation_district_rows=by.get('bunka_district',{}).get('district_rows'),district_source_duplicate_numbers=by.get('bunka_district',{}).get('source_duplicate_numbers'),district_source_missing_numbers=by.get('bunka_district',{}).get('source_missing_numbers'),cultural_landscape_count=by.get('bunka_landscape_list',{}).get('landscape_count'),history_city_index_links=by.get('nilim_city',{}).get('city_detail_links'),history_city_details=sum(r['series']=='history_city_detail' for r in saved),history_city_historic_character_rows=by.get('nilim_search_fuuchi',{}).get('table_rows'),history_priority_zone_rows=by.get('nilim_juuten',{}).get('table_rows'),history_building_rows=by.get('nilim_kenzou',{}).get('table_rows'),history_project_rows=by.get('nilim_jigyou',{}).get('table_rows'),multilingual_index_pages=len(indexes),multilingual_prefectures=len(complete),multilingual_listing_occurrences=sum(len(r['detail_urls']) for r in indexes),multilingual_unique_detail_urls=len(index_links),multilingual_detail_files=len(detail),multilingual_detail_prefectures=len({r['prefecture'] for r in detail}),multilingual_zero_result_prefectures=[k for k,n in pref.items() if n==0],multilingual_workbook_rows_source_only=9418,archive_parts=len(parts))
    m=root/'data/manifests';write(m/'historic_places.json',summary)
    with zipfile.ZipFile(m/'historic_places_records.zip','w') as z:zwrite(z,'historic_places_records.json',(json.dumps({'summary':summary,'resources':records},ensure_ascii=False,indent=2)+'\n').encode())
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    for r in records:
        if r.get('series') and r['status']!='downloaded':print(r.get('key'),r['status'],r.get('reason',''))
if __name__=='__main__':main()

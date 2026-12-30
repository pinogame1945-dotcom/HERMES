"""Original official food culture and historic-city catalogs; no linked photos.
Run from repo root. Does not update cumulative coverage; use --apply-coverage after
other collectors complete. Holds sources with ambiguous or specific restrictions.
"""
import fitz
import collections,concurrent.futures as cf,json,pathlib,re,sys,urllib.parse as up,zipfile
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
from collect_nature_round import fetch,sha,links,tree
from collect_water_heritage import rec,download,POLS,T
MD=pathlib.Path('data/manifests');TARGET=pathlib.Path('data/archives/culture_supplement')
M='https://www.maff.go.jp';B='https://www.bunka.go.jp';L='https://www.mlit.go.jp'
AREA=M+'/j/keikaku/syokubunka/k_ryouri/search_menu/area/index.html'
ABOUT=M+'/j/keikaku/syokubunka/k_ryouri/about/index.html'
FOOD=B+'/koho_hodo_oshirase/hodohappyo/94334601.html'
FM=B+'/seisaku/shokubunka/foodculture/about/foodculturemuseum/'
LC=L+'/toshi/rekimachi/toshi_history_tk_000010.html'
GIAHS=M+'/j/nousin/kantai/giahs_3.html'
MUSEUM='https://museum.bunka.go.jp/guide/'
MUSEUM_TERMS='https://museum.bunka.go.jp/copyright/'
def get(u):return fetch(u)[0]
def collect(r):
    a,b=download(r)
    if b is None:return a,b
    if 'cuisine_prefecture' in a:
        ids=sorted({u for n,u in links(b,r['resource_url']) if re.search('/k_ryouri/search_menu/menu/[^/]+[.]html$',u)})
        if not ids:return dict(a,status='failed',error='no recipe catalog links'),None
        a.update(catalog_item_ids=ids,catalog_items=len(ids))
    if a['format']=='PDF' and a['source']=='bunka':
        with fitz.open(stream=b,filetype='pdf') as d:
            numbers={line.strip() for p in d for line in p.get_text().splitlines()}
        # These totals refer to the specific verified snapshot, not a future edition.
        if a['resource_url'].endswith('94334601_02.pdf') and '329' in numbers:a['source_reported_count']=329
        elif a['resource_url'].endswith(('94334601_04.pdf','foodculturemuseum/list.pdf')) and '149' in numbers:a.update(source_reported_count=149,count_group='food_museum_2026')
    return a,b
def apply():
    s=json.loads((MD/'culture_supplement.json').read_text());p=MD/'coverage.json';c=json.loads(p.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='culture_supplement_'+k;c[k]+=s[k]-c.get(key,0);c[key]=s[k]
    c['culture_supplement_cuisine_catalog_items']=s['cuisine_unique_catalog_items'];c['culture_supplement_cuisine_prefectures']=s['cuisine_prefectures']
    json_write(p,c)
def main():
    if (MD/'culture_supplement.json').exists():raise RuntimeError('Stage already finalized')
    TARGET.mkdir(parents=True,exist_ok=True)
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        source_urls={'maff':POLS['maff'],'bunka':POLS['bunka'],'mlit':POLS['mlit'],'mext':T,'annex':'https://www.mext.go.jp/b_menu/1366610.htm','area':AREA,'about':ABOUT,'food':FOOD,'cities':LC}
        s=dict(zip(source_urls,ex.map(get,source_urls.values())))
        assert '商用利用も可能' in tree(s['mext']).text_content()
        assert '公共データ利用規約' in tree(s['maff']).text_content()
        assert '公共データ利用規約' in tree(s['mlit']).text_content()
        pref={u:n for n,u in links(s['area'],AREA) if re.search('/search_menu/area/(?!index)[^/]+[.]html$',u) and re.search('都$|道$|府$|県$',n)}
        assert len(pref)==47, len(pref)
        rs=[rec('maff',n+' 郷土料理索引',u,'HTML',AREA,series='regional_cuisine',cuisine_prefecture=n) for u,n in pref.items()]
        # Official selection-list PDFs in MAFF's project description.
        for n,u in dict(links(s['about'],ABOUT)).items():
            if re.search('令和[元23２３]年度郷土料理一覧',n) and u.endswith('.pdf'):rs.append(rec('maff',n,u,'PDF',ABOUT,series='regional_cuisine_selection'))
        for n,u in dict(links(s['food'],FOOD)).items():
            if re.search('/94334601_0[234][.]pdf$',u):rs.append(rec('bunka',n,u,'PDF',FOOD,series='food_culture'))
        rs.append(rec('bunka','食文化ミュージアム 認定施設一覧',B+'/seisaku/shokubunka/foodculture/assets/pdf/about/foodculturemuseum/list.pdf','PDF',FM,series='food_museum'))
        rs.append(rec('maff','世界農業遺産・日本農業遺産 認定地域',GIAHS,'HTML',GIAHS,series='agricultural_heritage'))
        latest=next((u for n,u in links(s['cities'],LC) if '認定都市一覧表' in n and u.endswith('.pdf')),None)
        assert latest
        rs.append(rec('mlit','歴史的風致維持向上計画 認定都市一覧表（最新）',latest,'PDF',LC,series='historic_cities'))
        print('CANDIDATES',len(rs),flush=True)
        out=list(ex.map(collect,rs))
    prior=set()
    for p in MD.glob('*.json'):
        try:
            d=json.loads(p.read_text());prior.update(r['sha256'] for k in ('resources','records') for r in d.get(k,[]) if isinstance(r,dict) and r.get('sha256') and r.get('status') in ('downloaded','saved'))
        except Exception:pass
    for p in MD.glob('*_records.zip'):
        with zipfile.ZipFile(p) as z:
            d=json.loads(z.read(z.namelist()[0]));prior.update(r['sha256'] for r in d.get('resources',[]) if r.get('sha256') and r.get('status')=='downloaded')
    evidence={'maff':{'policy.html':s['maff'],'cuisine-area.html':s['area'],'cuisine-about.html':s['about']},'bunka':{'policy.html':s['bunka'],'mext-policy.html':s['mext'],'mext-annex.html':s['annex'],'food-culture-source.html':s['food']},'mlit':{'policy.html':s['mlit'],'historic-cities-source.html':s['cities']}}
    allr=[];parts=collections.defaultdict(list)
    for r,b in out:
        allr.append(r)
        if b is None:continue
        if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
        prior.add(r['sha256']);src=r['source'];r['policy_sha256']=sha(s[src])
        if not parts[src] or sum(len(x[1]) for x in parts[src][-1])+len(b)>1_350_000:parts[src].append([])
        parts[src][-1].append((r,b))
    for src,batches in parts.items():
        for i,part in enumerate(batches,1):
            p=TARGET/f'{src}-{i:02}.zip'
            with zipfile.ZipFile(p,'w') as z:
                for name,b in evidence[src].items():stable_write(z,'evidence/'+name,b)
                for j,(r,b) in enumerate(part,1):
                    member='originals/'+f'{j:03}-'+r['resource_name']
                    stable_write(z,member,b);r.update(archive=p.as_posix(),archive_member=member,policy_archive_member='evidence/policy.html')
            with zipfile.ZipFile(p) as z:
                assert not z.testzip()
                for r,b in part:assert sha(z.read(r['archive_member']))==r['sha256']
    allr.extend([
      dict(source='bunka_museum',dataset_title='全国の登録博物館・博物館相当施設 CSV 2026-12-25',dataset_url=MUSEUM,resource_url='https://museum.bunka.go.jp/wp-content/uploads/2026/12/MuseumList_20261225.csv',license_evidence_url=MUSEUM_TERMS,status='license_review',reason='Site policy combines private-use/statutory-exception reproduction language with general use and attribution language; explicit commercial redistribution permission unclear; no public original.'),
      dict(source='bunka',dataset_title='国指定文化財等データベース',dataset_url='https://kunishitei.bunka.go.jp/',license_evidence_url='https://www.mext.go.jp/b_menu/1366610.htm',status='license_review',reason='Specific third-party rights exception in MEXT annex; no bulk mirror.')])
    ok=[r for r in allr if r['status']=='downloaded'];cuis=[r for r in allr if r.get('cuisine_prefecture') and r['status'] in ('downloaded','prior_exact_bytes')]
    info=dict(retrieved_at=now(),scope='Official cuisine prefecture index HTML and food culture, agriculture heritage and historic-city source lists. No linked images or recipe detail pages. No normalization.',original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=0,cuisine_prefectures=len({r['cuisine_prefecture'] for r in cuis}),cuisine_unique_catalog_items=len({u for r in cuis for u in r['catalog_item_ids']}),cuisine_catalog_items_by_prefecture={r['cuisine_prefecture']:r['catalog_items'] for r in cuis},formats=dict(collections.Counter(r['format'] for r in ok)),series_counts=dict(collections.Counter(r.get('series') for r in ok)),status_counts=dict(collections.Counter(r['status'] for r in allr)),resources=allr)
    info['source_reported_food_culture_items']=max([r.get('source_reported_count',0) for r in ok if r.get('resource_url','').endswith('94334601_02.pdf')]+[0])
    info['source_reported_food_museum_facilities']=max([r.get('source_reported_count',0) for r in ok if r.get('count_group')=='food_museum_2026']+[0])
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode();p=MD/'culture_supplement_records.zip'
    with zipfile.ZipFile(p,'w') as z:stable_write(z,'culture_supplement_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=p.as_posix(),records_member='culture_supplement_records.json',records_sha256=sha(raw),record_count=len(allr))
    json_write(MD/'culture_supplement.json',summary);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':
    if '--apply-coverage' in sys.argv:apply()
    else:main()

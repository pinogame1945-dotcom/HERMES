"""Additional public coastal-site indexes and survey GIS. Run after marine_round."""
import collections,concurrent.futures as cf,json,pathlib,re,zipfile
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
from collect_nature_round import fetch,sha,links,tree
from collect_water_heritage import rec,download,POLS
MD=pathlib.Path('data/manifests');TARGET=pathlib.Path('data/archives/marine_tourism')
FERRY='https://www.mlit.go.jp/maritime/bosai_shipslink.html'
OASIS='https://www.mlit.go.jp/kowan/kowan_tk1_000001.html'
ARIAKE='https://www.env.go.jp/water/heisa/arihachi.mobahigata.html'
def acquire(r):
    a,b=download(r)
    if b is None:return a,b
    t=tree(b) if a['format']=='HTML' else None
    if a['series']=='oasis':
        names=[]
        for tr in t.xpath('//tr'):
            cells=[' '.join(el.text_content().split()) for el in tr.xpath('./td|./th')]
            if len(cells)<4:continue
            # Location column is the second-to-last cell for each listed facility.
            if not re.search(r'^(北海道|東京都|.{2,3}県|.{2}府)',cells[-2]):continue
            n=cells[-4]
            if 'オアシス' in n:names.append(n)
        a.update(catalog_items=len(set(names)),oasis_names=sorted(set(names)))
    if a['series']=='ferry_operator':
        links0=[(a.get('href'),' '.join(a.text_content().split())) for a in t.xpath('//div[@id="innerL"]//a[@href]') if re.match(r'https?://',a.get('href','')) and a.text_content().strip()]
        a.update(external_operator_links=len({u for u,n in links0}),catalog_items=len(links0),caution='Operators with public websites only; link count not route count or current timetable.')
    return a,b
def main():
    if (MD/'marine_tourism.json').exists():raise RuntimeError('Already finalized')
    TARGET.mkdir(parents=True,exist_ok=True)
    with cf.ThreadPoolExecutor(max_workers=5) as ex:
        pol=dict(zip(['mlit','env'],ex.map(lambda u:fetch(u)[0],[POLS['mlit'],POLS['env']])))
        for b in pol.values():assert '公共データ利用規約' in tree(b).text_content()
        p=fetch(ARIAKE)[0]
        rs=[rec('mlit','旅客船・フェリー事業者の運航情報・航路索引',FERRY,'HTML',FERRY,series='ferry_operator'),rec('mlit','みなとオアシス 全国登録施設一覧',OASIS,'HTML',OASIS,series='oasis')]
        for n,u in links(p,ARIAKE):
            if 'GISデータ' in n and u.endswith('.zip'):
                rs.append(rec('env','有明海・八代海 藻場・干潟GIS '+u.rsplit('/',1)[-1],u,'SHAPE_ZIP',ARIAKE,series='ariake_tidal_gis'))
        print('CANDIDATES',len(rs),flush=True)
        out=list(ex.map(acquire,rs))
    prior=set()
    for zpath in MD.glob('*_records.zip'):
        with zipfile.ZipFile(zpath) as z:
            d=json.loads(z.read(z.namelist()[0]));prior.update(r['sha256'] for r in d.get('resources',[]) if r.get('sha256') and r.get('status')=='downloaded')
    allr=[]
    for a,b in out:
        allr.append(a)
        if b is None:continue
        if a['sha256'] in prior:a['status']='prior_exact_bytes';continue
        prior.add(a['sha256']);key=a['source'];a['policy_sha256']=sha(pol[key])
        path=TARGET/(a['series']+'-'+a['resource_name']+'.zip')
        with zipfile.ZipFile(path,'w') as z:
            stable_write(z,'evidence/policy.html',pol[key])
            if key=='env':stable_write(z,'evidence/ariake-source.html',p)
            member='originals/'+a['resource_name'];stable_write(z,member,b)
        with zipfile.ZipFile(path) as z:assert not z.testzip() and sha(z.read(member))==a['sha256']
        a.update(archive=path.as_posix(),archive_member=member,policy_archive_member='evidence/policy.html')
    ok=[x for x in allr if x['status']=='downloaded']
    info=dict(retrieved_at=now(),scope='Government public trade/ferry route links, registered port tourism centers, and official Ariake/Yatsushiro marine survey GIS. No photos, route schedules or normalization.',original_files=len(ok),original_bytes=sum(a['bytes'] for a in ok),csv_rows=0,oasis_catalog_items=max([a.get('catalog_items',0) for a in ok if a['series']=='oasis']+[0]),ferry_operator_external_links=max([a.get('external_operator_links',0) for a in ok if a['series']=='ferry_operator']+[0]),gis_features=sum(a.get('features',0) for a in ok),status_counts=dict(collections.Counter(a['status'] for a in allr)),resources=allr)
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode();p=MD/'marine_tourism_records.zip'
    with zipfile.ZipFile(p,'w') as z:stable_write(z,'marine_tourism_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=p.as_posix(),records_member='marine_tourism_records.json',records_sha256=sha(raw),record_count=len(allr))
    json_write(MD/'marine_tourism.json',summary);cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='marine_tourism_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    for k in ('gis_features','oasis_catalog_items','ferry_operator_external_links'):c['marine_tourism_'+k]=summary[k]
    json_write(cp,c);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()

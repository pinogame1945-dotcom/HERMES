"""Archive government coastal tourism reference originals, not travel-access advice.
Run from repository root. Explicitly non-commercial KSJ datasets are excluded.
"""
import collections,concurrent.futures as cf,hashlib,io,json,pathlib,re,struct,threading,urllib.parse as up,zipfile
import fitz
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
from collect_nature_round import fetch,sha,links,tree,sl
from collect_water_heritage import rec,download,POLS,PUB,PDL
MD=pathlib.Path('data/manifests');TARGET=pathlib.Path('data/archives/marine_round')
E='https://www.env.go.jp';B='https://www.biodic.go.jp';L='https://www.mlit.go.jp';K='https://nlftp.mlit.go.jp/ksj'
BEACH=E+'/water/suiyoku_cho/';PRESS=E+'/press/press_05229.html'
FISH='https://www.jfa.maff.go.jp/j/gyoko_gyozyo/g_zyoho_bako/gyoko_itiran/sub81.html'
ISLAND=L+'/kokudoseisaku/chirit/';TOUR=ISLAND+'ritousyoukai.html'
PORT=L+'/kowan/kowan_tk3_000002.html'
A19=K+'/gml/datalist/KsjTmplt-A19-2017.html';KPOL=K+'/other/agreement.html';KOLD=K+'/other/agreement_02.html'
TOKYO=E+'/water/heisa/tokyoise.mobahigata.html'
SETO=E+'/water/heisa/seto.mobahigata.html'
DR=B+'/shapedata/dr.html'
PUB['jfa']='水産庁';POLS['jfa']=POLS['maff'];PUB['ksj']='国土交通省 国土数値情報';POLS['ksj']=KOLD
def get(u):return fetch(u)[0]
def r(s,t,u,f,page,**kw):
    x=rec(s,t,u,f,page,**kw)
    if s=='ksj':x.update(license_id='KSJ commercial-use OK (legacy terms)',license_url=KOLD,license_evidence_url=KOLD,attribution=f'出典：国土数値情報（離島振興対策実施地域データ）（国土交通省）（{page}）（{now()[:10]}取得）',caution='2017 designated-area polygons; temporal/spatial inaccuracies; not navigation or current travel access.')
    return x
def acquire(x):
    if x['format'] in ('PDF','HTML','SHAPE_ZIP'):
        a,b=download(x)
        if b is None:return a,b
        if x['series']=='fishing_pref':
            with fitz.open(stream=b,filetype='pdf') as d:s='\n'.join(p.get_text() for p in d)
            ids=sorted(set(re.findall(r'(?m)^\s*(\d{7})(?=\s|\D)',s)))
            if not ids:return dict(a,status='failed',error='no seven-digit fishing-port codes'),None
            a.update(fishing_port_ids=ids,catalog_items=len(ids))
        if x['series']=='fishing_summary' and x['resource_url'].endswith('sub81-256.pdf'):
            with fitz.open(stream=b,filetype='pdf') as d:s='\n'.join(p.get_text() for p in d)
            if '2,768' in s:a.update(source_reported_count=2768)
        return a,b
    try:
        b,u=fetch(x['resource_url'])
        if x['format']=='XLSX':
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if z.testzip() or 'xl/workbook.xml' not in z.namelist():raise ValueError('invalid XLSX')
                if any(n.startswith('xl/media/') or n.startswith('xl/embeddings/') for n in z.namelist()):raise PermissionError('embedded image or object')
                extra={'worksheets':sum(n.startswith('xl/worksheets/sheet') and n.endswith('.xml') for n in z.namelist())}
        else:raise ValueError(x['format'])
        print('OK',x['dataset_title'],len(b),flush=True)
        return dict(x,status='downloaded',resolved_url=u,retrieved_at=now(),bytes=len(b),sha256=sha(b),**extra),b
    except PermissionError as e:return dict(x,status='license_review',error=str(e)),None
    except Exception as e:return dict(x,status='failed',error=str(e)),None
def held(title,url,reason,source='ksj',terms=KOLD):
    return dict(dataset_title=title,dataset_url=url,source=source,status='license_review',reason=reason,license_evidence_url=terms)
def main():
    if (MD/'marine_round.json').exists():raise RuntimeError('already finalized')
    TARGET.mkdir(parents=True,exist_ok=True)
    pu={'env':POLS['env'],'jfa':POLS['maff'],'mlit':POLS['mlit'],'ksj':KOLD,'ksj_current':KPOL,'biodic':POLS['biodic']}
    pages={'beach':BEACH,'press':PRESS,'fish':FISH,'island':ISLAND,'a19':A19,'tokyoise':TOKYO,'seto':SETO,'dr':DR}
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        pol=dict(zip(pu,ex.map(get,pu.values())));pbytes=dict(zip(pages,ex.map(get,pages.values())))
        for k in ('env','jfa','mlit','biodic'):
            assert '公共データ利用規約' in tree(pol[k]).text_content(),k
        assert '複製物の再配布を含む' in tree(pol['ksj']).text_content()
        assert '商用可' in tree(pbytes['a19']).text_content()
        rs=[]
        bs=[(n,u) for n,u in links(pbytes['beach'],BEACH) if '冊子版' in n and u.endswith('.pdf')]
        for i,(n,u) in enumerate(bs[:5]):
            rs.append(r('env',f'{2026-i}年 水浴場開設前水質調査結果 冊子版',u,'PDF',BEACH,series='beach_survey',survey_year=2026-i,**({'source_reported_count':731} if i==0 else {})))
        for n,u in dict(links(pbytes['press'],PRESS)).items():
            if '参考資料-２' in n and u.endswith('.pdf'):
                rs.append(r('env',n,u,'PDF',PRESS,series='beach_high_quality',source_reported_count=478))
        for n,u in dict(links(pbytes['fish'],FISH)).items():
            if not u.endswith('.pdf'):continue
            if n.startswith(('総括表','都道府県別')):rs.append(r('jfa',n,u,'PDF',FISH,series='fishing_summary'))
            elif re.match(r'[^ (]+(?:都|道|府|県)\(PDF',n):
                rs.append(r('jfa',n,u,'PDF',FISH,series='fishing_pref',prefecture=n.split('(')[0],survey_vintage='2026-04-01; official registry, not public access permission'))
        print('FISH PREF CANDIDATES',sum(x['series']=='fishing_pref' for x in rs),flush=True)
        for n,u in links(pbytes['island'],ISLAND):
            if n=='離島振興対策実施地域一覧' and u.endswith('.pdf'):rs.append(r('mlit','離島振興対策実施地域一覧 2026年4月1日',u,'PDF',ISLAND,series='island_registry',source_reported_count=255,source_reported_regions=77))
        rs.append(r('mlit','離島観光・移住情報の公的索引',TOUR,'HTML',TOUR,series='island_tourism'))
        rs.append(r('mlit','みなと一覧',PORT,'HTML',PORT,series='major_ports',caution='Includes major/evacuation ports; not complete or public access permission.'))
        for tr in tree(pbytes['a19']).xpath('//tr'):
            for a in tr.xpath('.//*[@onclick and contains(@onclick,"DownLd")]'):
                m=re.search(r"'(\.\./data/A19/A19-17/A19-17_(\d{2})_GML\.zip)'",a.get('onclick',''))
                if m:rs.append(r('ksj','離島振興対策実施地域GIS 2017 '+m[2],up.urljoin(A19,m[1]),'SHAPE_ZIP',A19,series='island_gis',prefecture_code=m[2],survey_year=2017))
        assert sum(x['series']=='island_gis' for x in rs)==25
        for key,page in [('tokyoise',TOKYO),('seto',SETO)]:
            for n,u in links(pbytes[key],page):
                if '衛星画像解析による藻場・干潟の面積' in n and u.endswith('.xlsx'):rs.append(r('env',key+' 藻場・干潟面積',u,'XLSX',page,series='tidal_area'))
                elif key=='tokyoise' and 'GISデータ' in n and u.endswith('.zip'):
                    rs.append(r('env',key+' 藻場・干潟GIS '+u.rsplit('/',1)[-1],u,'SHAPE_ZIP',page,series='tidal_gis'))
        print('CANDIDATES',len(rs),dict(collections.Counter(x['series'] for x in rs)),flush=True)
        out=list(ex.map(acquire,rs))
    prior=set()
    for p in MD.glob('*.json'):
        try:
            d=json.loads(p.read_text());prior.update(r['sha256'] for k in ('resources','records') for r in d.get(k,[]) if isinstance(r,dict) and r.get('sha256') and r.get('status') in ('downloaded','saved'))
        except Exception:pass
    for p in MD.glob('*_records.zip'):
        with zipfile.ZipFile(p) as z:
            d=json.loads(z.read(z.namelist()[0]));prior.update(r['sha256'] for r in d.get('resources',[]) if r.get('sha256') and r.get('status')=='downloaded')
    evidence={'env':{'policy.html':pol['env'],'beach-source.html':pbytes['beach'],'beach-press.html':pbytes['press'],'tokyoise-source.html':pbytes['tokyoise'],'seto-source.html':pbytes['seto']},'jfa':{'policy.html':pol['jfa'],'fishing-source.html':pbytes['fish']},'mlit':{'policy.html':pol['mlit'],'island-source.html':pbytes['island']},'ksj':{'policy.html':pol['ksj'],'current-policy.html':pol['ksj_current'],'a19-license-source.html':pbytes['a19']}}
    allr=[];parts=collections.defaultdict(list)
    for a,b in out:
        allr.append(a)
        if b is None:continue
        if a['sha256'] in prior:a['status']='prior_exact_bytes';continue
        prior.add(a['sha256']);k=a['source'];a['policy_sha256']=sha(pol[k])
        if not parts[k] or sum(len(x[1]) for x in parts[k][-1])+len(b)>2_000_000:parts[k].append([])
        parts[k][-1].append((a,b))
    for k,batches in parts.items():
        for i,part in enumerate(batches,1):
            p=TARGET/f'{k}-{i:02}.zip'
            with zipfile.ZipFile(p,'w') as z:
                for n,b in evidence[k].items():stable_write(z,'evidence/'+n,b)
                for j,(a,b) in enumerate(part,1):
                    member='originals/'+f'{j:03}-'+a['resource_name']
                    stable_write(z,member,b);a.update(archive=p.as_posix(),archive_member=member,policy_archive_member='evidence/policy.html')
            with zipfile.ZipFile(p) as z:
                assert not z.testzip()
                for a,b in part:assert sha(z.read(a['archive_member']))==a['sha256']
    for title,code in [('港湾','C02-2014'),('漁港','C09'),('定期旅客航路','N09'),('海岸線','C23'),('離島振興対策実施地域統計情報','A19s')]:
        allr.append(held('国土数値情報 '+title,K+'/gml/datalist/KsjTmplt-'+code+'.html','Individual data license explicitly non-commercial; legacy terms exclude redistribution.'))
    allr.append(held('干潟調査 旧GIS原本',DR,'Legacy Read_me.pdf explicitly requires procedures for use/redistribution, referred procedure page now HTTP 404; current PDL1.0 wording not treated as overriding the bundled instructions without clarification.',source='biodic',terms=POLS['biodic']))
    allr.append(dict(dataset_title='瀬戸内海 藻場・干潟GIS',dataset_url=SETO,resource_url=E+'/content/000246525.zip',source='env',status='scope_deferred',reason='40.5 MB GIS archive; separate review and upload. Area spreadsheet collected independently.'))
    ok=[a for a in allr if a['status']=='downloaded']
    ids=collections.Counter(id for a in ok for id in a.get('fishing_port_ids',[]))
    fish_count=max([a.get('source_reported_count',0) for a in ok if a.get('series')=='fishing_summary']+[0])
    fish_pref=len({a['prefecture'] for a in ok if a.get('series')=='fishing_pref'})
    gis={k:sum(a.get('features',0) for a in ok if a.get('series')==k) for k in ('island_gis','tidal_gis')}
    info=dict(retrieved_at=now(),scope='Official bathing-water surveys, fishing-port registry, island designation and tourist indexes, major ports, commercially redistributable 2017 island GIS, modern coastal survey summaries/GIS where verified. No photos or normalization. Not a navigation or public access guarantee.',original_files=len(ok),original_bytes=sum(a['bytes'] for a in ok),csv_rows=0,fishing_port_source_reported_total=fish_count,fishing_port_unique_ids=len(ids),fishing_port_duplicate_ids=sorted(k for k,v in ids.items() if v>1),fishing_prefectures=fish_pref,beach_2026_source_reported_count=max([a.get('source_reported_count',0) for a in ok if a.get('series')=='beach_survey' and a.get('survey_year')==2026]+[0]),island_2026_source_reported_count=max([a.get('source_reported_count',0) for a in ok if a.get('series')=='island_registry']+[0]),gis_features=sum(gis.values()),gis_by_series=gis,formats=dict(collections.Counter(a['format'] for a in ok)),series_counts=dict(collections.Counter(a['series'] for a in ok)),status_counts=dict(collections.Counter(a['status'] for a in allr)),resources=allr)
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode();p=MD/'marine_round_records.zip'
    with zipfile.ZipFile(p,'w') as z:stable_write(z,'marine_round_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=p.as_posix(),records_member='marine_round_records.json',records_sha256=sha(raw),record_count=len(allr))
    json_write(MD/'marine_round.json',summary);cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='marine_round_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    for k in ('gis_features','gis_by_series','fishing_port_unique_ids','fishing_port_source_reported_total','fishing_prefectures','beach_2026_source_reported_count','island_2026_source_reported_count'):
        c['marine_round_'+k]=summary[k]
    json_write(cp,c);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()

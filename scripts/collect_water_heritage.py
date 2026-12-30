"""Archive lake/wetland survey geometry and official scenic/heritage lists.
No photo files, no normalization. A catalog result is not a verified tourist attraction.
Requires lxml and PyMuPDF. Run from HERMES repository root.
"""
import collections,concurrent.futures as cf,io,json,pathlib,re,struct,threading,urllib.parse as up,zipfile
from lxml import html
import fitz
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
from collect_nature_round import fetch,sha,links,tree,sl
ROOT=pathlib.Path('.');MD=ROOT/'data/manifests';TARGET=ROOT/'data/archives/water_heritage'
B='https://www.biodic.go.jp';E='https://www.env.go.jp';M='https://www.maff.go.jp';C='https://www.bunka.go.jp';J='https://japan-heritage.bunka.go.jp';T='https://www.mext.go.jp/b_menu/1351168.htm'
POLS={'biodic':B+'/copyright/terms_of_service.html','env':E+'/mail.html','maff':M+'/j/use/link.html','heritage':J+'/ja/kiyaku/','bunka':C+'/bunkacho_homepage/index.html','mlit':'https://www.mlit.go.jp/link.html'}
PUB={'biodic':'環境省生物多様性センター','env':'環境省','maff':'農林水産省','heritage':'文化庁 日本遺産ポータル','bunka':'文化庁','mlit':'国土交通省'}
PDL='https://www.digital.go.jp/resources/open_data/public_data_license_v1.0'
WET=E+'/nature/important_wetland/senteichi_ichiran.html'
STORY=J+'/ja/stories/';CULTURE=J+'/ja/culturalproperties/result/'
sl[up.urlsplit(B).netloc]=threading.BoundedSemaphore(5)
def rec(s,t,u,f,page,**kw):
    return dict(source=s,publisher=PUB[s],dataset_title=t,resource_url=u,resource_name=up.urlsplit(u).path.rsplit('/',1)[-1] or 'index.html',format=f,dataset_url=page,status='candidate',license_id='MEXT PDL1.0-compatible terms' if s in ('heritage','bunka') else 'PDL1.0',license_url=T if s in ('heritage','bunka') else PDL,license_evidence_url=POLS[s],attribution=f'出典：{PUB[s]}「{t}」（{page}）',**kw)
def get(u):return fetch(u)[0]
def download(r):
    try:
        b,url=fetch(r['resource_url']);f=r['format'];extra={}
        if f=='SHAPE_ZIP':
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if z.testzip():raise ValueError('CRC error')
                counts={};types=collections.Counter();fields={}
                for n in z.namelist():
                    if n.lower().endswith('.dbf'):
                        d=z.read(n);count,header,length=struct.unpack_from('<IHH',d,4)
                        fs=[d[i:i+11].split(b'\0')[0].decode('cp932','replace') for i in range(32,header-1,32) if d[i]!=13]
                        # Only geometry and broad location/classification attributes, not
                        # private ownership or detailed species-location records.
                        if any(re.search(r'所有者|連絡先|電話|個人名|調査者名|住所|希少|絶滅|種名|SPECIES|OWNER|ADDRESS',x,re.I) for x in fs):raise PermissionError('potentially sensitive or personal field')
                        sh=next((x for x in z.namelist() if x.lower()==n[:-4].lower()+'.shp'),None)
                        if not sh:raise ValueError('missing geometry')
                        typ=struct.unpack_from('<i',z.read(sh),32)[0];counts[n]=count;fields[n]=fs;types[typ]+=count
                    elif n.lower().endswith(('.jpg','.jpeg','.png','.pdf','.doc','.docx')):raise PermissionError('embedded media/document')
                    elif n.lower().endswith('.xml') and re.search('無断転載|商用利用不可|再配布禁止',z.read(n).decode('utf-8','replace')):raise PermissionError('specific restriction')
                if not counts:raise ValueError('no GIS geometry')
                extra=dict(features=sum(counts.values()),shapefile_type_features=dict(types),dbf_features=counts,dbf_fields=fields)
        elif f=='HTML':
            t=tree(b);s=' '.join(t.text_content().split())
            if re.search('無断転載|転載禁止|商用利用不可|写真提供|写真：',s):raise PermissionError('possible rights exception')
            if re.search(rb'data:image/',b,re.I):raise PermissionError('inline image')
            if len(s)<80:raise ValueError('empty response')
            ids=[]
            if r['source']=='heritage':
                kind='story' if r.get('list_type')=='story' else 'culture'
                pat=r'/ja/stories/story\d+/?$' if kind=='story' else r'/ja/culturalproperties/result/\d+/?$'
                ids=sorted({up.urlsplit(a.get('href')).path for a in t.xpath('//a[@href]') if re.search(pat,a.get('href'))})
                if not ids:raise ValueError('catalog results missing')
                if kind=='culture':
                    m=re.search(r'([\d,]+)\s*[-–]\s*([\d,]+)\s*/\s*([\d,]+)件',s)
                    if not m or int(m.group(1).replace(',',''))!=(r['page_number']-1)*10+1:raise ValueError('result pagination mismatch')
                    extra.update(source_reported_total=int(m.group(3).replace(',','')))
                extra.update(catalog_item_ids=ids,catalog_items=len(ids))
            extra.update(table_rows=len(t.xpath('//tr')),asset_policy='Raw HTML response; external photos/assets are not included.')
        elif f=='PDF':
            with fitz.open(stream=b,filetype='pdf') as d:
                s=' '.join(p.get_text() for p in d);images=sum(len(p.get_images()) for p in d)
                if images:raise PermissionError('PDF has embedded image; manual review')
                if len(s)<80 or re.search('無断転載|転載禁止|商用利用不可|写真提供',s):raise PermissionError('text/rights review')
                extra=dict(pages=len(d),embedded_images=images)
        else:raise ValueError(f)
        print('OK',r['source'],r['dataset_title'],len(b),extra.get('features',extra.get('catalog_items','')),flush=True)
        return dict(r,status='downloaded',resolved_url=url,retrieved_at=now(),bytes=len(b),sha256=sha(b),**extra),b
    except PermissionError as e:
        print('HOLD',r['dataset_title'],str(e),flush=True);return dict(r,status='license_review',error=str(e)),None
    except Exception as e:
        print('FAIL',r['dataset_title'],str(e),flush=True);return dict(r,status='failed',error=str(e)),None
def main():
    if (MD/'water_heritage.json').exists():raise RuntimeError('stage already finalized')
    TARGET.mkdir(parents=True,exist_ok=True)
    pages={'lake':B+'/shapedata/lak.html','wetland':B+'/shapedata/swp.html','wet_list':WET,'tanada':M+'/j/nousin/tanada/nintei.html','tameike':M+'/j/nousin/bousai/bousai_saigai/b_tameike/hassin.html','dam':'https://www.mlit.go.jp/river/kankyo/campaign/shunnkan/damcard.html','heritage_press':C+'/koho_hodo_oshirase/hodohappyo/94429001.html','heritage_change':C+'/seisaku/bunkazai/nihon_isan/'}
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        policies=dict(zip(POLS,ex.map(get,POLS.values())))
        pbytes=dict(zip(pages,ex.map(get,pages.values())))
        extra_urls={'biodic-exhibit':B+'/copyright/img/exhibit.pdf','mext-policy':T,'mext-annex':'https://www.mext.go.jp/b_menu/1366610.htm'}
        extra=dict(zip(extra_urls,ex.map(get,extra_urls.values())))
        assert '公共データ利用規約' in tree(policies['biodic']).text_content()
        assert '商用利用も可能' in tree(extra['mext-policy']).text_content()
        # Official actual downloads only. Missing prefectures are explicitly noted.
        rs=[]
        for key,slug,title in [('lake','lak','湖沼調査'),('wetland','swp','湿地調査')]:
            for name,u in links(pbytes[key],pages[key]):
                if re.search('/'+slug+r'_\d+\.zip$',u):
                    rs.append(rec('biodic',title+' '+name,u,'SHAPE_ZIP',pages[key],series=key,survey_vintage='historical; source survey dates require layer-level review',caution='Geometry features are not places or public-access permissions.'))
        for name,u in links(pbytes['wet_list'],WET):
            m=re.search(r'/wetland/p\d+_(\d+)_[^/]+\.html$',u)
            if m:rs.append(rec('env','重要湿地 '+name,u,'HTML',WET,series='important_wetland',prefecture_code=m.group(1)))
        rs.append(rec('env','重要湿地 都道府県別索引',WET,'HTML',WET,series='important_wetland_index'))
        rs.append(rec('env','かおり風景100選 一覧',E+'/air/kaori/ichiran.htm','HTML',E+'/air/kaori/',source_reported_count=100))
        rs.append(rec('env','快水浴場百選 一覧','https://water-pub.env.go.jp/water-pub/mizu-site/suiyoku2006/list/index.html','HTML','https://water-pub.env.go.jp/water-pub/mizu-site/suiyoku2006/',source_reported_count=100))
        rs.append(rec('env','日本のラムサール条約湿地',E+'/nature/ramsar/conv/RamsarSites_in_Japan.html','HTML',E+'/nature/ramsar/conv/RamsarSites_in_Japan.html',source_reported_count=54))
        for k,term,title in [('tanada','認定棚田一覧','つなぐ棚田遺産 認定棚田一覧'),('tameike','ため池百選選定地区一覧','ため池百選 選定地区一覧')]:
            for n,u in links(pbytes[k],pages[k]):
                if term in n and u.endswith('.pdf'):rs.append(rec('maff',title,u,'PDF',pages[k]))
        for n,u in links(pbytes['dam'],pages['dam']):
            if 'damcard_261001_update_v2.pdf' in u:rs.append(rec('mlit','ダムカード配布場所一覧 2026年10月',u,'PDF',pages['dam']))
        rs.append(rec('heritage','日本遺産 ストーリー検索一覧',STORY,'HTML',STORY,list_type='story'))
        for i in range(1,21):
            rs.append(rec('heritage','日本遺産 構成文化財検索 '+str(i)+'ページ',CULTURE+'?page='+str(i),'HTML',CULTURE,list_type='culture',page_number=i))
        rs.append(rec('bunka','日本の世界遺産一覧',C+'/seisaku/bunkazai/shokai/sekai_isan/ichiran/index.html','HTML',C+'/seisaku/bunkazai/shokai/sekai_isan/ichiran/index.html'))
        for n,u in links(pbytes['heritage_press'],pages['heritage_press']):
            if '結果一覧' in n and u.endswith('.pdf'):rs.append(rec('bunka',n,u,'PDF',pages['heritage_press']))
        for n,u in links(pbytes['heritage_change'],pages['heritage_change']):
            if '認定内容の変更一覧' in n and u.endswith('.pdf'):rs.append(rec('bunka',n,u,'PDF',pages['heritage_change']))
        print('CANDIDATES',len(rs),dict(collections.Counter(x.get('series') or x['source'] for x in rs)),flush=True)
        # Interleave domains to allow unrelated official sources to progress.
        rs.sort(key=lambda r:(r.get('page_number',0),r.get('series',''),r['dataset_title']))
        out=list(ex.map(download,rs))
    prior=set()
    for p in MD.glob('*.json'):
        try:
            d=json.loads(p.read_text());prior.update(r['sha256'] for k in ('resources','records') for r in d.get(k,[]) if isinstance(r,dict) and r.get('sha256') and r.get('status') in ('downloaded','saved'))
        except Exception:pass
    for p in MD.glob('*_records.zip'):
        with zipfile.ZipFile(p) as z:
            d=json.loads(z.read(z.namelist()[0]));prior.update(r['sha256'] for r in d.get('resources',[]) if r.get('sha256') and r.get('status')=='downloaded')
    evidence={s:{'policy.html':x} for s,x in policies.items()}
    evidence['biodic'].update({'policy-exhibit.pdf':extra['biodic-exhibit'],'lake-source.html':pbytes['lake'],'wetland-source.html':pbytes['wetland']})
    for s in ('heritage','bunka'):evidence[s].update({'mext-policy.html':extra['mext-policy'],'mext-annex.html':extra['mext-annex']})
    allr=[];parts=collections.defaultdict(list)
    for r,b in out:
        allr.append(r)
        if b is None:continue
        if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
        prior.add(r['sha256']);src=r['source'];r['policy_sha256']=sha(policies[src])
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
    ok=[r for r in allr if r['status']=='downloaded']
    allr.extend([
        dict(source='mlit',dataset_title='国土数値情報 地域資源 P19',dataset_url='https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-P19.html',status='license_review',reason='2012 edition explicitly non-commercial; do not mirror in commercial project'),
        dict(source='biodic',dataset_title='自然景観資源調査報告書',dataset_url=B+'/kiso/19/19_keika.html',status='license_review',reason='Old report may contain third-party maps/photos; no full mirror until checked'),
        dict(source='heritage',dataset_title='日本遺産 構成文化財検索 21ページ以降',dataset_url=CULTURE,status='scope_deferred',reason='First 20 result pages this round; remainder separately'),
        dict(source='biodic',dataset_title='干潟調査',dataset_url=B+'/shapedata/dr.html',status='scope_deferred',reason='Next coastal series; prioritize lake and wetland this round')])
    stories=set();culture=set();wetids=set()
    for r,b in out:
        if r['status']=='downloaded' and r.get('series')=='important_wetland':
            wetids.update(a.get('href') for a in tree(b).xpath('//a[@href]') if re.fullmatch(r'w[0-9]+\.html',a.get('href')))
    for r in ok:
        if r.get('list_type')=='story':stories.update(r.get('catalog_item_ids',[]))
        if r.get('list_type')=='culture':culture.update(r.get('catalog_item_ids',[]))
    gis={k:sum(r.get('features',0) for r in ok if r.get('series')==k) for k in ('lake','wetland')}
    info=dict(retrieved_at=now(),scope='Original lake and wetland GIS, prefectural protected wetland name lists, public scenic registers and heritage catalog result pages; no images or normalization. Historical geometry features are not distinct attractions. Heritage properties include intangible items and duplicates across stories.',original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=0,gis_features=sum(gis.values()),gis_by_series=gis,source_counts=dict(collections.Counter(r['source'] for r in ok)),series_counts=dict(collections.Counter(r.get('series') or r['source'] for r in ok)),formats=dict(collections.Counter(r['format'] for r in ok)),status_counts=dict(collections.Counter(r['status'] for r in allr)),important_wetland_catalog_items=len(wetids),story_catalog_items=len(stories),culture_catalog_items=len(culture),culture_source_reported_total=max([r.get('source_reported_total',0) for r in ok]+[0]),resources=allr)
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode();p=MD/'water_heritage_records.zip'
    with zipfile.ZipFile(p,'w') as z:stable_write(z,'water_heritage_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=p.as_posix(),records_member='water_heritage_records.json',records_sha256=sha(raw),record_count=len(allr))
    json_write(MD/'water_heritage.json',summary)
    cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='water_heritage_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    for k in ('gis_features','gis_by_series','story_catalog_items','culture_catalog_items','important_wetland_catalog_items'):c['water_heritage_'+k]=summary[k]
    json_write(cp,c);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()

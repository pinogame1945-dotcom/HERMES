"""Archive official nature resource originals, with source-specific rights evidence.
No image downloads; old survey data are discovery material, not current travel advice.
Run from repo root. Requires lxml. Existing original hashes are deduplicated.
"""
import collections,concurrent.futures as cf,hashlib,io,json,pathlib,re,struct,threading,urllib.parse as up,urllib.request as ur,zipfile,time
from lxml import html
from collect_bodik import now,json_write,csv_info
from finalize_municipal_batch import stable_write
ROOT=pathlib.Path('.')
MD=ROOT/'data/manifests'
TARGET=ROOT/'data/archives/nature_round'
TARGET.mkdir(parents=True,exist_ok=True)
PDL='https://www.digital.go.jp/resources/open_data/public_data_license_v1.0'
B='https://www.biodic.go.jp'
F='https://www.rinya.maff.go.jp'
G='https://www.gsi.go.jp'
E='https://www.env.go.jp'
BIG=B+'/shapedata/big6.html'
FOREST=F+'/j/kokuyu_rinya/kokumin_mori/katuyo/reku/rekumori/rekumorikubun.html'
MOUNTAIN=G+'/kihonjohochousa/kihonjohochousa41139.html'
POLS={'biodic':B+'/copyright/terms_of_service.html','forest':'https://www.maff.go.jp/j/use/link.html','gsi':G+'/kikakuchousei/kikakuchousei40182.html','env':E+'/mail.html'}
PUB={'biodic':'環境省生物多様性センター','forest':'林野庁','gsi':'国土地理院','env':'環境省'}
sl=collections.defaultdict(lambda:threading.BoundedSemaphore(3))
def sha(b):return hashlib.sha256(b).hexdigest()
def fetch(u):
    if not u.startswith('https://'):raise ValueError('HTTPS only')
    with sl[up.urlsplit(u).netloc]:
        time.sleep(.2)
        with ur.urlopen(ur.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.2'}),timeout=20) as r:
            if not r.url.startswith('https://'):raise ValueError('HTTPS only')
            b=r.read(12_000_001)
            if len(b)>12_000_000:raise ValueError('size limit')
            return b,r.url
def get(u):return fetch(u)[0]
def tree(b):return html.fromstring(b)
def links(b,base):return [(' '.join(a.text_content().split()),up.urljoin(base,a.get('href'))) for a in tree(b).xpath('//a[@href]')]
def record(s,t,u,fmt,page,**x):return dict(source=s,publisher=PUB[s],dataset_title=t,dataset_url=page,resource_name=u.rsplit('/',1)[-1],resource_url=u,format=fmt,license_id='PDL1.0',license_url=PDL,license_evidence_url=POLS[s],attribution=f'出典：{PUB[s]}「{t}」（{page}）',status='candidate',**x)
def collect(r):
    try:
        b,u=fetch(r['resource_url']);fmt=r['format'];extra={}
        if fmt=='SHAPE_ZIP':
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                if z.testzip():raise ValueError('invalid archive CRC')
                files=z.namelist();counts={};fieldnames={};types=collections.Counter()
                for n in files:
                    if n.lower().endswith('.dbf'):
                        d=z.read(n);nr,header,rl=struct.unpack_from('<IHH',d,4);fields=[]
                        for pos in range(32,header-1,32):
                            if d[pos]==13:break
                            fields.append(d[pos:pos+11].split(b'\0')[0].decode('cp932','replace'))
                        if any(re.search('所有者|連絡先|電話|個人名|調査者名|住所',x) for x in fields):raise PermissionError('potential personal field')
                        counts[n]=nr;fieldnames[n]=fields
                        typ=struct.unpack_from('<i',z.read(n[:-4]+'.shp'),32)[0];types[typ]+=nr
                    elif n.lower().endswith(('.jpg','.jpeg','.png','.pdf','.doc','.docx')):raise PermissionError('embedded media or document')
                    elif n.lower().endswith('.xml'):
                        s=z.read(n).decode('utf-8','replace')
                        if re.search('無断転載|商用利用不可|再配布禁止',s):raise PermissionError('specific restriction')
                if not counts:raise ValueError('no DBF')
                extra=dict(features=sum(counts.values()),point_features=types[1],area_features=types[5],shapefile_type_features=dict(types),dbf_features=counts,dbf_fields=fieldnames)
        elif fmt=='CSV':
            enc,rows,cols=csv_info(b);extra=dict(encoding=enc,rows=rows,columns_count=len(cols))
        elif fmt=='HTML':
            t=tree(b);s=' '.join(t.text_content().split())
            if re.search('無断転載|転載禁止|商用利用不可|写真提供|写真：',s):raise PermissionError('possible third-party content; no publish')
            if t.xpath('//img[starts-with(@src,"data:")]'):raise PermissionError('embedded images')
            extra=dict(table_rows=sum(len(x.xpath('.//tr')) for x in t.xpath('//table')),asset_policy='HTML response bytes only; external images/assets not downloaded.')
        else:raise ValueError(fmt)
        print('OK',r['source'],r['dataset_title'],len(b),extra.get('features',extra.get('rows','')),flush=True)
        return dict(r,status='downloaded',resolved_url=u,retrieved_at=now(),bytes=len(b),sha256=sha(b),**extra),b
    except PermissionError as e:return dict(r,status='license_review',error=str(e)),None
    except Exception as e:
        print('FAIL',r['dataset_title'],str(e),flush=True);return dict(r,status='failed',error=str(e)),None
def main():
    if (MD/'nature_round.json').exists():raise RuntimeError('Archive stage already finalized; use a new stage to preserve originals.')
    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        policies=dict(zip(POLS,ex.map(get,POLS.values())))
        pages=dict(zip(['big','forest','mountain'],ex.map(get,[BIG,FOREST,MOUNTAIN])))
        exhibit=get(B+'/copyright/img/exhibit.pdf')
        # First-party GIS survey download, not crowd-submitted giant tree images/reports.
        if '公共データ利用規約' not in tree(policies['biodic']).text_content():raise ValueError('biodic policy missing')
        records=[]
        for name,u in links(pages['big'],BIG):
            m=re.search(r'/big6_(\d+)\.zip$',u)
            if m:records.append(record('biodic','第6回巨樹・巨木林調査 '+name,u,'SHAPE_ZIP',BIG,prefecture_code=m.group(1).zfill(2),survey_period='1999–2000',caution='Historical survey; site access is not established.'))
        assert len(records)==47
        forest_regions=[(n,u) for n,u in links(pages['forest'],FOREST) if n.endswith('森林管理局') and u.startswith(F+'/') and '/policy/' in u or n.endswith('森林管理局') and u.startswith(F+'/') and '/invitation/' in u]
        forest_regions=list(dict.fromkeys(forest_regions))
        regionbs=list(ex.map(get,[u for n,u in forest_regions]))
        # Save official list pages, not brochures, photo files or detail pages.
        records.append(record('forest','レクリエーションの森 全国集計',FOREST,'HTML',FOREST,source_reported_count=562))
        for (n,u),b in zip(forest_regions,regionbs):
            records.append(record('forest','レクリエーションの森 '+n,u,'HTML',FOREST))
            t=tree(b);extra=[]
            if '北海道' in n or '東北' in n:
                extra=[(' '.join(a.text_content().split()),up.urljoin(u,a.get('href'))) for a in t.xpath('//table//a[@href]') if ' '.join(a.text_content().split()) in {'自然休養林','自然観察教育林','森林スポーツ林','森林 スポーツ林','野外スポーツ地域','風景林','風致探勝林'}]
            elif '関東' in n:
                extra=[(' '.join(a.text_content().split()),up.urljoin(u,a.get('href'))) for a in t.xpath('//table//a[@href]') if re.fullmatch(r'[\u4e00-\u9fff]{2,3}[都県]',a.text_content().strip())]
            elif '近畿' in n:
                extra=[(a,v) for a,v in links(b,u) if 'レクリエーションの森一覧' in a]
            for a,v in extra:
                if v.startswith(F+'/') and v.endswith('.html'):records.append(record('forest','レクリエーションの森 '+n+' '+a,v,'HTML',u))
        for n,u in links(pages['mountain'],MOUNTAIN):
            if u.endswith('.csv') and '１００３山' in n:
                records.append(record('gsi','日本の主な山岳標高一覧（1003山）',u,'CSV',MOUNTAIN,edition='2026-03-31',note='GSI technical publication listing facts, source explicitly refers to GSI content policy; original survey map/grid and GeoJSON excluded pending review.'))
        # The dedicated site's terms prohibit unauthorized republication. Keep as candidates.
        spring_hold=[dict(record('env',n,'https://water-pub.env.go.jp/water-pub/mizu-site/'+slug+'/list/index.html','HTML',E+'/water/meisui/index.html',source_reported_count=100,caution='Selection does not establish potability.'), status='license_review',license_id='専用サイトの利用条件確認待ち',license_url='https://water-pub.env.go.jp/water-pub/mizu-site/'+slug+'/',license_evidence_url='https://water-pub.env.go.jp/water-pub/mizu-site/'+slug+'/',reason='Dedicated site prohibits unauthorized republication; do not mirror.') for n,slug in [('名水百選（昭和60年）','meisui'),('平成の名水百選','newmeisui')]]
        out=list(ex.map(collect,records))
    # Cross-stage exact original identity.
    prior=set()
    for p in MD.glob('*.json'):
        if p.stem=='nature_round':continue
        try:
            d=json.loads(p.read_text());prior.update(r['sha256'] for k in ('resources','records') for r in d.get(k,[]) if isinstance(r,dict) and r.get('sha256') and r.get('status') in ('downloaded','saved'))
        except Exception:pass
    for p in MD.glob('*_records.zip'):
        if p.stem=='nature_round_records':continue
        with zipfile.ZipFile(p) as z:
            d=json.loads(z.read(z.namelist()[0]));prior.update(r['sha256'] for r in d.get('resources',[]) if r.get('sha256') and r.get('status')=='downloaded')
    evidence={'biodic':{'policy.html':policies['biodic'],'policy-exhibit.pdf':exhibit,'download-list.html':pages['big']},'forest':{'policy.html':policies['forest']},'gsi':{'policy.html':policies['gsi'],'source.html':pages['mountain']},'env':{'policy.html':policies['env']}}
    allr=[];parts=collections.defaultdict(list)
    for r,b in out:
        allr.append(r)
        if b is None:continue
        if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
        prior.add(r['sha256']);src=r['source'];r['policy_sha256']=sha(policies[src])
        if not parts[src] or sum(len(x[1]) for x in parts[src][-1])+len(b)>900_000:parts[src].append([])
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
    hold=[
        {'source':'gsi','dataset_title':'日本の主な山岳標高 GeoJSON・地名集日本','dataset_url':MOUNTAIN,'status':'license_review','reason':'Separate survey-product and third-party rights review before public mirror','locator':'https://www.gsi.go.jp/kihonjohochousa/gazetteer.html'},
        {'source':'bunka','dataset_title':'全国の登録博物館等リスト','dataset_url':'https://museum.bunka.go.jp/guide/','status':'license_review','reason':'Portal-specific terms require clarification for full republication.'},
        {'source':'biodic','dataset_title':'第4回巨樹・巨木林調査','dataset_url':B+'/shapedata/big.html','status':'scope_deferred','reason':'Older 1988 survey; prioritize 1999–2000 edition.'}]
    allr+=hold+spring_hold
    info=dict(retrieved_at=now(),scope='Official historical natural-resource GIS, forest list HTML, mountain CSV. Spring lists held for specific license review. No images or site normalization. GIS features and HTML table rows are not counts of unique tourist destinations.',original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=sum(r.get('rows',0) for r in ok),gis_features=sum(r.get('features',0) for r in ok),giant_tree_point_features=sum(r.get('point_features',0) for r in ok),giant_tree_area_features=sum(r.get('area_features',0) for r in ok),source_counts=dict(collections.Counter(r['source'] for r in ok)),status_counts=dict(collections.Counter(r['status'] for r in allr)),formats=dict(collections.Counter(r['format'] for r in ok)),resources=allr)
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode()
    path=MD/'nature_round_records.zip'
    with zipfile.ZipFile(path,'w') as z:stable_write(z,'nature_round_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=path.as_posix(),records_member='nature_round_records.json',records_sha256=sha(raw),record_count=len(allr))
    json_write(MD/'nature_round.json',summary)
    cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='nature_round_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    for k in ('gis_features','giant_tree_point_features','giant_tree_area_features'):c['nature_round_'+k]=summary[k]
    json_write(cp,c);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()

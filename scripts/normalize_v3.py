#!/usr/bin/env python3
"""Additive v3: remaining structured source adapters + full source inventory.
No downloads, translation or geometry invention. Shapes remain in raw archives.
"""
import argparse, collections, csv, datetime, io, itertools, json, math, re, struct, zipfile
from pathlib import Path
from lxml import etree, html
from openpyxl import load_workbook
import normalize_v2 as v2
from normalize_v1 import PC, clean, norm, pref, classify, page

FAMILIES=v2.FAMILIES+['nature_round']
NAME_FIELDS=v2.NAMES+['タイトル','名所名','観光名所名','観光施設名称','史跡名','寺社名','寺社仏閣名','神社仏閣名','施設等名称','施設・場所名','名勝名','文化資産名','文化財の名称','公園の名称','直売所名','観光農園名','店舗名','施設等名','公園施設名','施設','NAME','名称（必須）','埋蔵文化財_名称','名称_日本語','名称(漢字)','観光資源名','名称(和文)','名称(日本語)','名称(表記)','観光スポット','スポット','観光地点','ポイント','句碑等の名称','名称(必須項目)']
ADDR_FIELDS=v2.ADDRESS+['所在地(表記)','住所_連結表記','所 在 地','所在地住所','場所住所','所在地(市町村)','postalAddress','所在地(基本、名称と同じもの)']
EN_FIELDS=v2.ENGLISH+['titleEn','nameEn','nameEnglish','名称(英)','名称(英文)','英名']
EXCLUDE=re.compile(r'統計|利用状況|利用者数|入込客数|観光客数|気象|マーケティング|調査結果|決算|歳入|予算|選定数|交通量|意識調査|来訪者数|鑑賞者数|議事録|審議会|作品一覧|コレクション|ベンチ設置|遊具|街灯設置|トイレ設置|アンケート|運行実績|旅客数')
PC_EN={x.lower():f'{i:02}' for i,x in enumerate('Hokkaido Aomori Iwate Miyagi Akita Yamagata Fukushima Ibaraki Tochigi Gunma Saitama Chiba Tokyo Kanagawa Niigata Toyama Ishikawa Fukui Yamanashi Nagano Gifu Shizuoka Aichi Mie Shiga Kyoto Osaka Hyogo Nara Wakayama Tottori Shimane Okayama Hiroshima Yamaguchi Tokushima Kagawa Ehime Kochi Fukuoka Saga Nagasaki Kumamoto Oita Miyazaki Kagoshima Okinawa'.split(),1)}

def strval(x):
    if x is None:return ''
    if isinstance(x,(datetime.datetime,datetime.date,datetime.time)):return x.isoformat()
    if isinstance(x,(str,int,float,bool)):return str(x)
    return ''
def proper_header(x):return re.sub(r'\s+','',v2.hnorm(strval(x)))
def index(row):
    cols=[proper_header(x) for x in row];cnt=collections.Counter(cols)
    return {x:i for i,x in enumerate(cols) if x and cnt[x]==1}
def get(row,idx,keys):return v2.get([strval(x) for x in row],idx,[proper_header(k) for k in keys])
def get_header(row):
    idx=index(row)
    nf=next((proper_header(x) for x in NAME_FIELDS if proper_header(x) in idx),None)
    # Do not treat a lone title/name in a preamble as a table.
    support=set(proper_header(x) for x in ADDR_FIELDS+v2.LAT+v2.LON+v2.PREF+v2.LOCAL+v2.IDCOL+v2.CATEGORY+EN_FIELDS+['電話番号','概要','説明','開催日','開始日','利用時間','面積','指定日','休館日','郵便番号','分類','所在地_都道府県','設置場所','地点','時代'])
    if nf and (set(idx)&support) and len(idx)>=2:return idx,nf
    return None
def kind(title,idx):
    if EXCLUDE.search(title):return None
    k=v2.decide(title,list(idx))
    if k in ('scope_review','out_of_scope_statistics_or_inventory'):
        if re.search('寺社|神社|仏閣|名勝|庭園|道の駅|温泉|直売所|散策|名水|体験|農園|工芸|産業|観光|句碑|百景|特産|宿泊|施設|文化|公園|景観|歴史|自然|山岳',title):return 'municipal_listing'
        return None
    return k
def make_listing(dataset,key,source_key,loc,title,r,row,idx,nf,k,geometry=None,crs=None):
    name=get(row,idx,[nf])
    if not name or len(name)>400 or re.fullmatch(r'[\d./-]+',name):return None
    en=get(row,idx,EN_FIELDS) or None
    addr=get(row,idx,ADDR_FIELDS)
    p=get(row,idx,v2.PREF+['pref','prefecture']);city=get(row,idx,v2.LOCAL+['city'])
    if not addr:addr=''.join(dict.fromkeys(x for x in (p,city,get(row,idx,['所在地_町字']),get(row,idx,['所在地_番地以下'])) if x))
    codes=pref(p) or pref(addr)
    if not codes:
        code=v2.pcode(get(row,idx,v2.LCODE+['prefCode','cityCode']) or r.get('prefecture_code') or r.get('publisher_id') or '')
        if code:codes=[code]
        else:codes=pref(r.get('publisher',''))
    lat,lon=get(row,idx,v2.LAT),get(row,idx,v2.LON)
    pt=v2.coord(lat,lon,'source_catalog_coordinate') if lat and lon else None
    if geometry and geometry.get('type')=='Point':
        cs=geometry.get('coordinates') or []
        if len(cs)>=2:pt=v2.coord(cs[1],cs[0],'source_municipal_geometry',crs)
    cats=[title]+[get(row,idx,[x]) for x in v2.CATEGORY+['category','classification','施設カテゴリ','観光カテゴリ'] if get(row,idx,[x])]
    meta={'source_locator':loc,'original_id':get(row,idx,v2.IDCOL+['id','identification','identifierValue']) or None,'name_field':nf,'municipality_raw':city or None,'source_date_raw':r.get('source_modified'),'begin_date_raw':get(row,idx,['開始日','開催日','開催日時(表示用)']) or None,'end_date_raw':get(row,idx,['終了日']) or None,'status_current':'unverified'}
    o=v2.rec(dataset,key,name,k,[{'source_key':source_key,'locator':loc}],name_en=en,prefecture_codes=codes,address_raw=addr or None,address_role='source_listed_address' if addr else None,coordinates=[pt] if pt else [],categories=list(dict.fromkeys(cats)),category_codes=classify(dataset,cats),metadata=meta)
    if geometry and geometry.get('type')!='Point':
        o['geometry_reference']={'type':geometry.get('type'),'crs':crs,'locator':loc}
    return o
def table(rows,dataset,key,sk,title,r,locprefix):
    # Scan 40 records, including titles and notes. Choose a recognized header.
    it=iter(enumerate(rows,1));first=list(itertools.islice(it,40))
    selection=next(((n,idx,nf,k) for n,row in first if (h:=get_header(row)) for idx,nf in [h] if (k:=kind(title,idx))),None)
    if selection is None:return [],'header_or_scope_review'
    hn,idx,nf,k=selection;result=[]
    for n,row in itertools.chain((x for x in first if x[0]>hn),it):
        if not any(strval(x).strip() for x in row):continue
        if get_header(row):continue
        loc=f'{locprefix} row={n}'
        o=make_listing(dataset,key+':'+str(n),sk,loc,title,r,row,idx,nf,k)
        if o:result.append(o)
    return result,'normalized' if result else 'no_usable_rows'
def audit(family,sk,r,status,**kw):
    AUDIT.append(dict(family=family,source_key=sk,title=r.get('dataset_title') or r.get('title') or r.get('resource_name'),format=r.get('format'),status=status,**kw))
def initial_processed():
    keys=set();hashes=set();registries={}
    for layer in ('v1','v2'):
        root=ROOT/'data/normalized'/layer
        for p in root.glob('sources-*.zip') if layer=='v1' else [root/'source-register.zip']:
            with zipfile.ZipFile(p) as z:
                for l in z.read('sources.jsonl').splitlines():
                    x=json.loads(l);registries[x['source_key']]=x
        for p in root.glob('*-records-*.zip'):
            with zipfile.ZipFile(p) as z:
                for l in z.read('records.jsonl').splitlines():
                    x=json.loads(l)
                    keys.update(q['source_key'] for q in x['source_refs'])
    for k in keys:
        if k in registries:hashes.add(registries[k]['sha256'])
    return keys,hashes,registries
def structured():
    allout=collections.defaultdict(list)
    for family in FAMILIES:
        rr=[r for r in v2.manifest(family) if r.get('status')=='downloaded' and r.get('format') in ('XLSX','CSV','GEOJSON','KML','JSON')]
        for r in rr:
            fmt=r['format'];title=r.get('dataset_title') or r.get('title') or r.get('resource_name') or ''
            if r['sha256'] in PROCESSED_HASH:continue
            # Reattempt unrecognized CSV; previously skipped statistical sources remain excluded.
            if EXCLUDE.search(title):
                continue
            if fmt=='CSV' and family=='nature_round' and '山岳' in title:pass
            b,st=v2.read(r);sk=v2.addsrc(r,st)
            if r['sha256'] in SEEN_STRUCT:
                audit(family,sk,r,'exact_duplicate',same_as=SEEN_STRUCT[r['sha256']]);continue
            SEEN_STRUCT[r['sha256']]=sk
            arr=[];sheet_audit=[]
            try:
                if fmt=='XLSX':
                    w=load_workbook(io.BytesIO(b),read_only=True,data_only=True,keep_links=False)
                    for si,ws in enumerate(w.worksheets,1):
                        if EXCLUDE.search(ws.title):
                            sheet_audit.append({'sheet':ws.title,'status':'out_of_scope'});continue
                        if ws.max_column and ws.max_column>5000:
                            sheet_audit.append({'sheet':ws.title,'status':'wide_sheet_review'});continue
                        data,stt=table(ws.iter_rows(values_only=True),'municipal_xlsx',r['sha256'][:24]+':'+str(si),sk,title+' '+ws.title,r,f'Sheet {si} {ws.title}')
                        arr.extend(data);sheet_audit.append({'sheet':ws.title,'status':stt,'records':len(data)})
                    w.close()
                elif fmt=='CSV':
                    rd=csv.reader(io.StringIO(b.decode(r.get('encoding') or 'utf-8-sig'),newline=''),strict=True)
                    arr,stt=table(rd,'municipal_csv_recovery',r['sha256'][:24],sk,title,r,'CSV')
                elif fmt in ('GEOJSON','JSON'):
                    j=json.loads(b.decode('utf-8-sig'));features=None;rows=None
                    if isinstance(j,dict) and j.get('type')=='FeatureCollection':features=j.get('features')
                    elif isinstance(j,list):rows=j
                    elif isinstance(j,dict) and isinstance(j.get('dataset'),list):rows=j['dataset']
                    if features is not None:
                        crs='EPSG:4326' if not j.get('crs') else None
                        if j.get('crs'):
                            rawcrs=str(j['crs'])
                            if '4326' in rawcrs or 'CRS84' in rawcrs:crs='EPSG:4326'
                            elif '6668' in rawcrs:crs='EPSG:6668'
                        for i,f in enumerate(features,1):
                            q=f.get('properties') or {};geom=f.get('geometry') or None
                            if not isinstance(q,dict):continue
                            keys=list(q);idx=index(keys);nf=next((proper_header(x) for x in NAME_FIELDS if proper_header(x) in idx),None);k=kind(title,idx)
                            if nf and k:
                                o=make_listing('municipal_geojson',r['sha256'][:24]+':'+str(i),sk,'Feature '+str(i),title,r,list(q.values()),idx,nf,k,geom,crs)
                                if o:arr.append(o)
                    elif isinstance(rows,list):
                        for i,q in enumerate(rows,1):
                            if not isinstance(q,dict):continue
                            idx=index(list(q));nf=next((proper_header(x) for x in NAME_FIELDS if proper_header(x) in idx),None);k=kind(title,idx)
                            if nf and k:
                                o=make_listing('municipal_json',r['sha256'][:24]+':'+str(i),sk,'JSON item '+str(i),title,r,list(q.values()),idx,nf,k)
                                if o:arr.append(o)
                elif fmt=='KML':
                    root=etree.fromstring(b,parser=etree.XMLParser(resolve_entities=False,no_network=True))
                    for i,el in enumerate(root.xpath('//*[local-name()="Placemark"]'),1):
                        props={}
                        for e in el.xpath('.//*[local-name()="SimpleData"]'):
                            if e.get('name'):props[e.get('name')]=e.text
                        for e in el.xpath('.//*[local-name()="Data"]'):
                            if e.get('name'):props[e.get('name')]=''.join(e.xpath('./*[local-name()="value"]/text()'))
                        nm=''.join(el.xpath('./*[local-name()="name"]/text()')).strip()
                        if nm:props.setdefault('name',nm)
                        loc=''.join(el.xpath('./*[local-name()="address"]/text()')).strip()
                        if loc:props.setdefault('address',loc)
                        idx=index(list(props));nf=next((proper_header(x) for x in NAME_FIELDS if proper_header(x) in idx),None);k=kind(title,idx)
                        if not nf or not k:continue
                        geom=None;cx=el.xpath('./*[local-name()="Point"]/*[local-name()="coordinates"]/text()')
                        if cx:
                            xy=cx[0].strip().split(',')
                            try:geom={'type':'Point','coordinates':[float(x) for x in xy[:2]]}
                            except ValueError:pass
                        elif el.xpath('.//*[local-name()="Polygon" or local-name()="LineString"]'):geom={'type':'KMLGeometry'}
                        o=make_listing('municipal_kml',r['sha256'][:24]+':'+str(i),sk,'Placemark '+str(i),title,r,list(props.values()),idx,nf,k,geom,'EPSG:4326')
                        if o:arr.append(o)
            except (ValueError,UnicodeError,csv.Error,etree.XMLSyntaxError,zipfile.BadZipFile,OSError,KeyError,TypeError) as e:
                audit(family,sk,r,'parse_review',reason=type(e).__name__,sheets=sheet_audit);continue
            audit(family,sk,r,'normalized' if arr else 'header_or_scope_review',records=len(arr),sheets=sheet_audit)
            for x in arr:allout[x['dataset']].append(x)
        print('structured',family,{k:len(v) for k,v in allout.items()},flush=True)
    for ds,rows in sorted(allout.items()):v2.emit(ds,sorted(rows,key=lambda x:x['id']),5000)

def dbf_rows(b,encoding):
    n,hlen,rlen=struct.unpack_from('<IHH',b,4);fields=[];p=32
    while p<hlen and b[p]!=13:
        f=b[p:p+32];fields.append((f[:11].split(b'\0')[0].decode(encoding,errors='replace'),f[16]));p+=32
    if 1+sum(l for _,l in fields)>rlen or hlen+n*rlen>len(b):raise ValueError('DBF length mismatch')
    def it():
        for i in range(n):
            row=b[hlen+i*rlen:hlen+(i+1)*rlen];off=1;values={}
            for name,l in fields:
                x=row[off:off+l].decode(encoding,errors='replace').strip('\x00 ');off+=l
                if name not in values:values[name]=x
            yield row[:1]==b'*',values
    return n,it()
def shape_rows(b):
    if len(b)<100 or struct.unpack_from('>i',b,0)[0]!=9994:raise ValueError('bad SHP')
    p=100;i=0
    while p<len(b):
        if p+12>len(b):raise ValueError('truncated SHP')
        rec,words=struct.unpack_from('>ii',b,p);sz=words*2;p+=8;i+=1
        if sz<4 or p+sz>len(b):raise ValueError('bad shape length')
        t=struct.unpack_from('<i',b,p)[0]
        if t==0:bbox=None;point=None
        elif t in (1,11,21):
            x,y=struct.unpack_from('<dd',b,p+4);bbox=[x,y,x,y];point=[x,y]
        elif t in (3,5,8,13,15,18,23,25,28,31):
            bbox=list(struct.unpack_from('<dddd',b,p+4));point=None
        else:raise ValueError('unsupported SHP type '+str(t))
        if bbox is not None and (not all(math.isfinite(x) for x in bbox) or bbox[0]>bbox[2] or bbox[1]>bbox[3]):raise ValueError('invalid bbox')
        yield i,rec,t,bbox,point
        p+=sz
def shape_crs(prj,layer,series):
    if not prj and series=='ksj_lake':return 'EPSG:4612','JGD2000 / (B,L) from archived GML envelope'
    upper=prj.upper()
    if 'PROJCS' in upper:
        m=re.search(r'UTM[_ ]ZONE[_ ](\d+)(?:N)?',upper)
        if 'WGS_1984' in upper and m:return 'EPSG:'+str(32600+int(m[1])),'projection file'
        return None,'projection file (native projected coordinates)'
    if 'JGD_2011' in upper or 'JGD2011' in upper:return 'EPSG:6668','projection file'
    if 'JGD_2000' in upper or 'JGD2000' in upper:return 'EPSG:4612','projection file'
    if 'WGS_1984' in upper:return 'EPSG:4326','projection file'
    return None,'unknown'
def gv(d,*keys):
    return next((v2.val(d.get(k)) for k in keys if v2.val(d.get(k)) and '\ufffd' not in v2.val(d.get(k))),None)
def shape_adapter(family,r,series,layer,t,d):
    pc=r.get('prefecture_code');codes=[str(pc).zfill(2)] if pc is not None and str(pc).isdigit() and 1<=int(pc)<=47 else []
    addr=None;name=None;meta={};cats=[]
    if family=='nature_round':
        ds='giant_tree_points' if t in (1,11,21) else 'giant_tree_areas';name=gv(d,'名称','PLACE');addr=gv(d,'市町村名');species=gv(d,'樹種','SPECIES')
        meta={'species':species,'trunk_raw':gv(d,'樹幹'),'height_raw':gv(d,'樹高'),'survey_year_raw':gv(d,'調査年_西','調査年_和'),'survey_type':gv(d,'調査種別'),'source_tree_id':gv(d,'連番','ID','DB_key'),'access_status':'unverified'}
        cat='giant_tree';kind='natural_survey_feature';cats=['巨樹・巨木林調査']+([species] if species else [])
    elif series=='ksj_lake':
        ds='lakes';name=gv(d,'W09_001');code=v2.pcode(gv(d,'W09_002') or '');codes=[code] if code else [];meta={'municipality_code':gv(d,'W09_002'),'source_fields':{k:d[k] for k in ('W09_003','W09_004') if k in d},'edition':'2005'}
        cat='lake';kind='natural_area_feature';cats=['湖沼']
    elif series=='island_gis':
        ds='island_areas';name=gv(d,'A19_008','A19_009');addr=gv(d,'A19_007');meta={'region_id':gv(d,'A19_001'),'municipality_code':gv(d,'A19_002'),'island_region':gv(d,'A19_009'),'edition':'2017'}
        cat='island';kind='designated_region_geometry';cats=['離島振興対策実施地域']
    elif series in ('tidal_gis','ariake_tidal_gis'):
        ds='coastal_habitat';lab=layer.lower();isgrass='moba' in lab or 'seagrass' in lab
        isflat='higata' in lab or 'tidalflat' in lab
        habitat='seagrass' if isgrass else 'tidal_flat' if isflat else 'coastal_habitat_unspecified'
        cat=habitat;kind='environmental_geometry';cats=['藻場' if isgrass else '干潟' if isflat else '藻場・干潟関連地物']
        pp=gv(d,'pref','県')
        if pp:codes=pref(pp) or ([PC_EN[pp.lower()]] if pp.lower() in PC_EN else [])
        meta={'habitat_type':habitat,'source_prefecture_raw':pp,'sea_area':gv(d,'海域'),'area_ha_raw':gv(d,'area_ha','面積_ha'),'source_id':gv(d,'Id','ID'),'source_area_raw':gv(d,'area')}
    elif series=='natural_park':
        ds='natural_park_areas';name=gv(d,'OBJ_NAME');addr=gv(d,'CTV_NAME');meta={'layer_code':gv(d,'LAYER_NO'),'object_id':gv(d,'OBJECTID'),'survey_year_raw':gv(d,'FIS_YEAR'),'area_raw':gv(d,'AREA_SIZE'),'inside_outside_code':gv(d,'IOSIDE_DIV')}
        cat='nature_protection';kind='protected_area_geometry';cats=['自然公園地域']
    elif series=='airport':
        match=re.search(r'_(AirportReferencePoint|Airport|SurveyContent|TerminalBuilding)\.shp$',layer)
        if not match:raise ValueError('unknown airport layer')
        typ=match[1];ds={'Airport':'airport_areas','AirportReferencePoint':'airport_reference_points','SurveyContent':'airport_survey_features','TerminalBuilding':'airport_terminal_features'}[typ]
        name=gv(d,'C28_005');code=v2.pcode(gv(d,'C28_001') or '');codes=[code] if code else []
        cat='transport';kind='transport_airport_feature';cats=['空港GIS',typ];meta={'feature_id':gv(d,'C28_000'),'airport_classification':gv(d,'C28_008'),'operation_status_raw':gv(d,'C28_004'),'reference_point_id':gv(d,'C28_101'),'terminal_id':gv(d,'C28_102'),'edition':'2021'}
    elif series=='craft_gis':
        ds='okinawa_craft_areas';name=gv(d,'国指定品','県指定品','分類','品目');addr=gv(d,'市町村名');codes=['47'];meta={'national_designation_raw':gv(d,'国指定日'),'prefecture_designation_raw':gv(d,'県指定日'),'craft_classification':gv(d,'分類')}
        cat='craft_industry';kind='craft_region_geometry';cats=['伝統的工芸品']
    else:raise ValueError(series)
    return ds,name,kind,codes,addr,cats,[cat],meta
def shapes():
    total=collections.Counter()
    for family in ['nature_round','water_heritage','marine_round','marine_tourism','park_airport_gis','industry_supplement']:
        allout=collections.defaultdict(list)
        for r in v2.manifest(family):
            if r.get('status')!='downloaded' or r.get('format') not in ('SHAPE_ZIP','ZIP'):continue
            if family=='industry_supplement' and r.get('series')!='craft_gis':continue
            series=r.get('series') or family;b,st=v2.read(r);sk=v2.addsrc(r,st)
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                layers=[n for n in z.namelist() if n.lower().endswith('.shp')]
                if series=='airport':layers=[n for n in layers if 'UTF-8/' in n]
                for layer in sorted(layers):
                    stem=layer[:-4];names=z.namelist();dp=stem+'.dbf';pr=stem+'.prj'
                    if dp not in names:raise ValueError('missing dbf '+layer)
                    prj=z.read(pr).decode('ascii',errors='replace') if pr in names else ''
                    if series=='ksj_lake' and not prj:
                        xml=next(n for n in names if n.endswith('.xml') and not n.startswith('KS-META'))
                        assert b'JGD2000 / (B, L)' in z.read(xml)
                    crs,basis=shape_crs(prj,layer,series)
                    encoding='utf-8' if 'UTF-8/' in layer else 'cp932'
                    if stem+'.cpg' in names:
                        enc=z.read(stem+'.cpg').decode('ascii',errors='ignore').strip()
                        if enc.lower() in ('utf-8','utf8','65001'):encoding='utf-8'
                    n,db=dbf_rows(z.read(dp),encoding);layerid=v2.sha((sk+'\n'+layer).encode())[:24]
                    LAYERS[layerid]={'layer_id':layerid,'source_key':sk,'shape_member':layer,'dbf_member':dp,'prj_member':pr if pr in names else None,'crs':crs,'crs_basis':basis,'native_crs_wkt':prj or None,'attribute_encoding':encoding,'attribute_rows':n}
                    count=0;deleted=0
                    for shape,attr in itertools.zip_longest(shape_rows(z.read(layer)),db):
                        if shape is None or attr is None:raise ValueError('shape/dbf row count mismatch '+layer)
                        i,rec,t,bbox,pt=shape;isdeleted,d=attr;count+=1
                        ds,name,k,codes,addr,cats,cat,meta=shape_adapter(family,r,series,layer,t,d)
                        meta['dbf_deleted']=isdeleted;deleted+=isdeleted
                        loc=f'{layer}#record={i}'
                        coords=[]
                        if pt and crs in ('EPSG:4612','EPSG:6668','EPSG:4326'):
                            p=v2.coord(pt[1],pt[0],'source_shape_point',crs)
                            if p:coords=[p]
                        o=v2.rec(ds,layerid+':'+str(i),name,k,[{'source_key':sk,'locator':loc}],prefecture_codes=codes,address_raw=addr,address_role='source_region_or_municipality' if addr else None,coordinates=coords,categories=cats,category_codes=cat,metadata=meta,geometry_index={'layer_id':layerid,'record_ordinal':i,'shp_record_number':rec,'shape_type':t,'bbox_native':bbox,'crs':crs,'storage':'original_shape_geometry'})
                        allout[ds].append(o)
                    if count!=n:raise ValueError('shape count mismatch')
                    LAYERS[layerid]['feature_count']=count;LAYERS[layerid]['deleted_dbf_rows']=deleted
            audit(family,sk,r,'normalized_shape_layers')
        for ds,rows in sorted(allout.items()):v2.emit(ds,rows,5000);total[ds]+=len(rows)
        print('GIS',family,{k:len(v) for k,v in allout.items()},flush=True)
    expected={'giant_tree_points':36830,'giant_tree_areas':1045,'lakes':556,'island_areas':264,'coastal_habitat':132824,'natural_park_areas':18961,'airport_areas':108,'airport_reference_points':97,'airport_survey_features':3904,'airport_terminal_features':96,'okinawa_craft_areas':116}
    if dict(total)!=expected:raise ValueError(f'GIS manifest count mismatch {dict(total)}')
    return dict(total)
def japansearch():
    m=json.loads((ROOT/'data/manifests/japansearch.json').read_text());p=m['files'][0];r=dict(p,resource_url=m['scroll_api_url'],publisher=m['publisher'],license_id=m['metadata_license'],license_url=m['license_url'],retrieved_at=m['retrieved_at'])
    b,st=v2.read(r);sk=v2.addsrc(r,st);out=[];seen=set()
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for x in m['members']:
            bb=z.read(x['archive_member']);assert len(bb)==x['bytes'] and v2.sha(bb)==x['sha256']
            if x['role']!='api_response':continue
            data=json.loads(bb)
            assert len(data['list'])==x['records']
            for f in data['list']:
                c=f['common'];id=f['id'];assert id not in seen;seen.add(id)
                name=v2.val(c.get('title')) or None;en=v2.val(c.get('titleEn')) or None
                loc=' / '.join(c.get('location') or []);xy=c.get('coordinates') or {};pt=v2.coord(xy.get('lat'),xy.get('lon'),'source_metadata_location')
                cats=['文化財デジタルコンテンツ']+[x for x in str(f.get('cb1-21-s') or '').split(',') if x]
                out.append(v2.rec('japansearch_metadata',id,name,'cultural_content_metadata',[{'source_key':sk,'locator':x['archive_member']+'#'+id}],name_en=en,prefecture_codes=pref(loc),address_raw=loc or None,address_role='subject_associated_location' if loc else None,coordinates=[pt] if pt else [],categories=cats,category_codes=classify('japansearch_metadata',cats),metadata={'media_item_title_ja':f.get('cb1-2-s'),'media_item_title_en':f.get('cb1-3-s'),'subject_id_raw':f.get('cb1-16-s'),'content_type':c.get('contentsType'),'description_ja':c.get('description'),'description_en':c.get('descriptionEn'),'source_page':c.get('linkUrl'),'metadata_only':True}))
    assert len(out)==m['unique_metadata_records']==3688
    v2.emit('japansearch_metadata',out,2000);print('JapanSearch',len(out),flush=True)

def selected_html():
    specs={
        ('satoyama','site_detail'):('satoyama_sites','natural_site','里地里山'),
        ('water_source_forests','detail'):('water_source_forests','natural_site','水源の森百選'),
        ('water_towns','detail'):('water_towns','region','水の郷'),
        ('industry_supplement','infra_facility_detail'):('infra_facilities','infrastructure_listing','インフラツーリズム'),
        ('industry_supplement','water_history_detail'):('water_history','heritage_listing','水土里の足跡'),
        ('industry_round','agriculture_gi_detail'):('agriculture_gi','regional_product','地理的表示登録'),
        ('national_park_tourism','course_detail'):('national_park_courses','route','国立公園モデルコース'),
        ('national_park_tourism','park_overview'):('national_park_overviews','region','国立公園'),
        ('designated_nature','ecotourism_certified_detail'):('ecotourism_plans','regional_plan','エコツーリズム認定全体構想'),
        ('designated_nature','waterfowl_detail'):('waterfowl_centres','place','水鳥・湿地センター'),
        ('heritage_stories','story'):('heritage_stories','interpretive_text','日本遺産ストーリー'),
        ('tourism_routes','cycle_detail'):('cycle_routes','route','ナショナルサイクルルート'),
        ('lighthouses','meiji_detail'):('lighthouse_details','heritage_listing','明治期灯台'),
    }
    for (family,series),(ds,k,cat) in specs.items():
        out=[]
        for r in v2.manifest(family):
            if r.get('status')!='downloaded' or r.get('series')!=series:continue
            b,st=v2.read(r);sk=v2.addsrc(r,st)
            try:
                b.decode('utf-8-sig');p=html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
            except UnicodeDecodeError:p=html.fromstring(b)
            name=''
            if family=='satoyama' or family=='water_source_forests' or (family=='designated_nature' and series=='waterfowl_detail'):name=r.get('index_label') or ''
            elif family=='water_towns':name=r.get('page_title') or ''
            elif family=='industry_round':name=re.sub(r'^第\d+号[:：]\s*','',str(r.get('page_title') or '')).split('：農林水産省')[0]
            elif series=='water_history_detail':name=(r.get('page_title') or '').split('：農林水産省')[0]
            else:name=re.split(r'\s*[｜|]\s*',r.get('page_title') or '')[0]
            name=clean(name)
            if not name:raise ValueError('missing source title '+sk)
            code=r.get('prefecture_code');codes=[str(code).zfill(2)] if code and str(code).isdigit() and 1<=int(code)<=47 else pref(r.get('index_prefecture',''))
            if family=='heritage_stories':codes=pref(r.get('index_label',''))
            meta={x:r[x] for x in ('site_id','index_id','story_id','park','registration_number','registration_status') if x in r}
            meta['source_page_title']=r.get('page_title');meta['status_current']='unverified'
            # Specific labelled table/dl fields only. Do not extract contact or owner fields.
            addr=None
            for dt in p.xpath('//dt|//th'):
                field=clean(dt.text_content()).rstrip('：:')
                if field in ('所在地','位置','場所','所在地・アクセス'):
                    nxt=dt.getnext()
                    if nxt is not None and nxt.tag in ('dd','td'):
                        a=clean(nxt.text_content())
                        if a and len(a)<300 and not re.search(r'TEL|電話|FAX|メール|@',a):addr=a;break
            if not codes and addr:codes=pref(addr)
            key=str(r.get('site_id') or r.get('index_id') or r.get('story_id') or r.get('registration_number') or v2.sha(r['resource_url'].encode())[:24])
            out.append(v2.rec(ds,key,name,k,[{'source_key':sk,'locator':'official detail page'}],prefecture_codes=codes,address_raw=addr,address_role='source_listed_location' if addr else None,categories=[cat],category_codes=classify(ds,[cat]),metadata=meta))
        v2.emit(ds,out,5000);print('HTML',ds,len(out),flush=True)
def parse_html(b):
    try:
        b.decode('utf-8-sig')
        return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
    except UnicodeDecodeError:
        return html.fromstring(b)

def table_rows(t):
    return [[clean(c.text_content()) for c in tr.xpath('./th|./td')] for tr in t.xpath('.//tr')]

def more_html():
    wetlands={}
    for r in v2.manifest('water_heritage'):
        if r.get('status')!='downloaded' or r.get('series')!='important_wetland':continue
        b,st=v2.read(r);sk=v2.addsrc(r,st);p=parse_html(b)
        count=0
        for ti,t in enumerate(p.xpath('//table'),1):
            rows=table_rows(t)
            if not rows or rows[0][:4]!=['番号','市町村','湿地名','ふりがな']:continue
            for i,row in enumerate(rows[1:],2):
                if len(row)<4 or not re.fullmatch(r'\d+',row[0]) or not row[2]:continue
                key=str(int(row[0]));w=wetlands.setdefault(key,{'names':set(),'addresses':set(),'readings':set(),'prefs':set(),'refs':[]})
                w['names'].add(row[2]);w['addresses'].add(row[1]);w['readings'].add(row[3]);w['prefs'].add(r['prefecture_code']);w['refs'].append({'source_key':sk,'locator':f'table={ti};row={i};designation={key}'})
                count+=1
        audit('water_heritage',sk,r,'normalized' if count else 'header_or_scope_review')
    out=[]
    for key,w in sorted(wetlands.items(),key=lambda kv:int(kv[0])):
        if len(w['names'])!=1:raise ValueError('wetland name discrepancy '+key)
        addr=' / '.join(sorted(w['addresses']))
        out.append(v2.rec('important_wetlands',key,next(iter(w['names'])),'designated_natural_area',w['refs'],prefecture_codes=sorted(w['prefs']),address_raw=addr,address_role='source_designated_municipalities',categories=['重要湿地'],category_codes=['nature'],metadata={'reading_variants':sorted(w['readings']),'designation_number':key}))
    assert len(out)==633,len(out)
    v2.emit('important_wetlands',out);print('HTML important_wetlands',len(out),flush=True)
    for family,series,ds in [('historic_places','history_city_detail','historical_cities'),('tourism_routes','trail_region','long_trail_courses'),('tourism_routes','hokkaido_detail','hokkaido_trail_courses')]:
        out=[]
        for r in v2.manifest(family):
            if r.get('status')!='downloaded' or r.get('series')!=series:continue
            b,st=v2.read(r);sk=v2.addsrc(r,st);p=parse_html(b);before=len(out)
            if series=='history_city_detail':
                names=[clean(h.text_content())[:-5] for h in p.xpath('//h3') if clean(h.text_content()).endswith('の基本情報')]
                if len(names)==1:
                    name=names[0]
                    out.append(v2.rec(ds,sk,name,'historical_region',[{'source_key':sk,'locator':'h3: '+name+'の基本情報'}],prefecture_codes=pref(name),address_raw=name,address_role='source_certified_city',categories=['歴史まちづくり認定都市'],category_codes=['heritage']))
            elif series=='trail_region':
                for ti,box in enumerate(p.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," c-trailSlider__box ")]'),1):
                    titles=box.xpath('.//div[contains(concat(" ",normalize-space(@class)," ")," c-trailSlider__title ")]')
                    if len(titles)!=1:continue
                    fields={}
                    for t in box.xpath('.//table'):
                        fields.update({x[0]:x[1] for x in table_rows(t) if len(x)==2})
                    name=clean(titles[0].text_content());name=re.sub(r'^\s*\d+\s*[.．]\s*','',name)
                    heads=box.xpath('preceding::h2[1]');region=clean(heads[0].text_content()) if heads else ''
                    out.append(v2.rec(ds,sk+':'+str(ti),name,'route',[{'source_key':sk,'locator':f'course-card={ti}'}],prefecture_codes=pref(region),address_raw=fields.get('区間'),address_role='source_route_section' if fields.get('区間') else None,categories=['長距離自然歩道'],category_codes=['nature','route'],metadata={'distance_raw':fields.get('距離'),'difficulty_raw':fields.get('難易度'),'highlights_raw':fields.get('みどころ'),'regional_heading':region}))
            else:
                for ti,t in enumerate(p.xpath('//table'),1):
                    rows=table_rows(t)
                    if not rows or not ({'コース名','コース一覧'} & set(rows[0])) or '起点' not in rows[0] or '終点' not in rows[0]:continue
                    namecol='コース名' if 'コース名' in rows[0] else 'コース一覧'
                    idx={x:i for i,x in enumerate(rows[0])}
                    for i,row in enumerate(rows[1:],2):
                        if len(row)!=len(rows[0]):continue
                        if not row[idx[namecol]] or not re.fullmatch(r'[0-9]+|[a-zA-Z]',row[0]):continue
                        fields=dict(zip(rows[0],row));name=fields[namecol];addr=fields['起点']+' ～ '+fields['終点']
                        out.append(v2.rec(ds,sk+':'+str(ti)+':'+str(i),name,'route',[{'source_key':sk,'locator':f'table={ti};row={i}'}],prefecture_codes=['01'],address_raw=addr,address_role='source_route_section',categories=['北海道自然歩道'],category_codes=['nature','route'],metadata={'source_course_number':row[0],'distance_raw':fields.get('距離（Km）') or fields.get('距離（km）'),'usage_type':fields.get('利用タイプ'),'waypoints_raw':fields.get('主要経過地'),'status_current':'unverified'}))
            audit(family,sk,r,'normalized' if len(out)>before else 'header_or_scope_review')
        expected={'historical_cities':102,'long_trail_courses':1275,'hokkaido_trail_courses':289}
        assert len(out)==expected[ds],(ds,len(out))
        v2.emit(ds,out,5000);print('HTML',ds,len(out),flush=True)

def inventory():
    inv=[];v3keys={r['source_key'] for r in AUDIT if r['status'] in ('normalized','normalized_shape_layers')}
    # Actual source register entries used by IDs in v3 are collected during final scan.
    for fn in sorted((ROOT/'data/manifests').glob('*.json')):
        fam=fn.stem
        if fam in ('coverage','japansearch'):continue
        for r in v2.manifest(fam):
            if not isinstance(r,dict):continue
            url=r.get('resource_url') or r.get('url');h=r.get('sha256')
            if not url:continue
            sk=v2.sha((url+'\n'+h).encode())[:24] if h else None
            status=r.get('status','unknown')
            if status not in ('downloaded','saved'):state='not_saved_'+status
            elif sk in BASE_USED or h in PROCESSED_HASH:state='previous_layer_or_exact_original'
            elif sk in V3_USED:state='v3_normalized'
            elif sk in v2.SOURCES:state='v3_review_or_alias'
            else:
                fmt=(r.get('format') or '').upper()
                if fam=='jta' or EXCLUDE.search(r.get('dataset_title') or r.get('title') or ''):state='statistics_or_non_tourism_review'
                elif fmt in ('PDF','XLS','XLSX','CSV','HTML','JSON','KML','GEOJSON','SHAPE_ZIP','ZIP'):state='manual_adapter_pending'
                else:state='other_format_review'
            inv.append({'manifest':fam,'source_key':sk,'url':url,'title':r.get('dataset_title') or r.get('title') or r.get('page_title'),'format':r.get('format'),'source_status':status,'normalization_status':state,'sha256':h})
    for k in V3_USED:
        r=v2.SOURCES[k]
        if r['resource_url'].startswith('https://jpsearch.go.jp/') and not any(x['source_key']==k for x in inv):
            inv.append({'manifest':'japansearch','source_key':k,'url':r['resource_url'],'title':'Japan Search metadata','format':'ZIP','source_status':'downloaded','normalization_status':'v3_normalized','sha256':r['sha256']})
    return inv

def main():
    global ROOT,OUT,AUDIT,LAYERS,BASE_USED,PROCESSED_HASH,SEEN_STRUCT,V3_USED
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));ap.add_argument('--out',type=Path,default=Path('data/normalized/v3'));a=ap.parse_args()
    ROOT=a.root.resolve();OUT=(ROOT/a.out).resolve()
    if any(OUT.is_relative_to(ROOT/'data'/x) for x in ('raw','archives','manifests','normalized/v1','normalized/v2')):raise ValueError('output overlaps originals/base layer')
    OUT.mkdir(parents=True,exist_ok=True)
    v2.ROOT=ROOT;v2.OUT=OUT;v2.SOURCES={};v2.ZIPS={};v2.VERIFIED=set();v2.ARTIFACTS=[];v2.IDS=set();v2.STATS=collections.defaultdict(collections.Counter);v2.TYPES=collections.Counter();v2.PREFS=set();v2.PARTS=collections.Counter()
    AUDIT=[];LAYERS={};SEEN_STRUCT={};BASE_USED,PROCESSED_HASH,base_reg=initial_processed()
    structured();gis=shapes();japansearch();selected_html();more_html()
    finalize(gis)
def finalize(gis):
    global V3_USED
    V3_USED=set()
    for art in v2.ARTIFACTS:
        with zipfile.ZipFile(OUT/art['path']) as z:
            for l in z.read(art['member']).splitlines():
                x=json.loads(l);V3_USED.update(r['source_key'] for r in x['source_refs'])
    inv=inventory()
    v2.writezip('source-register.zip','sources.jsonl',[x for _,x in sorted(v2.SOURCES.items())])
    v2.writezip('geometry-layers.zip','layers.jsonl',[x for _,x in sorted(LAYERS.items())])
    v2.writezip('adapter-audit.zip','audit.jsonl',AUDIT)
    for i in range(0,len(inv),5000):v2.writezip(f'original-inventory-{i//5000+1:02}.zip','inventory.jsonl',inv[i:i+5000])
    base=json.loads((ROOT/'data/normalized/v2/summary.json').read_text())['combined_records']
    s={'schema_version':'3.0-incremental','base_layers':['data/normalized/v1','data/normalized/v2'],'base_records':base,'new_records':len(v2.IDS),'combined_records':base+len(v2.IDS),'datasets':{k:dict(v) for k,v in v2.STATS.items()},'type_counts':dict(v2.TYPES),'geometry_index_features':sum(gis.values()),'gis_counts':gis,'geometry_layers':len(LAYERS),'source_register_records':len(v2.SOURCES),'used_source_keys':len(V3_USED),'raw_members_sha256_verified':len(v2.VERIFIED),'adapter_audit_status':dict(collections.Counter(x['status'] for x in AUDIT)),'inventory_status':dict(collections.Counter(x['normalization_status'] for x in inv)),'pending_by_format':dict(collections.Counter(x['format'] or 'unspecified' for x in inv if x['normalization_status'] in ('manual_adapter_pending','other_format_review','v3_review_or_alias'))),'pending_by_manifest':dict(collections.Counter(x['manifest'] for x in inv if x['normalization_status'] in ('manual_adapter_pending','other_format_review','v3_review_or_alias'))),'automatic_cross_source_merges':0,'within_source_official_id_merges':['important_wetlands'],'artifacts':v2.ARTIFACTS}
    (OUT/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print('TOTAL',s['new_records'],s['combined_records'],s['geometry_index_features'],s['raw_members_sha256_verified'],'ZIP bytes',sum(x['bytes'] for x in s['artifacts']),flush=True)
if __name__=='__main__':main()

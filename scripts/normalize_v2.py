#!/usr/bin/env python3
"""HERMES incremental v2: CSV catalog records and national transport GIS.
Offline, no external requests. Preserve v1 and source originals.
"""
import argparse, collections, csv, hashlib, io, json, math, re, unicodedata, zipfile
from pathlib import Path
from lxml import etree
from normalize_v1 import clean, norm, pref, classify, PC

FAMILIES=['bodik','regional','regional_supplement','municipal_batch','candidate_round','ibaraki_supplement','historic_places','local_experience','industry_round']
NAMES=['名称','施設名','文化財名','観光地名','イベント名','施設名称','公園名称','公園名','文化財名称','観光施設名','観光ポイント_名称','観光地点名称','遺跡名称','遺跡名','施設_名称','公園_名称','観光地_名称','都市公園の名称','名称(必須)','観光スポット名','スポット名','名称(日本語)','名称(表記)','名称1(表記)','文化資産等の名称','寺社名・遺跡名','埋蔵文化財_名称','直売所の名称','店名','施設名所','名前','name','NAME']
ENGLISH=['名称_英語','名称英語','名称(英語)','名称_英字','名称_英字(半角英数字)','名称(英字)','名称_英語表記','施設_名称(英字)','イベント名_英語','埋蔵文化財_名称(英字)','観光ポイント_名称(英字)','施設名(英語)','英語名称','英語名']
ADDRESS=['所在地_連結表記','住所','所在地','場所_住所','観光地_所在地','施設_所在地','施設_住所','埋蔵文化財_所在地','住所1','住所(表記)','所在地(住所)','address','ADDRESS']
LAT=['緯度','位置情報(緯度)','場所_緯度','施設_緯度','観光ポイント_緯度','埋蔵文化財_緯度','latitude','Latitude','LATITUDE','lat']
LON=['経度','位置情報(経度)','場所_経度','施設_経度','観光ポイント_経度','埋蔵文化財_経度','longitude','Longitude','LONGITUDE','lon','lng']
PREF=['所在地_都道府県','都道府県名','都道府県']
LOCAL=['所在地_市区町村','市区町村名','市区町村','市町村名','市町名']
LCODE=['所在地_全国地方公共団体コード','都道府県コード又は市区町村コード','全国地方公共団体コード','団体コード','市区町村コード','自治体コード']
CATEGORY=['文化財分類','種類','指定区分','カテゴリ','カテゴリー','分類','POIコード','イベント種類','文化資産等の種別','埋蔵文化財_種別']
IDCOL=['ID','NO','No','No.','番号','管理番号','埋蔵文化財_ID','施設ID']
SKIP_TITLE=re.compile(r'統計|利用状況|利用者数|入込客数|観光客数|気象|マーケティング|調査結果|決算|歳入|予算|選定数|交通量|意識調査|来訪者数|鑑賞者数|議事録|審議会|作品一覧|コレクション|ベンチ設置|遊具情報|街灯設置|トイレ設置|アンケート|運行実績')
PLACEHOLDER={'','-','―','－','なし','不明','null','none','n/a','nan','未入力','未定','名称','施設名','公園名','イベント名','タイトル','文化財名'}
def sha(b):return hashlib.sha256(b).hexdigest()
def hnorm(s):return unicodedata.normalize('NFKC',str(s)).replace('\ufeff','').strip()
def val(s):
    a=clean(str(s or ''))
    return '' if norm(a) in PLACEHOLDER else a
def get(row,idx,keys):
    for k in keys:
        j=idx.get(k)
        if j is not None and j<len(row) and (v:=val(row[j])):return v
    return ''
def pcode(s):
    s=hnorm(s)
    if re.fullmatch(r'\d{2}|\d{5,6}',s) and 1<=int(s[:2])<=47:return s[:2]
    return None
def preferred_pref(row,idx,r,addr):
    # Explicit place-location information first; publisher code only as fallback.
    found=pref(get(row,idx,PREF)) or pref(addr)
    if not found:
        x=pcode(get(row,idx,LCODE))
        if x:found=[x]
    if not found:
        found=pref(r.get('publisher',''))
        x=pcode(r.get('prefecture_code') or r.get('publisher_id') or '')
        if not found and x:found=[x]
    return found
def decide(title,header):
    if SKIP_TITLE.search(title):return 'out_of_scope_statistics_or_inventory'
    if any(c in header for c in ['イベント名','開催日時(表示用)','イベント名_英語','イベント種類']):return 'event_listing'
    if re.search('イベント|祭り|行事|祭事',title):return 'event_listing'
    if any(c in header for c in ['文化財分類','文化財名','文化財名称','文化資産等の名称','埋蔵文化財_名称']) or re.search('文化財|文化資産|史跡|遺跡|寺院跡|歴史的',title):return 'heritage_listing'
    if re.search('公園|緑地|庭園|広場',title):return 'park_listing'
    if re.search('観光|名所|景勝|名勝|博物館|美術館|観光地|寺社|神社|自然|直売所|地産地消|工芸|農業体験|体験|酒蔵|ホテル|宿泊|旅館|温泉|施設|名産|名物|観光資源|郷土|句碑|百景|歴史|文化|キャンプ|遺産|特産|公共施設',title):return 'municipal_listing'
    return 'scope_review'
def coord(lat,lon,role,crs=None):
    try:
        y,x=float(lat),float(lon)
    except (ValueError,TypeError):return None
    if not (math.isfinite(x) and math.isfinite(y) and 20<=y<=46 and 122<=x<=154):return None
    return {'type':'Point','coordinates':[x,y],'crs':crs,'role':role}
def addsrc(r,storage,locator=None):
    k=sha((r.get('resource_url') or r['url']).encode()+b'\n'+r['sha256'].encode())[:24]
    out={a:r[a] for a in ('publisher','retrieved_at','sha256','bytes','license_evidence_url','policy_url','dataset_url','source_url','attribution','source_modified','catalog_metadata_modified') if a in r}
    out.update(source_key=k,resource_url=r.get('resource_url') or r['url'],license_id=r.get('license_id') or r.get('license'),license_url=r.get('license_url') or r.get('terms_url') or r.get('license_evidence_url') or r.get('policy_url'),license_url_kind='license_or_terms' if r.get('license_url') or r.get('terms_url') else 'source_license_evidence_or_policy',storage=storage)
    if not out['license_id'] or not out['license_url']:raise ValueError('missing license '+out['resource_url'])
    SOURCES[k]=out
    return k
def read(r):
    if r.get('archive') and r.get('archive_member'):
        p=r['archive']
        if p not in ZIPS:ZIPS[p]=zipfile.ZipFile(ROOT/p)
        b=ZIPS[p].read(r['archive_member']);storage={'archive':p,'archive_member':r['archive_member']}
    else:
        p=r.get('raw_path') or r.get('path');b=(ROOT/p).read_bytes();storage={'path':p}
    if sha(b)!=r['sha256'] or len(b)!=r['bytes']:raise ValueError('raw mismatch '+str(storage))
    VERIFIED.add(tuple(sorted(storage.items())))
    return b,storage
def manifest(n):
    p=ROOT/'data/manifests'/f'{n}_records.zip'
    if p.exists():
        with zipfile.ZipFile(p) as z:m=json.loads(z.read(next(x for x in z.namelist() if x.endswith('.json'))))
    else:m=json.loads((ROOT/'data/manifests'/f'{n}.json').read_text())
    return m.get('resources',m.get('records',[]))
def rec(dataset,key,name,kind,refs,**kw):
    out={'id':dataset+':'+key,'source_id':key,'dataset':dataset,'record_type':kind,'name_ja':name,'name_en':None,'name_key':norm(name) if name else None,
    'prefecture_codes':[],'address_raw':None,'address_role':None,'coordinates':[],'categories':[],'category_codes':[],'source_refs':refs}
    out.update(kw);return out
def writezip(name,member,items):
    p=OUT/name;b=''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)+'\n' for x in items).encode()
    info=zipfile.ZipInfo(member,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(p,'w') as z:z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
    ARTIFACTS.append({'path':name,'records':len(items),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes()),'member':member})
def emit(dataset,rows,part_size=10000):
    # write + maintain aggregates; dataset may be emitted once per group
    ct=STATS[dataset]
    for r in rows:
        if r['id'] in IDS:raise ValueError('duplicate ID '+r['id'])
        IDS.add(r['id']);ct['records']+=1
        ct['named_records']+=bool(r['name_ja'] or r['name_en'])
        ct['with_english_name']+=bool(r['name_en'])
        ct['with_address']+=bool(r['address_raw'])
        ct['with_coordinates']+=bool(r['coordinates'])
        ct['with_prefecture']+=bool(r['prefecture_codes'])
        ct['with_geometry']+=bool(r.get('geometry'))
        PREFS.update(r['prefecture_codes'])
        TYPES[r['record_type']]+=1
    for i in range(0,len(rows),part_size):
        PARTS[dataset]+=1
        writezip(f'{dataset}-records-{PARTS[dataset]:03}.zip','records.jsonl',rows[i:i+part_size])

def csv_adapters():
    staged=[];seen_hash={}
    for family in FAMILIES:
        selected=[r for r in manifest(family) if r.get('status')=='downloaded' and (family=='bodik' or r.get('format')=='CSV')]
        for r in selected:
            b,storage=read(r);key=addsrc(r,storage)
            title=r.get('dataset_title') or r.get('title') or r.get('resource_name') or ''
            audit={'family':family,'source_key':key,'title':title,'declared_data_rows':r.get('rows',r.get('csv_rows'))}
            # Exact bytes processed only once; aliases remain traceable.
            if r['sha256'] in seen_hash:
                audit.update(status='exact_duplicate_source',same_as=seen_hash[r['sha256']]);AUDIT.append(audit);continue
            seen_hash[r['sha256']]=key
            try:
                rd=csv.reader(io.StringIO(b.decode(r.get('encoding') or 'utf-8-sig'),newline=''),strict=True)
                header=next(rd,[])
            except (UnicodeError,csv.Error) as ex:
                audit.update(status='parse_review',reason=str(ex));AUDIT.append(audit);continue
            h=[hnorm(x) for x in header];freq=collections.Counter(h)
            idx={s:i for i,s in enumerate(h) if s and freq[s]==1}
            kind=decide(title,h)
            namefields=(['イベント名','タイトル']+NAMES if kind=='event_listing' else NAMES)
            nf=next((x for x in namefields if x in idx),None)
            if not nf or kind in ('out_of_scope_statistics_or_inventory','scope_review'):
                audit.update(status='header_review' if not nf and kind not in ('out_of_scope_statistics_or_inventory','scope_review') else kind,header=h[:100]);AUDIT.append(audit);continue
            # Read without assuming blank rows count as source data. CSV record
            # ordinal 1 means header, even when quoted fields span physical lines.
            data=0;written=0;unmapped=0;invalid=0;otherlang=0
            try:
                local=[]
                for i,row in enumerate(rd,2):
                    if not any(x.strip() for x in row):continue
                    data+=1
                    if len(row)<len(h) and len(row)<=idx[nf]:unmapped+=1;continue
                    name=val(row[idx[nf]])
                    if not name or len(name)>500:unmapped+=1;continue
                    # Avoid treating clearly non-Japanese names as Japanese.
                    english=get(row,idx,ENGLISH) or None
                    if not re.search(r'[ぁ-ヿ㐀-鿿]',name) and re.search(r'[A-Za-z]',name):
                        if english is None and nf in ('NAME','name'):english=name
                    addr=get(row,idx,ADDRESS)
                    pc=get(row,idx,PREF);city=get(row,idx,LOCAL)
                    if not addr:
                        addr=''.join(dict.fromkeys(x for x in (pc,city,get(row,idx,['所在地_町字']),get(row,idx,['所在地_番地以下'])) if x))
                    codes=preferred_pref(row,idx,r,addr)
                    lat,lon=get(row,idx,LAT),get(row,idx,LON)
                    pt=coord(lat,lon,'source_catalog_coordinate') if lat and lon else None
                    if (lat or lon) and not pt:invalid+=1
                    cats=[title]+[val(row[idx[x]]) for x in CATEGORY if x in idx and idx[x]<len(row) and val(row[idx[x]])]
                    # Explicit old date often appears in event and catalog versions;
                    # no claim of current operation or event occurrence.
                    meta={'source_family':family,'source_row':i,'original_id':get(row,idx,IDCOL) or None,'name_field':nf,
                          'publisher_municipality_raw':r.get('publisher'),'municipality_raw':city or None,'name_reading':get(row,idx,['名称_カナ','イベント名_カナ','名称カナ']) or None,
                          'source_date_raw':r.get('source_modified'),'begin_date_raw':get(row,idx,['開始日','開催日','開催日時(表示用)']) or None,'end_date_raw':get(row,idx,['終了日']) or None,'status_current':'unverified'}
                    if kind=='heritage_listing':meta['designation_date_raw']=get(row,idx,['文化財指定日','指定年月日','指定日']) or None
                    rr=rec('municipal_csv',r['sha256'][:24]+':'+str(i),name,kind,[{'source_key':key,'locator':f'CSV record {i}'}],name_en=english,
                           prefecture_codes=codes,address_raw=addr or None,address_role='source_listed_address' if addr else None,
                           coordinates=[pt] if pt else [],categories=list(dict.fromkeys(cats)),category_codes=classify('municipal_csv',cats),metadata=meta)
                    local.append(rr);written+=1
            except csv.Error as ex:
                audit.update(status='parse_review',reason=str(ex));AUDIT.append(audit);continue
            audit.update(status='normalized' if local else 'no_usable_names',nonempty_records=data,normalized_records=written,skipped_names=unmapped,unusable_coordinates=invalid,name_field=nf)
            declared=audit.get('declared_data_rows')
            if declared is not None and isinstance(declared,int) and declared!=data:audit['count_difference']=data-declared
            AUDIT.append(audit);staged.extend(local)
        print(f'{family}: {len(selected)} CSV sources reviewed, cumulative {len(staged)} records',flush=True)
    staged.sort(key=lambda x:x['id'])
    emit('municipal_csv',staged,5000)
    # Candidate groups strong enough to be useful: exact normalized name and
    # source-stated address, from differing source documents. No merging.
    groups=collections.defaultdict(list)
    for r in staged:
        if r['address_raw'] and len(norm(r['address_raw']))>=5:
            groups[(r['name_key'],norm(r['address_raw']))].append(r)
    for (n,a),rs in sorted(groups.items()):
        if len({r['source_refs'][0]['source_key'] for r in rs})>1:
            CANDIDATES.append({'name_key':n,'address_key':a,'record_ids':sorted(r['id'] for r in rs),'reason':'exact_normalized_name_and_address_multiple_source_documents','status':'review_required'})

def transport():
    rs=manifest('national')
    rail=next(r for r in rs if r.get('id')=='rail')
    b,st=read(rail);key=addsrc(rail,st)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for dataset,suffix,expected in [('rail_stations','_Station.geojson',10234),('rail_sections','_RailroadSection.geojson',21933)]:
            m=next(n for n in z.namelist() if n.endswith(suffix) and '/UTF-8/' in n)
            d=json.loads(z.read(m));assert len(d['features'])==expected
            crs='EPSG:6668' # corresponding PRJ explicitly GCS_JGD_2011
            assert b'JGD_2011' in z.read(m.replace('.geojson','.prj'))
            out=[]
            for i,f in enumerate(d['features'],1):
                p=f['properties'];g=f['geometry']
                name=val(p.get('N02_005') if dataset=='rail_stations' else p.get('N02_003'))
                if not name:name=None
                if g['type'] not in ('LineString','MultiLineString'):raise ValueError('rail geometry '+g['type'])
                points=g['coordinates'] if g['type']=='LineString' else [v for line in g['coordinates'] for v in line]
                if not points or any(not coord(v[1],v[0],'geometry_vertex',crs) for v in points):raise ValueError('rail invalid coordinate')
                # Preserve full original line geometry, without inventing station entrances.
                meta={'operator':p.get('N02_004'),'line_name':p.get('N02_003'),'railway_type_code':p.get('N02_001'),'operator_type_code':p.get('N02_002'),'station_id':p.get('N02_005c'),'station_group_id':p.get('N02_005g'),'edition':'2025'}
                out.append(rec(dataset,str(i),name,'transport_station_feature' if dataset=='rail_stations' else 'transport_line_feature',[{'source_key':key,'locator':m+'#feature='+str(i)}],geometry=dict(g,crs=crs),categories=['鉄道駅' if dataset=='rail_stations' else '鉄道路線'],category_codes=['transport'],metadata=meta))
            emit(dataset,out,6000);print(dataset,len(out),flush=True)
    bus=next(r for r in rs if r.get('id')=='bus');b,st=read(bus);key=addsrc(bus,st)
    total=0
    with zipfile.ZipFile(io.BytesIO(b)) as outer:
        for m in sorted(outer.namelist()):
            match=re.fullmatch(r'P11-22_(\d{2})_GML\.zip',m)
            if not match:continue
            code=match[1];out=[]
            with zipfile.ZipFile(io.BytesIO(outer.read(m))) as inner:
                xml=next(n for n in inner.namelist() if n.endswith('.xml') and 'KS-META' not in n)
                root=etree.fromstring(inner.read(xml))
                gml='http://schemas.opengis.net/gml/3.2.1';ksj='http://nlftp.mlit.go.jp/ksj/schemas/ksj-app';xl='http://www.w3.org/1999/xlink'
                q=lambda ns,n:f'{{{ns}}}{n}'
                envelope=root.find('.//'+q(gml,'EnvelopeWithTimePeriod'))
                if envelope is None or envelope.get('srsName')!='JGD2011 / (B, L)':raise ValueError('unexpected bus CRS')
                points={}
                for e in root.findall(q(gml,'Point')):
                    y,x=e.findtext(q(gml,'pos')).split();p=coord(y,x,'source_bus_stop_point','EPSG:6668')
                    if not p:raise ValueError('invalid bus point '+code)
                    points[e.get(q(gml,'id'))]=p
                used=set()
                for e in root.findall(q(ksj,'BusStop')):
                    sid=e.get(q(gml,'id'));loc=e.find(q(ksj,'loc')).get(q(xl,'href')).lstrip('#')
                    if loc not in points:raise ValueError('unresolved point '+loc)
                    used.add(loc);name=val(e.findtext(q(ksj,'bsn'))) or None
                    routes=[{'name':x.findtext(q(ksj,'brn')),'type_code':x.findtext(q(ksj,'brt'))} for x in e.findall(q(ksj,'bri'))]
                    out.append(rec('bus_stops',code+':'+sid,name,'transport_stop_feature',[{'source_key':key,'locator':m+'/'+xml+'#'+sid}],prefecture_codes=[code],coordinates=[points[loc]],categories=['バス停留所'],category_codes=['transport'],metadata={'operator':e.findtext(q(ksj,'boc')),'routes':routes,'edition':'2022'}))
                if used!=set(points):raise ValueError('bus geometry coverage mismatch '+code)
            total+=len(out);emit('bus_stops',out,10000)
        if total!=278515:raise ValueError('bus count mismatch '+str(total))
    print('bus_stops',total,flush=True)
def main():
    global ROOT,OUT,SOURCES,ZIPS,VERIFIED,ARTIFACTS,AUDIT,IDS,STATS,TYPES,PREFS,PARTS,CANDIDATES
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));ap.add_argument('--out',type=Path,default=Path('data/normalized/v2'));a=ap.parse_args()
    ROOT=a.root.resolve();OUT=(ROOT/a.out).resolve()
    if any(OUT.is_relative_to(ROOT/'data'/x) for x in ('raw','archives','manifests')) or OUT==ROOT/'data/normalized/v1':raise ValueError('output overlaps source or v1')
    OUT.mkdir(parents=True,exist_ok=True)
    SOURCES={};ZIPS={};VERIFIED=set();ARTIFACTS=[];AUDIT=[];IDS=set();STATS=collections.defaultdict(collections.Counter);TYPES=collections.Counter();PREFS=set();PARTS=collections.Counter();CANDIDATES=[]
    csv_adapters();transport()
    writezip('source-register.zip','sources.jsonl',[v for _,v in sorted(SOURCES.items())])
    writezip('csv-audit.zip','audit.jsonl',AUDIT)
    writezip('match-candidates.zip','candidates.jsonl',CANDIDATES)
    v1=json.loads((ROOT/'data/normalized/v1/summary.json').read_text())
    docs_used={a['source_key'] for a in AUDIT if a['status']=='normalized'}
    stats={'schema_version':'2.0-incremental','base_layer':'data/normalized/v1','base_records':v1['records'],'new_records':len(IDS),'combined_records':len(IDS)+v1['records'],'datasets':{k:dict(v) for k,v in STATS.items()},'type_counts':dict(TYPES),'source_register_records':len(SOURCES),'raw_members_sha256_verified':len(VERIFIED),'csv_sources_with_normalized_records':len(docs_used),'csv_audit_status':dict(collections.Counter(x['status'] for x in AUDIT)),'csv_sources_reviewed':len(AUDIT),'exact_name_address_candidate_groups':len(CANDIDATES),'automatic_cross_source_merges':0,'prefectures_present':sorted(PREFS),'artifacts':ARTIFACTS}
    (OUT/'summary.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    for z in ZIPS.values():z.close()
    print('TOTAL',len(IDS),'combined',stats['combined_records'],'verified input',len(VERIFIED),'ZIP bytes',sum(x['bytes'] for x in ARTIFACTS),flush=True)
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Curated residual table adapters. Source row indices are pinned to the v4 audit hash.
Preserve source editions and distinguish facilities, products, events, and natural features.
"""
import argparse,collections,csv,io,json,re,zipfile
from pathlib import Path
from openpyxl import load_workbook
import normalize_v2 as v
import normalize_v4 as n
from normalize_v1 import pref,classify

PIN='4f0df0d6c7f0e302bf83b3dcf40b8de111b71fc6085fb479340b27af8544e218'
PENDING={'manual_semantic_adapter_pending','reference_index_or_policy_review'}
OUT=collections.defaultdict(list)
# row -> dataset, type, category, source name header, explicit prefecture fallback
S={}
def spec(ids,ds,kind,cat,name,pr=''):
    for i in ids:S[i]=(ds,kind,cat,name,pr)
spec([3],'municipal_heritage_supplement','heritage_listing','指定文化財','名称','大阪府')
spec([4],'municipal_tourism_supplement','place','観光施設','名称','長崎県')
spec([5],'municipal_event_supplement','event_listing','イベント','Event','鹿児島県')
spec([6],'municipal_tourism_supplement','place','観光地点','観光地点等名','広島県')
spec(range(9,13),'hot_spring_sources','natural_feature','温泉源泉','源泉名')
spec([14,15],'roadside_stations_supplement','place','道の駅','駅名')
spec([16],'historic_hotel_registry_ja','historical_listing','登録ホテル','施設名称')
spec([17,18],'historic_hotel_registry_en','historical_listing','登録宿泊施設','Accommodadation Name')
spec([258],'municipal_heritage_supplement','heritage_listing','歴史的風致形成建造物','指定名称','奈良県')
spec([260],'municipal_heritage_supplement','heritage_listing','句碑','句碑名','三重県')
spec([261,262],'municipal_tourism_supplement','place','観光名所・寺社','地物型_名称','愛知県')
spec([263],'municipal_tourism_supplement','place','みどころ','ゆうぞう','東京都')
spec([535,536,538,539],'traditional_craft_products','regional_product','伝統工芸品','工芸品名','三重県')
spec([537],'craft_experience_supplement','experience_listing','伝統工芸品見学・体験','工芸品名','栃木県')
spec([540,541],'farm_experience_supplement','experience_listing','農業体験受入先','受入農家名')
spec([587],'craft_workshops','organization_listing','伝統工芸工房','屋号・会社名','東京都')
spec([588,589,590],'local_food_supplement','business_listing','地産地消推進店','お店の名称','福岡県')
spec([593],'local_food_supplement','business_listing','地場もの協力店','店名','石川県')
spec(range(594,597),'local_food_supplement','business_listing','農産物直売所・地産地消店','SAFIELD000','新潟県')
spec([597,598],'local_food_supplement','experience_listing','市民農園・朝市','SAFIELD000','新潟県')
spec([599],'local_food_supplement','business_listing','工場併設直売所','事業者名','静岡県')
spec([600,601],'farm_experience_supplement','experience_listing','市民農園','農園名')
spec([605],'local_food_supplement','business_listing','地域産品施設','施設名所','福井県')
spec([768],'municipal_heritage_supplement','heritage_listing','指定重要文化財','名称1','神奈川県')
spec([769,770],'municipal_park_supplement','land_parcel_listing','緑地構成筆','緑地名','愛知県')
spec([771],'municipal_park_supplement','park_listing','地域広場','広場名','愛知県')
spec([773],'roadside_stations_supplement','place','道の駅','道の駅名','滋賀県')
spec([774],'municipal_tourism_supplement','place','観光施設','z','滋賀県')
spec([778],'historic_document_places','historical_listing','歴史資料掲載項目','項目名','大阪府')
spec([779],'municipal_park_supplement','park_listing','都市公園','Name','奈良県')
spec([780],'municipal_tourism_supplement','place','観光地','観光名称','徳島県')
spec([784],'kumamoto_tour_courses','route','観光コース','course_name','熊本県')
spec([786],'municipal_museum_supplement','place','資料館','名称','熊本県')
spec([787,792],'municipal_heritage_supplement','heritage_listing','指定文化財','名称又は物件','大分県')
spec([797,817],'municipal_heritage_supplement','heritage_listing','指定文化財','名称及び物件','大分県')
spec([798],'roadside_stations_supplement','place','道の駅','駅名')
spec([825],'municipal_park_supplement','park_listing','公園','ParkName','福島県')
spec([827],'municipal_park_supplement','park_listing','公園・児童遊園・緑地','ページタイトル','東京都')
spec([865],'municipal_park_supplement','park_listing','都市公園','名称','神奈川県')
spec([871],'botanical_specimens','natural_feature','園内植物','植物名','山口県')
spec([872,873],'municipal_tourism_supplement','place','観光施設','名称','静岡県')
spec([1046],'mountain_summits','natural_feature','山岳標高点','山名<山頂名>')
spec([1047],'municipal_tourism_supplement','place','観光地点','観光地点等名','福井県')
spec([1048],'roadside_stations_supplement','place','道の駅','駅名','福井県')
spec([1083,1084],'municipal_tourism_supplement','place','観光地物・地点','地物・地点_名称','東京都')
spec([1185],'dam_card_distribution','distribution_listing','ダムカード配布場所','ダム名')
spec([1087],'municipal_event_supplement','event_listing','イベント・祭り','イベント・祭りの名称','富山県')
def h(x):return re.sub(r'\s+','',v.hnorm(x or ''))
def val(x):return n.text(x)
def get(d,*ks):return next((d[h(k)] for k in ks if d.get(h(k))), '')
def point(lat,lon):
    def angle(x):
        m=re.fullmatch(r'(\d+)°(\d+)[′\']([\d.]+)[″"]',x)
        if m:
            x,y,z=map(float,m.groups());return x+y/60+z/3600 if y<60 and z<60 else ''
        return x
    return v.coord(angle(val(lat)),angle(val(lon)),'source_listed_point')
def emit(ds,kind,cat,sk,loc,name,addr='',pr='',lat='',lon='',en='',meta=None,extra=None):
    name=val(name);en=val(en);addr=val(addr)
    if not (name or en) or (name and (len(name)>300 or re.fullmatch(r'[\d.,\s-]+',name) or re.search(r'^(合計|総計|小計|計$|備考|注[：:]|※|資料|出典|名称$|工芸品名$|空欄|なし$|－$|未設定$)',name))):return False
    codes=pref(addr) or n.localpref(pr) or pref(pr)
    p=point(lat,lon);key=v.sha((sk+'\n'+loc).encode())[:24]
    record=v.rec(ds,key,name or None,kind,[{'source_key':sk,'locator':loc}],name_en=en or None,prefecture_codes=sorted(set(codes)),address_raw=addr or None,address_role='source_listed_region_or_location' if addr else None,coordinates=[p] if p else [],categories=[cat],category_codes=classify(ds,[cat]),metadata=meta or {})
    if extra:record.update(extra)
    OUT[ds].append(record);return True
def sheets(b,r,fmt):
    if fmt=='XLSX':
        w=load_workbook(io.BytesIO(b),read_only=True,data_only=True)
        try:
            for sh in w:yield 'sheet='+sh.title,[list(map(val,row)) for row in sh.iter_rows(values_only=True,max_col=min(sh.max_column or 100,100))]
        finally:w.close()
    else:
        for enc in dict.fromkeys([r.get('encoding') or 'utf-8-sig','utf-8-sig','cp932','shift_jis']):
            try:rr=list(csv.reader(io.StringIO(b.decode(enc),newline=''),strict=True));break
            except (UnicodeError,csv.Error,LookupError):continue
        else:raise ValueError('CSV decode failed')
        yield 'csv',rr
def structured(i,b,sk,r,x):
    ds,kind,cat,nm,pr=S[i];nn=h(nm)
    count=0
    for sheet,rows in sheets(b,r,x.get('format')):
        hi=next((j for j,row in enumerate(rows[:25]) if nn in [h(y) for y in row]),None)
        if hi is None:continue
        header=list(map(h,rows[hi]))
        # Hotel registry repeats its name/ID in a second, enriched block.
        if i==16:
            assert header[3:6]==['登録番号','施設名称','住所']
        for j,row in enumerate(rows[hi+1:],hi+2):
            d=dict(zip(header,row))
            name=d.get(nn,'')
            if h(name) in {nn,'名称又は物件','名称及び物件'}:continue
            if i in (17,18):en=name;name=''
            else:en=get(d,'名称_英語','名称_英字','地物・地点_名称_英字')
            if i in (540,541) and not re.search(r'農園|果樹園|ファーム|牧場|農場|組合|法人|会社|園$|農業|農家',name):continue # omit bare personal names
            if i==537:
                operator=get(d,'運営者')
                if operator and re.search(r'組合|センター|会|会社|工房|窯|館|店|陶|株式会社|有限会社|園|施設',operator):name=name+'（'+operator+'）'
            addr=get(d,'所在地_連結表記','住所_連結表記','連結表記','地物型_住所_表記','所在地（指定地）','所在地','住所','Address','Location','開催場所','湧出地','設置場所','所在','市町名')
            # Sennan field mixes place and manager; excluded on purpose.
            if i==3:addr=''
            if i==1185:
                addr=get(d,'配布場所の住所'); station=get(d,'配布場所')
                if not (name and station):continue
                name=name+'（'+station+'）'
            if i in (769,770):addr='愛知県豊田市'+get(d,'構成筆')
            if i==771 and addr:addr='愛知県豊田市'+addr
            if i==825:addr=''.join(get(d,k) for k in ['Prefecture','City','Quarter','Neighbourhood','BlockNumber'])
            if i in range(594,599):addr=get(d,'SAFIELD001') # verified address column in these exports
            p=get(d,'ダム所在県名','都道府県名','都道府県','所在地_都道府県','住所_都道府県','Prefecture') or pr or r.get('publisher','')
            if not n.localpref(p) and not pref(p):
                code=v.pcode(get(d,'全国地方公共団体コード','地物・地点_全国地方公共団体コード','地物型_ID_全国地方公共団体コード','市区町村コード') or r.get('prefecture_code') or '')
                if code:
                    from normalize_v1 import PC
                    p=next((k for k,z in PC.items() if z==code),p)
            lat=get(d,'緯度','Latitude','latitude','CenterLatitude','地物型_地理座標_緯度','緯度_世界測地系','地理座標_緯度','地物・地点_緯度','地物・地点_地理座標_緯度')
            lon=get(d,'経度','Longitude','longitude','CenterLongitude','地物型_地理座標_経度','経度_世界測地系','地理座標_経度','地物・地点_経度','地物・地点_地理座標_経度')
            meta={'source_title':x['title'],'status_current':'unverified'}
            if i in (769,770):meta['parcel_area_raw']=get(d,'台帳地積(m2)','台帳地積(m²)','台帳地積(㎡)')
            for field,aliases in {'listing_id':['ID','No.','No','番号','指定番号','管理番号','登録番号','Registration Number','ParkNO','course_key','地物・地点_ID','連番','SAUID'],'source_category':['種別','分類','観光地点等分類','観光地点等大分類','公園種別','ParkType','ジャンル','部類','区分','業種名','科'],'reading':['ふりがな','名称_カナ','山名よみ<山頂名よみ>'],'date_raw':['Date','指定年月日','開催時期','登録年月日'],'altitude_m_raw':['標高値(m)'],'source_route_name':['街道等名'],'description_ja':['description','解説','地物型_説明','地物・地点_説明']}.items():
                a=get(d,*aliases)
                if a:meta[field]=a
            if i==1185:meta.update({'dam_name':get(d,'ダム名'),'distribution_location':get(d,'配布場所'),'as_of':'2026-10-01','distribution_times_raw':get(d,'配布日時'),'version':get(d,'ver'),'river':get(d,'河川名')})
            if i in (17,18):
                from normalize_v1 import PC
                names='Hokkaido Aomori Iwate Miyagi Akita Yamagata Fukushima Ibaraki Tochigi Gunma Saitama Chiba Tokyo Kanagawa Niigata Toyama Ishikawa Fukui Yamanashi Nagano Gifu Shizuoka Aichi Mie Shiga Kyoto Osaka Hyogo Nara Wakayama Tottori Shimane Okayama Hiroshima Yamaguchi Tokushima Kagawa Ehime Kochi Fukuoka Saga Nagasaki Kumamoto Oita Miyazaki Kagoshima Okinawa'.split()
                m=re.search(r'[, ]([A-Za-z]+)(?:[- ](?:ken|fu|to|prefecture))?[, ]*$',addr,re.I)
                if m and m.group(1).lower() in [z.lower() for z in names]:
                    code=f'{[z.lower() for z in names].index(m.group(1).lower())+1:02d}';p=next(k for k,z in PC.items() if z==code)
            if i in (16,17,18):meta['registry_as_of']='2018-12-31';meta['accommodation_type']='旅館' if i==18 else 'ホテル'
            if i==1046 and not (lat and lon and get(d,'標高値(m)')):continue
            if i in (787,792) and not (get(d,'指定年月日') or addr):continue
            count+=emit(ds,kind,cat,sk,f'{sheet};row={j}',name,addr,p,lat,lon,en,meta)
    return count

def special(i,b,sk,r,x):
    c=0
    if i==13:
        for j,row in enumerate(json.loads(b),1):
            assert row['type']=='Park'
            d={k:val(y.get('value')) for k,y in row.items() if isinstance(y,dict)}
            c+=emit('municipal_park_supplement','park_listing','公園',sk,f'json={j}',d.get('name'),d.get('postalAddress'),d.get('prefecture'),d.get('latitude'),d.get('longitude'),meta={'listing_id':row['id'],'source_category':d.get('parkType'),'status_current':'unverified'})
    elif i==8:
        for sheet,rows in sheets(b,r,'CSV'):
            for j,row in enumerate(rows,1):
                if len(row)<11 or row[0]!='173240' or row[3:5]!=['石川県','川北町']:continue
                c+=emit('municipal_tourism_supplement','place','観光施設',sk,f'csv;row={j}',row[5],row[10],row[3],en=row[7],meta={'listing_id':row[2],'status_current':'unverified'})
    elif i==7:
        for sheet,rows in sheets(b,r,'XLSX'):
            assert rows[3][3]=='公園の名称'
            for j,row in enumerate(rows[4:],5):
                for k in (3,5,7,9,11):
                    if k+1>=len(row) or not row[k] or not re.search(r'\d',row[k+1]):continue
                    c+=emit('municipal_park_supplement','park_listing','公園',sk,f'{sheet};row={j};column={k+1}',row[k],rows[2][k], '富山県',meta={'area_raw':row[k+1],'status_current':'unverified'})
    elif i==259:
        for sheet,rows in sheets(b,r,'CSV'):
            assert rows[0][:5]==['管理番号','街道等名','街道ルート名','過去経路','緯度・経度変換後文字列']
            for j,row in enumerate(rows[1:],2):
                if len(row)!=5:continue
                line=[]
                for pair in row[4].split():
                    a=pair.split(',');p=point(*a) if len(a)==2 else None
                    if not p:line=[];break
                    line.append(p['coordinates'])
                if len(line)<2:continue
                c+=emit('historic_road_segments','route','歴史街道',sk,f'csv;row={j}',row[2] or row[1],pr='三重県',meta={'listing_id':row[0],'route_name':row[1],'past_route_flag':row[3]},extra={'geometry':{'type':'LineString','coordinates':line,'crs':None}})
    elif i==868:
        for sheet,rows in sheets(b,r,'XLSX'):
            if len(rows)<3 or '博物館' not in rows[0][0]:continue
            for j,row in enumerate(rows[2:],3):
                if not re.fullmatch(r'\d+',row[0]) or len(row)<14:continue
                c+=emit('municipal_museum_supplement','place','登録博物館・博物館相当施設',sk,f'{sheet};row={j}',row[1],pr='岐阜県',meta={'listing_id':row[0],'status_current':'unverified'})
    elif i in {575,577,581,582,583,584,585,586,1179,1181,1182}:
        p=n.v3.parse_html(b)
        if i==1181:
            for j,h3 in enumerate(p.xpath('//h3'),1):
                label=val(h3.text_content())
                m=re.fullmatch(r'(.+?)[（(]([^）)]+)[）)]',label)
                if not m or not h3.xpath('.//a[contains(@href,"ramsarleaflet")]'):continue
                c+=emit('ramsar_wetlands','designated_natural_area','ラムサール条約湿地',sk,f'h3={j}',m[1],meta={'reading':m[2]})
        else:
            for ti,t,rr in n.tables(p):
                if not rr:continue
                hd=list(map(h,rr[0][1]))
                for j,row in rr[1:] if i!=1179 else rr:
                    if i in (575,577) and hd[:3]==['管区','標識名','所在地'] and len(row)>=3 and row[1] and pref(row[2]):
                        c+=emit('lighthouse_designations','place','明治期灯台' if i==575 else 'デザイン灯台',sk,n.loc(ti,j),row[1],row[2])
                    elif i in range(581,587) and hd[:3]==['都道府県','灯台名','所在地'] and len(row)==5 and n.localpref(row[0]):
                        c+=emit('lighthouse_card_locations','distribution_listing','灯台カード提供場所',sk,n.loc(ti,j),row[1],row[2],row[0],meta={'poster_location':row[3]})
                    elif i==1179 and ti in {6,9,12,15,18,21,24,27,30} and len(row)==1 and '／' in row[0]:
                        pr,name=row[0].split('／',1)
                        if n.localpref(pr):c+=emit('selected_bathing_beaches','place','快水浴場百選',sk,n.loc(ti,j),name,pr,pr)
                    elif i==1182 and hd[:5]==['No.','資産名','所在地','記載年','区分'] and len(row)==5 and row[0].isdigit():
                        c+=emit('world_heritage_properties','designated_area','世界遺産',sk,n.loc(ti,j),row[1],row[2],meta={'inscription_year_raw':row[3],'classification':row[4]})
    elif i in {1167,1168}:
        import fitz,unicodedata
        with fitz.open(stream=b,filetype='pdf') as d:
            for pi,page in enumerate(d,1):
                for ti,t in enumerate(page.find_tables().tables,1):
                    rr=t.extract()
                    if not rr:continue
                    hd=[h(unicodedata.normalize('NFKC',z or '')) for z in rr[0]]
                    if i==1167 and hd[:6]==['都道府県名','市町村名','ため池名']*2:
                        for j,row in enumerate(rr[1:],2):
                            for k in (0,3):
                                pr,city,name=row[k:k+3]
                                if n.localpref(pr) and name:c+=emit('selected_irrigation_ponds','place','ため池百選',sk,f'page={pi};table={ti};row={j};col={k+3}',name, val(pr)+val(city),pr)
                    elif i==1168 and hd[:3]==['No.','所在地','棚田名']:
                        for j,row in enumerate(rr[1:],2):
                            if len(row)!=3 or not re.fullmatch(r'\d+',val(row[0])):continue
                            addr=unicodedata.normalize('NFKC',val(row[1]));name=unicodedata.normalize('NFKC',val(row[2]))
                            if pref(addr):c+=emit('terraced_rice_field_heritage','designated_area','つなぐ棚田遺産',sk,f'page={pi};table={ti};row={j}',name,addr,meta={'listing_id':row[0]})
    return c

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));a=p.parse_args();root=a.root.resolve();out=root/'data/normalized/v5';out.mkdir(parents=True,exist_ok=True)
    v.ROOT=root;v.OUT=out;v.SOURCES={};v.ZIPS={};v.VERIFIED=set();v.ARTIFACTS=[];v.IDS=set();v.STATS=collections.defaultdict(collections.Counter);v.TYPES=collections.Counter();v.PREFS=set();v.PARTS=collections.Counter()
    pp=root/'data/normalized/v4/residual-audit.zip';assert v.sha(pp.read_bytes())==PIN
    with zipfile.ZipFile(pp) as z:prior=[json.loads(l) for l in z.read('audit.jsonl').splitlines()]
    cache={};audit=[];seen={};used=set()
    for i,x in enumerate(prior):
        if x['v4_status'] not in PENDING:continue
        f=x['manifest']
        if f not in cache:
            cache[f]={}
            for r in v.manifest(f):
                key=(r.get('resource_url') or r.get('url'),r.get('sha256'))
                if key not in cache[f] or r.get('archive_member') or r.get('path') or r.get('raw_path'):cache[f][key]=r
        r=cache[f][(x['url'],x['sha256'])];b,sk=n.source(r);assert sk==x['source_key']
        state=x['v4_status'];reason='not yet semantically resolved';c=0
        if x['sha256'] in seen:
            state='exact_bytes_already_normalized';reason='same original SHA-256 as '+seen[x['sha256']]
        elif i in S or i in {7,8,13,259,868,575,577,581,582,583,584,585,586,1167,1168,1179,1181,1182}:
            c=structured(i,b,sk,r,x) if i in S else special(i,b,sk,r,x)
            if c:
                state='v5_records_normalized';reason='curated named-field adapter';seen[x['sha256']]=sk;used.add(sk)
                if i in {15,539}:
                    ds=S[i][0];current=OUT[ds][-c:];other_index={15:14,539:535}[i]
                    other_key=prior[other_index]['source_key']
                    older=[z for z in OUT[ds][:-c] if z['source_refs'][0]['source_key']==other_key]
                    def fingerprint(z):return (z['name_ja'],z['address_raw'],json.dumps(z['coordinates'],sort_keys=True))
                    by={fingerprint(z):z for z in older}
                    if len(by)==len(older)==len(current) and len({fingerprint(z) for z in current})==c and set(by)=={fingerprint(z) for z in current}:
                        for z in current:by[fingerprint(z)]['source_refs'].extend(z['source_refs'])
                        del OUT[ds][-c:];c=0;state='matching_parallel_listing';reason='one-to-one identical name, address and coordinate projection; retained both source locators'
            else:reason='adapter found no safe named data rows'
            print(i,x['title'],c,flush=True)
        elif i in set(range(828,864))|set(range(810,816))|set(range(1050,1083))|{762,763,764,777,781,793,794,795,796,809,818,819,820,821,822,823,824,864,866,867,1049,1088}:
            state='statistics_or_non_tourism';reason='verified header indicates aggregate statistics, non-tourism survey, or park equipment (not distinct destinations)'
        elif i in {782,783}:
            state='reference_schema_document';reason='Kumamoto course export field specification, not data rows'
        elif i in {788,789,790,791}:
            state='historical_edition_review';reason='older Oita city cultural-property tables; latest edition prioritized; may include historical-only records'
        audit.append(dict(x,v4_audit_index=i,v5_status=state,v5_records=c,v5_reason=reason))
    for ds,rr in sorted(OUT.items()):
        if rr:v.emit(ds,rr,5000)
    v.writezip('residual-audit.zip','audit.jsonl',audit);v.writezip('source-register.zip','sources.jsonl',[v.SOURCES[k] for k in sorted(v.SOURCES)])
    base=json.loads((root/'data/normalized/v4/summary.json').read_text())['combined_records']
    s={'schema_version':'5.0-incremental','base_layers':['v1','v2','v3','v4'],'base_records':base,'new_records':len(v.IDS),'combined_records':base+len(v.IDS),'datasets':{k:dict(c) for k,c in v.STATS.items()},'type_counts':dict(v.TYPES),'source_register_records':len(v.SOURCES),'raw_members_sha256_verified':len(v.VERIFIED),'used_source_keys':len(used),'residual_audit_rows':len(audit),'residual_status':dict(collections.Counter(x['v5_status'] for x in audit)),'automatic_cross_source_merges':0,'artifacts':v.ARTIFACTS}
    (out/'summary.json').write_text(json.dumps(s,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print('TOTAL',s['new_records'],s['combined_records'],s['residual_status'],flush=True)
if __name__=='__main__':main()

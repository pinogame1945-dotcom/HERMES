#!/usr/bin/env python3
"""Offline, reproducible normalization of downloaded, rights-reviewed HERMES originals.
Python 3.10+, lxml. Never fetches, geocodes, translates or modifies raw assets.
"""
import argparse, collections, csv, hashlib, html as stdhtml, io, json, re, unicodedata, zipfile
from pathlib import Path
from urllib.parse import urljoin, urlparse
from lxml import html, etree

PREFS="北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 富山県 石川県 福井県 山梨県 長野県 岐阜県 静岡県 愛知県 三重県 滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県".split()
PC={p:f"{i:02}" for i,p in enumerate(PREFS,1)}
def sha(b): return hashlib.sha256(b).hexdigest()
def clean(s): return re.sub(r"\s+"," ",s or "").strip()
def norm(s): return clean(unicodedata.normalize("NFKC",s or "")).casefold()
def txt(e): return clean(e.text_content()) if e is not None else ""
def one(e,x): return next(iter(e.xpath(x)),None)
def cls(e,c): return e.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," '+c+' ")]')
def ct(e,c): return txt(next(iter(cls(e,c)),None))
def page(b):
    # All selected source families have UTF-8 inputs, except older GSI pages
    # whose original declared encoding is used if UTF-8 decoding fails.
    try: return html.fromstring(b.decode('utf-8-sig'))
    except UnicodeDecodeError: return html.fromstring(b)
def pref(s): return sorted(set(PC[p] for p in PREFS if p in (s or "")))
def point(lat,lon,role):
    try: lat,lon=float(lat),float(lon)
    except (ValueError,TypeError): return None
    if not 20<=lat<=46 or not 122<=lon<=154: return None
    return {"type":"Point","coordinates":[lon,lat],"crs":"EPSG:4326" if role=="source_monument_point" else None,"role":role}
def source_ref(r,locator=None):
    if not r.get('archive') or not r.get('archive_member') or not r.get('sha256') or not r.get('license_id') or not r.get('license_url'): raise ValueError(r.get('resource_url'))
    k=sha((r['resource_url']+'\n'+r['sha256']).encode())[:24]
    SOURCES[k]={a:r[a] for a in ('resource_url','publisher','license_id','license_url','license_evidence_url','attribution','retrieved_at','sha256','bytes','archive','archive_member') if a in r}
    return dict(source_key=k,locator=locator)
def record(dataset,key,kind,name,refs,**attrs):
    if not name or not key: raise ValueError((dataset,key,name))
    rid=dataset+':'+str(key)
    if rid in IDS: raise ValueError('duplicate record '+rid)
    IDS.add(rid)
    o=dict(id=rid,dataset=dataset,source_id=str(key),record_type=kind,name_ja=name,name_key=norm(name),name_en=None,prefecture_codes=[],address_raw=None,coordinates=[],categories=[],source_refs=refs)
    o.update(attrs)
    if o['name_en']:o['name_en']=clean(o['name_en'])
    o['category_codes']=classify(dataset,o['categories'])
    o['address_role']={
        'tagengo':'associated_location', 'gsi_landforms':'administrative_area',
        'kawamachi':'river_system_or_region', 'japan_heritage_components':'listed_municipality',
        'kcloud':'historical_catalog_address',
    }.get(dataset,'source_location') if o['address_raw'] else None
    return o
def classify(dataset,cats):
    fixed={'forest_recreation':'forest','gsi_landforms':'landform','disaster_monument':'disaster_heritage',
           'kawamachi':'waterfront','scenic_routes':'scenic_route','regional_cuisine':'regional_food',
           'japan_heritage_components':'heritage'}
    codes={fixed[dataset]} if dataset in fixed else set()
    # Controlled, deliberately broad taxonomy. Source labels stay unchanged.
    rules=[('religious_site',r'神社|仏閣|寺院|教会'),('historic_site',r'史跡|歴史|城跡|遺跡'),
           ('museum',r'博物館|美術館|資料館'),('built_facility',r'建造物|建築|施設'),
           ('nature',r'自然|山岳|海岸|河川|水のある風景|山や植物|動・植物|地形'),
           ('wildlife',r'生き物|動物|植物'),('garden_park',r'公園|庭園'),
           ('hot_spring',r'温泉'),('event',r'祭|行事|イベント'),('food',r'料理|食べる|飲食|食文化'),
           ('lodging',r'泊まる|旅館|ホテル|民宿'),('craft_industry',r'工芸|伝統産業|産業観光'),
           ('activity',r'体験|遊ぶ|レジャー|アクティビティ'),('culture',r'文化|芸能|くらし|伝統'),
           ('transport',r'交通|駅|港'),('shopping',r'買う|ショッピング|土産|名産品')]
    for code,pat in rules:
        if any(re.search(pat,c) for c in cats):codes.add(code)
    return sorted(codes or {'unclassified'})
def rows(n):
    return MANIFESTS[n]
def records(n,series=None):
    return [r for r in rows(n) if r.get('status')=='downloaded' and (series is None or r.get('series')==series)]
def raw(r):
    p=ROOT/r['archive']
    if p not in ZIPS: ZIPS[p]=zipfile.ZipFile(p)
    b=ZIPS[p].read(r['archive_member'])
    if sha(b)!=r['sha256'] or len(b)!=r['bytes']:raise ValueError('raw hash/size mismatch '+r['resource_url'])
    VERIFIED.add((r['archive'],r['archive_member']))
    return b
def fields(e):
    return {txt(dt).rstrip('：:'):txt(one(dt,'following-sibling::dd[1]')) for dt in e.xpath('.//dt') if one(dt,'following-sibling::dd[1]') is not None}
def paragraphs(e):
    # Preserve body text, paragraph boundaries, and explicit breaks, removing
    # only layout whitespace, markup and non-content nodes.
    chunks=[]
    def walk(x):
        if isinstance(x.tag,str) and x.tag not in ('script','style','img','iframe','svg'):
            if x.text:chunks.append(x.text)
            for c in x:
                walk(c)
                if c.tail:chunks.append(c.tail)
            if x.tag in ('p','br','div','li','h1','h2','h3','h4','tr'):chunks.append('\n')
    walk(e)
    return '\n'.join(t for t in (clean(x) for x in ''.join(chunks).splitlines()) if t)

def tagengo():
    allr=records('historic_places','multilingual_detail')
    for n in sorted(MANIFESTS):
        if re.fullmatch(r'tagengo_detail_\d+',n):allr+=records(n,'multilingual_detail')
    memberships=collections.defaultdict(set)
    for r in records('historic_places','multilingual_index'):
        for u in r.get('detail_urls',[]):memberships[u].add(r['prefecture'])
    out=[]
    for r in sorted(allr,key=lambda r:r['resource_url']):
        p=page(raw(r));name=txt(one(p,'//h2[contains(@class,"title")]/strong'));m=one(p,'//div[contains(@class,"search__detail")]')
        if m is None:raise ValueError(r['resource_url'])
        f=fields(m); regions=[txt(x) for x in cls(m,'list__region')[0].xpath('.//li')]
        genre=[txt(x) for x in cls(m,'genre')[0].xpath('.//span')] if cls(m,'genre') else []
        langs={}
        for block in cls(m,'text'):
            for cm in block.xpath('.//comment()'):
                v=re.fullmatch(r'\s*commentary_(en|ja)\s*',str(cm.text or ''))
                if v:
                    if v[1] in langs:raise ValueError('duplicate language '+r['resource_url'])
                    langs[v[1]]=paragraphs(block)
        if not langs.get('en'):raise ValueError('missing English '+r['resource_url'])
        key=Path(urlparse(r['resource_url']).path).stem
        out.append(record('tagengo',key,'interpretive_text',name,[source_ref(r,'search__detail')],prefecture_codes=sorted({PC[x] for x in regions if x in PC}|{PC[x] for x in memberships[r['resource_url']] if x in PC}),address_raw=f.get('位置情報') or None,categories=genre,metadata={"region_labels":regions,"index_prefectures":sorted(memberships[r['resource_url']]),"media": [txt(x) for x in cls(m,'media')[0].xpath('.//span')] if cls(m,'media') else [],"creation_year_raw":f.get('作成年度'),"word_count_band":f.get('ワード数'),"location_role":"source_associated_location_not_verified_as_subject_location"},texts=langs))
    return out
def parks():
    out=[]
    for r in records('national_park_tourism','park_spot'):
        p=page(raw(r));park=r['resource_url'].split('/')[-3]
        for el in cls(p,'p-spotModal'):
            id=el.get('id');name=re.sub(r'^\s*\d+[.．、]\s*','',ct(el,'p-spotModal__head__text'));cat=ct(el,'p-spotModal__category')
            attrs={ct(x,'p-spotModal__detail__head'):ct(x,'p-spotModal__detail__body') for x in cls(el,'p-spotModal__detail__item')}
            addr=attrs.get('所在地') or None
            out.append(record('national_park_spots',park+':'+id,'park_listing',name,[source_ref(r,'#'+id)],prefecture_codes=pref(addr),address_raw=addr,categories=[cat] if cat else [],metadata={'park_slug':park,'season_hours_raw':attrs.get('おすすめの時期、見頃、施設の営業時間 など')},texts={'ja':ct(el,'p-spotModal__body__text')}))
    return out
def forests():
    out=[];rs=records('forest_tourism','forest_detail');by_url={r['resource_url']:r for r in rs}
    for r in sorted((r for r in rs if r['language']=='ja'),key=lambda r:r['resource_url']):
        en=by_url[r['counterpart_url']]
        if en['counterpart_url']!=r['resource_url']:raise ValueError('forest bilingual mismatch')
        a,b=page(raw(r)),page(raw(en));f=fields(a);g=fields(b);addr=f.get('所在地')
        out.append(record('forest_recreation',Path(urlparse(r['resource_url']).path).stem,'area',r['index_title'],[source_ref(r),source_ref(en)],name_en=en['index_title'],prefecture_codes=pref(addr) or pref(r['index_region']),address_raw=addr or None,categories=['レクリエーションの森'],metadata={'region_raw':r['index_region']},texts={'ja':f.get('概要') or '', 'en':g.get('Overview') or ''}))
    return out
def landforms():
    out=[]
    for r in records('gsi_landforms','region'):
        p=page(raw(r));seen=[]
        for tr in p.xpath('//tr'):
            cells=tr.xpath('./td|./th')
            if len(cells)!=5:continue
            cat,name,addr,note,key=map(txt,cells)
            if key not in r['landform_ids']:continue
            seen.append(key)
            coord=[]
            for a in cells[1].xpath('.//a[@href]'):
                m=re.search(r'maps\.gsi\.go\.jp/#\d+/([\d.]+)/([\d.]+)/',a.get('href'))
                if m and (pt:=point(*m.groups(),'source_map_view_center')):coord.append(pt)
            out.append(record('gsi_landforms',key,'natural_feature',name,[source_ref(r,'ID='+key)],prefecture_codes=[key[:2]],address_raw=addr or None,coordinates=coord,categories=[cat],metadata={'note':note or None}))
        if set(seen)!=set(r['landform_ids']):raise ValueError('landform ID mismatch')
    return out
def disaster():
    r=records('disaster_lore','geojson')[0];csvr=records('disaster_lore','csv')[0]
    with zipfile.ZipFile(io.BytesIO(raw(r))) as z:
        inner=next(n for n in z.namelist() if n.endswith('.geojson')); d=json.loads(z.read(inner))
    # CSV was independently compared by the collector. Verify its outer bytes too.
    raw(csvr);out=[]
    for f in d['features']:
        p=f['properties'];key=p['ID'];lon,lat=f['geometry']['coordinates'];pt=point(lat,lon,'source_monument_point')
        if pt is None:raise ValueError('invalid disaster coordinate '+key)
        out.append(record('disaster_monument',key,'place',p['碑名'],[source_ref(r,inner+'#ID='+key),source_ref(csvr,'ID='+key)],prefecture_codes=pref(p['所在地']),address_raw=clean(p['所在地']) or None,coordinates=[pt],categories=['自然災害伝承碑',clean(p['災害種別'])],metadata={k:clean(p.get(k)) or None for k in ('建立年','災害名','公開日','修正等公開日','制限事項')},texts={'ja':clean(p.get('伝承内容'))}))
    return out
def rivers():
    out=[]
    for r in records('kawamachi','detail'):
        p=page(raw(r));loc=txt(one(p,'//*[@id="riverName"]'));key=Path(urlparse(r['resource_url']).path).stem
        coord=[pt for a,b in r.get('coordinate_pairs',[]) if (pt:=point(a,b,'source_access_reference'))]
        out.append(record('kawamachi',key,'area',r['heading'],[source_ref(r,'#areaDetail')],prefecture_codes=pref(loc),address_raw=loc or None,coordinates=coord,categories=['かわまちづくり']))
    return out
def scenic():
    ms=records('tourism_routes','scenic_master');jr=next(r for r in ms if r['language']=='ja');er=next(r for r in ms if r['language']=='en')
    ja,en=json.loads(raw(jr)),json.loads(raw(er));assert ja.keys()==en.keys()
    dr={next(iter(d)): (r,d) for r in records('tourism_routes','scenic_detail') for d in [json.loads(raw(r))]}
    out=[]
    for key,a in sorted(ja.items()):
        b=en[key];r,d=dr[key];v=d[key]
        if a[1]!=key or b[1]!=key or v[2]!=a[2]:raise ValueError('route mismatch')
        coords=[pt] if (pt:=point(a[-2],a[-1],'source_route_reference')) else []
        codes=[x.strip().zfill(2) for x in a[-3].split(',') if x.strip().isdigit() and 1<=int(x)<=47]
        out.append(record('scenic_routes',key,'route',a[2],[source_ref(jr,key),source_ref(er,key),source_ref(r,key)],name_en=b[2],prefecture_codes=sorted(set(codes)),coordinates=coords,categories=['日本風景街道'],metadata={'region_raw':a[0],'municipalities_raw':stdhtml.unescape(v[14]) if len(v)>14 else None},texts={'ja':'\n\n'.join(dict.fromkeys(stdhtml.unescape(t) for t in v[10:14] if t))}))
    return out
def cuisine():
    out=[]
    for r in records('culture_supplement','regional_cuisine'):
        p=page(raw(r));wanted=set(r['catalog_item_ids']);seen=set()
        for a in p.xpath('//a[@href]'):
            u=urljoin(r['resource_url'],a.get('href'))
            if u not in wanted or u in seen:continue
            seen.add(u)
            # The first text line in the card is its display name; never use image names.
            name=next((clean(t) for t in a.xpath('.//text()') if clean(t)), '')
            key=Path(urlparse(u).path).stem
            out.append(record('regional_cuisine',key,'food_culture',name,[source_ref(r,u)],prefecture_codes=[PC[r['cuisine_prefecture']]],categories=['郷土料理'],metadata={'linked_detail_url_not_downloaded':u}))
        if seen!=wanted:raise ValueError('cuisine index mismatch '+r['resource_url'])
    return out
def heritage():
    out=[];seen=set()
    for r in rows('water_heritage')+rows('heritage_catalog'):
        if r.get('status')!='downloaded' or r.get('list_type')!='culture':continue
        p=page(raw(r));wanted=set(r['catalog_item_ids']);local=set()
        for a in p.xpath('//a[@href]'):
            u=urljoin(r['resource_url'],a.get('href'));path=urlparse(u).path
            if path not in wanted or path in local:continue
            local.add(path);key=path.rstrip('/').split('/')[-1]
            if key in seen:continue
            seen.add(key);name=txt(one(a,'.//p[contains(@class,"st")]//em'))
            if not name:raise ValueError('heritage name missing '+path)
            labels=[txt(x) for x in a.xpath('.//ul[contains(@class,"key")]/li')]
            stories=[m[1] for s in labels if (m:=re.match(r'#(\d+)',s))]
            locs=[s for s in labels if not s.startswith('#') and pref(s)]
            out.append(record('japan_heritage_components',key,'heritage_component',name,[source_ref(r,path)],prefecture_codes=pref(' '.join(locs)),address_raw=' / '.join(locs) or None,categories=['日本遺産構成文化財'],metadata={'story_ids':stories,'source_labels':labels,'linked_detail_url_not_downloaded':u}))
        if local!=wanted:raise ValueError('heritage index mismatch '+r['resource_url'])
    return out
def kcloud():
    out=[]
    for r in records('kcloud'):
        table=csv.DictReader(io.StringIO(raw(r).decode(r['encoding'])))
        count=0
        required={'ID','名称1(表記)','都道府県','市区町村','住所(表記)','緯度','経度','ジャンル情報'}
        if not required.issubset(table.fieldnames or []):raise ValueError('unsupported kcloud schema')
        for row in table:
            count+=1
            key=r['municipality_code_5']+':'+clean(row['ID'])
            genre=clean(row['ジャンル情報'])
            pt=point(row['緯度'],row['経度'],'historical_source_coordinate')
            # Datum is not declared in the archived CSV/catalog. Do not assert WGS84.
            if pt:pt['crs']=None
            out.append(record('kcloud',key,'historical_listing',clean(row['名称1(表記)']),[source_ref(r,'ID='+clean(row['ID']))],
                prefecture_codes=[r['prefecture_code']],address_raw=clean(row['住所(表記)']) or None,
                coordinates=[pt] if pt else [],categories=[genre] if genre else [],
                metadata={'municipality_code':r['municipality_code_5'],'municipality_raw':clean(row['市区町村']),
                    'ward_raw':clean(row.get('行政区')) or None,'name_reading':clean(row.get('名称1(よみ)')) or None,
                    'alternate_name':clean(row.get('名称2(表記)')) or None,'source_updated_raw':clean(row.get('更新日時')) or None,
                    'source_period':r['source_period'],'current_status':'unverified'}))
        if count!=r['rows']:raise ValueError('kcloud row count mismatch '+r['resource_url'])
    return out
def writezip(path,member,items):
    b=''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)+'\n' for x in items).encode()
    info=zipfile.ZipInfo(member,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(path,'w') as z:z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return dict(path=str(path.relative_to(OUT)),records=len(items),bytes=path.stat().st_size,sha256=sha(path.read_bytes()))
def writejson(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def main():
    global ROOT,OUT,MANIFESTS,ZIPS,VERIFIED,SOURCES,IDS
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));ap.add_argument('--out',type=Path,default=Path('data/normalized/v1'));a=ap.parse_args();ROOT=a.root.resolve();OUT=(ROOT/a.out).resolve()
    if OUT.is_relative_to(ROOT/'data/raw') or OUT.is_relative_to(ROOT/'data/archives') or OUT.is_relative_to(ROOT/'data/manifests'):raise ValueError('output must not be raw or collection manifests')
    OUT.mkdir(parents=True,exist_ok=True)
    MANIFESTS={};ZIPS={};VERIFIED=set();SOURCES={};IDS=set()
    for path in sorted((ROOT/'data/manifests').glob('*_records.zip')):
        with zipfile.ZipFile(path) as z:m=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))
        MANIFESTS[path.name.removesuffix('_records.zip')]=m['resources'] if isinstance(m,dict) and 'resources' in m else m.get('records',[]) if isinstance(m,dict) else m
    MANIFESTS['kcloud']=json.loads((ROOT/'data/manifests/kcloud.json').read_text())['resources']
    # Explicit adapters. Fail closed if any tested source count changes unexpectedly.
    adapters=[(tagengo,9310),(parks,1164),(forests,94),(landforms,3923),(disaster,2523),(rivers,292),(scenic,149),(cuisine,1365),(heritage,4687),(kcloud,21776)]
    result=[];summary={};artifacts=[]
    for fn,expected in adapters:
        data=fn()
        if len(data)!=expected:raise ValueError(f'{fn.__name__}: expected {expected} found {len(data)}')
        data.sort(key=lambda x:x['id']);dataset=data[0]['dataset'];result.extend(data)
        summary[dataset]={'records':len(data),'with_official_english_name':sum(bool(x['name_en']) for x in data),'with_english_text':sum(bool(x.get('texts',{}).get('en')) for x in data),'with_japanese_text':sum(bool(x.get('texts',{}).get('ja')) for x in data),'with_address':sum(bool(x['address_raw']) for x in data),'with_coordinate_references':sum(bool(x['coordinates']) for x in data),'with_prefecture':sum(bool(x['prefecture_codes']) for x in data)}
        # Metadata and longer texts stay separate, joined by stable record ID.
        for label,items in [('records',[{k:v for k,v in x.items() if k!='texts'} for x in data]),('texts',[{'id':x['id'],'texts':{k:v for k,v in x['texts'].items() if v}} for x in data if any(x.get('texts',{}).values())])]:
            if not items:continue
            for i in range(0,len(items),500 if label=='texts' else 2000):
                pageitems=items[i:i+(500 if label=='texts' else 2000)]
                path=OUT/f'{dataset}-{label}-{i//(500 if label=="texts" else 2000)+1:02}.zip'
                artifacts.append(writezip(path,label+'.jsonl',pageitems))
        print(dataset,summary[dataset],flush=True)
    items=[dict(source_key=k,**v) for k,v in sorted(SOURCES.items())]
    for i in range(0,len(items),1500):artifacts.append(writezip(OUT/f'sources-{i//1500+1:02}.zip','sources.jsonl',items[i:i+1500]))
    # Candidate groups are intentionally not merged: exact normalized name plus
    # overlapping prefecture across different sources, not proof of same entity.
    groups=collections.defaultdict(list)
    for x in result:
        for code in x['prefecture_codes']:
            groups[(x['name_key'],code)].append(x)
    candidates=[]
    for (key,code),xs in sorted(groups.items()):
        if len({x['dataset'] for x in xs})>1:
            candidates.append({'name_key':key,'prefecture_code':code,'record_ids':sorted(x['id'] for x in xs),'reason':'exact_nfkc_name_and_prefecture_overlap','status':'review_required'})
    artifacts.append(writezip(OUT/'match-candidates.zip','candidates.jsonl',candidates))
    inventory={k:dict(manifest_records=len(v),downloaded=sum(isinstance(r,dict) and r.get('status')=='downloaded' for r in v),verified_and_read=sum(isinstance(r,dict) and (r.get('archive'),r.get('archive_member')) in VERIFIED for r in v)) for k,v in MANIFESTS.items() if isinstance(v,list)}
    stats=dict(schema_version='1.0',records=len(result),datasets=summary,type_counts=dict(collections.Counter(x['record_type'] for x in result)),source_documents=len(SOURCES),raw_members_sha256_verified=len(VERIFIED),cross_source_match_candidate_groups=len(candidates),automatic_cross_source_merges=0,prefectures_present=sorted({c for x in result for c in x['prefecture_codes']}),archive_manifest_inventory=inventory,artifacts=artifacts)
    writejson(OUT/'summary.json',stats)
    print('TOTAL',len(result),'source docs',len(SOURCES),'verified',len(VERIFIED),'candidates',len(candidates),'compressed bytes',sum(x['bytes'] for x in artifacts),flush=True)
if __name__=='__main__':main()

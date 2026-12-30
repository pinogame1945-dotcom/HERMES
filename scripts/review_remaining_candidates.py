#!/usr/bin/env python3
"""Raw catalogue correspondence and explicit-coordinate review, additive only.

Verified same-listing correspondences are kept separately from physical places.
In particular a survey's distinct tree identifiers are never merged just
because the recorded survey points coincide.
"""
import argparse, collections, csv, datetime, decimal, io, itertools, json, re, struct, zipfile
from pathlib import Path
from build_match_index import key, sha, read, POINT_ROLES
from resolve_parallel_entities import emit
from resolve_row_entities import load_artifacts
from resolve_address_candidates import ROOT, MASTER, source_artifacts
import openpyxl

# Explicitly reviewed official resources; the rules below are limited to these
# catalogues, not generalized to similarly named fields in unrelated data.
HACH_X='7e313f9f3a87d37c362ff7d9'
HACH_C='e1b5472ca32a0a4035983ca6'
SHIZ_C='82535e30a6bf37cdbbad7f8e'
SHIZ_X='757ebc1c011f731945fb5db5'
TOTT_NEW='550fa34da03d1fd08b869120'
TOTT_OLD='950d3bdf368077b1e74e06e7'
OHT_H='1ada04012829959b6361fdba'
OHT_F='62e740ed22615977b81c6b77'
CAT_SOURCES={HACH_X,HACH_C,SHIZ_C,SHIZ_X,TOTT_NEW,TOTT_OLD}
OHT_SOURCES={OHT_H,OHT_F}

def raw_bytes(root,s):
    loc=s['storage']
    if 'archive' in loc:
        with zipfile.ZipFile(root/loc['archive']) as z:b=z.read(loc['archive_member'])
    else:b=(root/loc['path']).read_bytes()
    assert len(b)==s['bytes'] and sha(b)==s['sha256'],s['source_key']
    return b

def csv_rows(b):
    for enc in ('utf-8-sig','cp932'):
        try:text=b.decode(enc);break
        except UnicodeError:continue
    else:raise ValueError('unknown source encoding')
    rows=list(csv.reader(io.StringIO(text,newline='')))
    assert len({len(r) for r in rows})==1
    return rows

def workbook_rows(b,sheet):
    wb=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=True)
    try:return [list(r) for r in wb[sheet].values]
    finally:wb.close()

def header_records(rows,header):
    fields=rows[header-1]
    # Only named, unique headers are used in keyed correspondence.
    assert len(set(fields))==len(fields)
    return {i:dict(zip(fields,r)) for i,r in enumerate(rows[header:],header+1)}

def cell(v,c=None):
    """Lossless textual comparison except explicit serialization conventions."""
    if v is None:return ''
    if isinstance(v,datetime.datetime):
        return v.date().isoformat() if c=='文化財指定日' and v.time()==datetime.time() else v.isoformat()
    s=str(v).replace('_x000D_','\n').replace('\r\n','\n').replace('\r','\n')
    if c=='文化財指定日' and re.fullmatch(r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',s):
        y,m,d=map(int,re.split('[-/]',s));return datetime.date(y,m,d).isoformat()
    return s

def numeric(v):
    if v is None or str(v).strip()=='':return None
    try:return decimal.Decimal(str(v).strip())
    except decimal.InvalidOperation:return None

def keyed(rows,keyfn):
    r=collections.defaultdict(list)
    for ix,row in rows.items():r[keyfn(row)].append((ix,row))
    return r

def ref_of(r,s):
    x,=r['source_refs'];return {'record_id':r['id'],**x,'source_sha256':s[x['source_key']]['sha256']}

def tree_original(root,source):
    b=raw_bytes(root,source)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        shapes=[n for n in z.namelist() if n.lower().endswith('.shp')]
        shape=next((n for n in shapes if n.lower().endswith('p.shp')),None)
        if shape is None:
            shape,=shapes
        base=shape[:-4];shp=z.read(shape);assert struct.unpack_from('<I',shp,32)[0]==1
        dbf=z.read(base+'.dbf');prj=z.read(base+'.prj')
    assert b'GCS_JGD_2000' in prj and b'D_JGD_2000' in prj
    count,hl,rl=struct.unpack_from('<IHH',dbf,4)
    fields={};offset=1
    for i in range(32,hl-1,32):
        f=dbf[i:i+32];name=f[:11].split(b'\0')[0].decode('cp932');size=f[16]
        assert name not in fields
        fields[name]=(offset,size);offset+=size
    assert offset==rl and {'連番','名称','樹種','樹幹','樹高'}<=fields.keys()
    assert len(dbf)>=hl+count*rl
    points={};pos=100;ordinal=0
    while pos<len(shp):
        record,length=struct.unpack_from('>II',shp,pos)
        sh=struct.unpack_from('<I',shp,pos+8)[0];ordinal+=1
        if sh==1:points[ordinal]=(record,struct.unpack_from('<dd',shp,pos+12))
        pos+=8+length*2
    assert ordinal==count and pos==len(shp)
    def get(ix):
        assert 1<=ix<=count
        raw=dbf[hl+(ix-1)*rl:hl+ix*rl];assert raw[:1]==b' '
        def val(field):
            start,size=fields[field];return raw[start:start+size].strip(b' \x00').decode('cp932')
        record,point=points[ix]
        return {'ordinal':ix,'shp_record_number':record,'point':list(point),'source_tree_id':val('連番'),
                'name':val('名称'),'species':val('樹種'),'trunk_raw':val('樹幹'),'height_raw':val('樹高')}
    return get

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    src,source_checked=source_artifacts(root)
    groups=list(load_artifacts(root,ROOT+'matching-v1','candidates.jsonl'))
    mapping={}
    for layer in MASTER:
        for r in load_artifacts(root,layer,'membership.jsonl'):
            assert r['record_id'] not in mapping;mapping[r['record_id']]=r['entity_id']
    assert len(mapping)==34021
    node=lambda i:mapping.get(i,i)
    held={r['entity_id'] for r in load_artifacts(root,MASTER[2],'held_entities.jsonl')}
    held.update(node(r['record_id']) for r in load_artifacts(root,MASTER[2],'quality_flags.jsonl'))
    prior_copy={r['source_node_id']:r['resource_copy_id'] for r in load_artifacts(root,ROOT+'address-review-v1','membership.jsonl')}
    assert len(prior_copy)==906
    oldlocations={r['listing_entity_id'] for r in load_artifacts(root,ROOT+'location-master-v1','membership.jsonl')}
    decisions={r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[1],'review.jsonl')}
    decisions.update({r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[2],'review.jsonl')})
    addr=[g for g in groups if decisions[g['group_id']]=='review_same_address']
    point=[g for g in groups if decisions[g['group_id']]=='review_same_explicit_point']
    assert len(addr)==5006 and len(point)==450
    def live_nodes(g):return {node(i) for i in g['member_ids'] if node(i) not in held}
    def blocks(g,field):
        result=[]
        for bucket in g[field]:
            b=[i for i in bucket if node(i) not in held]
            if len({node(i) for i in b})>1:result.append(b)
        return result
    want={i for g in point for b in blocks(g,'shared_direct_point_member_buckets') for i in b}
    assert len(want)==1604
    records={};cat_records=collections.defaultdict(dict);checked=0;scanned=0
    for i,prefixes in {2:('municipal_csv',),3:('municipal_xlsx','municipal_geojson','municipal_kml','giant_tree_points')}.items():
        layer=root/ROOT/f'v{i}';s=json.loads((layer/'summary.json').read_text())
        for f in s['artifacts']:
            if not any(f['path'].startswith(p+'-records-') for p in prefixes):continue
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];checked+=1;n=0
            for r in read(p):
                n+=1;scanned+=1
                if r['id'] in want:records[r['id']]=r
                refs=r['source_refs']
                if len(refs)!=1 or refs[0]['source_key'] not in CAT_SOURCES:continue
                sk=refs[0]['source_key'];loc=refs[0]['locator']
                if sk in {HACH_X,SHIZ_X} and not loc.startswith('Sheet 1 '):continue
                ix=int(loc.rsplit(' ',1)[-1] if ' row=' not in loc else loc.rsplit('=',1)[-1])
                assert ix not in cat_records[sk];cat_records[sk][ix]=r
            assert n==f['records']
    assert records.keys()==want
    raw={sk:raw_bytes(root,src[sk]) for sk in CAT_SOURCES|OHT_SOURCES}
    rels=[];members=[];audit=[];node_rel={};tested=collections.Counter();accepted=collections.Counter()
    def approve(rule,sk1,ix1,sk2,ix2,evidence):
        a,b=cat_records[sk1][ix1],cat_records[sk2][ix2]
        assert key(a['name_ja'])==key(b['name_ja'])==key(evidence['name_ja'])
        assert a['record_type']==b['record_type'] and a['prefecture_codes']==b['prefecture_codes']
        if evidence.get('address'):
            assert key(a.get('address_raw') or '')==key(b.get('address_raw') or '')==key(evidence['address'])
        na,nb=node(a['id']),node(b['id'])
        if na in held or nb in held:tested[(rule,'quality_hold')]+=1;return
        accepted[rule]+=1
        if na==nb:
            tested[(rule,'already_same_entity')]+=1;return
        assert not {na,nb}&prior_copy.keys()
        assert not {na,nb}&node_rel.keys(),(rule,na,nb)
        nodes=sorted([na,nb]);rid='hermes:catalogue-correspondence:'+sha(('\n'.join([rule,*nodes])).encode())[:24]
        node_rel[na]=node_rel[nb]=rid
        rels.append({'correspondence_id':rid,'rule':rule,'source_node_ids':nodes,
             'record_type':a['record_type'],'prefecture_codes':a['prefecture_codes'],
             'raw_evidence_refs':[ref_of(a,src),ref_of(b,src)],'evidence':evidence,
             'decision':'verified_catalogue_correspondence_keep_source_listings','physical_place_identity':'unconfirmed'})
        members.extend({'source_node_id':x,'correspondence_id':rid} for x in nodes)
        tested[(rule,'new_relation')]+=1

    # Hachioji: official complete park listing in different schemas. Require
    # unique exact raw name/address plus equal positive raw area and city code.
    hx=header_records(workbook_rows(raw[HACH_X],'公園一覧'),2)
    hc=header_records(csv_rows(raw[HACH_C]),1)
    assert set(hx)==cat_records[HACH_X].keys() and set(hc)==cat_records[HACH_C].keys()
    aa=keyed(hx,lambda r:(r['名称'],r['所在地']));bb=keyed(hc,lambda r:(r['名称'],r['所在地_連結表記']))
    assert len(hx)==796 and len(hc)==811
    for k in sorted(aa.keys()&bb.keys()):
        rule='hachioji_park_exact_name_address_area'
        if not all(k) or len(aa[k])!=1 or len(bb[k])!=1:
            tested[(rule,'nonunique_key')]+=1;continue
        (xi,x),(ci,c)=aa[k][0],bb[k][0]
        assert str(x['都道府県コード又\nは市区町村コード'])==c['全国地方公共団体コード']=='132012'
        assert x['都道府県名']+x['市区町村名']==c['地方公共団体名']=='東京都八王子市'
        # Source coordinates are both absent in this reviewed catalogue pair.
        assert not any(x[f] or c[f] for f in ('緯度','経度'))
        va,vb=numeric(x['面積']),numeric(c['面積(㎡)'])
        if va is None or va<=0 or va!=vb:
            tested[(rule,'different_or_missing_area')]+=1;continue
        approve(rule,HACH_X,xi,HACH_C,ci,{'name_ja':k[0],'address':k[1],
               'municipality_code':'132012','area_square_metres_exact':str(va),'source_point_absent':True})
    tested[('hachioji_park_exact_name_address_area','only_csv_key')]+=len(bb.keys()-aa.keys())

    # Shizuoka: full-prefecture sheet and CSV have identical header order
    # and 923 rows. Match full row projections including blank-header
    # positions; do not merge changed values or duplicate projections.
    sc=csv_rows(raw[SHIZ_C]);sx=workbook_rows(raw[SHIZ_X],'全県')
    assert len(sc)==len(sx)==924 and len(sc[0])==len(sx[0])==47
    assert [cell(v) for v in sc[0]]==[cell(v) for v in sx[0]]
    hdr=sc[0]
    def project(r):return tuple(cell(v,c) for v,c in zip(r,hdr))
    cc=collections.Counter(project(r) for r in sc[1:]);xx=collections.Counter(project(r) for r in sx[1:])
    assert cat_records[SHIZ_C].keys()==cat_records[SHIZ_X].keys()==set(range(2,925))
    rule='shizuoka_full_sheet_exact_row_projection'
    for ix in range(2,925):
        a,b=project(sc[ix-1]),project(sx[ix-1])
        if a!=b:
            tested[(rule,'different_raw_cell_projection')]+=1;continue
        if cc[a]!=1 or xx[b]!=1:
            tested[(rule,'nonunique_raw_projection')]+=1;continue
        approve(rule,SHIZ_C,ix,SHIZ_X,ix,{'name_ja':a[3],
          'address':a[12] or None,'original_id':a[1] or None,'compared_columns':len(hdr),
          'projection_sha256':sha(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode())})

    # Tottori: distinct published editions, not exact row copies. Require
    # unique original ID, exact names, full address, classification and
    # designation date; differences in non-core fields are retained.
    old=csv_rows(raw[TOTT_OLD]);new=csv_rows(raw[TOTT_NEW])
    # Old headers include duplicates; core column names must be unique.
    cols=('全国地方公共団体コード','ID','名称','所在地_連結表記','文化財分類','種類','文化財指定日','緯度','経度')
    def core(rows):
        h=rows[0];assert all(h.count(c)==1 for c in cols)
        return {i:{c:r[h.index(c)] for c in cols} for i,r in enumerate(rows[1:],2)}
    oa,nb=core(old),core(new)
    assert set(oa)==cat_records[TOTT_OLD].keys() and set(nb)==cat_records[TOTT_NEW].keys()
    oo=keyed(oa,lambda r:r['ID']);nn=keyed(nb,lambda r:r['ID'])
    rule='tottori_edition_same_designation_id_and_core'
    for k in sorted(oo.keys()&nn.keys()):
        if not k or len(oo[k])!=1 or len(nn[k])!=1:
            tested[(rule,'nonunique_id')]+=1;continue
        (oi,o),(ni,n)=oo[k][0],nn[k][0]
        if not all(o[f] for f in ('名称','所在地_連結表記','文化財分類','種類','文化財指定日')) or any(cell(o[f],f)!=cell(n[f],f) for f in cols[:7]):
            tested[(rule,'core_fields_differ_or_missing')]+=1;continue
        assert o['全国地方公共団体コード']==n['全国地方公共団体コード']=='310000'
        op=[numeric(o[f]) for f in ('緯度','経度')];np=[numeric(n[f]) for f in ('緯度','経度')]
        if any(a is not None and b is not None and a!=b for a,b in zip(op,np)):
            tested[(rule,'different_raw_point_values')]+=1;continue
        approve(rule,TOTT_OLD,oi,TOTT_NEW,ni,{'name_ja':o['名称'],'address':o['所在地_連結表記'],
          'original_id':k,'municipality_code':'310000','designation_type':o['文化財分類'],
          'category':o['種類'],'designation_date':cell(o['文化財指定日'],'文化財指定日'),
          'edition_fields_may_differ':True})
    tested[(rule,'only_new_id')]+=len(nn.keys()-oo.keys());tested[(rule,'only_old_id')]+=len(oo.keys()-nn.keys())

    # Re-evaluate address queue with both reversible correspondence layers.
    def collapse(n):return prior_copy.get(n,node_rel.get(n,n))
    addr_review=[];addr_status=collections.Counter()
    for g in addr:
        ns=live_nodes(g);previous={prior_copy.get(n,n) for n in ns};after={collapse(n) for n in ns}
        linked=sorted({node_rel[n] for n in ns if n in node_rel and len({x for x in ns if node_rel.get(x)==node_rel[n]})>1})
        if len(previous)==1:status='already_closed_by_regional_copy'
        elif len(after)==1:status='newly_correspondence_resolved_all_live_nodes'
        elif len(after)<len(previous):status='new_correspondence_partial_other_nodes_open'
        else:status='unchanged_open'
        addr_status[status]+=1
        addr_review.append({'group_id':g['group_id'],'decision':status,'previous_node_count':len(previous),
             'remaining_node_count':len(after),'new_correspondence_ids':linked,
             'physical_place_identity':'unconfirmed'})

    # Direct point queue: independently verify raw DBF IDs and SHP point values.
    tree_sources={r['source_refs'][0]['source_key'] for r in records.values() if r['dataset']=='giant_tree_points'}
    tree_get={sk:tree_original(root,src[sk]) for sk in sorted(tree_sources)}
    tree_rows={}
    for i,r in records.items():
        if r['dataset']!='giant_tree_points':continue
        sk=r['source_refs'][0]['source_key'];ix=r['geometry_index']['record_ordinal']
        evidence=tree_get[sk](ix)
        assert evidence['shp_record_number']==r['geometry_index']['shp_record_number']
        assert evidence['source_tree_id']==r['metadata']['source_tree_id']
        assert key(evidence['name'])==key(r['name_ja'])
        assert any(p['crs']=='EPSG:4612' and p['coordinates']==evidence['point'] for p in r['coordinates'])
        assert numeric(evidence['source_tree_id']) is not None
        tree_rows[i]={'record_id':i,'source_key':sk,'locator':r['source_refs'][0]['locator'],**evidence}
    assert len(tree_rows)==1596
    point_review=[];locs=[];loc_members=[];point_stats=collections.Counter();pair_count=0
    geo={sk:json.loads(raw[sk]) for sk in OHT_SOURCES}
    inverse=collections.defaultdict(list)
    for i,n in mapping.items():inverse[n].append(i)
    for g in point:
        bs=blocks(g,'shared_direct_point_member_buckets')
        obs=sorted({i for b in bs for i in b})
        if all(i in tree_rows for i in obs):
            count=0
            for b in bs:
                for a,b in itertools.combinations(b,2):
                    if node(a)==node(b):continue
                    ar,br=tree_rows[a],tree_rows[b]
                    assert ar['point']==br['point']
                    assert numeric(ar['source_tree_id'])!=numeric(br['source_tree_id'])
                    count+=1
            pair_count+=count
            status='distinct_original_survey_ids_keep_observations_separate'
            point_review.append({'group_id':g['group_id'],'decision':status,
              'source_tree_observations':[tree_rows[i] for i in obs],'distinct_id_point_pairs':count,
              'physical_tree_identity':'unconfirmed'})
        else:
            assert g['normalized_name_key'] in {'上侍塚古墳','下侍塚古墳'}
            raw_evidence=[]
            for i in obs:
                r=records[i]
                if r['dataset']!='municipal_geojson':continue
                sk=r['source_refs'][0]['source_key'];assert sk in OHT_SOURCES
                ix=int(r['source_refs'][0]['locator'].rsplit(' ',1)[-1]);f=geo[sk]['features'][ix-1];p=f['properties']
                addr=p.get('所在地') or p.get('住所');coords=[float(v) for v in f['geometry']['coordinates'][:2]]
                assert f['geometry']['type']=='Point'
                assert p['名称']==r['name_ja'] and addr==r['address_raw']
                assert any(x['crs']=='EPSG:4326' and x['coordinates']==coords for x in r['coordinates'])
                assert sum(x['properties'].get('名称')==p['名称'] for x in geo[sk]['features'])==1
                item={'record_id':i,'source_key':sk,'locator':r['source_refs'][0]['locator'],'name_ja':p['名称'],'address':addr,'point':coords}
                if sk==OHT_H:
                    assert p['種別']=='国指定' and p['種類']=='記念物(史跡)'
                    item.update(designation=p['種別'],category=p['種類'],designation_date_raw=p['指定等年月日[西暦]'])
                else:
                    assert p['施設カテゴリ']=='歴史・文化'
                    item.update(category=p['施設カテゴリ'],website_source_value=p['関連HP'])
                raw_evidence.append(item)
            assert len(raw_evidence)==2
            a,b=raw_evidence;assert all(a[f]==b[f] for f in ('name_ja','address','point'))
            assert {a['source_key'],b['source_key']}==OHT_SOURCES
            ns=sorted({node(i) for i in obs})
            assert len(ns)==2 and all(n in inverse for n in ns) and not set(ns)&oldlocations
            lid='hermes:location:'+sha(('\n'.join(ns)).encode())[:24]
            locs.append({'location_id':lid,'candidate_group_id':g['group_id'],'listing_entity_ids':ns,
                 'source_observation_ids':sorted({i for n in ns for i in inverse[n]}),
                 'name_ja':a['name_ja'],'prefecture_codes':['09'],'address':a['address'],
                 'coordinates':{'type':'Point','coordinates':a['point'],'crs':'EPSG:4326','role':'source_municipal_geometry'},
                 'raw_evidence':raw_evidence,'decision':'verified_shared_listed_location_keep_culture_and_facility_listings',
                 'current_status':'unverified','public_access':'unverified'})
            loc_members.extend({'listing_entity_id':n,'location_id':lid} for n in ns)
            status='verified_ohtawara_shared_listed_location'
            point_review.append({'group_id':g['group_id'],'decision':status,'location_id':lid,'evidence_record_ids':obs})
        point_stats[status]+=1
    assert len(point_review)==450 and len(locs)==2 and len(loc_members)==4
    assert pair_count==6023
    used=CAT_SOURCES|OHT_SOURCES|tree_sources
    arts=[]
    emit(out,'catalogue-correspondence','correspondence.jsonl',sorted(rels,key=lambda x:x['correspondence_id']),arts)
    emit(out,'catalogue-membership','membership.jsonl',sorted(members,key=lambda x:x['source_node_id']),arts)
    emit(out,'address-review','address_review.jsonl',sorted(addr_review,key=lambda x:x['group_id']),arts)
    emit(out,'explicit-point-review','point_review.jsonl',sorted(point_review,key=lambda x:x['group_id']),arts)
    emit(out,'locations','locations.jsonl',sorted(locs,key=lambda x:x['location_id']),arts)
    emit(out,'location-membership','location_membership.jsonl',sorted(loc_members,key=lambda x:x['listing_entity_id']),arts)
    emit(out,'source-register','sources.jsonl',[src[k] for k in sorted(used)],arts)
    summary={'schema_version':'candidate-review-v2','base_review':'address-review-v1',
        'address_group_status':dict(addr_status),'address_groups_reviewed':len(addr_review),
        'address_groups_remaining_open':sum(x['remaining_node_count']>1 for x in addr_review),
        'catalogue_tests':[{'rule':a,'result':b,'count':n} for (a,b),n in sorted(tested.items())],
        'catalogue_raw_accepted_pairs_by_rule':dict(accepted),
        'new_catalogue_correspondences':len(rels),'linked_catalogue_source_nodes':len(members),
        'explicit_point_groups_reviewed':len(point_review),'explicit_point_group_status':dict(point_stats),
        'tree_original_observations_verified':len(tree_rows),'tree_distinct_id_equal_point_pairs':pair_count,
        'new_shared_listed_locations':len(locs),'new_linked_listing_entities':len(loc_members),
        'cumulative_shared_listed_locations':5+len(locs),'raw_source_files_sha256_verified':len(used),
        'raw_tree_original_files_sha256_verified':len(tree_sources),'source_register_archives_sha256_verified':source_checked,
        'normalized_archives_sha256_verified':checked,'normalized_records_scanned':scanned,
        'existing_ids_modified':0,'physical_place_merges':0,'artifacts':arts}
    (out/'summary.json').write_text(json.dumps(summary,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='artifacts'},ensure_ascii=False,indent=2))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path,default=Path(ROOT+'candidate-review-v2'))
    a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())

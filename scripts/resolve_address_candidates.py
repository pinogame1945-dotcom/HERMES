#!/usr/bin/env python3
"""Review the v3 same-address queue and verify Ishikawa regional catalogue copies.

A cross-catalogue copy relation is not a physical-place equivalence. In
particular a designated cultural object is not necessarily a visitable POI.
No record or existing entity ID is changed; unsupported groups remain open.
"""
import argparse, collections, csv, hashlib, io, itertools, json, re, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from build_match_index import key, sha, read
from resolve_parallel_entities import emit, original_id
from resolve_row_entities import load_artifacts

PATTERNS = {
    1: ('kcloud', 'disaster_monument'),
    2: ('municipal_csv',),
    3: ('municipal_xlsx', 'municipal_geojson', 'municipal_kml', 'municipal_csv_recovery'),
}
MUNICIPALITIES = {'172014':'金沢市','172090':'かほく市','172103':'白山市',
                  '172120':'野々市市','173614':'津幡町','173657':'内灘町'}
REGIONAL_FILES = {'cultural_property':'ishikawa-central_cultural_property.csv',
                  'tourism':'ishikawa-central-tourism.csv'}
ROOT='data/normalized/'
MASTER=[ROOT+'entity-master-v'+str(i) for i in range(1,4)]

def source_artifacts(root):
    src={}; checked=0
    for i in (1,2,3):
        layer=root/ROOT/f'v{i}'
        summary=json.loads((layer/'summary.json').read_text())
        for f in summary['artifacts']:
            if f.get('member')!='sources.jsonl' and not (i==1 and f['path'].startswith('sources-')):continue
            p=layer/f['path']; assert sha(p.read_bytes())==f['sha256']; checked+=1
            with zipfile.ZipFile(p) as z:
                assert z.namelist()==['sources.jsonl']
                rows=[json.loads(l) for l in z.open('sources.jsonl')]
            assert len(rows)==f['records']
            for r in rows:
                old=src.get(r['source_key'])
                if old:assert old['sha256']==r['sha256'] and old['resource_url']==r['resource_url']
                else:src[r['source_key']]=r
    return src,checked

def raw_csv(root,s):
    loc=s['storage']
    with zipfile.ZipFile(root/loc['archive']) as z:data=z.read(loc['archive_member'])
    assert sha(data)==s['sha256'] and len(data)==s['bytes']
    reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''))
    fields=set(reader.fieldnames);assert len(fields)==len(reader.fieldnames)
    result={}
    for ix,row in enumerate(reader,2):
        # Row index here is logical CSV record, not a physical line number.
        assert None not in row and None not in row.values()
        k=(row['全国地方公共団体コード'],row['ID'])
        assert k[0] in MUNICIPALITIES and k[1] and k not in result
        result[k]=(ix,row)
    return fields,result

def select_regional(src):
    selected={}
    for sk,s in src.items():
        u=urlsplit(s.get('resource_url') or '')
        if u.scheme!='https' or u.hostname!='ckan.opendata.pref.ishikawa.lg.jp':continue
        filename=u.path.rsplit('/',1)[-1]
        for typ,fn in REGIONAL_FILES.items():
            if filename==fn and s.get('publisher')=='石川中央都市圏':
                k=(typ,'region')
            else:
                m=re.fullmatch(r'(\d{6})_'+typ+r'\.csv',filename)
                if not m or MUNICIPALITIES.get(m[1])!=s.get('publisher'):continue
                k=(typ,m[1])
            assert k not in selected, (k,selected.get(k),sk)
            selected[k]=sk
    assert len(selected)==14
    return selected

def explicit_point(r):
    return {(p.get('crs'),tuple(p['coordinates'])) for p in r.get('coordinates',[])
            if p.get('type')=='Point' and p.get('role') in
            {'source_catalog_coordinate','source_municipal_geometry','source_listed_point',
             'source_shape_point','historical_source_coordinate','source_monument_point'}
            and len(p.get('coordinates',[]))==2}

def pair_status(a,b,sa,sb):
    if a['record_type']!=b['record_type']:return 'different_record_type'
    if sa['source_key']==sb['source_key']:return 'same_original_source_distinct_rows'
    ap,bp=explicit_point(a),explicit_point(b)
    # An unspecified CRS is not silently treated as WGS84.
    if ap and bp and not ap&bp:return 'different_point_or_crs_values'
    ida,idb=original_id(a),original_id(b)
    samepub=bool(sa.get('publisher') and sa.get('publisher')==sb.get('publisher'))
    samecat=bool(samepub and sa.get('dataset_url') and sa.get('dataset_url')==sb.get('dataset_url'))
    if samecat and ida and ida==idb:return 'same_catalog_equal_source_id_review'
    if samecat and ida and idb:return 'same_catalog_different_source_ids'
    if samecat:return 'same_catalog_missing_equal_id'
    if ida and ida==idb:return 'different_catalog_equal_source_id_review'
    if ap&bp:return 'different_catalog_equal_numeric_point_review'
    return 'address_only_or_insufficient_fields'

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    groups=list(load_artifacts(root,ROOT+'matching-v1','candidates.jsonl'))
    assert len(groups)==38113 and len({g['group_id'] for g in groups})==len(groups)
    mapping={}
    for layer in MASTER:
        for row in load_artifacts(root,layer,'membership.jsonl'):
            assert row['record_id'] not in mapping
            mapping[row['record_id']]=row['entity_id']
    assert len(mapping)==34021
    entity_count=len(set(mapping.values()));assert entity_count==16293
    node=lambda i:mapping.get(i,i)
    held={r['entity_id'] for r in load_artifacts(root,MASTER[2],'held_entities.jsonl')}
    held.update(node(r['record_id']) for r in load_artifacts(root,MASTER[2],'quality_flags.jsonl'))
    decisions={r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[1],'review.jsonl')}
    decisions.update({r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[2],'review.jsonl')})
    assert len(decisions)==len(groups)
    queue=[g for g in groups if decisions[g['group_id']]=='review_same_address']
    assert len(queue)==5006
    wanted=set()
    def address_blocks(g):
        result=[]
        for bucket in g['shared_address_member_buckets']:
            b=[i for i in bucket if node(i) not in held]
            if len({node(i) for i in b})>1:result.append(b)
        return result
    for g in queue:
        for b in address_blocks(g):wanted.update(b)
    src,source_checked=source_artifacts(root)
    selected=select_regional(src); selected_keys=set(selected.values())
    rec={};regional=collections.defaultdict(dict);record_checked=0;scanned=0
    for i,prefixes in PATTERNS.items():
        layer=root/ROOT/f'v{i}';summary=json.loads((layer/'summary.json').read_text())
        for f in summary['artifacts']:
            if not any(f['path'].startswith(p+'-records-') for p in prefixes):continue
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];record_checked+=1;n=0
            for r in read(p):
                n+=1;scanned+=1
                if r['id'] in wanted:
                    assert r['id'] not in rec;rec[r['id']]=r
                refs=r['source_refs']
                if len(refs)==1 and refs[0]['source_key'] in selected_keys:
                    sk=refs[0]['source_key'];ix=r['metadata']['source_row']
                    assert ix not in regional[sk];regional[sk][ix]=r
            assert n==f['records']
    assert wanted==rec.keys()
    raw={k:raw_csv(root,src[k]) for k in sorted(selected_keys)}
    assert len(raw)==14
    copies=[];members=[];proof=[];nodes_to_copy={};exact_ids=set();by_typ=collections.Counter()
    for typ in sorted(REGIONAL_FILES):
        rkey=selected[(typ,'region')];rf,rr=raw[rkey];union=set()
        assert set(regional[rkey])=={ix for ix,_ in rr.values()}
        for code in sorted(MUNICIPALITIES):
            lkey=selected[(typ,code)];lf,lr=raw[lkey]
            assert set(regional[lkey])=={ix for ix,_ in lr.values()}
            assert all(k[0]==code for k in lr)
            assert not union.intersection(lr);union.update(lr)
            assert set(lr)<={k for k in rr if k[0]==code}
            assert len(lr)==sum(k[0]==code for k in rr)
            common=sorted(rf&lf)
            assert {'全国地方公共団体コード','ID','名称','所在地_連結表記','緯度','経度'}<=set(common)
            assert len(common)>=40
            for k,(li,lrow) in sorted(lr.items()):
                ri,rrow=rr[k]
                # Every common column (including blanks) must agree; the
                # different headers/other columns remain in the originals.
                assert all(lrow[f]==rrow[f] for f in common)
                a,b=regional[lkey][li],regional[rkey][ri]
                assert a['metadata']['original_id']==b['metadata']['original_id']==k[1]
                assert key(a['name_ja'])==key(b['name_ja'])==key(lrow['名称']), (a['name_ja'],b['name_ja'],lrow['名称'])
                assert a['address_raw']==b['address_raw']
                assert a['prefecture_codes']==b['prefecture_codes']==['17']
                assert a['record_type']==b['record_type']
                ids=sorted([a['id'],b['id']]);assert not exact_ids.intersection(ids);exact_ids.update(ids)
                nodes=sorted({node(i) for i in ids});assert len(nodes)==2 and not set(nodes)&held
                cid='hermes:resource-copy:'+sha(('\n'.join([typ,*k])).encode())[:24]
                assert not set(nodes)&nodes_to_copy.keys()
                for x in nodes:nodes_to_copy[x]=cid
                refs=[{'record_id':r['id'],'source_key':r['source_refs'][0]['source_key'],
                       'locator':r['source_refs'][0]['locator'],'raw_sha256':src[r['source_refs'][0]['source_key']]['sha256']}
                      for r in (a,b)]
                copies.append({'resource_copy_id':cid,'catalogue_kind':typ,'municipality_code':k[0],
                    'municipality_publisher':MUNICIPALITIES[k[0]],'original_id':k[1],
                    'name_ja':a['name_ja'],'record_type':a['record_type'],'source_node_ids':nodes,
                    'evidence_record_ids':ids,'raw_source_refs':refs,
                    'common_column_count':len(common),'common_column_projection_sha256':
                    sha(json.dumps({f:lrow[f] for f in common},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()),
                    'decision':'verified_regional_catalogue_copy_not_physical_place',
                    'current_status':'unverified','public_access':'unverified'})
                members.extend({'source_node_id':x,'resource_copy_id':cid} for x in nodes)
                by_typ[typ]+=1
            proof.append({'catalogue_kind':typ,'municipality_code':code,'local_source_key':lkey,'regional_source_key':rkey,
                          'matched_original_rows':len(lr),'identical_common_columns':common,
                          'decision':'full_keyed_municipal_projection_verified'})
        assert union==rr.keys()
    assert len(copies)==453 and len(members)==906
    reviews=[];group_stats=collections.Counter();pair_stats=collections.Counter()
    for g in queue:
        blocks=address_blocks(g);live=[i for i in g['member_ids'] if node(i) not in held]
        nodes={node(i) for i in live}
        reduced={nodes_to_copy.get(n,n) for n in nodes}
        edges=set()
        for bucket in blocks:
            edges.update(tuple(sorted((a,b))) for a,b in itertools.combinations(bucket,2) if node(a)!=node(b))
        statuses=collections.Counter(); confirmed=set()
        for i,j in sorted(edges):
            a,b=rec[i],rec[j];na,nb=node(i),node(j)
            sa,sb=(src[r['source_refs'][0]['source_key']] for r in (a,b))
            if na in nodes_to_copy and nodes_to_copy[na]==nodes_to_copy.get(nb):
                status='verified_regional_catalogue_copy';confirmed.add(nodes_to_copy[na])
            else:status=pair_status(a,b,sa,sb)
            statuses[status]+=1
        if confirmed and len(reduced)==1:decision='verified_regional_copy_all_live_nodes'
        elif confirmed:decision='verified_regional_copy_partial_other_nodes_open'
        else:decision='reviewed_address_evidence_not_resolved'
        assert edges
        group_stats[decision]+=1;pair_stats.update(statuses)
        reviews.append({'group_id':g['group_id'],'prefecture_code':g['prefecture_code'],
                        'record_types':g['record_types'],'decision':decision,
                        'live_source_observations':len(live),'live_node_count':len(nodes),
                        'remaining_node_count_after_copy_view':len(reduced),
                        'address_pair_observation_counts':dict(sorted(statuses.items())),
                        'verified_resource_copy_ids':sorted(confirmed),
                        'physical_place_identity':'unconfirmed'})
    assert len(reviews)==5006
    arts=[]
    emit(out,'resource-copies','copies.jsonl',sorted(copies,key=lambda r:r['resource_copy_id']),arts)
    emit(out,'resource-copy-members','membership.jsonl',sorted(members,key=lambda r:r['source_node_id']),arts)
    emit(out,'regional-projection-proof','proof.jsonl',proof,arts)
    emit(out,'address-review','review.jsonl',sorted(reviews,key=lambda r:r['group_id']),arts)
    emit(out,'source-register','sources.jsonl',[src[k] for k in sorted(selected_keys)],arts)
    summary={'schema_version':'address-review-v1-regional-copy','base_entity_layer':'entity-master-v3',
             'address_candidate_groups_reviewed':len(reviews),'address_candidate_observations_loaded':len(rec),
             'review_group_status':dict(sorted(group_stats.items())),'address_pair_observation_status':dict(sorted(pair_stats.items())),
             'source_register_archives_sha256_verified':source_checked,
             'normalized_archives_sha256_verified':record_checked,'normalized_records_scanned':scanned,
             'regional_raw_sources_verified':len(raw),'regional_projection_pairs_verified':len(proof),
             'verified_regional_resource_copies':len(copies),'regional_resource_copies_by_catalogue_kind':dict(by_typ),
             'linked_source_nodes':len(members),'raw_projection_evidence_observations':len(exact_ids),
             'listing_entities_modified':0,'physical_place_merges':0,'artifacts':arts}
    (out/'summary.json').write_text(json.dumps(summary,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='artifacts'},ensure_ascii=False,indent=2))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path,default=Path(ROOT+'address-review-v1'))
    a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())

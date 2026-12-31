#!/usr/bin/env python3
"""Verify source concordance, coordinate proof and deterministic regeneration."""
import argparse,collections,json,zipfile,tempfile,csv,io,re,math
from pathlib import Path
from build_match_index import sha
from build_tourism_release import read_layer,license_gate
from build_tourism_readiness import OUT,PRE,EVIDENCE,read_release,manifest_index,raw_bytes,decode,build

def verify(root,out,rebuild):
    a=json.loads((out/'summary.json').read_text());e=json.loads((root/EVIDENCE).read_text())
    assert a['manual_evidence_sha256']==sha((root/EVIDENCE).read_bytes())
    assert a['input_release_summary_sha256']==sha((root/PRE/'summary.json').read_bytes())
    assert a['input_tourism_master_summary_sha256']==sha((root/'data/normalized/tourism-master-v1/summary.json').read_bytes())
    _,c=read_release(root);_,m=read_layer(root)
    d={x['resource_id']:x for x in c['directory.jsonl']};p={x['resource_id']:x for x in m['resources.jsonl']}
    s={x['source_key']:x for x in c['sources.jsonl'] if x['used_in_initial_projection']}
    data=collections.defaultdict(list)
    for f in a['artifacts']:
        b=out/f['path'];assert b.stat().st_size==f['bytes'] and sha(b.read_bytes())==f['sha256']
        with zipfile.ZipFile(b) as z:
            assert z.namelist()==[f['member']]
            rr=[json.loads(l) for l in z.open(f['member'])]
        assert len(rr)==f['records'];data[f['member']].extend(rr)
    sources={x['source_key']:x for x in data['sources.jsonl']};pr={x['resource_id']:x for x in data['preparation.jsonl']};coords={x['resource_id']:x for x in data['coordinates.jsonl']}
    assert sources.keys()==s.keys() and len(sources)==len(data['sources.jsonl'])==411
    assert pr.keys()==d.keys() and len(pr)==len(data['preparation.jsonl'])==20751
    assert len(coords)==len(data['coordinates.jsonl'])==90
    assert coords.keys()<=pr.keys()
    idx=manifest_index(root,e)
    raw=set(e['raw_file_sha256_review_scope']);skipped=set(e['raw_retrieval_copy_mismatch_excluded']);assert not raw&skipped
    aliases=0
    for k,x in sources.items():
        orig=s[k]
        assert x['resource_sha256']==orig['sha256'] and x['resource_url']==orig['resource_url'] and x['bytes']==orig['bytes']
        matches=idx[(orig['sha256'],orig['bytes'],orig['resource_url'])]
        assert matches and len(matches)==len(x['manifest_matches'])
        for path,field,i,r in matches:
            assert any(q['path']==path and q['array']==field and q['row_index_zero_based']==i for q in x['manifest_matches'])
            assert license_gate({'license_id':r.get('license_id',r.get('license')),'license_url':r.get('license_url',r.get('terms_url'))})==x['source_license_family']==orig['license_metadata_gate']
        aliases+=any(not q['label_verbatim_match'] for q in x['manifest_matches'])
        if k in raw:
            raw_bytes(root,orig);assert x['raw_revalidation_status']=='sha256_and_size_revalidated'
        elif k in skipped:assert x['raw_revalidation_status']=='connector_copy_hash_mismatch_excluded'
        else:assert x['raw_revalidation_status']=='not_revalidated_this_round'
        assert x['attribution_fields']['resource_url']==orig['resource_url'] and x['attribution_fields']['source_register_text']==orig.get('attribution')
        assert x['photo_or_media_permission']==x['legal_clearance']=='not_determined'
    assert aliases==a['source_license_id_alias_differences']==2
    assert sum(x['raw_revalidation_status']=='sha256_and_size_revalidated' for x in sources.values())==a['raw_source_sha256_size_revalidated']
    for rid,x in coords.items():
        y=p[rid];k=x['source_key'];assert k in e['crs_recovery']['source_keys']
        _,b=raw_bytes(root,s[k]);t,_=decode(b);rr=list(csv.DictReader(io.StringIO(t,newline='')))
        n=int(re.fullmatch(r'CSV record (\d+)',x['source_locator'])[1]);row=rr[n-2]
        assert row['座標系']==x['source_crs_label']=='JGD2011' and x['source_crs']=='EPSG:6668' and x['target_crs']=='EPSG:4326'
        assert x['source_facility_name']==row['施設名']==y['display_name_ja'] and row['所在地']==x['source_address']
        assert x['source_lon_lat']==[float(row['経度']),float(row['緯度'])]
        assert any(r['source_key']==k and r['locator']==x['source_locator'] and r['record_id']==x['record_id'] for r in y['source_refs'])
        assert any(x['record_id'] in z['record_ids'] and z['source_point']['coordinates']==x['source_lon_lat'] and not z['source_point']['crs'] for z in y['unresolved_crs_point_observations'])
        assert x['actual_position_accuracy']=='not_verified' and x['coordinate_operation']=='EPSG:9936'
        assert x['operation_accuracy_m']==1.0
        assert pr[rid]['map_lon_lat_wgs84']==x['map_lon_lat_wgs84']
        assert all(math.isfinite(v) for v in x['map_lon_lat_wgs84'])
    cnt=collections.Counter();mc=collections.Counter();pref=collections.Counter()
    for rid,x in pr.items():
        y=d[rid];assert x['source_keys']==y['source_keys'] and x['prefecture_code']==y['prefecture_code']
        assert x['resource_scope']==y['resource_scope']
        assert x['photo_permission']=='not_determined' and x['translation_status']=='not_started'
        assert x['website_publication']=='not_published' and x['current_visitability']=='unverified'
        if rid not in coords:assert x['map_lon_lat_wgs84'] is None and x['coordinate_proof_resource_id'] is None and x['map_status']==y['map_status']
        else:assert x['coordinate_proof_resource_id']==rid and x['map_status']=='source_explicit_crs_transformed_wgs84_position_unverified'
        cnt[x['preparation_state']]+=1;mc[x['map_status']]+=1
        if x['preparation_state']=='editorial_preparation_source_evidence_corroborated':
            assert all(sources[k]['source_rights_evidence_tier']!='acquisition_manifest_only' and k not in skipped for k in x['source_keys'])
            pref[x['prefecture_code']]+=1
    assert dict(cnt)==a['editorial_preparation_state_counts'] and dict(mc)==a['map_status_counts']
    assert len(pref)==a['corroborated_evidence_prefecture_count']==47
    stats=out/'statistics.json';assert sha(stats.read_bytes())==a['statistics_sha256']
    assert json.loads(stats.read_text())['source_evidence_corroborated_prefecture_counts']==dict(pref)
    assert a['existing_ids_modified']==0 and a['legal_clearance']=='not_determined' and a['website_publication']=='not_published'
    if rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            o=Path(tmp);build(root,o)
            assert {x.name for x in o.iterdir()}=={x.name for x in out.iterdir()}
            for x in o.iterdir():assert x.read_bytes()==(out/x.name).read_bytes(),x.name
    print('verified:',len(pr),'candidates;',len(sources),'sources;',len(raw),'raw originals;',len(coords),'coordinate proofs; rebuild',rebuild)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=OUT);p.add_argument('--rebuild',action='store_true');a=p.parse_args();r=a.root.resolve()
    verify(r,(r/a.out).resolve(),a.rebuild)

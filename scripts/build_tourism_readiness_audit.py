#!/usr/bin/env python3
"""Add-only review layer; never upgrades unknown datums or rights by inference."""
import argparse, collections, csv, hashlib, io, json, math, re, zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
REL=ROOT/'data/normalized/tourism-release-v1'
MASTER=ROOT/'data/normalized/tourism-master-v1'
V1=ROOT/'data/normalized/tourism-readiness-v1'
EVIDENCE=ROOT/'catalog/tourism_readiness_audit_evidence_v2.json'
DEFAULT=ROOT/'data/normalized/tourism-readiness-audit-v2'
def sha(b): return hashlib.sha256(b).hexdigest()
def read_json(p): return json.loads(p.read_bytes())
def dump(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def checked_rows(root,summary,prefixes):
    for a in summary['artifacts']:
        if not a['path'].startswith(prefixes): continue
        b=(root/a['path']).read_bytes()
        if len(b)!=a['bytes'] or sha(b)!=a['sha256']: raise ValueError(a['path'])
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            if z.namelist()!=[a['member']]: raise ValueError(a['path'])
            rows=[json.loads(line) for line in z.read(a['member']).splitlines()]
        if len(rows)!=a['records']: raise ValueError(a['path'])
        yield from rows
def keyed(rows,key):
    d={}
    for r in rows:
        if r[key] in d: raise ValueError(f'duplicate {key}: {r[key]}')
        d[r[key]]=r
    return d
def raw_bytes(s):
    st=s.get('storage') or {}
    if st.get('path'): return (ROOT/st['path']).read_bytes(),st['path']
    a=st.get('archive') or s.get('archive');m=st.get('archive_member') or s.get('archive_member')
    with zipfile.ZipFile(ROOT/a) as z: return z.read(m),m
def csv_rows(b):
    for enc in ('utf-8-sig','cp932','utf-16'):
        try: return list(csv.reader(io.StringIO(b.decode(enc))))
        except UnicodeError: continue
    return None
def counts(xs): return dict(sorted(collections.Counter(xs).items()))
def bounds(p):
    return len(p)==2 and all(isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x) for x in p) and 122.38<=p[0]<=157.65 and 17.09<=p[1]<=46.05
def write_zip(out,name,member,rows):
    data=('\n'.join(dump(x) for x in rows)+'\n').encode()
    p=out/name
    info=zipfile.ZipInfo(member,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o600<<16
    with zipfile.ZipFile(p,'w') as z:z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    b=p.read_bytes()
    return dict(path=name,member=member,records=len(rows),bytes=len(b),sha256=sha(b))

def build(out):
    out.mkdir(parents=True,exist_ok=True)
    e=read_json(EVIDENCE);rel=read_json(REL/'summary.json');master=read_json(MASTER/'summary.json')
    release=keyed(checked_rows(REL,rel,('visitor-',)),'resource_id')
    sources=keyed(checked_rows(REL,rel,('source-review-',)),'source_key')
    parents=keyed(checked_rows(MASTER,master,('visitor-',)),'resource_id')
    if len(release)!=20751 or len(parents)!=46586 or not release.keys()<=parents.keys():raise ValueError('parent row count')
    prev=read_json(V1/'summary.json')
    prev_sources=keyed(checked_rows(V1,prev,('source-evidence-',)),'source_key')
    prev_candidates=keyed(checked_rows(V1,prev,('editorial-preparation-',)),'resource_id')
    prev_points=keyed(checked_rows(V1,prev,('coordinate-evidence-',)),'resource_id')
    if prev_candidates.keys()!=release.keys():raise ValueError('v1 candidate coverage')
    used=collections.Counter(k for r in release.values() for k in r['source_keys'])
    with_points=collections.Counter(k for r in release.values() if r['map_status']!='no_source_point' for k in r['source_keys'])
    if len(used)!=411 or set(with_points)!=set(e['coordinate_source_copy_audit']):raise ValueError('source scope')
    if {k for k,v in sources.items() if v['used_in_initial_projection']}!=set(used):raise ValueError('source selection')
    originals={};source_rows=[];licenses={}
    for k in sorted(used):
        s=sources[k];lic=s['license_metadata_gate'];base=e['general_licenses'][lic];page=s['source_page_for_review']
        ds=e['dataset_pages'].get(page);portal=e['portal_policies'].get(urlsplit(page).netloc)
        raw_audit=e['coordinate_source_copy_audit'].get(k)
        header_status='not_checked_for_point'
        if raw_audit and raw_audit['status']=='sha256_and_size_verified':
            b,name=raw_bytes(s)
            if len(b)!=s['bytes'] or sha(b)!=s['sha256'] or sha(b)!=raw_audit['sha256']:raise ValueError(f'raw hash {k}')
            header_status='verified_native_non_csv_not_inspected_by_csv_rule'
            if name.lower().endswith('.csv'):
                rows=csv_rows(b)
                header_status='csv_header_not_interpreted'
                if rows:
                    hdr=rows[0]
                    crscols=[i for i,h in enumerate(hdr) if re.search('座標系|参照系|測地系|WGS84|EPSG|JGD',h,re.I)]
                    header_status='csv_no_explicit_crs_column'
                    if crscols:
                        header_status='csv_explicit_crs_columns_empty_or_placeholder'
                        cells={r[i].strip() for r in rows[1:] for i in crscols if i<len(r)}-{'','-','－','—'}
                        if cells:header_status='csv_crs_values_present_review'
                    if hdr==['区市町村名','施設区分','施設名','所在地','緯度','経度','座標系','電話番号','備考']:
                        if k not in ('e8b01968f28ae3dc6b1bfa2d','194f1bb8833906024175dc73'):raise ValueError('unreviewed candidate source')
                        originals[k]=rows
                        header_status='csv_facility_jgd2011_rule'
        elif raw_audit:header_status=raw_audit['status']
        if ds and ds.get('third_party_origin'): status='named_external_creator_followup'
        elif portal and portal.get('version_discrepancy'):status='portal_license_version_discrepancy_review'
        elif ds:status='dataset_license_display_rechecked'
        elif portal:status='portal_policy_rechecked_dataset_pending'
        elif s.get('policy_url') in e['unavailable_policy_pages']:status='policy_page_recheck_unavailable'
        else:status='stored_license_metadata_only'
        licenses[k]=status
        source_rows.append(dict(previous_raw_revalidation_status=prev_sources[k]['raw_revalidation_status'],previous_rights_evidence_tier=prev_sources[k]['source_rights_evidence_tier'],new_dataset_page_review=bool(ds and not prev_sources[k]['dataset_page_review']),source_key=k,source_page=page,publisher=s['publisher'],resource_url=s['resource_url'],license_id=s['license_id'],license_metadata_gate=lic,license_text_url=base['url'],license_conditions=base['condition'],source_attribution=s['attribution_for_projection'],attribution_basis=s['attribution_basis'],modification_notice='HERMESが原典を抽出・整理・加工',review_status=status,dataset_page_evidence=ds,portal_policy_evidence=portal,coordinate_copy_audit=raw_audit,coordinate_header_review=header_status,candidate_references=used[k],point_candidate_references=with_points[k],legal_clearance='not_determined',photo_or_description_rights='not_reviewed'))
    rows=[];point_sources=collections.Counter();per_pref=collections.defaultdict(collections.Counter);point_keys=collections.Counter();row_points={}
    for rid in sorted(release):
        r=release[rid];m=parents[rid];obs=m['explicit_point_observations']+m['unresolved_crs_point_observations']
        if set(r['source_keys'])!={x['source_key'] for x in m['source_refs']}:raise ValueError(f'source keys {rid}')
        points={tuple(o['source_point']['coordinates']) for o in obs}
        if bool(points)!=(r['map_status']!='no_source_point'):raise ValueError(f'point status {rid}')
        srefs={x['record_id']:x for x in m['source_refs']}
        if not points: mapstatus='no_source_point'
        elif any(not bounds(p) for p in points):mapstatus='outside_japan_epsg_area_bbox_review'
        elif len(points)>1:mapstatus='conflicting_source_point_values_review'
        else:mapstatus='single_point_crs_unresolved'
        evidence=[];native=None;display=None
        if mapstatus=='single_point_crs_unresolved' and len(obs)==1 and r['prefecture_code']=='13':
            o=obs[0];sp=o['source_point']
            if sp['role']=='source_catalog_coordinate' and set(o['record_ids'])=={r['display_record_id']} and len(r['source_keys'])==1:
                ref=srefs[r['display_record_id']];k=ref['source_key']
                if k in originals:
                    match=re.fullmatch(r'CSV record ([0-9]+)',ref['locator'])
                    if not match:raise ValueError(ref)
                    no=int(match.group(1));raw=originals[k][no-1]
                    if raw[2].strip()!=r['name_ja'] or raw[3].strip()!=r['source_address'] or raw[6].strip()!='JGD2011' or (float(raw[5]),float(raw[4]))!=next(iter(points)):raise ValueError(f'row mismatch {rid}')
                    native=dict(crs='EPSG:6668',source_label='JGD2011',coordinates=[float(raw[5]),float(raw[4])],role='source_catalog_coordinate')
                    display=dict(crs='EPSG:4326',coordinates=native['coordinates'],operation='EPSG:9936',operation_accuracy_m=1,source_accuracy='not_verified',role='approximate_catalogue_location_not_entrance')
                    mapstatus='source_crs_confirmed_approximate_map_point'
                    evidence=[dict(source_key=k,record_id=ref['record_id'],locator=ref['locator'],sha256=sources[k]['sha256'],columns=['施設名','所在地','緯度','経度','座標系'])]
                    point_sources[k]+=1
        q=sorted({licenses[k] for k in r['source_keys']})
        per_pref[r['prefecture_code']][mapstatus]+=1
        if len(points)==1:
            pt=next(iter(points));point_keys[pt]+=1;row_points[rid]=pt
        rows.append(dict(resource_id=rid,prefecture_code=r['prefecture_code'],source_keys=r['source_keys'],rights_review_statuses=q,legal_clearance='not_determined',map_review_status=mapstatus,source_point_variant_count=len(points),source_point_observation_groups=len(obs),source_coordinate=native,approximate_map_point=display,coordinate_evidence=evidence,public_access='unverified',current_status='unverified',publication_status='not_published'))
    for row in rows:
        pt=row_points.get(row['resource_id']);row['same_numeric_point_candidate_count']=point_keys[pt] if pt is not None else 0
    if sum(point_sources.values())!=90:raise ValueError(f'expected 90 checked museum coordinates {point_sources}')
    # The already-published v1 is authoritative: compare all 90 coordinate proofs
    # rather than adding a second set of map points.
    ours={r['resource_id']:r for r in rows if r['approximate_map_point']}
    if set(ours)!=set(prev_points):raise ValueError('v1 point IDs')
    for rid,r in ours.items():
        q=prev_points[rid]
        if r['source_coordinate']['coordinates']!=q['source_lon_lat'] or r['approximate_map_point']['coordinates']!=q['map_lon_lat_wgs84'] or r['coordinate_evidence'][0]['source_key']!=q['source_key'] or r['coordinate_evidence'][0]['locator']!=q['source_locator'] or r['coordinate_evidence'][0]['sha256']!=q['source_sha256']:raise ValueError('v1 point mismatch')
    recovered={k for k,v in e['coordinate_source_copy_audit'].items() if v['status']=='sha256_and_size_verified' and prev_sources[k]['raw_revalidation_status']=='connector_copy_hash_mismatch_excluded'}
    new_raw={k for k,v in e['coordinate_source_copy_audit'].items() if v['status']=='sha256_and_size_verified' and prev_sources[k]['raw_revalidation_status']=='not_revalidated_this_round'}
    new_pages={s['source_key'] for s in source_rows if s['new_dataset_page_review']}
    # Keep only new source checks, unresolved retrievals and explicit additional rights notes.
    source_delta=[s for s in source_rows if s['source_key'] in e['coordinate_source_copy_audit'] or s['new_dataset_page_review'] or s['review_status'] in ('named_external_creator_followup','portal_license_version_discrepancy_review')]
    delta=[]
    for r in rows:
        reasons=[]
        if r['map_review_status']=='conflicting_source_point_values_review':reasons.append('conflicting_numeric_source_points')
        if r['same_numeric_point_candidate_count']>1:reasons.append('same_numeric_point_as_other_candidate')
        if set(r['source_keys'])&recovered:reasons.append('previous_copy_mismatch_resolved')
        if set(r['source_keys'])&new_pages:reasons.append('additional_dataset_page_review')
        if 'named_external_creator_followup' in r['rights_review_statuses']:reasons.append('named_external_creator_followup')
        if 'portal_license_version_discrepancy_review' in r['rights_review_statuses']:reasons.append('portal_license_version_discrepancy_review')
        if reasons:
            # Existing v1 map point and preparation state remain authoritative.
            delta.append(dict(resource_id=r['resource_id'],source_keys=r['source_keys'],prefecture_code=r['prefecture_code'],review_reasons=reasons,point_variant_count=r['source_point_variant_count'],same_numeric_point_candidate_count=r['same_numeric_point_candidate_count'],v1_preparation_state=prev_candidates[r['resource_id']]['preparation_state'],legal_clearance='not_determined',publication_status='not_published'))
    artifacts=[write_zip(out,'source-audit.zip','source-audit.jsonl',source_delta)]
    for i in range(0,len(delta),4000):
        artifacts.append(write_zip(out,f'candidate-audit-{i//4000+1:03}.zip','candidate-audit.jsonl',delta[i:i+4000]))
    summary=dict(schema_version='tourism-readiness-audit-v2',input_v1_summary_sha256=sha((V1/'summary.json').read_bytes()),v1_coordinate_proofs_exact_match=len(ours),newly_revalidated_point_source_keys=len(new_raw),previous_copy_mismatch_recovered_source_keys=sorted(recovered),previous_copy_mismatch_recovered_candidate_references=sum(bool(set(r['source_keys'])&recovered) for r in rows),additional_dataset_page_review_source_keys=len(new_pages),source_audit_delta_rows=len(source_delta),candidate_audit_delta_rows=len(delta),candidate_delta_reason_memberships=counts(reason for r in delta for reason in r['review_reasons']),reviewed_at=e['reviewed_at'],input_release_summary_sha256=sha((REL/'summary.json').read_bytes()),input_master_summary_sha256=sha((MASTER/'summary.json').read_bytes()),evidence_sha256=sha(EVIDENCE.read_bytes()),initial_candidates=len(rows),selected_source_keys=len(source_rows),source_license_counts=counts(x['license_metadata_gate'] for x in source_rows),source_review_counts=counts(x['review_status'] for x in source_rows),candidate_rights_review_memberships=counts(s for r in rows for s in r['rights_review_statuses']),candidate_all_sources_dataset_license_rechecked=sum(r['rights_review_statuses']==['dataset_license_display_rechecked'] for r in rows),candidate_any_dataset_license_rechecked=sum(any(licenses[k] in ('dataset_license_display_rechecked','named_external_creator_followup') for k in r['source_keys']) for r in rows),point_source_copy_audit_counts=counts(v['status'] for v in e['coordinate_source_copy_audit'].values()),point_source_header_review_counts=counts(x['coordinate_header_review'] for x in source_rows if x['point_candidate_references']),map_review_counts=counts(r['map_review_status'] for r in rows),map_points_by_source=dict(point_sources),same_numeric_single_point_candidate_memberships=sum(n for n in point_keys.values() if n>1),map_review_by_prefecture={k:dict(sorted(v.items())) for k,v in sorted(per_pref.items())},general_license_texts_reviewed=3,individual_dataset_pages_rechecked=len(e['dataset_pages']),portal_policy_pages_rechecked=len(e['portal_policies']),legal_clearance='not_determined',website_publication='not_published',existing_ids_modified=0,artifacts=artifacts)
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    return summary
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=DEFAULT);p.add_argument('--verify',action='store_true');a=p.parse_args()
    if a.verify:
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            other=Path(t);build(other)
            original={p.name:p.read_bytes() for p in a.out.iterdir() if p.is_file()}
            rebuilt={p.name:p.read_bytes() for p in other.iterdir() if p.is_file()}
            if original!=rebuilt:raise ValueError('byte-for-byte verification failed')
        print('PASS: all output files byte-identical; IDs, source hashes, rights status and coordinate evidence verified')
    else: print(json.dumps(build(a.out),ensure_ascii=False,indent=2))

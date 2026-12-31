#!/usr/bin/env python3
"""Add source evidence, explicit CRS recovery and editorial preparation status.
No existing ID/record/raw byte is changed, and no website or image is published.
"""
import argparse, collections, csv, io, json, math, re, sqlite3, subprocess, tempfile, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from build_match_index import sha
from build_tourism_release import read_layer, license_gate
from resolve_parallel_entities import emit

ROOT=Path('data/normalized')
PRE=ROOT/'tourism-release-v1'
OUT=ROOT/'tourism-readiness-v1'
EVIDENCE=Path('catalog/tourism_readiness_evidence_v1.json')
TOKEN=re.compile(r'世界測地系|WGS\s*[-_]?84|JGD\s*20(?:00|11)|EPSG\s*[:：]?\s*\d+|測地系|座標系|geodetic|coordinate reference system',re.I)
def read_release(root):
    s=json.loads((root/PRE/'summary.json').read_text());c=collections.defaultdict(list)
    for f in s['artifacts']:
        p=root/PRE/f['path'];assert sha(p.read_bytes())==f['sha256'] and p.stat().st_size==f['bytes']
        with zipfile.ZipFile(p) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records'];c[f['member']].extend(rows)
    assert sha((root/PRE/'statistics.json').read_bytes())==s['statistics_sha256']
    return s,c

def read_json(p):
    if p.suffix=='.zip':
        with zipfile.ZipFile(p) as z:
            assert len(z.namelist())==1
            return json.load(z.open(z.namelist()[0]))
    return json.loads(p.read_text())

def manifest_index(root,e):
    idx=collections.defaultdict(list)
    for x in e['manifest_inputs']:
        p=root/x['path'];assert sha(p.read_bytes())==x['sha256']
        data=read_json(p);field='resources' if 'resources' in data else 'records'
        for i,r in enumerate(data[field]):
            if not isinstance(r,dict) or not r.get('sha256'):continue
            idx[(r['sha256'],r.get('bytes'),r.get('resource_url',r.get('url')))].append((x['path'],field,i,r))
    return idx
def discovery_index(root,e):
    idx=collections.defaultdict(list)
    for f in e['discovery_inputs']:
        p=root/f['path'];assert sha(p.read_bytes())==f['sha256'];d=read_json(p)
        for i,x in enumerate(d.get('resources',[])):
            idx[x['resource_url']].append((f['path'],f'resources[{i}]',x))
        for i,x in enumerate(d.get('datasets',[])):
            for j,r in enumerate(x.get('resources',[])):
                idx[r['url']].append((f['path'],f'datasets[{i}].resources[{j}]',x))
    return idx
def raw_bytes(root,s):
    st=s['storage']
    if st.get('archive'):
        with zipfile.ZipFile(root/st['archive']) as z:b=z.read(st['archive_member'])
        name=st['archive_member']
    else:b=(root/st['path']).read_bytes();name=st['path']
    assert len(b)==s['bytes'] and sha(b)==s['sha256'],s['source_key']
    return name,b
def decode(b):
    for enc in ('utf-8-sig','cp932'):
        try:return b.decode(enc),enc
        except UnicodeDecodeError:pass
    return None,None
def scan_raw(name,b):
    if name.lower().endswith('.xlsx'):
        count=0
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            for m in z.namelist():
                if m.endswith('.xml') and ('sharedStrings' in m or 'comments' in m or 'worksheets/sheet' in m):
                    count+=len(TOKEN.findall(z.read(m).decode('utf-8',errors='replace')))
        return 'xlsx_cells_and_comments_token_scan',count
    t,enc=decode(b)
    return ('decoded_text_token_scan',len(TOKEN.findall(t))) if t is not None else ('unsupported_binary_or_encoding_no_token_scan',None)

def scope_policy(s,e):
    urls=[s.get('dataset_url'),s.get('source_url'),s.get('resource_url')]
    out=[]
    for p in e['publisher_policy_reviews']:
        if p['license_family']!=s['license_metadata_gate']:continue
        # Use exact dataset or source site, not the publisher name alone.
        if any(u and urlsplit(u).hostname==p['host'] and urlsplit(u).path.startswith(p['path_prefix']) for u in urls):
            out.append(p['policy_id'])
    return sorted(out)

def source_review(root,src,points,e):
    idx=manifest_index(root,e);disc=discovery_index(root,e)
    pages={x['url']:x for x in e['dataset_page_reviews']};raw=set(e['raw_file_sha256_review_scope'])
    skipped=set(e['raw_retrieval_copy_mismatch_excluded']);assert raw<=src.keys() and skipped<=src.keys() and not raw&skipped
    out={};all_raw={}
    for k,s in sorted(src.items()):
        matches=idx[(s['sha256'],s['bytes'],s['resource_url'])]
        assert matches, (k,'manifest URL, bytes and SHA mismatch')
        proofs=[];titles=[];creators=[]
        for f,field,i,r in matches:
            lid=r.get('license_id',r.get('license'));u=r.get('license_url',r.get('terms_url'))
            assert license_gate({'license_id':lid,'license_url':u})==s['license_metadata_gate'],(k,lid,u)
            proof={'path':f,'array':field,'row_index_zero_based':i,'license_id':lid,'license_url':u,'label_verbatim_match':lid==s['license_id'],'license_url_verbatim_match':u==s['license_url']}
            proofs.append(proof)
            for v in (r.get('dataset_title'),r.get('title'),r.get('resource_name')):
                if isinstance(v,str) and v and v not in titles:titles.append(v)
            for g in ('creator','author','maintainer'):
                if isinstance(r.get(g),str) and r[g] not in creators and r[g]:creators.append(r[g])
        corroboration=[]
        for f,loc,v in disc.get(s['resource_url'],[]):
            if license_gate(v)==s['license_metadata_gate']:
                corroboration.append({'path':f,'locator':loc,'license_id':v.get('license_id'),'license_url':v.get('license_url'),'restriction_hint':v.get('restriction_hint')})
        page=pages.get(s.get('source_page_for_review'))
        if page:
            assert page['license_family']==s['license_metadata_gate']
            if page['creator'] and page['creator'] not in creators:creators.append(page['creator'])
        pol=scope_policy(s,e)
        tier='dataset_page_label_corroborated' if page else ('publisher_policy_default_corroborated' if pol else 'acquisition_manifest_only')
        raw_status='not_revalidated_this_round';scan=None;hits=None
        if k in raw:
            name,b=raw_bytes(root,s);raw_status='sha256_and_size_revalidated'
            if k in points:
                scan,hits=scan_raw(name,b)
                if k in e['crs_recovery']['source_keys']:all_raw[k]=(name,b)
        elif k in skipped:raw_status='connector_copy_hash_mismatch_excluded'
        term=e['canonical_terms'][s['license_metadata_gate']]
        out[k]={'source_key':k,'resource_url':s['resource_url'],'publisher_as_recorded':s['publisher'],'resource_sha256':s['sha256'],'bytes':s['bytes'],
          'manifest_matches':proofs,'acquisition_discovery_metadata_matches':corroboration,'source_license_family':s['license_metadata_gate'],
          'source_license_id':s['license_id'],'source_license_url':s['license_url'],'canonical_terms_url':term['canonical_url'],
          'license_conditions':term['conditions'],'source_rights_evidence_tier':tier,'dataset_page_review':page,'publisher_policy_review_ids':pol,
          'raw_revalidation_status':raw_status,'raw_crs_token_scan_status':scan,'raw_crs_token_hits':hits,
          'attribution_fields':{'source_register_text':s.get('attribution'),'publisher':s['publisher'],'resource_titles_from_manifest':titles,'creator_or_maintainer_metadata':creators,'source_page_url':s['source_page_for_review'],'resource_url':s['resource_url'],'license_url':term['canonical_url'],'processing_notice':'HERMES: source information selected and structured; no endorsement implied.'},
          'individual_exceptions_and_third_party_rights':'pending_per_use','photo_or_media_permission':'not_determined','legal_clearance':'not_determined'}
    return out,all_raw

def coordinate_recovery(root,e,old,directory,src,raw):
    spec=e['crs_recovery'];keys=set(spec['source_keys']);assert raw.keys()==keys
    rows={}
    for k,(_,b) in raw.items():
        t,enc=decode(b);assert enc=='cp932'
        rr=list(csv.DictReader(io.StringIO(t,newline='')))
        assert rr and all(set(['施設名','所在地','緯度','経度','座標系'])<=r.keys() for r in rr)
        rows[k]=rr
    proofs=[]
    for r in sorted(directory,key=lambda x:x['resource_id']):
        y=old[r['resource_id']]
        for ref in y['source_refs']:
            k=ref['source_key']
            if k not in keys:continue
            assert r['source_keys']==[k] and y['explicit_point_observations']==[]
            n=int(re.fullmatch(r'CSV record (\d+)',ref['locator'])[1])
            rr=rows[k][n-2];point=[float(rr['経度']),float(rr['緯度'])]
            assert rr['施設名']==y['display_name_ja'] and rr['所在地'] in y['address_source_variants']
            assert rr['座標系']==spec['source_raw_crs'] and 122<=point[0]<=154 and 20<=point[1]<=46
            pp=[q['source_point'] for q in y['unresolved_crs_point_observations'] if ref['record_id'] in q['record_ids']]
            assert len(pp)==1 and pp[0]['coordinates']==point and pp[0]['crs'] is None and pp[0]['role']==spec['original_role']
            proofs.append({'resource_id':r['resource_id'],'record_id':ref['record_id'],'source_key':k,'source_sha256':src[k]['resource_sha256'],'source_locator':ref['locator'],
              'source_facility_name':rr['施設名'],'source_address':rr['所在地'],'source_crs_label':rr['座標系'],'source_crs':spec['source_crs'],
              'source_longitude_text':rr['経度'],'source_latitude_text':rr['緯度'],'source_lon_lat':point,'coordinate_role':spec['original_role'],
              'target_crs':spec['target_crs'],'coordinate_operation':spec['coordinate_operation'],'operation_accuracy_m':spec['operation_accuracy_m'],
              'actual_position_accuracy':'not_verified'})
    assert len(proofs)==90 and len({x['resource_id'] for x in proofs})==90
    # Verify operation identifier, source/target CRS and stated accuracy in the
    # installed EPSG registry before applying the explicitly chosen operation.
    with sqlite3.connect('/usr/share/proj/proj.db') as db:
        row=db.execute("SELECT source_crs_auth_name,source_crs_code,target_crs_auth_name,target_crs_code,accuracy,deprecated FROM helmert_transformation_table WHERE auth_name='EPSG' AND code=9936").fetchone()
    assert row==('EPSG',6668,'EPSG',4326,1.0,0),row
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'source.geojson'
        features=[{'type':'Feature','properties':{'resource_id':x['resource_id']},'geometry':{'type':'Point','coordinates':x['source_lon_lat']}} for x in proofs]
        p.write_text(json.dumps({'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'urn:ogc:def:crs:EPSG::6668'}},'features':features},ensure_ascii=False))
        res=subprocess.run(['ogr2ogr','-f','GeoJSON','/vsistdout/',str(p),'-s_srs','EPSG:6668','-t_srs','EPSG:4326','-ct','urn:ogc:def:coordinateOperation:EPSG::9936','-lco','COORDINATE_PRECISION=8'],check=True,capture_output=True,text=True)
        coords={x['properties']['resource_id']:x['geometry']['coordinates'] for x in json.loads(res.stdout)['features']}
    assert len(coords)==len(proofs)
    for p in proofs:
        xy=coords[p['resource_id']]
        assert all(math.isfinite(v) for v in xy) and 122<=xy[0]<=154 and 20<=xy[1]<=46
        assert all(abs(x-y)<0.0001 for x,y in zip(xy,p['source_lon_lat']))
        p['map_lon_lat_wgs84']=xy
    return proofs

def build(root,out):
    out.mkdir(parents=True,exist_ok=True);e=json.loads((root/EVIDENCE).read_text())
    sm,parent=read_release(root);master,content=read_layer(root)
    directory=parent['directory.jsonl'];old={x['resource_id']:x for x in content['resources.jsonl']}
    src={s['source_key']:s for s in parent['sources.jsonl'] if s['used_in_initial_projection']}
    assert len(directory)==20751 and len(src)==411
    point_candidates=[x for x in directory if x['map_status']=='source_point_requires_crs_or_role_review']
    points={k for x in point_candidates for k in x['source_keys']}
    review,raw=source_review(root,src,points,e)
    proof=coordinate_recovery(root,e,old,directory,review,raw)
    coord={x['resource_id']:x for x in proof}
    cnt=collections.Counter();mapcnt=collections.Counter();cands=[];pref=collections.Counter();by_scope=collections.Counter()
    for r in sorted(directory,key=lambda x:x['resource_id']):
        rs=[review[k] for k in r['source_keys']];rid=r['resource_id'];p=coord.get(rid)
        if any(s['raw_revalidation_status']=='connector_copy_hash_mismatch_excluded' for s in rs):state='source_copy_retrieval_recheck'
        elif all(s['source_rights_evidence_tier']!='acquisition_manifest_only' for s in rs):state='editorial_preparation_source_evidence_corroborated'
        else:state='editorial_preparation_manifest_evidence_only'
        # Coordinate proof is separate from the directory's original fields.
        mapstate='source_explicit_crs_transformed_wgs84_position_unverified' if p else r['map_status']
        flags=[]
        if re.match(r'^[＊*][?？]',r['name_ja']):flags.append('source_name_marker_editorial_review')
        if not r['source_address']:flags.append('source_address_review')
        if r['identity_status']=='reference_relationship_review_no_staged_peer':flags.append('reference_relationship_review')
        if state=='source_copy_retrieval_recheck':flags.append('source_retrieval_copy_mismatch')
        cands.append({'resource_id':rid,'source_keys':r['source_keys'],'resource_scope':r['resource_scope'],'prefecture_code':r['prefecture_code'],
          'preparation_state':state,'source_name_and_address_review_flags':flags,
          'map_status':mapstate,'coordinate_proof_resource_id':rid if p else None,'map_lon_lat_wgs84':p['map_lon_lat_wgs84'] if p else None,
          'source_english_name_present':bool(r['name_en_source']),'photo_permission':'not_determined','translation_status':'not_started','current_visitability':'unverified','website_publication':'not_published'})
        cnt[state]+=1;mapcnt[mapstate]+=1
        if state=='editorial_preparation_source_evidence_corroborated':pref[r['prefecture_code']]+=1;by_scope[r['resource_scope']]+=1
    assert len(cands)==len(directory)
    art=[];emit(out,'source-evidence','sources.jsonl',list(review.values()),art,size=1000)
    emit(out,'coordinate-evidence','coordinates.jsonl',proof,art,size=1000)
    emit(out,'editorial-preparation','preparation.jsonl',cands,art,size=5000)
    stats={'source_evidence_corroborated_prefecture_counts':dict(sorted(pref.items())),'source_evidence_corroborated_scope_counts':dict(by_scope),
      'note':'Initial directory candidate listings, not verified distinct physical destinations or permissions to use images.'}
    (out/'statistics.json').write_text(json.dumps(stats,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    rv=set(e['raw_file_sha256_review_scope']);s={'schema_version':'tourism-readiness-v1','input_release_summary_sha256':sha((root/PRE/'summary.json').read_bytes()),
      'input_tourism_master_summary_sha256':sha((root/ROOT/'tourism-master-v1/summary.json').read_bytes()),'manual_evidence_sha256':sha((root/EVIDENCE).read_bytes()),'input_directory_candidates':len(directory),
      'source_keys_reviewed':len(review),'source_manifest_exact_url_bytes_sha256_matches':len(review),'manifest_inputs_sha256_verified':len(e['manifest_inputs']),
      'source_license_id_alias_differences':sum(any(not p['label_verbatim_match'] for p in x['manifest_matches']) for x in review.values()),
      'discovery_metadata_corroborated_sources':sum(bool(x['acquisition_discovery_metadata_matches']) for x in review.values()),
      'source_license_family_counts':dict(collections.Counter(x['source_license_family'] for x in review.values())),
      'source_rights_evidence_tier_counts':dict(collections.Counter(x['source_rights_evidence_tier'] for x in review.values())),
      'canonical_terms_reviewed':len(e['canonical_terms']),'publisher_policy_reviews':len(e['publisher_policy_reviews']),'dataset_page_reviews':len(e['dataset_page_reviews']),
      'raw_source_sha256_size_revalidated':len(rv),'raw_point_source_keys_scanned':len(points&rv),'point_source_keys_total':len(points),
      'raw_point_candidates_all_source_keys_revalidated':sum(set(x['source_keys'])<=rv for x in point_candidates),
      'source_retrieval_copy_mismatch_excluded':len(e['raw_retrieval_copy_mismatch_excluded']),
      'raw_point_source_keys_with_crs_token_hits':sum(bool(x['raw_crs_token_hits']) for x in review.values()),
      'coordinate_recovered_listing_candidates':len(proof),'coordinate_recovered_source_keys':len(raw),'coordinate_operation':e['crs_recovery']['coordinate_operation'],'coordinate_operation_accuracy_m':e['crs_recovery']['operation_accuracy_m'],
      'editorial_preparation_state_counts':dict(cnt),'map_status_counts':dict(mapcnt),'corroborated_evidence_prefecture_count':len(pref),
      'name_marker_review_candidates':sum('source_name_marker_editorial_review' in x['source_name_and_address_review_flags'] for x in cands),
      'existing_ids_modified':0,'website_publication':'not_published','legal_clearance':'not_determined','photo_permission':'not_determined','translation_status':'not_started',
      'statistics_sha256':sha((out/'statistics.json').read_bytes()),'artifacts':art}
    (out/'summary.json').write_text(json.dumps(s,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:v for k,v in s.items() if k!='artifacts'},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=OUT);a=p.parse_args();r=a.root.resolve();build(r,(r/a.out).resolve())

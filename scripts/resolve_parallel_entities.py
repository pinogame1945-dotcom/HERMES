#!/usr/bin/env python3
"""Build a reversible first entity view from provably parallel municipal source projections.

Never merge merely by name/address/coordinates across independent catalog datasets.
Complete normalized projections must agree one-to-one in same publisher/catalog/file stem.
"""
import argparse,collections,itertools,json,math,re,unicodedata,zipfile
from pathlib import Path,PurePosixPath
from urllib.parse import urlsplit,unquote
from build_match_index import ELIGIBLE,key,sha,read

FORMATS={'.csv','.xlsx','.xls','.json','.geojson','.kml'}
MUNICIPAL={'municipal_csv','municipal_csv_recovery','municipal_geojson','municipal_json','municipal_kml','municipal_xlsx'}
ELIGIBLE_TYPES={'place','park_listing','heritage_listing','municipal_listing','historical_listing','natural_feature','natural_site','museum_listing','experience_listing','business_listing','market_listing','amenity','archaeological_feature'}
DIRECT={'source_catalog_coordinate','source_municipal_geometry','source_listed_point','source_shape_point','historical_source_coordinate'}
# A tolerance of 1e-6 degrees is used ONLY to check conversion precision between
# parallel formats from the same catalogue, not to infer a location or merge neighbours.
TOL=1e-6
def jlines(p,member):
    with zipfile.ZipFile(p) as z:
        assert z.namelist()==[member]
        for l in z.open(member):yield json.loads(l)
def emit(out,prefix,member,rows,artifacts,size=3000):
    for i in range(0,len(rows),size):
        part=rows[i:i+size];p=out/f'{prefix}-{i//size+1:03}.zip'
        b=''.join(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n' for r in part).encode()
        zi=zipfile.ZipInfo(member,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED
        with zipfile.ZipFile(p,'w') as z:z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
        artifacts.append({'path':p.name,'member':member,'records':len(part),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())})
def sources(root):
    result={};artifact_count=0
    for i in range(2,8):
        layer=root/'data/normalized'/f'v{i}'
        summary=json.loads((layer/'summary.json').read_text())
        for f in summary['artifacts']:
            if f.get('member')!='sources.jsonl':continue
            path=layer/f['path'];assert sha(path.read_bytes())==f['sha256'];artifact_count+=1
            rr=list(jlines(path,'sources.jsonl'));assert len(rr)==f['records']
            for r in rr:
                sk=r['source_key']
                if sk in result:
                    assert result[sk]['sha256']==r['sha256'] and result[sk]['resource_url']==r['resource_url']
                    continue
                result[sk]=r
    return result,artifact_count
def family(r):
    if not r.get('publisher') or not r.get('dataset_url') or not r.get('resource_url'):return None
    p=PurePosixPath(unquote(urlsplit(r['resource_url']).path));ext=p.suffix.lower()
    if ext not in FORMATS or not p.stem:return None
    # URL and publisher are exact catalogue identity, not fuzzy aliases.
    return (r['dataset_url'],r['publisher'],p.stem),ext
def signature(r):
    return (key(r['name_ja'] or ''),tuple(sorted(r['prefecture_codes'])),r['record_type'],key(r.get('address_raw') or ''),tuple(sorted(r['category_codes'])))
def original_id(r):
    val=r.get('metadata',{}).get('original_id')
    return key(str(val)) if val is not None else ''
def coords(r):
    return [(p.get('crs'),tuple(p['coordinates'])) for p in r.get('coordinates',[]) if p.get('role') in DIRECT and p.get('type')=='Point' and len(p.get('coordinates',[]))==2]
def point_agreement(a,b):
    aa,bb=coords(a),coords(b)
    if not aa or not bb:return None
    if len(aa)!=1 or len(bb)!=1:return False
    ca,pa=aa[0];cb,pb=bb[0]
    if ca and cb and ca!=cb:return False
    return all(abs(x-y)<=TOL for x,y in zip(pa,pb))
def pair_projection(a,b):
    """Full normalized row multiset, with IDs used only to disambiguate duplicated signatures."""
    if not a or not b:return 'missing_normalized_rows',None
    if len(a)!=len(b):return 'different_normalized_row_counts',None
    aa=collections.defaultdict(list);bb=collections.defaultdict(list)
    for r in a:aa[signature(r)].append(r)
    for r in b:bb[signature(r)].append(r)
    if set(aa)!=set(bb) or any(len(aa[k])!=len(bb[k]) for k in aa):return 'projection_mismatch',None
    matches=[]
    for k in sorted(aa):
        n,p,t,addr,cat=k
        if not n or len(p)!=1 or not cat:return 'missing_name_prefecture_or_type_category',None
        ar,br=aa[k],bb[k]
        if len(ar)>1:
            ai={original_id(r):r for r in ar};bi={original_id(r):r for r in br}
            if '' in ai or '' in bi or len(ai)!=len(ar) or len(bi)!=len(br) or set(ai)!=set(bi):return 'ambiguous_duplicate_projection',None
            pairs=[(ai[x],bi[x]) for x in sorted(ai)]
        else:pairs=[(ar[0],br[0])]
        for x,y in pairs:
            ix,iy=original_id(x),original_id(y)
            if ix and iy and ix!=iy:return 'conflicting_source_row_id',None
            pc=point_agreement(x,y)
            if pc is False:return 'conflicting_point_values_or_crs',None
            # Address or equal explicitly supplied original ID required for every row.
            # For very small catalogues require ID or point corroboration as well.
            id_match=bool(ix and iy and ix==iy)
            if not addr and not id_match:return 'insufficient_row_identity_fields',None
            if len(a)<3 and not (id_match or pc is True):return 'small_projection_without_id_or_point',None
            # Explicit dates that both formats carry must not contradict each other.
            for fld in ('begin_date_raw','end_date_raw'):
                m=x.get('metadata',{}).get(fld);q=y.get('metadata',{}).get(fld)
                if m and q and key(str(m))!=key(str(q)):return 'conflicting_explicit_event_dates',None
            matches.append((x['id'],y['id'],id_match,pc is True))
    return 'parallel_projection_verified',matches
def raw_verify(root,src,keys):
    archives={};seen=set()
    try:
        for sk in sorted(keys):
            s=src[sk];loc=s['storage']
            if loc.get('archive'):
                path=loc['archive']
                if path not in archives:archives[path]=zipfile.ZipFile(root/path)
                b=archives[path].read(loc['archive_member'])
            else:b=(root/loc['path']).read_bytes()
            assert len(b)==s['bytes'] and sha(b)==s['sha256'],sk
            seen.add(tuple(sorted(loc.items())))
    finally:
        for z in archives.values():z.close()
    return len(seen)
def master_row(rs,group_key,source_lookup):
    rs=sorted(rs,key=lambda r:(-sum(p.get('crs') is not None for p in r.get('coordinates',[])),-bool(r.get('name_en')),-bool(r.get('address_raw')),r['id']))
    ids=sorted(r['id'] for r in rs);canonical=rs[0]
    pref=canonical['prefecture_codes'];assert len(pref)==1
    refs=[{'record_id':r['id'],**x} for r in sorted(rs,key=lambda x:x['id']) for x in r['source_refs']]
    variants=sorted({r['name_ja'] for r in rs if r['name_ja']})
    en=sorted({r['name_en'] for r in rs if r.get('name_en')})
    address=sorted({r['address_raw'] for r in rs if r.get('address_raw')})
    unique_pts={json.dumps(p,sort_keys=True,separators=(',',':')):p for r in rs for p in r.get('coordinates',[])}
    # This is a source-listing entity, not a verified operating/visitable physical POI.
    return {'entity_id':'hermes:parallel:'+sha(('\n'.join(ids)).encode())[:24],'resolution_status':'parallel_source_projection','record_type':canonical['record_type'],'canonical_record_id':canonical['id'],'member_ids':ids,'prefecture_codes':pref,'name_ja':canonical['name_ja'],'name_ja_variants':variants,'name_en_source_variants':en,'address_source_variants':address,'coordinate_source_observations':[unique_pts[k] for k in sorted(unique_pts)],'category_codes':canonical['category_codes'],'source_refs':refs,'catalog_dataset_url':group_key[0],'publisher':group_key[1],'parallel_filename_stem':group_key[2],'current_status':'unverified','public_access':'unverified'}
def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    src,source_artifacts=sources(root)
    families=collections.defaultdict(list)
    for sk,r in src.items():
        f=family(r)
        if f:families[f[0]].append((f[1],sk))
    families={k:sorted(v) for k,v in families.items() if len({x[0] for x in v})>1}
    sks={sk for rr in families.values() for ext,sk in rr}
    allrows={};by_source=collections.defaultdict(list);artifact_count=0;scan_count=0
    for i in range(2,8):
        layer=root/'data/normalized'/f'v{i}'
        summary=json.loads((layer/'summary.json').read_text())
        for f in summary['artifacts']:
            if f.get('member')!='records.jsonl' or not any(f['path'].startswith(ds+'-records-') for ds in MUNICIPAL):continue
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];artifact_count+=1;n=0
            for r in read(p):
                n+=1;scan_count+=1
                rr=r['source_refs']
                if len(rr)!=1 or rr[0]['source_key'] not in sks:continue
                sk=rr[0]['source_key'];assert r['id'] not in allrows
                allrows[r['id']]=r;by_source[sk].append(r)
            assert n==f['records']
    print('municipal record scan',scan_count,'selected',len(allrows),'source families',len(families),flush=True)
    audits=[];masters=[];resolved={};used=set();source_pairs=collections.Counter();family_counts=collections.Counter();linked_excluded=0
    for fam,rs in sorted(families.items()):
        # Pairwise check each normalized source; no unchecked transitive linking.
        passed={}
        for (ea,sa),(eb,sb) in itertools.combinations(rs,2):
            if ea==eb:continue
            status,links=pair_projection(by_source[sa],by_source[sb])
            source_pairs[status]+=1
            rec={'catalog_dataset_url':fam[0],'publisher':fam[1],'filename_stem':fam[2],'source_a':sa,'source_b':sb,'format_a':ea,'format_b':eb,'records_a':len(by_source[sa]),'records_b':len(by_source[sb]),'status':status,'matched_rows':len(links or []),'same_explicit_id_rows':sum(x[2] for x in links or []),'numeric_direct_point_agreement_rows':sum(x[3] for x in links or []),'selected_for_resolution':False}
            audits.append(rec)
            if links:passed[sa,sb]=(links,rec)
        # Build disjoint complete-clique source sets. A pair can only participate
        # if each other source in that set also passed and identical row links agree.
        remaining={sk for a,b in passed for sk in (a,b)}
        family_used=False
        def links_for(a,b):
            if (a,b) in passed:return {x:y for x,y,*_ in passed[a,b][0]}
            if (b,a) in passed:return {y:x for x,y,*_ in passed[b,a][0]}
            return None
        while len(remaining)>1:
            options=[(len(links),a,b) for (a,b),(links,rec) in passed.items() if a in remaining and b in remaining]
            if not options:break
            _,a,b=sorted(options,key=lambda x:(-x[0],x[1],x[2]))[0]
            cluster=[a,b];maps={a:{r['id']:r['id'] for r in by_source[a]},b:links_for(a,b)}
            for q in sorted(remaining-{a,b}):
                qm=links_for(a,q)
                if qm is None:continue
                if all((other_map:=links_for(other,q)) is not None and all(other_map[maps[other][k]]==qm[k] for k in maps[a]) for other in cluster[1:]):
                    cluster.append(q);maps[q]=qm
            remaining.difference_update(cluster)
            for y,z in itertools.combinations(cluster,2):
                pp=passed.get((y,z)) or passed[(z,y)];pp[1]['selected_for_resolution']=True
            n_entities=0
            for rid in sorted(maps[a]):
                group=[allrows[maps[sk][rid]] for sk in cluster]
                r=group[0]
                # Different record types would have failed the full projection.
                if r['record_type'] not in ELIGIBLE_TYPES or r['record_type'] not in ELIGIBLE:
                    linked_excluded+=1;continue
                assert all(x['id'] not in resolved for x in group)
                master=master_row(group,fam,src);masters.append(master)
                for x in master['member_ids']:resolved[x]=master['entity_id']
                used.update(x['source_key'] for x in master['source_refs']);n_entities+=1
            if n_entities:family_used=True;family_counts['selected_source_cliques']+=1
        if family_used:family_counts['families_with_entity_resolution']+=1
    # The prior matching layer remains read-only. Re-evaluate candidates after
    # collapsing only proven parallel listing observations. Unresolved stays open.
    matchdir=root/'data/normalized/matching-v1';sm=json.loads((matchdir/'summary.json').read_text())
    candidate_audit=[];candidate_status=collections.Counter();candidate_multi=collections.Counter();seen=set()
    for f in sm['artifacts']:
        p=matchdir/f['path'];assert sha(p.read_bytes())==f['sha256'];n=0
        for r in jlines(p,'candidates.jsonl'):
            n+=1;gid=r['group_id'];assert gid not in seen;seen.add(gid)
            def node(id):return resolved.get(id,id)
            members=r['member_ids'];reps=sorted({node(i) for i in members})
            def buckets(field):return sorted({tuple(sorted({node(i) for i in b})) for b in r[field] if len({node(i) for i in b})>1})
            ab=buckets('shared_address_member_buckets');pb=buckets('shared_direct_point_member_buckets')
            # A pair must occur in the SAME address and the SAME point bucket.
            both=any(len(set(x)&set(y))>1 for x in ab for y in pb)
            collapsed=len(members)-len(reps)
            if len(reps)==1:status='resolved_parallel_projection'
            elif both:status='review_same_address_and_explicit_point'
            elif ab:status='review_same_address'
            elif pb:status='review_same_explicit_point'
            elif len(r['record_types'])>1:status='review_mixed_record_types'
            else:status='review_name_prefecture_only'
            candidate_status[status]+=1
            if collapsed:candidate_multi['groups_with_parallel_links']+=1
            if collapsed and len(reps)>1:candidate_multi['partially_resolved_groups']+=1
            candidate_audit.append({'group_id':gid,'prefecture_code':r['prefecture_code'],'source_record_count':len(members),'reduced_node_count':len(reps),'parallel_entity_ids':sorted({node(i) for i in members if i in resolved}),'decision':status,'independent_identity_unconfirmed':len(reps)>1})
        assert n==f['records']
    assert len(seen)==sm['candidate_stats']['candidate_groups']
    assert len({r['entity_id'] for r in masters})==len(masters)
    # No unmerged record is asserted to be a unique resource. A consumer may
    # preserve it as a source observation by its original ID.
    raw_count=raw_verify(root,src,used)
    artifacts=[]
    emit(out,'entities','entities.jsonl',sorted(masters,key=lambda r:r['entity_id']),artifacts,1000)
    emit(out,'source-membership','membership.jsonl',[{'record_id':k,'entity_id':v} for k,v in sorted(resolved.items())],artifacts,5000)
    emit(out,'parallel-source-audit','pairs.jsonl',audits,artifacts,3000)
    emit(out,'candidate-review','review.jsonl',candidate_audit,artifacts,5000)
    # Compact source register for the referenced original files.
    emit(out,'source-register','sources.jsonl',[src[k] for k in sorted(used)],artifacts,1000)
    summary={'schema_version':'entity-master-v1-parallel','input_records':sm['input_records'],'prior_candidate_groups':len(seen),'prior_candidate_eligible_records':sm['coverage']['eligible_records'],'municipal_records_scanned':scan_count,'municipal_record_artifacts_sha256_verified':artifact_count,'source_register_artifacts_sha256_verified':source_artifacts,'parallel_family_candidates':len(families),'parallel_source_pair_status':dict(source_pairs),'parallel_family_results':dict(family_counts),'parallel_entities':len(masters),'member_records':len(resolved),'redundant_parallel_observations':len(resolved)-len(masters),'linked_non_resource_projection_rows_not_added':linked_excluded,'candidate_review_status':dict(candidate_status),'candidate_partial_results':dict(candidate_multi),'raw_members_sha256_verified':raw_count,'used_source_keys':len(used),'independent_catalog_merges':0,'type_counts':dict(collections.Counter(r['record_type'] for r in masters)),'prefecture_counts':dict(collections.Counter(r['prefecture_codes'][0] for r in masters)),'artifacts':artifacts}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='artifacts'},ensure_ascii=False),flush=True)
    return summary
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/entity-master-v1'));a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())
if __name__=='__main__':main()

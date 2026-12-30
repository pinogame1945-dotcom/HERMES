#!/usr/bin/env python3
"""Second reversible entity layer: strict row-level same-catalog matching.

The v1 full-projection entities are immutable; extensions reuse their IDs.
Cross-catalog address/point evidence is published as review links, not identity merges.
"""
import argparse,collections,itertools,json,re
from pathlib import Path
from build_match_index import read,key,sha,ADDRESS_ROLES,POINT_ROLES
from resolve_parallel_entities import (jlines,emit,sources,family,original_id,
  point_agreement,coords,raw_verify,master_row,MUNICIPAL,ELIGIBLE_TYPES)

def load_artifacts(root,rel,member):
    directory=root/rel;s=json.loads((directory/'summary.json').read_text())
    for f in s['artifacts']:
        if f.get('member')!=member and not (member=='candidates.jsonl' and f['path'].startswith('candidates-')):continue
        p=directory/f['path'];assert sha(p.read_bytes())==f['sha256'];n=0
        for r in jlines(p,member):n+=1;yield r
        assert n==f['records']

def sign(r):
    return (key(r.get('name_ja') or ''),tuple(sorted(r.get('prefecture_codes',[]))),r['record_type'],key(r.get('address_raw') or ''))
def source_key(r):
    return r['source_refs'][0]['source_key'] if len(r['source_refs'])==1 else None
def catalog(s):
    return (s['dataset_url'],s['publisher']) if s and s.get('dataset_url') and s.get('publisher') else None
def category_tail(r):return {key(x) for x in r.get('categories',[])[1:] if x}
def raw_addr(r):return key(r.get('address_raw') or '') if r.get('address_role') in ADDRESS_ROLES else ''
def point_exact(r):
    return {(p['crs'],*p['coordinates']) for p in r.get('coordinates',[]) if p.get('crs') and p.get('type')=='Point' and p.get('role') in POINT_ROLES and len(p.get('coordinates',[]))==2}
def check_pair(a,b,src,sig_counts,id_counts):
    """A source-listing identity check, not geographic distance matching."""
    sa,sb=source_key(a),source_key(b)
    if not sa or not sb or sa==sb:return 'same_or_multiple_source',None
    fa,fb=family(src.get(sa,{})),family(src.get(sb,{}))
    if not fa or not fb or fa[0][:2]!=fb[0][:2]:return 'different_catalog',None
    if a['dataset'] not in MUNICIPAL or b['dataset'] not in MUNICIPAL:return 'not_municipal_adapter',None
    if a['record_type'] not in ELIGIBLE_TYPES or sign(a)!=sign(b):return 'different_name_location_or_type',None
    s=sign(a);name,prefs,typ,addr=s
    if not name or len(prefs)!=1:return 'incomplete_name_or_prefecture',None
    ia,ib=original_id(a),original_id(b)
    if ia and ib and ia!=ib:return 'conflicting_original_id',None
    idmatch=bool(ia and ib and ia==ib and id_counts[sa,ia]==id_counts[sb,ib]==1)
    unique_sig=sig_counts[sa,s]==sig_counts[sb,s]==1
    if not (unique_sig or idmatch):return 'ambiguous_row_identity',None
    points=point_agreement(a,b)
    if points is False:return 'conflicting_point_or_crs',None
    for fld in ('begin_date_raw','end_date_raw','designation_date_raw'):
        x=a['metadata'].get(fld);y=b['metadata'].get(fld)
        if x and y and key(str(x))!=key(str(y)):return 'conflicting_explicit_date',None
    ta,tb=category_tail(a),category_tail(b)
    if ta and tb and ta!=tb:return 'conflicting_explicit_category',None
    same_stem=fa[0]==fb[0];different_format=fa[1]!=fb[1]
    # Unknown CRS is not promoted: same-family numerical equality is just
    # serialization evidence. Other filenames require stable original ID.
    addr_match=bool(raw_addr(a) and raw_addr(a)==raw_addr(b))
    if same_stem and different_format:
        if idmatch and (addr_match or points is True or a['category_codes']==b['category_codes']):rule='same_stem_unique_original_id'
        elif unique_sig and addr_match and points is True:rule='same_stem_unique_address_numeric_point'
        else:return 'insufficient_same_stem_row_evidence',None
    else:
        if idmatch and addr_match and (ta==tb or a['category_codes']==b['category_codes']):rule='same_catalog_unique_original_id_address'
        else:return 'different_stem_or_format_requires_id_address',None
    return 'passed',{'record_a':a['id'],'record_b':b['id'],'source_a':sa,'source_b':sb,'rule':rule,'same_stem':same_stem,'different_format':different_format,'same_unique_original_id':idmatch,'unique_row_signature':unique_sig,'listed_address_agreement':addr_match,'numeric_point_agreement':points is True,'explicit_category_codes_equal':a['category_codes']==b['category_codes']}

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    matchrel='data/normalized/matching-v1';priorrel='data/normalized/entity-master-v1'
    base=json.loads((root/priorrel/'summary.json').read_text())
    groups=list(load_artifacts(root,matchrel,'candidates.jsonl'))
    assert len(groups)==base['prior_candidate_groups']
    all_ids={i for g in groups for i in g['member_ids']}
    previous={r['entity_id']:r for r in load_artifacts(root,priorrel,'entities.jsonl')}
    prevmap={r['record_id']:r['entity_id'] for r in load_artifacts(root,priorrel,'membership.jsonl')}
    assert len(previous)==base['parallel_entities'] and len(prevmap)==base['member_records'] and set(prevmap)<=all_ids
    assert all(prevmap[i]==e for e,r in previous.items() for i in r['member_ids'])
    prior_review={r['group_id']:r['decision'] for r in load_artifacts(root,priorrel,'review.jsonl')}
    src,source_artifacts=sources(root)
    # v1 source records have storage keys at top level and may have no dataset URL.
    v1=root/'data/normalized/v1';v1s=json.loads((v1/'summary.json').read_text())
    for f in v1s['artifacts']:
        if not f['path'].startswith('sources-'):continue
        p=v1/f['path'];assert sha(p.read_bytes())==f['sha256'];source_artifacts+=1;n=0
        for r in jlines(p,'sources.jsonl'):
            n+=1;sk=r['source_key']
            if sk in src:
                assert src[sk]['sha256']==r['sha256'];continue
            r=dict(r);r['storage']={k:r[k] for k in ('archive','archive_member','path') if k in r}
            src[sk]=r
        assert n==f['records']
    records={};sig_counts=collections.Counter();id_counts=collections.Counter();scan=0;art_count=0
    for i in range(1,8):
        d=root/'data/normalized'/f'v{i}';summary=json.loads((d/'summary.json').read_text())
        for f in summary['artifacts']:
            if f.get('member')!='records.jsonl' and not(i==1 and '-records-' in f['path']):continue
            p=d/f['path'];assert sha(p.read_bytes())==f['sha256'];art_count+=1;n=0
            for r in read(p):
                n+=1;scan+=1
                if r['dataset'] in MUNICIPAL:
                    sk=source_key(r)
                    if sk:
                        sig_counts[sk,sign(r)]+=1
                        oi=original_id(r)
                        if oi:id_counts[sk,oi]+=1
                if r['id'] not in all_ids:continue
                assert r['id'] not in records
                # Geometry bodies aren't needed for listing identity.
                records[r['id']]={k:r[k] for k in ('id','dataset','record_type','name_ja','name_en','prefecture_codes','address_raw','address_role','coordinates','categories','category_codes','source_refs')}
                records[r['id']]['metadata']=r.get('metadata') or {}
            assert n==f['records']
        print('scanned',i,scan,'candidate rows',len(records),flush=True)
    assert scan==base['input_records'] and set(records)==all_ids
    mapping=dict(prevmap);entities={};edges=[];audit=[];used=set();dec=collections.Counter();rules=collections.Counter();new_n=extend_n=0
    # Process eligible single-prefecture candidate groups. Existing v1 entities
    # have disjoint member sets and may be extended, but two previous IDs are
    # never joined automatically.
    for g in groups:
        ids=[i for i in g['member_ids'] if len(records[i]['prefecture_codes'])==1]
        if len(ids)<2:continue
        nodes=collections.defaultdict(list)
        for i in ids:nodes[mapping.get(i,i)].append(i)
        catalog_nodes=collections.defaultdict(set)
        for node,rr in nodes.items():
            cc={catalog(src.get(source_key(records[x]))) for x in rr}
            if len(cc)==1 and None not in cc:catalog_nodes[next(iter(cc))].add(node)
        graph=collections.defaultdict(set);proof={}
        for _,nn in sorted(catalog_nodes.items()):
            for a,b in itertools.combinations(sorted(nn),2):
                if a in previous and b in previous:continue
                pair_proofs=[];failure=None
                for ia,ib in itertools.product(nodes[a],nodes[b]):
                    status,ev=check_pair(records[ia],records[ib],src,sig_counts,id_counts)
                    if status!='passed':failure=status;break
                    pair_proofs.append(ev)
                if failure:dec[failure]+=1;continue
                dec['passed_node_pair']+=1;graph[a].add(b);graph[b].add(a);proof[a,b]=pair_proofs
        visited=set()
        for start in sorted(graph):
            if start in visited:continue
            stack=[start];component=set()
            while stack:
                q=stack.pop()
                if q in component:continue
                component.add(q);stack.extend(graph[q]-component)
            visited|=component
            ns=sorted(component);old=[x for x in ns if x in previous]
            if len(old)>1 or not all(b in graph[a] for a,b in itertools.combinations(ns,2)):
                status='review_multiple_prior_ids' if len(old)>1 else 'review_nonclique_ambiguity'
                audit.append({'group_id':g['group_id'],'status':status,'nodes':ns});dec[status]+=1;continue
            rr=[records[i] for node in ns for i in nodes[node]];member_ids=sorted(r['id'] for r in rr)
            # Each source resource contributes at most one original row.
            sks=[source_key(r) for r in rr]
            if len(set(sks))!=len(sks):
                audit.append({'group_id':g['group_id'],'status':'review_multiple_rows_same_source','nodes':ns});dec['review_multiple_rows_same_source']+=1;continue
            fam=family(src[sks[0]])[0]
            e=master_row(rr,fam,src)
            oldid=old[0] if old else None
            eid=oldid or 'hermes:row:'+sha(('\n'.join(member_ids)).encode())[:24]
            assert eid not in entities
            e['entity_id']=eid;e['resolution_status']='same_catalog_row_projection'
            e['prior_entity_id']=oldid
            e['parallel_filename_stems']=sorted({family(src[k])[0][2] for k in sks})
            e.pop('parallel_filename_stem',None)
            e['category_codes']=sorted({k for r in rr for k in r['category_codes']})
            e['original_category_variants']=sorted({x for r in rr for x in r['categories']})
            for a,b in itertools.combinations(ns,2):
                pp=proof[a,b]
                for x in pp:
                    x=dict(x,entity_id=eid,group_id=g['group_id']);edges.append(x);rules[x['rule']]+=1
            new_members=[i for i in member_ids if i not in prevmap]
            if oldid:
                assert set(previous[oldid]['member_ids'])<=set(member_ids);extend_n+=1
            else:new_n+=1
            assert len(new_members)>0
            for i in member_ids:
                assert i not in mapping or mapping[i]==eid;mapping[i]=eid
            e['added_member_ids']=new_members;entities[eid]=e;used.update(sks)
            audit.append({'group_id':g['group_id'],'status':'extended_prior_entity' if oldid else 'created_row_entity','entity_id':eid,'nodes':ns,'member_count':len(member_ids),'added_members':len(new_members)})
    # Every strong remaining group is inspected at observation-pair level. Do not
    # intersect evidence by master alone (different members could supply each item).
    reviews=[];strong=[];status_counts=collections.Counter();transitions=collections.Counter();strong_status=collections.Counter()
    for g in groups:
        ids=g['member_ids'];reps={mapping.get(i,i) for i in ids}
        def blocks(field):return [{mapping.get(i,i) for i in b} for b in g[field] if len({mapping.get(i,i) for i in b})>1]
        ab=blocks('shared_address_member_buckets');pb=blocks('shared_direct_point_member_buckets')
        both=any(len(x&y)>1 for x in ab for y in pb)
        if len(reps)==1:status='resolved_same_catalog'
        elif both:status='review_same_address_and_explicit_point'
        elif ab:status='review_same_address'
        elif pb:status='review_same_explicit_point'
        elif len(g['record_types'])>1:status='review_mixed_record_types'
        else:status='review_name_prefecture_only'
        status_counts[status]+=1;transitions[prior_review[g['group_id']],status]+=1
        reviews.append({'group_id':g['group_id'],'prefecture_code':g['prefecture_code'],'source_record_count':len(ids),'reduced_node_count':len(reps),'entity_ids':sorted({mapping[i] for i in ids if i in mapping}),'decision':status,'independent_identity_unconfirmed':len(reps)>1})
        if not both:continue
        # Same raw pair must share both full address and direct explicit point.
        exact_pairs=set()
        for x in g['shared_address_member_buckets']:
            for y in g['shared_direct_point_member_buckets']:
                for a,b in itertools.combinations(sorted(set(x)&set(y)),2):
                    if mapping.get(a,a)!=mapping.get(b,b):exact_pairs.add((a,b))
        per_node=collections.defaultdict(list)
        for ia,ib in sorted(exact_pairs):
            a,b=records[ia],records[ib]
            ad=raw_addr(a);pa=point_exact(a)&point_exact(b)
            if not ad or ad!=raw_addr(b) or not pa:continue
            ca=catalog(src.get(source_key(a)));cb=catalog(src.get(source_key(b)))
            relation='same_catalog_unresolved' if ca and ca==cb else 'different_catalog' if ca and cb else 'catalog_identity_unavailable'
            type_match=a['record_type']==b['record_type']
            cat_match=a.get('category_codes')==b.get('category_codes')
            na,nb=sorted((mapping.get(ia,ia),mapping.get(ib,ib)))
            # Source identity unknown or mixed record types is evidence only.
            per_node[na,nb].append({'source_record_a':ia,'source_record_b':ib,'source_keys_a':[x['source_key'] for x in a['source_refs']],'source_keys_b':[x['source_key'] for x in b['source_refs']],'catalog_relation':relation,'same_record_type':type_match,'same_category_codes':cat_match,'exact_full_address_key_sha256':sha(ad.encode()),'shared_explicit_point_count':len(pa)})
        if not per_node:
            strong_status['group_evidence_only_after_projection']+=1;continue
        for (na,nb),ev in sorted(per_node.items()):
            kinds=sorted({x['catalog_relation'] for x in ev})
            strong.append({'group_id':g['group_id'],'node_a':na,'node_b':nb,'evidence':ev,'catalog_relations':kinds,'same_type_evidence':any(x['same_record_type'] for x in ev),'decision':'review_location_agreement_not_identity'})
            strong_status['node_pairs']+=1
            for k in kinds:strong_status[k]+=1
        strong_status['groups_with_same_observation_pair_evidence']+=1
    assert set(prevmap)<=set(mapping) and all(mapping[i]==e for i,e in prevmap.items())
    delta={i:e for i,e in mapping.items() if i not in prevmap}
    assert len(entities)==new_n+extend_n
    raw_count=raw_verify(root,src,used)
    artifacts=[]
    emit(out,'entity-delta','entities.jsonl',sorted(entities.values(),key=lambda r:r['entity_id']),artifacts,1000)
    emit(out,'membership-delta','membership.jsonl',[{'record_id':i,'entity_id':e} for i,e in sorted(delta.items())],artifacts,5000)
    emit(out,'row-evidence','evidence.jsonl',sorted(edges,key=lambda r:(r['entity_id'],r['record_a'],r['record_b'])),artifacts,3000)
    emit(out,'resolution-audit','audit.jsonl',audit,artifacts,5000)
    emit(out,'candidate-review','review.jsonl',reviews,artifacts,5000)
    emit(out,'strong-location-review','location_review.jsonl',strong,artifacts,3000)
    emit(out,'source-register','sources.jsonl',[src[k] for k in sorted(used)],artifacts,1000)
    total_e=len(previous)+new_n;total_m=len(mapping)
    summary={'schema_version':'entity-master-v2-row-delta','base_layer':'entity-master-v1','input_records':scan,'input_record_artifacts_sha256_verified':art_count,'source_register_artifacts_sha256_verified':source_artifacts,'candidate_records_loaded':len(records),'candidate_groups':len(groups),'base_entities':len(previous),'base_member_records':len(prevmap),'new_entities':new_n,'extended_entities':extend_n,'added_member_records':len(delta),'cumulative_entities':total_e,'cumulative_member_records':total_m,'additional_redundant_observations':len(delta)-new_n,'cumulative_redundant_observations':total_m-total_e,'raw_members_sha256_verified':raw_count,'used_source_keys':len(used),'row_evidence_links':len(edges),'row_evidence_rules':dict(rules),'row_pair_decisions':dict(dec),'candidate_review_status':dict(status_counts),'review_transitions':[{ 'from':a,'to':b,'groups':n} for (a,b),n in sorted(transitions.items())],'strong_location_review':dict(strong_status),'independent_catalog_merges':0,'artifacts':artifacts}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('artifacts','review_transitions')},ensure_ascii=False),flush=True)
    return summary

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/entity-master-v2'));a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())
if __name__=='__main__':main()

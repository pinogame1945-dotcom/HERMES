#!/usr/bin/env python3
"""Quality quarantine and exact-ID same-catalog matching for opaque download URLs.

Preserves prior master IDs and all immutable observations. No geographic matching.
"""
import argparse, collections, itertools, json, re
from pathlib import Path
from resolve_row_entities import (load_artifacts, source_key, sign, category_tail,
    raw_addr, catalog, point_agreement, original_id, family, sources, raw_verify,
    master_row, emit, read, key, sha, MUNICIPAL, ELIGIBLE_TYPES)

EXAMPLE_SHEET=re.compile(r'^(?:(?:観光施設一覧|文化財一覧)[_・\- ]?)?(?:記載例|記入例|入力例|作成例|見本|サンプル)$')
EXAMPLE_NAME=re.compile(r'^[○◯〇]{2,}(?:博物館|美術館|屏風|図|フクロウ)$')
EXAMPLE_ADDRESS=re.compile(r'[○◯〇]{1,}')
def quality(r):
    loc=r['source_refs'][0]['locator'] if len(r['source_refs'])==1 else ''
    m=re.fullmatch(r'Sheet \d+ (.*?) row=\d+',loc)
    if m and EXAMPLE_SHEET.fullmatch(m[1]):return 'explicit_example_worksheet'
    if EXAMPLE_NAME.fullmatch(r.get('name_ja') or '') and EXAMPLE_ADDRESS.search(r.get('address_raw') or ''):
        return 'placeholder_name_and_address'
    return None

def pair(a,b,src,sigs,ids):
    sa,sb=source_key(a),source_key(b)
    if not sa or not sb or sa==sb:return 'same_or_missing_source'
    x,y=src.get(sa,{}),src.get(sb,{})
    if not catalog(x) or catalog(x)!=catalog(y):return 'different_catalog'
    if not x.get('resource_url') or not y.get('resource_url') or x['resource_url']==y['resource_url']:return 'same_or_missing_resource_url'
    if family(x) and family(y):return 'previous_filename_scope'
    if a['record_type'] not in ELIGIBLE_TYPES or sign(a)!=sign(b):return 'different_signature'
    s=sign(a)
    if not s[0] or len(s[1])!=1 or not raw_addr(a) or raw_addr(a)!=raw_addr(b):return 'missing_explicit_address'
    ia,ib=original_id(a),original_id(b)
    if not ia or ia!=ib or ids[sa,ia]!=1 or ids[sb,ib]!=1:return 'nonunique_or_conflicting_explicit_id'
    if sigs[sa,s]!=1 or sigs[sb,s]!=1:return 'nonunique_signature'
    if point_agreement(a,b) is False:return 'conflicting_coordinate'
    for fld in ('begin_date_raw','end_date_raw','designation_date_raw'):
        av,bv=a['metadata'].get(fld),b['metadata'].get(fld)
        if av and bv and key(str(av))!=key(str(bv)):return 'conflicting_date'
    ta,tb=category_tail(a),category_tail(b)
    if ta and tb and ta!=tb:return 'conflicting_explicit_category'
    if ta!=tb and a['category_codes']!=b['category_codes']:return 'insufficient_category_agreement'
    return 'passed'

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    groups=list(load_artifacts(root,'data/normalized/matching-v1','candidates.jsonl'))
    prior_review={r['group_id']:r for r in load_artifacts(root,'data/normalized/entity-master-v2','review.jsonl')}
    prev={};mapping={}
    for v in (1,2):
        path=f'data/normalized/entity-master-v{v}'
        prev.update({r['entity_id']:r for r in load_artifacts(root,path,'entities.jsonl')})
        mapping.update({r['record_id']:r['entity_id'] for r in load_artifacts(root,path,'membership.jsonl')})
    before=dict(mapping)
    src,_=sources(root)
    candidate_ids={i for g in groups if prior_review[g['group_id']]['decision']=='review_same_address' for i in g['member_ids']}
    records={};sigs=collections.Counter();ids=collections.Counter();flags=[];scanned=0;art_count=0
    for v in range(2,8):
        d=root/'data/normalized'/f'v{v}'
        for f in json.loads((d/'summary.json').read_text())['artifacts']:
            if f.get('member')!='records.jsonl' or not any(f['path'].startswith(k+'-records-') for k in MUNICIPAL):continue
            p=d/f['path'];assert sha(p.read_bytes())==f['sha256'];art_count+=1;n=0
            for r in read(p):
                n+=1;scanned+=1;sk=source_key(r)
                if sk:
                    sigs[sk,sign(r)]+=1
                    if original_id(r):ids[sk,original_id(r)]+=1
                reason=quality(r)
                if reason:
                    assert sk and sk in src
                    flags.append({'record_id':r['id'],'source_ref':r['source_refs'][0],'reason':reason,'decision':'hold_from_place_publication_and_matching','name_ja':r['name_ja']})
                if r['id'] in candidate_ids:records[r['id']]=r
            assert n==f['records']
    flagged={r['record_id'] for r in flags};held_nodes={mapping.get(i,i) for i in flagged}
    entities=[];edges=[];used={r['source_ref']['source_key'] for r in flags};dec=collections.Counter();new=extended=0;group_changes=set()
    for g in groups:
        if prior_review[g['group_id']]['decision']!='review_same_address':continue
        nodes=collections.defaultdict(list)
        for i in g['member_ids']:
            if i in records:nodes[mapping.get(i,i)].append(i)
        graph=collections.defaultdict(set);proof={}
        for a,b in itertools.combinations(sorted(nodes),2):
            if a in held_nodes or b in held_nodes:continue
            if a in prev and b in prev:continue
            if any(n in prev and set(nodes[n])!=set(prev[n]['member_ids']) for n in (a,b)):continue
            pairs=list(itertools.product(nodes[a],nodes[b]))
            # Existing node may already have standard URL members; all cross
            # pair evidence must pass; never infer through a weaker link.
            results=[pair(records[i],records[j],src,sigs,ids) for i,j in pairs]
            failure=next((r for r in results if r!='passed'),None)
            if failure:dec[failure]+=1;continue
            graph[a].add(b);graph[b].add(a);proof[a,b]=pairs;dec['passed_node_pair']+=1
        visited=set()
        for a in sorted(graph):
            if a in visited:continue
            stack=[a];component=set()
            while stack:
                n=stack.pop()
                if n in component:continue
                component.add(n);stack.extend(graph[n]-component)
            visited|=component;ns=sorted(component);old=[n for n in ns if n in prev]
            if len(old)>1 or not all(b in graph[a] for a,b in itertools.combinations(ns,2)):
                dec['nonclique_or_multiple_existing_ids']+=1;continue
            rows=[records[i] for n in ns for i in nodes[n]]
            sks=[source_key(r) for r in rows]
            if len(set(sks))!=len(sks):dec['multiple_rows_same_source']+=1;continue
            cat=catalog(src[sks[0]]);assert cat and all(catalog(src[k])==cat for k in sks)
            e=master_row(rows,(*cat,''),src);e.pop('parallel_filename_stem',None)
            e['resolution_status']='same_catalog_opaque_url_explicit_id'
            e['prior_entity_id']=old[0] if old else None
            eid=old[0] if old else 'hermes:opaque:'+sha(('\n'.join(e['member_ids'])).encode())[:24]
            e['entity_id']=eid;e['category_codes']=sorted({c for r in rows for c in r['category_codes']})
            e['original_category_variants']=sorted({c for r in rows for c in r['categories']})
            e['added_member_ids']=[i for i in e['member_ids'] if i not in before]
            assert e['added_member_ids']
            for i in e['member_ids']:
                assert i not in mapping or mapping[i]==eid;mapping[i]=eid
            for a,b in itertools.combinations(ns,2):
                for i,j in proof[a,b]:
                    edges.append({'entity_id':eid,'group_id':g['group_id'],'record_a':i,'record_b':j,'source_a':source_key(records[i]),'source_b':source_key(records[j]),'rule':'same_catalog_unique_explicit_id_full_address_opaque_url'})
            used.update(sks);entities.append(e);group_changes.add(g['group_id'])
            if old:extended+=1
            else:new+=1
    delta={i:e for i,e in mapping.items() if i not in before}
    assert all(mapping[i]==e for i,e in before.items())
    held_entities=[{'entity_id':n,'flagged_record_ids':sorted(i for i in flagged if mapping.get(i)==n),'decision':'hold_entire_listing_pending_review'} for n in sorted(held_nodes&prev.keys())]
    held_groups=sorted(g['group_id'] for g in groups if flagged.intersection(g['member_ids']))
    # Refresh group status as a reversible delta. Held example nodes cannot
    # serve as matching evidence, even if a previous master contained them.
    reviews=[];status_counts=collections.Counter()
    for g in groups:
        live=[i for i in g['member_ids'] if mapping.get(i,i) not in held_nodes]
        live_set=set(live);nodes={mapping.get(i,i) for i in live}
        def blocks(field):
            return [{mapping.get(i,i) for i in b if i in live_set} for b in g[field]]
        ab=[b for b in blocks('shared_address_member_buckets') if len(b)>1]
        pb=[b for b in blocks('shared_direct_point_member_buckets') if len(b)>1]
        if len(live)<2:status='held_or_single_remaining_observation'
        elif len(nodes)==1:status='resolved_same_catalog'
        elif any(len(a&b)>1 for a in ab for b in pb):status='review_same_address_and_explicit_point'
        elif ab:status='review_same_address'
        elif pb:status='review_same_explicit_point'
        elif len(g['record_types'])>1:status='review_mixed_record_types'
        else:status='review_name_prefecture_only'
        status_counts[status]+=1
        if g['group_id'] in group_changes or len(live)!=len(g['member_ids']) or status!=prior_review[g['group_id']]['decision']:
            reviews.append({'group_id':g['group_id'],'previous_decision':prior_review[g['group_id']]['decision'],'decision':status,'remaining_observations':len(live),'held_observations':len(g['member_ids'])-len(live),'reduced_node_count':len(nodes)})
    assert sum(status_counts.values())==len(groups)
    raw=raw_verify(root,src,used)
    artifacts=[]
    emit(out,'quality-flags','quality_flags.jsonl',sorted(flags,key=lambda r:r['record_id']),artifacts)
    emit(out,'held-entities','held_entities.jsonl',held_entities,artifacts)
    emit(out,'affected-candidate-groups','affected_groups.jsonl',[{'group_id':g,'decision':'rebuild_candidate_without_held_records'} for g in held_groups],artifacts)
    emit(out,'candidate-review-delta','review.jsonl',reviews,artifacts)
    emit(out,'entities','entities.jsonl',sorted(entities,key=lambda r:r['entity_id']),artifacts,1000)
    emit(out,'membership','membership.jsonl',[{'record_id':i,'entity_id':e} for i,e in sorted(delta.items())],artifacts,5000)
    emit(out,'evidence','evidence.jsonl',sorted(edges,key=lambda r:(r['entity_id'],r['record_a'],r['record_b'])),artifacts,3000)
    emit(out,'sources','sources.jsonl',[src[k] for k in sorted(used)],artifacts,1000)
    s={'schema_version':'entity-master-v3-opaque-url-and-quality','base_layer':'entity-master-v2','municipal_records_scanned':scanned,'municipal_artifacts_sha256_verified':art_count,'quality_flags':len(flags),'quality_flag_reasons':dict(collections.Counter(r['reason'] for r in flags)),'held_prior_entities':len(held_entities),'affected_candidate_groups':len(held_groups),'new_entities':new,'extended_entities':extended,'added_member_records':len(delta),'additional_redundant_observations':len(delta)-new,'cumulative_entities':len(prev)+new,'cumulative_member_records':len(mapping),'cumulative_redundant_observations':len(mapping)-len(prev)-new,'candidate_groups_with_new_resolution':len(group_changes),'candidate_review_status_after_quality':dict(status_counts),'candidate_review_delta_groups':len(reviews),'independent_catalog_merges':0,'raw_members_sha256_verified':raw,'evidence_links':len(edges),'pair_decisions':dict(dec),'artifacts':artifacts}
    (out/'summary.json').write_text(json.dumps(s,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:v for k,v in s.items() if k!='artifacts'},ensure_ascii=False),flush=True)
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/entity-master-v3'));a=p.parse_args();r=a.root.resolve();build(r,(r/a.out).resolve())
if __name__=='__main__':main()

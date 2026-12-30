#!/usr/bin/env python3
"""Check entity master membership, source evidence and deterministic regeneration."""
import argparse,collections,json,tempfile
from pathlib import Path
from build_match_index import sha
from resolve_parallel_entities import build,jlines,raw_verify

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--rebuild',action='store_true');p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=root/'data/normalized/entity-master-v1';s=json.loads((out/'summary.json').read_text())
    entities={};members={};mapping={};sources={};pairs=[];reviews={};paths=set();used=set();types=collections.Counter();prefs=collections.Counter()
    for f in s['artifacts']:
        path=out/f['path'];assert path.name not in paths;paths.add(path.name)
        b=path.read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256']
        rr=list(jlines(path,f['member']));assert len(rr)==f['records']
        for r in rr:
            m=f['member']
            if m=='entities.jsonl':
                ids=r['member_ids'];eid=r['entity_id']
                assert len(ids)>=2 and ids==sorted(set(ids)) and eid=='hermes:parallel:'+sha('\n'.join(ids).encode())[:24] and eid not in entities
                assert r['canonical_record_id'] in ids and r['resolution_status']=='parallel_source_projection'
                assert r['name_ja'] in r['name_ja_variants'] and len(r['prefecture_codes'])==1 and r['current_status']==r['public_access']=='unverified'
                assert sorted({x['record_id'] for x in r['source_refs']})==ids
                assert len({x['source_key'] for x in r['source_refs']})==len(ids)
                for id in ids:assert id not in members;members[id]=eid
                used.update(x['source_key'] for x in r['source_refs']);entities[eid]=r
                types[r['record_type']]+=1;prefs[r['prefecture_codes'][0]]+=1
            elif m=='membership.jsonl':
                assert r['record_id'] not in mapping;mapping[r['record_id']]=r['entity_id']
            elif m=='sources.jsonl':
                sk=r['source_key'];assert sk not in sources;sources[sk]=r
            elif m=='pairs.jsonl':
                assert r['source_a']!=r['source_b'] and r['format_a']!=r['format_b']
                if r['selected_for_resolution']:assert r['status']=='parallel_projection_verified' and r['records_a']==r['records_b']==r['matched_rows']>0
                pairs.append(r)
            elif m=='review.jsonl':
                assert r['group_id'] not in reviews and r['reduced_node_count']<=r['source_record_count'];reviews[r['group_id']]=r
                assert r['independent_identity_unconfirmed']==(r['reduced_node_count']>1)
            else:raise AssertionError(m)
    assert paths=={f.name for f in out.glob('*.zip')}
    assert mapping==members and len(entities)==s['parallel_entities'] and len(mapping)==s['member_records']
    assert len(mapping)-len(entities)==s['redundant_parallel_observations'] and s['independent_catalog_merges']==0
    assert dict(types)==s['type_counts'] and dict(prefs)==s['prefecture_counts']
    assert used==set(sources) and len(used)==s['used_source_keys']
    selected={frozenset((r['source_a'],r['source_b'])) for r in pairs if r['selected_for_resolution']}
    from itertools import combinations
    for e in entities.values():
        ss=[sources[x['source_key']] for x in e['source_refs']]
        assert all(x['publisher']==e['publisher'] and x['dataset_url']==e['catalog_dataset_url'] for x in ss)
        assert all(frozenset((x['source_key'],y['source_key'])) in selected for x,y in combinations(ss,2))
    assert dict(collections.Counter(r['status'] for r in pairs))==s['parallel_source_pair_status']
    # Independently check every prior group membership, reduced-node count and
    # whether claimed evidence applies to the same surviving node pairs.
    matchdir=root/'data/normalized/matching-v1';ms=json.loads((matchdir/'summary.json').read_text())
    seen=set();seen_members=set();counts=collections.Counter();partial=collections.Counter()
    for f in ms['artifacts']:
        path=matchdir/f['path'];assert sha(path.read_bytes())==f['sha256']
        for r in jlines(path,'candidates.jsonl'):
            gid=r['group_id'];assert gid not in seen;seen.add(gid)
            ids=r['member_ids'];seen_members.update(ids);rr=reviews[gid]
            nodes={mapping.get(i,i) for i in ids};eids=sorted({mapping[i] for i in ids if i in mapping})
            assert rr['source_record_count']==len(ids) and rr['reduced_node_count']==len(nodes) and rr['parallel_entity_ids']==eids
            def buckets(field):return [{mapping.get(i,i) for i in b} for b in r[field] if len({mapping.get(i,i) for i in b})>1]
            aa=buckets('shared_address_member_buckets');pp=buckets('shared_direct_point_member_buckets')
            status='resolved_parallel_projection' if len(nodes)==1 else 'review_same_address_and_explicit_point' if any(len(x&y)>1 for x in aa for y in pp) else 'review_same_address' if aa else 'review_same_explicit_point' if pp else 'review_mixed_record_types' if len(r['record_types'])>1 else 'review_name_prefecture_only'
            assert rr['decision']==status;counts[status]+=1
            if len(nodes)<len(ids):
                partial['groups_with_parallel_links']+=1
                if len(nodes)>1:partial['partially_resolved_groups']+=1
    assert set(mapping)<=seen_members and seen==set(reviews) and len(seen)==s['prior_candidate_groups']
    assert dict(counts)==s['candidate_review_status'] and dict(partial)==s['candidate_partial_results']
    if a.verify_raw:assert raw_verify(root,sources,used)==s['raw_members_sha256_verified']
    if a.rebuild:
        with tempfile.TemporaryDirectory() as d:assert build(root,Path(d))==s
    print('OK',len(entities),'parallel entities;',len(mapping),'source records;',len(reviews),'review groups; raw=',a.verify_raw,'rebuild=',a.rebuild)
if __name__=='__main__':main()

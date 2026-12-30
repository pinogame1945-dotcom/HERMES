#!/usr/bin/env python3
"""Verify delta closure, stable prior IDs, review index and deterministic rebuild."""
import argparse,collections,itertools,json,tempfile
from pathlib import Path
from build_match_index import sha
from resolve_parallel_entities import jlines,raw_verify
from resolve_row_entities import build,load_artifacts

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--rebuild',action='store_true');p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=root/'data/normalized/entity-master-v2';s=json.loads((out/'summary.json').read_text())
    base='data/normalized/entity-master-v1'
    prior={r['entity_id']:r for r in load_artifacts(root,base,'entities.jsonl')}
    oldmap={r['record_id']:r['entity_id'] for r in load_artifacts(root,base,'membership.jsonl')}
    oldreview={r['group_id']:r['decision'] for r in load_artifacts(root,base,'review.jsonl')}
    entities={};mapping={};sources={};evidence=collections.defaultdict(list);reviews={};audit=[];strong=[];paths=set();used=set();rules=collections.Counter()
    for f in s['artifacts']:
        path=out/f['path'];assert path.name not in paths;paths.add(path.name)
        b=path.read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256']
        rr=list(jlines(path,f['member']));assert len(rr)==f['records']
        for r in rr:
            m=f['member']
            if m=='entities.jsonl':
                eid=r['entity_id'];ids=r['member_ids'];added=r['added_member_ids']
                assert eid not in entities and ids==sorted(set(ids)) and len(ids)>=2 and len(added)>0
                assert r['canonical_record_id'] in ids and r['current_status']==r['public_access']=='unverified'
                assert r['resolution_status']=='same_catalog_row_projection'
                if r['prior_entity_id']:
                    assert eid==r['prior_entity_id'] and eid in prior and set(ids)==set(prior[eid]['member_ids'])|set(added)
                else:
                    assert eid not in prior and eid=='hermes:row:'+sha('\n'.join(ids).encode())[:24] and added==ids
                assert not set(added)&set(oldmap) and all(oldmap.get(i,eid)==eid for i in ids)
                assert sorted({x['record_id'] for x in r['source_refs']})==ids
                assert len({x['source_key'] for x in r['source_refs']})==len(ids)
                entities[eid]=r;used.update(x['source_key'] for x in r['source_refs'])
            elif m=='membership.jsonl':
                i=r['record_id'];assert i not in mapping and i not in oldmap;mapping[i]=r['entity_id']
            elif m=='sources.jsonl':
                sk=r['source_key'];assert sk not in sources;sources[sk]=r
            elif m=='evidence.jsonl':
                assert r['record_a']!=r['record_b'] and r['source_a']!=r['source_b'];evidence[r['entity_id']].append(r);rules[r['rule']]+=1
                assert r['same_unique_original_id'] or (r['unique_row_signature'] and r['listed_address_agreement'] and r['numeric_point_agreement'])
                if r['rule']=='same_catalog_unique_original_id_address':assert r['same_unique_original_id'] and r['listed_address_agreement']
                else:assert r['same_stem'] and r['different_format']
            elif m=='review.jsonl':
                gid=r['group_id'];assert gid not in reviews;reviews[gid]=r
            elif m=='audit.jsonl':audit.append(r)
            elif m=='location_review.jsonl':
                assert r['node_a']!=r['node_b'] and r['evidence'] and r['decision']=='review_location_agreement_not_identity';strong.append(r)
            else:raise AssertionError(m)
    assert paths=={f.name for f in out.glob('*.zip')}
    assert used==set(sources) and len(used)==s['used_source_keys']
    expected={i:e for e,r in entities.items() for i in r['added_member_ids']}
    assert len(expected)==sum(len(r['added_member_ids']) for r in entities.values()) and mapping==expected
    assert len(mapping)==s['added_member_records'];fullmap={**oldmap,**mapping}
    ne=sum(e not in prior for e in entities);ex=len(entities)-ne
    assert (ne,ex)==(s['new_entities'],s['extended_entities'])
    assert s['cumulative_entities']==len(prior)+ne and s['cumulative_member_records']==len(fullmap)
    assert s['cumulative_redundant_observations']==len(fullmap)-s['cumulative_entities']
    assert s['additional_redundant_observations']==len(mapping)-ne
    assert s['independent_catalog_merges']==0 and set(evidence)==set(entities)
    for eid,e in entities.items():
        ids=set(e['member_ids']);old=set(prior[eid]['member_ids']) if eid in prior else set()
        want={frozenset((x,y)) for x,y in itertools.combinations(ids,2) if not {x,y}<=old}
        actual={frozenset((r['record_a'],r['record_b'])) for r in evidence[eid]}
        assert actual==want and len(actual)==len(evidence[eid])
        ref={r['record_id']:r['source_key'] for r in e['source_refs']}
        for ev in evidence[eid]:assert ref[ev['record_a']]==ev['source_a'] and ref[ev['record_b']]==ev['source_b']
        assert all(sources[k]['dataset_url']==e['catalog_dataset_url'] and sources[k]['publisher']==e['publisher'] for k in ref.values())
    assert dict(rules)==s['row_evidence_rules'] and sum(rules.values())==s['row_evidence_links']
    # Independently validate group reduction and evidence tier.
    seen=set();counts=collections.Counter();trans=collections.Counter();matching='data/normalized/matching-v1'
    strong_by_group=collections.defaultdict(list)
    for r in strong:strong_by_group[r['group_id']].append(r)
    seen_strong=set();strong_counts=collections.Counter()
    for g in load_artifacts(root,matching,'candidates.jsonl'):
        gid=g['group_id'];assert gid not in seen;seen.add(gid);rr=reviews[gid];ids=g['member_ids']
        nodes={fullmap.get(i,i) for i in ids}
        assert rr['source_record_count']==len(ids) and rr['reduced_node_count']==len(nodes)
        assert rr['entity_ids']==sorted({fullmap[i] for i in ids if i in fullmap})
        def buckets(field):return [{fullmap.get(i,i) for i in b} for b in g[field] if len({fullmap.get(i,i) for i in b})>1]
        aa=buckets('shared_address_member_buckets');pp=buckets('shared_direct_point_member_buckets')
        both=any(len(x&y)>1 for x in aa for y in pp)
        status='resolved_same_catalog' if len(nodes)==1 else 'review_same_address_and_explicit_point' if both else 'review_same_address' if aa else 'review_same_explicit_point' if pp else 'review_mixed_record_types' if len(g['record_types'])>1 else 'review_name_prefecture_only'
        assert rr['decision']==status and rr['independent_identity_unconfirmed']==(len(nodes)>1)
        counts[status]+=1;trans[oldreview[gid],status]+=1
        if not both:assert gid not in strong_by_group;continue
        if gid not in strong_by_group:strong_counts['group_evidence_only_after_projection']+=1;continue
        strong_counts['groups_with_same_observation_pair_evidence']+=1;seen_strong.add(gid)
        for q in strong_by_group[gid]:
            strong_counts['node_pairs']+=1
            for k in q['catalog_relations']:strong_counts[k]+=1
            assert q['catalog_relations']==sorted({ev['catalog_relation'] for ev in q['evidence']})
            for ev in q['evidence']:
                a1,b1=ev['source_record_a'],ev['source_record_b'];assert {fullmap.get(a1,a1),fullmap.get(b1,b1)}=={q['node_a'],q['node_b']}
                assert any({a1,b1}<=set(x) for x in g['shared_address_member_buckets'])
                assert any({a1,b1}<=set(x) for x in g['shared_direct_point_member_buckets'])
    assert set(strong_by_group)==seen_strong and dict(strong_counts)==s['strong_location_review']
    assert seen==set(reviews) and dict(counts)==s['candidate_review_status']
    assert [{'from':x,'to':y,'groups':n} for (x,y),n in sorted(trans.items())]==s['review_transitions']
    if a.verify_raw:assert raw_verify(root,sources,used)==s['raw_members_sha256_verified']
    if a.rebuild:
        with tempfile.TemporaryDirectory() as d:assert build(root,Path(d))==s
    print('OK',ne,'new entities;',ex,'extensions;',len(mapping),'new mappings;',len(reviews),'review groups;',len(strong),'explicit-location review links; raw=',a.verify_raw,'rebuild=',a.rebuild)
if __name__=='__main__':main()

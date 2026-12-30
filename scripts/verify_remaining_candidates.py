#!/usr/bin/env python3
"""Verify additive candidate review, source relations and byte-exact rebuild."""
import argparse, collections, json, tempfile, zipfile
from pathlib import Path
from build_match_index import sha
from review_remaining_candidates import build, ROOT

def verify(root,out,rebuild):
    summary=json.loads((out/'summary.json').read_text())
    content=collections.defaultdict(list)
    for f in summary['artifacts']:
        p=out/f['path'];b=p.read_bytes()
        assert len(b)==f['bytes'] and sha(b)==f['sha256']
        with zipfile.ZipFile(p) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records'];content[f['member']].extend(rows)
    rs=content['correspondence.jsonl'];ms=content['membership.jsonl']
    rid={r['correspondence_id'] for r in rs}
    assert len(rs)==len(rid)==summary['new_catalogue_correspondences']==1548
    assert len(ms)==len({r['source_node_id'] for r in ms})==3096
    assert {(m['source_node_id'],m['correspondence_id']) for m in ms}=={
        (n,r['correspondence_id']) for r in rs for n in r['source_node_ids']}
    assert all(r['physical_place_identity']=='unconfirmed' for r in rs)
    addr=content['address_review.jsonl']
    assert len(addr)==len({r['group_id'] for r in addr})==5006
    assert dict(collections.Counter(r['decision'] for r in addr))==summary['address_group_status']
    assert sum(r['remaining_node_count']>1 for r in addr)==summary['address_groups_remaining_open']==3891
    for a in addr:assert set(a['new_correspondence_ids'])<=rid
    pt=content['point_review.jsonl'];loc=content['locations.jsonl'];lm=content['location_membership.jsonl']
    assert len(pt)==len({r['group_id'] for r in pt})==450
    assert dict(collections.Counter(r['decision'] for r in pt))==summary['explicit_point_group_status']
    assert sum(r.get('distinct_id_point_pairs',0) for r in pt)==summary['tree_distinct_id_equal_point_pairs']==6023
    assert len({r['record_id'] for p in pt for r in p.get('source_tree_observations',[])})==1596
    assert len(loc)==len({r['location_id'] for r in loc})==2
    assert {(r['listing_entity_id'],r['location_id']) for r in lm}=={
        (n,r['location_id']) for r in loc for n in r['listing_entity_ids']}
    assert {r['location_id'] for r in pt if 'location_id' in r}=={r['location_id'] for r in loc}
    assert len(content['sources.jsonl'])==summary['raw_source_files_sha256_verified']==54
    assert summary['existing_ids_modified']==summary['physical_place_merges']==0
    if rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);build(root,p)
            assert {f.name for f in p.iterdir()}=={f.name for f in out.iterdir()}
            for f in p.iterdir():assert f.read_bytes()==(out/f.name).read_bytes(),f.name
    print('verified:',len(rs),'new catalogue relations;',len(addr),'address groups;',len(pt),'point groups;',len(loc),'shared listed locations; rebuild',rebuild)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path,default=Path(ROOT+'candidate-review-v2'))
    p.add_argument('--rebuild',action='store_true');a=p.parse_args();root=a.root.resolve()
    verify(root,(root/a.out).resolve(),a.rebuild)

#!/usr/bin/env python3
"""Verify address review artifacts and optionally reproduce byte-identically."""
import argparse, collections, json, tempfile, zipfile
from pathlib import Path
from build_match_index import sha
from resolve_address_candidates import build, ROOT

def verify(root,out,rebuild):
    summary=json.loads((out/'summary.json').read_text())
    content=collections.defaultdict(list)
    for f in summary['artifacts']:
        p=out/f['path'];data=p.read_bytes();assert len(data)==f['bytes'] and sha(data)==f['sha256']
        with zipfile.ZipFile(p) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records']
        content[f['member']].extend(rows)
    copies=content['copies.jsonl'];members=content['membership.jsonl'];review=content['review.jsonl']
    ids={r['resource_copy_id'] for r in copies}
    assert len(copies)==len(ids)==summary['verified_regional_resource_copies']==453
    assert len(members)==len({r['source_node_id'] for r in members})==906
    assert {(m['source_node_id'],m['resource_copy_id']) for m in members}=={
        (n,r['resource_copy_id']) for r in copies for n in r['source_node_ids']}
    assert len({i for c in copies for i in c['evidence_record_ids']})==906
    assert len(review)==len({r['group_id'] for r in review})==5006
    assert dict(collections.Counter(r['decision'] for r in review))==summary['review_group_status']
    counter=collections.Counter()
    for r in review:
        assert set(r['verified_resource_copy_ids'])<=ids
        assert r['physical_place_identity']=='unconfirmed'
        counter.update(r['address_pair_observation_counts'])
    assert dict(counter)==summary['address_pair_observation_status']
    assert sum(r['matched_original_rows'] for r in content['proof.jsonl'])==453
    assert len(content['sources.jsonl'])==14
    assert summary['listing_entities_modified']==summary['physical_place_merges']==0
    if rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);build(root,p)
            assert {f.name for f in p.iterdir()}=={f.name for f in out.iterdir()}
            for f in p.iterdir():assert f.read_bytes()==(out/f.name).read_bytes(),f.name
    print('verified:',len(copies),'regional copy relations;',len(review),'review groups; rebuild',rebuild)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path,default=Path(ROOT+'address-review-v1'));p.add_argument('--rebuild',action='store_true')
    a=p.parse_args();root=a.root.resolve();verify(root,(root/a.out).resolve(),a.rebuild)

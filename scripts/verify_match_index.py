#!/usr/bin/env python3
"""Validate the candidate artifact inventory, evidence subset, and optional deterministic rebuild."""
import argparse,collections,json,tempfile,zipfile
from pathlib import Path
from build_match_index import sha,build

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--rebuild',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=root/'data/normalized/matching-v1';s=json.loads((out/'summary.json').read_text())
    seen=set();members=set();cross=set();c=collections.Counter();paths=set()
    for f in s['artifacts']:
        path=out/f['path'];assert path.name not in paths;paths.add(path.name)
        b=path.read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256']
        with zipfile.ZipFile(path) as z:
            assert z.namelist()==['candidates.jsonl']
            rr=[json.loads(l) for l in z.read('candidates.jsonl').splitlines()]
        assert len(rr)==f['records']
        for r in rr:
            gid=sha((r['prefecture_code']+'\n'+r['normalized_name_key']).encode())[:24]
            assert r['group_id']==gid and gid not in seen;seen.add(gid)
            ids=r['member_ids'];assert len(ids)>=2 and sorted(set(ids))==ids and r['decision']=='unreviewed_candidate'
            assert r['datasets']==sorted({i.split(':',1)[0] for i in ids}) and r['cross_dataset']==(len(r['datasets'])>1)
            for field in ('shared_address_member_buckets','shared_direct_point_member_buckets'):
                for bucket in r[field]:assert sorted(set(bucket))==bucket and len(bucket)>=2 and set(bucket)<=set(ids)
            members.update(ids)
            if r['cross_dataset']:cross.update(ids)
            c['cross_dataset_groups' if r['cross_dataset'] else 'within_dataset_only_groups']+=1;c['candidate_groups']+=1;c['group_member_occurrences']+=len(ids)
            c['groups_with_exact_address_evidence']+=bool(r['shared_address_member_buckets']);c['groups_with_exact_coordinate_evidence']+=bool(r['shared_direct_point_member_buckets']);c['groups_with_multiple_record_types']+=len(r['record_types'])>1
    assert paths=={f.name for f in out.glob('*.zip')}
    assert len(members)==s['unique_candidate_member_records'] and len(cross)==s['unique_cross_dataset_member_records']
    assert all(s['candidate_stats'][k]==v for k,v in c.items())
    assert sum(s['coverage'].values())==sum(s['input_layers'].values())==s['input_records'] and s['automatic_merges']==0
    if a.rebuild:
        with tempfile.TemporaryDirectory() as d:assert build(root,Path(d))==s
    print('OK',len(seen),'groups;',len(members),'unique candidate members;',len(cross),'cross-dataset members; rebuild=',a.rebuild)
if __name__=='__main__':main()

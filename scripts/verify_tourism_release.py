#!/usr/bin/env python3
"""Verify directory projection, provenance, exclusions and reproducibility."""
import argparse,collections,json,tempfile,zipfile
from pathlib import Path
from build_match_index import key,sha
from build_tourism_release import OUT,PRE,read_layer,build,source_row,map_gate,MIXED,PREFS

def verify(root,out,rebuild):
    s,c=read_layer(root)
    a=json.loads((out/'summary.json').read_text())
    assert a['input_tourism_master_summary_sha256']==sha((root/PRE/'summary.json').read_bytes())
    data=collections.defaultdict(list)
    for f in a['artifacts']:
        p=out/f['path'];assert p.stat().st_size==f['bytes'] and sha(p.read_bytes())==f['sha256']
        with zipfile.ZipFile(p) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records'];data[f['member']].extend(rows)
    old={x['resource_id']:x for x in c['resources.jsonl']}
    held={x['resource_id'] for x in c['withheld.jsonl']}
    quality={x['group_id'] for x in c['quality.jsonl']}
    sources={x['source_key']:x for x in c['sources.jsonl']}
    src={x['source_key']:x for x in data['sources.jsonl']}
    directory=data['directory.jsonl'];queue=data['review.jsonl']
    d={x['resource_id']:x for x in directory};q={x['resource_id']:x for x in queue}
    assert len(d)==len(directory)==a['initial_directory_candidates']
    assert len(q)==len(queue)==a['new_editorial_review_candidates']
    assert not d.keys()&q.keys() and d.keys()|q.keys()==old.keys()
    assert not (d.keys()|q.keys())&(held|quality)
    assert len(held)==a['prior_withheld_candidates'] and len(held)+len(q)==a['all_nonselected_tourism_candidates']
    assert src.keys()==sources.keys()
    groups=collections.defaultdict(set);names=collections.defaultdict(set);example_found=set()
    for x in old.values():
        for g in x['unresolved_candidate_group_ids']:groups[g].add(x['resource_id'])
        for p in x['prefecture_codes']:names[(p,key(x['display_name_ja']))].add(x['resource_id'])
        for ref in x['source_refs']:
            k=ref['source_key']
            if k in MIXED and MIXED[k][1] in x['display_name_ja']:example_found.add(k)
    assert example_found==set(MIXED),example_found
    used=set();pref=collections.defaultdict(collections.Counter);cats=collections.defaultdict(collections.Counter);maps=collections.Counter();scope=collections.Counter();identity=collections.Counter()
    for rid,x in d.items():
        y=old[rid];p=x['prefecture_code'];assert p in PREFS and y['prefecture_codes']==[p]
        assert x['display_record_id']==y['display_record_id'] and x['name_ja']==y['display_name_ja']
        assert x['resource_scope']==y['resource_scope'] and x['category_codes']==y['category_codes']
        assert x['name_en_source'] is None or x['name_en_source'] in y['name_en_source_variants']
        assert x['source_address'] is None or x['source_address'] in y['address_source_variants']
        assert x['source_keys']==sorted({r['source_key'] for r in y['source_refs']})
        assert x['publication_status']=='initial_directory_candidate_not_published'
        assert x['current_status']==x['public_access']=='unverified'
        assert all(len(groups[g])==1 for g in y['unresolved_candidate_group_ids'])
        assert names[(p,key(x['name_ja']))]=={rid}
        for k in x['source_keys']:
            assert source_row(sources[k])['source_review_reasons']==[]
            assert not src[k]['source_review_reasons'] and src[k]['attribution_for_projection']
            used.add(k)
        assert (x['map_status'],x['source_point_epsg4326'])==map_gate(y)
        if x['source_point_epsg4326'] is not None:
            assert y['point_status']=='single_explicit_point'
            assert any(v['source_point']['crs']=='EPSG:4326' and v['source_point']['coordinates']==x['source_point_epsg4326'] for v in y['explicit_point_observations'])
        sc=x['resource_scope'];scope[sc]+=1;pref[sc][p]+=1;cats[sc].update(x['category_codes']);maps[x['map_status']]+=1;identity[x['identity_status']]+=1
    assert used=={k for k,v in src.items() if v['used_in_initial_projection']}
    reason=collections.Counter();primary=collections.Counter();refs=collections.Counter()
    for rid,x in q.items():
        assert x['review_reasons']==sorted(set(x['review_reasons'])) and x['review_reasons']
        y=old[rid];assert x['source_keys']==sorted({r['source_key'] for r in y['source_refs']})
        reason.update(x['review_reasons']);primary[x['review_reasons'][0]]+=1;refs.update(x['source_keys'])
    for k,x in src.items():
        assert x=={**source_row(sources[k]),'used_in_initial_projection':k in used,'held_candidate_references':refs[k]}
    assert dict(reason)==a['review_reason_memberships'] and dict(primary)==a['review_primary_reason_counts']
    assert dict(scope)==a['initial_directory_by_scope'] and dict(maps)==a['map_status_counts'] and dict(identity)==a['identity_status_counts']
    assert len({x['prefecture_code'] for x in d.values()})==a['prefectures_represented']==47
    stats=out/'statistics.json';assert sha(stats.read_bytes())==a['statistics_sha256']
    st=json.loads(stats.read_text())
    assert st['prefecture_memberships']=={k:dict(v) for k,v in pref.items()}
    assert st['category_memberships']=={k:dict(v) for k,v in cats.items()}
    assert a['website_publication']=='not_published' and a['legal_clearance']=='not_determined' and a['existing_ids_modified']==0
    if rebuild:
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);build(root,p)
            assert {x.name for x in p.iterdir()}=={x.name for x in out.iterdir()}
            for x in p.iterdir():assert x.read_bytes()==(out/x.name).read_bytes(),x.name
    print('verified:',len(d),'directory candidates;',len(q),'review candidates;',len(held),'prior holds;',len(used),'sources; 47 prefectures; rebuild',rebuild)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=OUT);p.add_argument('--rebuild',action='store_true');a=p.parse_args();r=a.root.resolve()
    verify(r,(r/a.out).resolve(),a.rebuild)

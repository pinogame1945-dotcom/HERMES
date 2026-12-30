#!/usr/bin/env python3
"""Verify staged tourism master, all input partitions and deterministic rebuild."""
import argparse, collections, json, tempfile, zipfile
from pathlib import Path
from build_match_index import sha
from build_tourism_master import build, ROOT, PRE, PREFS, rights

def verify(root,out,rebuild):
    summary=json.loads((out/'summary.json').read_text())
    contents=collections.defaultdict(list)
    artifacts=set()
    for f in summary['artifacts']:
        p=out/f['path'];b=p.read_bytes()
        assert len(b)==f['bytes'] and sha(b)==f['sha256']
        assert f['path'] not in artifacts;artifacts.add(f['path'])
        with zipfile.ZipFile(p) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records'];contents[f['member']].extend(rows)
    resources=contents['resources.jsonl'];withheld=contents['withheld.jsonl'];quality=contents['quality.jsonl']
    sources={s['source_key']:s for s in contents['sources.jsonl']}
    assert len(sources)==len(contents['sources.jsonl'])==summary['screened_candidate_source_keys']
    assert len(resources)==summary['staged_candidates'] and len(withheld)==summary['withheld_candidates']
    assert len({r['resource_id'] for r in resources+withheld})==summary['candidate_groups_before_screening']
    assert len(quality)==summary['quality_observation_holds']
    forbidden={r['group_id'] for r in quality};bad_records={r['record_id'] for r in quality}
    assert not forbidden.intersection(r['resource_id'] for r in resources)
    used=set();status=collections.Counter();points=collections.Counter();identities=collections.Counter()
    per_pref=collections.defaultdict(collections.Counter);per_cat=collections.defaultdict(collections.Counter)
    good={'explicit_license_metadata','explicit_versioned_cc_by_url'}
    seen_records=set()
    for r in resources:
        status[r['resource_scope']]+=1;points[r['point_status']]+=1;identities[r['identity_status']]+=1
        assert r['display_name_ja'] and r['display_record_id'] in r['included_record_ids']
        assert r['display_name_ja'] in r['name_ja_source_variants']
        assert r['prefecture_codes'] and set(r['prefecture_codes'])<=PREFS
        assert not set(r['included_record_ids'])&bad_records
        assert not set(r['included_record_ids'])&seen_records;seen_records.update(r['included_record_ids'])
        assert r['rights_status']=='source_metadata_screened_not_final_clearance'
        assert r['current_status']==r['public_access']=='unverified'
        assert r['publication_status']=='staged_for_editorial_review'
        assert {x['record_id'] for x in r['source_refs']}==set(r['included_record_ids'])
        for ref in r['source_refs']:
            sk=ref['source_key'];used.add(sk);assert rights(sources[sk]) in good
        for p in r['explicit_point_observations']:
            assert p['source_point']['crs'] and p['source_point']['type']=='Point'
            assert set(p['record_ids'])<=set(r['included_record_ids'])
        for p in r['unresolved_crs_point_observations']:
            assert not p['source_point']['crs'] and p['source_point']['type']=='Point'
            assert set(p['record_ids'])<=set(r['included_record_ids'])
        if r['point_status']=='single_explicit_point':
            assert len({(p['source_point']['crs'],tuple(p['source_point']['coordinates'])) for p in r['explicit_point_observations']})==1
            assert not r['unresolved_crs_point_observations']
        if r['point_status']=='unresolved_crs_point_values':
            assert not r['explicit_point_observations'] and r['unresolved_crs_point_observations']
        if r['point_status']=='no_source_point':
            assert not r['explicit_point_observations'] and not r['unresolved_crs_point_observations']
        for pref in r['prefecture_codes']:per_pref[r['resource_scope']][pref]+=1
        for cat in r['category_codes']:per_cat[r['resource_scope']][cat]+=1
    assert used==sources.keys()
    for r in withheld:status[r['reason']]+=1
    assert dict(status)==summary['candidate_status_counts']
    assert dict(points)==summary['candidate_point_status_counts']
    assert dict(identities)==summary['candidate_identity_status_counts']
    assert len(per_pref['visitor_place'])==47
    statistics=out/'statistics.json';assert sha(statistics.read_bytes())==summary['statistics_sha256']
    stats=json.loads(statistics.read_text())
    assert {k:dict(v) for k,v in per_pref.items()}==stats['candidate_prefecture_memberships']
    assert {k:dict(v) for k,v in per_cat.items()}==stats['candidate_category_memberships']
    parts=contents['partitions.jsonl'];assert len(parts)==summary['normalized_record_archives_sha256_verified']==289
    assert len({(p['layer'],p['archive_path']) for p in parts})==len(parts)
    totals=collections.Counter();layers=collections.Counter()
    for p in parts:
        f=root/ROOT/p['layer']/p['archive_path']
        assert sha(f.read_bytes())==p['sha256']
        assert sum(p['source_record_roles'].values())==p['records']
        totals.update(p['source_record_roles']);layers[p['layer']]+=p['records']
    assert dict(totals)==summary['source_record_roles']
    assert dict(layers)==summary['input_layers']
    assert sum(totals.values())==summary['input_normalized_records']==755779
    assert sum(stats['listing_group_counts_by_primary_role'].values())==summary['source_listing_groups_all_roles']==736050
    assert summary['actual_publication_status']=='not_published_to_website'
    assert summary['existing_ids_modified']==0 and summary['missing_source_keys']==0
    if rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);build(root,p)
            assert {f.name for f in p.iterdir()}=={f.name for f in out.iterdir()}
            for f in p.iterdir():assert f.read_bytes()==(out/f.name).read_bytes(),f.name
    print('verified:',len(resources),'staged candidates;',len(withheld),'withheld;',len(parts),'partitions; 47 prefectures; rebuild',rebuild)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'))
    p.add_argument('--out',type=Path,default=Path(ROOT+PRE));p.add_argument('--rebuild',action='store_true')
    a=p.parse_args();root=a.root.resolve();verify(root,(root/a.out).resolve(),a.rebuild)

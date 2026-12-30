#!/usr/bin/env python3
"""Verify v7 checksums, pinned input coverage, source links, and counts."""
import argparse,collections,json,zipfile
from pathlib import Path
import normalize_v2 as v
import normalize_v7 as n

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=root/'data/normalized/v7';s=json.loads((out/'summary.json').read_text())
    bp=root/'data/normalized/v6';assert v.sha((bp/'residual-audit.zip').read_bytes())==n.PIN and v.sha((bp/'source-register.zip').read_bytes())==n.SOURCE_PIN
    old={r['source_key']:r for r in n.rows(bp/'residual-audit.zip','audit.jsonl') if r['v6_status'] in ('manual_semantic_adapter_pending','historical_edition_review')}
    old_src={r['source_key']:r for r in n.rows(bp/'source-register.zip','sources.jsonl')}
    src={};audit={};ids=set();refs=collections.Counter();parallel=collections.Counter();hist=collections.Counter();match=collections.Counter();stats=collections.defaultdict(collections.Counter);types=collections.Counter();seen_paths=set()
    indexes={k:n.candidates(root,ds) for k,ds in [('cuisine_edition','regional_cuisine'),('museum_edition','food_culture_museums')]}
    pc_rev={v:k for k,v in n.PC.items()}
    for f in s['artifacts']:
        path=out/f['path'];assert path.name not in seen_paths;seen_paths.add(path.name)
        b=path.read_bytes();assert len(b)==f['bytes'] and v.sha(b)==f['sha256']
        with zipfile.ZipFile(path) as z:assert z.namelist()==[f['member']];rr=[json.loads(l) for l in z.read(f['member']).splitlines()]
        assert len(rr)==f['records']
        for r in rr:
            m=f['member']
            if m=='records.jsonl':
                assert r['id']==r['dataset']+':'+r['source_id'] and r['id'] not in ids and r['name_ja'] and r['category_codes'];ids.add(r['id'])
                assert all(x in pc_rev for x in r['prefecture_codes'])
                if r['coordinates']:
                    assert r['dataset']=='gsi_broad_landform_examples' and len(r['coordinates'])==1
                    pt=r['coordinates'][0];assert pt['role']=='source_map_view_center' and v.coord(pt['coordinates'][1],pt['coordinates'][0],pt['role'])==pt
                for x in r['source_refs']:assert x['locator'];refs[x['source_key']]+=1
                c=stats[r['dataset']];c['records']+=1;c['named_records']+=1;c['with_english_name']+=bool(r['name_en']);c['with_address']+=bool(r['address_raw']);c['with_coordinates']+=bool(r['coordinates']);c['with_prefecture']+=bool(r['prefecture_codes']);c['with_geometry']+=bool(r.get('geometry'));types[r['record_type']]+=1
            else:
                sk=r['source_key'];assert sk in old
                if m=='sources.jsonl':assert sk not in src and r==old_src[sk];src[sk]=r
                elif m=='audit.jsonl':assert sk not in audit and all(r[k]==old[sk][k] for k in old[sk]);audit[sk]=r
                elif m=='listings.jsonl':
                    assert r['locator'] and r['prefecture_code'] in pc_rev and r['name_ja']
                    c=indexes[r['kind']].get((r['prefecture_code'],n.matchkey(r['name_ja'])),[])
                    assert c==r['same_name_same_prefecture_candidate_ids']
                    match[r['kind'],'no_exact_candidate' if not c else 'unique_candidate' if len(c)==1 else 'multiple_candidates']+=1;parallel[sk]+=1
                elif m=='historical.jsonl':
                    assert r['locator'] and r['edition'] and r['name_ja'] and r['municipality']=='大分市' and r['prefecture_code']=='44'
                    assert not any(k in r for k in ('owner','manager','owner_name'));hist[sk]+=1
                else:raise AssertionError(m)
    assert set(src)==set(audit)==set(old) and len(src)==14
    assert set(refs)<=set(src) and len(refs)==6
    for sk,r in audit.items():assert (refs[sk],parallel[sk],hist[sk])==(r['v7_records'],r['v7_parallel_rows'],r['v7_historical_rows'])
    assert sum(parallel.values())==s['parallel_rows']==1514 and sum(hist.values())==s['historical_rows']==883
    assert s['parallel_candidates']=={k:{q:nn for (kind,q),nn in match.items() if kind==k} for k in sorted({k for k,q in match})}
    assert len(ids)==s['new_records']==356 and s['base_records']==json.loads((bp/'summary.json').read_text())['combined_records'] and s['combined_records']==s['base_records']+len(ids)
    assert s['datasets']==dict(stats) and s['type_counts']==dict(types)
    assert {k:c['records'] for k,c in stats.items()}=={'gsi_broad_landform_examples':33,'island_designation_2026':255,'rural_award_region_selections_2026':32,'wholesale_market_visual_transcriptions':36}
    assert s['residual_status']==dict(collections.Counter(r['v7_status'] for r in audit.values()))
    assert seen_paths=={f.name for f in out.glob('*.zip')}
    if a.verify_raw:
        v.ROOT=root;v.ZIPS={};v.VERIFIED=set()
        for r in src.values():v.read(dict(r,**r['storage']))
        assert len(v.VERIFIED)==s['raw_members_sha256_verified']==14
    print('OK:',len(ids),'new records;',s['combined_records'],'combined;',s['parallel_rows'],'parallel edition rows;',s['historical_rows'],'historical rows; 14 verified residuals; raw=',a.verify_raw)
if __name__=='__main__':main()

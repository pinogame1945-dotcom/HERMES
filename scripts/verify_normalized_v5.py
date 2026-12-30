#!/usr/bin/env python3
"""Check v5 generated outputs, references, counts, and archived raw bytes."""
import argparse,collections,json,math,re,zipfile
from pathlib import Path
from normalize_v1 import norm
import normalize_v2 as v

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/v5'));p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=(root/a.out).resolve();s=json.loads((out/'summary.json').read_text())
    base=json.loads((root/'data/normalized/v4/summary.json').read_text());assert s['base_records']==base['combined_records']
    stats=collections.defaultdict(collections.Counter);types=collections.Counter();ids=set();sources={};refs=set();audit=[];relations=[];paths=set()
    for f in s['artifacts']:
        path=out/f['path'];assert path.resolve().parent==out and path.name not in paths
        paths.add(path.name);b=path.read_bytes();assert len(b)==f['bytes'] and v.sha(b)==f['sha256']
        with zipfile.ZipFile(path) as z:
            assert z.namelist()==[f['member']];rr=[json.loads(x) for x in z.read(f['member']).splitlines()]
        assert len(rr)==f['records']
        for r in rr:
            m=f['member']
            if m=='sources.jsonl':
                k=r['source_key'];assert k not in sources and v.sha((r['resource_url']+'\n'+r['sha256']).encode())[:24]==k
                assert r['license_id'] and r['license_url'];sources[k]=r
            elif m=='audit.jsonl':audit.append(r)
            elif m=='relationships.jsonl':
                assert r['relationship_type']=='japan_heritage_story_component';assert r['story_id'] and r['component_id']
                relations.append((r['story_id'],r['component_id'],r['source_refs'][0]['source_key']))
                refs.update(x['source_key'] for x in r['source_refs'])
            elif m=='records.jsonl':
                ds=r['dataset'];k=r['id'];assert k==ds+':'+r['source_id'] and k not in ids;ids.add(k)
                assert r['name_ja'] or r['name_en'];assert r['name_key']==(norm(r['name_ja']) if r['name_ja'] else None)
                assert r['source_refs'] and r['category_codes']
                assert all(re.fullmatch(r'0[1-9]|[1-3][0-9]|4[0-7]',x) for x in r['prefecture_codes'])
                for pt in r['coordinates']:
                    assert pt['type']=='Point' and len(pt['coordinates'])==2
                    lon,lat=pt['coordinates'];assert 122<=lon<=154 and 20<=lat<=46
                if r.get('geometry'):
                    g=r['geometry'];assert g['type']=='LineString' and len(g['coordinates'])>=2
                    assert all(122<=x<=154 and 20<=y<=46 for x,y in g['coordinates'])
                for x in r['source_refs']:assert x['locator'];refs.add(x['source_key'])
                ct=stats[ds];ct['records']+=1;ct['named_records']+=bool(r['name_ja'] or r['name_en']);ct['with_english_name']+=bool(r['name_en']);ct['with_address']+=bool(r['address_raw']);ct['with_coordinates']+=bool(r['coordinates']);ct['with_prefecture']+=bool(r['prefecture_codes']);ct['with_geometry']+=bool(r.get('geometry'));types[r['record_type']]+=1
            else:raise AssertionError(m)
    assert paths=={p.name for p in out.glob('*.zip')}
    assert dict(stats)==s['datasets'] and dict(types)==s['type_counts']
    assert len(ids)==s['new_records'] and s['base_records']+len(ids)==s['combined_records']
    for layer in ('v1','v2','v3','v4'):
        bb=json.loads((root/'data/normalized'/layer/'summary.json').read_text())
        assert not(set(bb['datasets'])&set(stats))
    assert not relations
    assert len(sources)==s['source_register_records']==780 and refs<=set(sources) and len(refs)==s['used_source_keys']
    assert len(audit)==s['residual_audit_rows']==780
    assert dict(collections.Counter(r['v5_status'] for r in audit))==s['residual_status']
    prior_path=root/'data/normalized/v4/residual-audit.zip'
    with zipfile.ZipFile(prior_path) as z:prior=[json.loads(l) for l in z.read('audit.jsonl').splitlines()]
    eligible={i for i,r in enumerate(prior) if r['v4_status'] in ('manual_semantic_adapter_pending','reference_index_or_policy_review')}
    assert eligible=={r['v4_audit_index'] for r in audit}
    assert sum(r['v5_records'] for r in audit)==len(ids)
    for r in audit:
        old=prior[r['v4_audit_index']];assert all(r[k]==old[k] for k in old)
        assert r['source_key'] in sources
        if r['v5_status'] in ('v5_records_normalized','matching_parallel_listing'):assert r['source_key'] in refs
    expected={'ramsar_wetlands':54,'selected_bathing_beaches':100,'selected_irrigation_ponds':100,'lighthouse_card_locations':161,'world_heritage_properties':27,'historic_hotel_registry_en':2394,'historic_hotel_registry_ja':944}
    for ds,count in expected.items():assert stats[ds]['records']==count,(ds,stats[ds]['records'],count)
    if a.verify_raw:
        v.ROOT=root;v.ZIPS={};v.VERIFIED=set()
        for r in sources.values():v.read(dict(r,**r['storage']))
        assert len(v.VERIFIED)==s['raw_members_sha256_verified']
        for z in v.ZIPS.values():z.close()
    print('OK:',len(ids),'new records;',s['combined_records'],'combined;',len(audit),'residual review rows;',len(sources),'source entries; raw verification=',a.verify_raw)

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Check v4 generated outputs, references, counts, and archived raw bytes."""
import argparse,collections,json,math,re,zipfile
from pathlib import Path
from normalize_v1 import norm
import normalize_v2 as v

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/v4'));p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=(root/a.out).resolve();s=json.loads((out/'summary.json').read_text())
    base=json.loads((root/'data/normalized/v3/summary.json').read_text());assert s['base_records']==base['combined_records']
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
                assert not r['coordinates'] # no fabricated/geocoded points in v4
                for x in r['source_refs']:assert x['locator'];refs.add(x['source_key'])
                ct=stats[ds];ct['records']+=1;ct['named_records']+=bool(r['name_ja'] or r['name_en']);ct['with_english_name']+=bool(r['name_en']);ct['with_address']+=bool(r['address_raw']);ct['with_coordinates']+=bool(r['coordinates']);ct['with_prefecture']+=bool(r['prefecture_codes']);ct['with_geometry']+=bool(r.get('geometry'));types[r['record_type']]+=1
            else:raise AssertionError(m)
    assert paths=={p.name for p in out.glob('*.zip')}
    assert dict(stats)==s['datasets'] and dict(types)==s['type_counts']
    assert len(ids)==s['new_records'] and s['base_records']+len(ids)==s['combined_records']
    for layer in ('v1','v2','v3'):
        bb=json.loads((root/'data/normalized'/layer/'summary.json').read_text())
        assert not(set(bb['datasets'])&set(stats))
    assert len(relations)==s['relationship_rows'] and len(set(relations))==len(relations)
    components=set()
    for path in (root/'data/normalized/v1').glob('japan_heritage_components-records-*.zip'):
        with zipfile.ZipFile(path) as z:
            components.update(json.loads(l)['source_id'] for l in z.read(z.namelist()[0]).splitlines())
    assert all(c in components for _,c,_ in relations)
    assert len(sources)==s['source_register_records'] and refs<=set(sources) and len(refs)==s['used_source_keys']
    assert len(audit)==s['residual_audit_rows']==1192
    assert dict(collections.Counter(r['v4_status'] for r in audit))==s['residual_status']
    for r in audit:
        if r['v4_status'] in ('v4_records_normalized','v4_relationships_normalized'):assert r['source_key'] in refs
    # Exact-count sources, with intentionally blank source names excluded separately.
    expected={'roadside_stations':1234,'farmstay_regions':666,'fishing_ports':2768,'historic_landscape_items':913,'scent_landscapes':100,'infrastructure_tours':491,'sixth_industry_plans':2653,'heritage_story_access':103,'national_park_english_names':35}
    if s['heavy_pdf_skipped']:expected.pop('sixth_industry_plans')
    for ds,count in expected.items():assert stats[ds]['records']==count,(ds,stats[ds]['records'],count)
    if a.verify_raw:
        v.ROOT=root;v.ZIPS={};v.VERIFIED=set()
        for r in sources.values():v.read(dict(r,**r['storage']))
        assert len(v.VERIFIED)==s['raw_members_sha256_verified']
        for z in v.ZIPS.values():z.close()
    print('OK:',len(ids),'new records;',s['combined_records'],'combined;',len(relations),'story relationships;',len(audit),'residual review rows;',len(sources),'source entries; raw verification=',a.verify_raw)

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Verify v3 output and optionally independently reread the referenced originals."""
import argparse, collections, json, math, re, zipfile
from pathlib import Path
from normalize_v1 import norm
import normalize_v2 as v2

def rows(path,member):
    with zipfile.ZipFile(path) as z:
        assert z.namelist()==[member]
        return [json.loads(x) for x in z.read(member).splitlines()]

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/v3'));p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=(root/a.out).resolve();s=json.loads((out/'summary.json').read_text())
    base=json.loads((root/'data/normalized/v2/summary.json').read_text())
    assert s['base_records']==base['combined_records']
    ids=set();refs=set();stats=collections.defaultdict(collections.Counter);types=collections.Counter();paths=set();sources={};layers={};features=collections.defaultdict(set);layer_crs={};inventory=[];audits=[];gis=collections.Counter()
    for f in s['artifacts']:
        path=out/f['path'];assert path.resolve().parent==out and path.name not in paths;paths.add(path.name)
        b=path.read_bytes();assert len(b)==f['bytes'] and v2.sha(b)==f['sha256']
        rr=rows(path,f['member']);assert len(rr)==f['records']
        for r in rr:
            m=f['member']
            if m=='sources.jsonl':
                k=r['source_key'];assert k not in sources and v2.sha((r['resource_url']+'\n'+r['sha256']).encode())[:24]==k
                assert r['license_id'] and r['license_url'];sources[k]=r
            elif m=='layers.jsonl':
                k=r['layer_id'];assert k not in layers and r['feature_count']==r['attribute_rows'];layers[k]=r
            elif m=='inventory.jsonl':inventory.append(r)
            elif m=='audit.jsonl':audits.append(r)
            elif m=='records.jsonl':
                k=r['id'];ds=r['dataset'];assert k not in ids and k==ds+':'+r['source_id'];ids.add(k)
                assert r['source_refs'] and r['category_codes']
                assert r['name_key']==(norm(r['name_ja']) if r['name_ja'] else None)
                assert all(re.fullmatch(r'0[1-9]|[1-3][0-9]|4[0-7]',c) for c in r['prefecture_codes'])
                for ref in r['source_refs']:assert ref['locator'];refs.add(ref['source_key'])
                for pt in r['coordinates']:
                    x,y=pt['coordinates'];assert pt['type']=='Point' and math.isfinite(x) and math.isfinite(y) and 20<=y<=46 and 122<=x<=154
                if 'geometry_index' in r:
                    g=r['geometry_index'];layer=g['layer_id'];ordinal=g['record_ordinal'];assert ordinal>=1 and ordinal not in features[layer];features[layer].add(ordinal);gis[ds]+=1
                    assert g['storage']=='original_shape_geometry'
                    layer_crs.setdefault(layer,set()).add((g['crs'],r['source_refs'][0]['source_key']))
                    if g['bbox_native'] is not None:
                        x1,y1,x2,y2=g['bbox_native'];assert all(map(math.isfinite,(x1,y1,x2,y2))) and x1<=x2 and y1<=y2
                ct=stats[ds];ct['records']+=1;ct['named_records']+=bool(r['name_ja'] or r['name_en']);ct['with_english_name']+=bool(r['name_en']);ct['with_address']+=bool(r['address_raw']);ct['with_coordinates']+=bool(r['coordinates']);ct['with_prefecture']+=bool(r['prefecture_codes']);ct['with_geometry']+=bool(r.get('geometry'));types[r['record_type']]+=1
            else:raise AssertionError(m)
    assert paths=={p.name for p in out.glob('*.zip')}
    assert dict(stats)==s['datasets'] and dict(types)==s['type_counts']
    assert len(ids)==s['new_records'] and len(ids)+s['base_records']==s['combined_records']
    # IDs use disjoint dataset namespaces, so v1+v2+v3 can be read together.
    for v in ('v1','v2'):
        b=json.loads((root/'data/normalized'/v/'summary.json').read_text())
        assert not (set(b['datasets']) & set(stats))
    assert len(sources)==s['source_register_records'] and len(refs)==s['used_source_keys'] and refs<=set(sources)
    assert set(features)=={k for k,l in layers.items() if l['feature_count']} and len(layers)==s['geometry_layers']
    for k,l in layers.items():
        assert features[k]==set(range(1,l['feature_count']+1))
        assert l['source_key'] in sources
        if l['feature_count']:assert layer_crs[k]=={(l['crs'],l['source_key'])}
    assert dict(gis)==s['gis_counts'] and sum(gis.values())==s['geometry_index_features']
    assert dict(collections.Counter(r['status'] for r in audits))==s['adapter_audit_status']
    assert dict(collections.Counter(r['normalization_status'] for r in inventory))==s['inventory_status']
    for r in audits:assert r['source_key'] in sources
    if a.verify_raw:
        v2.ROOT=root;v2.ZIPS={};v2.VERIFIED=set()
        for r in sources.values():
            v2.read(dict(r,**r['storage']))
        assert len(v2.VERIFIED)==s['raw_members_sha256_verified']
        for z in v2.ZIPS.values():z.close()
    print('OK:',len(ids),'new records;',s['combined_records'],'combined;',sum(gis.values()),'shape feature indexes;',len(sources),'source entries;',len(inventory),'inventory rows;',len(paths),'ZIPs;',f'raw verification={a.verify_raw}')

if __name__=='__main__':main()

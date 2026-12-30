#!/usr/bin/env python3
"""Verify normalized shard checksums, source linkage, schema and optionally raw bytes."""
import argparse, collections, hashlib, json, zipfile
from pathlib import Path
def sha(data):return hashlib.sha256(data).hexdigest()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));ap.add_argument('--out',type=Path,default=Path('data/normalized/v1'));ap.add_argument('--verify-raw',action='store_true');a=ap.parse_args()
    root=a.root.resolve();out=root/a.out;s=json.loads((out/'summary.json').read_text())
    records={};sources={};texts={};candidates=[];all_paths=set()
    for artifact in s['artifacts']:
        file=out/artifact['path'];assert file.resolve().parent==out.resolve()
        b=file.read_bytes();assert len(b)==artifact['bytes'] and sha(b)==artifact['sha256'],file
        assert file.name not in all_paths;all_paths.add(file.name)
        with zipfile.ZipFile(file) as z:
            assert len(z.namelist())==1;member=z.namelist()[0];rows=[json.loads(x) for x in z.read(member).splitlines()]
        assert len(rows)==artifact['records']
        if member=='records.jsonl':
            for r in rows:
                k=r['id'];assert k not in records and k==r['dataset']+':'+r['source_id']
                assert r['name_ja'] and r['name_key'] and r['category_codes'] and r['source_refs']
                assert all(c in {f'{i:02}' for i in range(1,48)} for c in r['prefecture_codes'])
                for g in r['coordinates']:
                    lon,lat=g['coordinates'];assert 20<=lat<=46 and 122<=lon<=154 and g['type']=='Point'
                    assert g['crs']==('EPSG:4326' if g['role']=='source_monument_point' else None)
                records[k]=r
        elif member=='texts.jsonl':
            for r in rows:
                k=r['id'];assert k not in texts and r['texts'] and all(x in ('en','ja') and v for x,v in r['texts'].items());texts[k]=r
        elif member=='sources.jsonl':
            for r in rows:
                k=r['source_key'];assert k not in sources and len(r['sha256'])==64 and r['license_id'] and r['license_url']
                assert sha((r['resource_url']+'\n'+r['sha256']).encode())[:24]==k
                sources[k]=r
        elif member=='candidates.jsonl':candidates.extend(rows)
        else:raise ValueError(member)
    assert all_paths=={f.name for f in out.glob('*.zip')}
    assert len(records)==s['records'] and len(sources)==s['source_documents']
    assert collections.Counter(r['dataset'] for r in records.values())=={k:v['records'] for k,v in s['datasets'].items()}
    assert set(texts)<=set(records)
    assert all(ref['source_key'] in sources for r in records.values() for ref in r['source_refs'])
    assert set(sources)=={ref['source_key'] for r in records.values() for ref in r['source_refs']}
    assert len(candidates)==s['cross_source_match_candidate_groups']
    for c in candidates:
        rs=[records[k] for k in c['record_ids']];assert c['status']=='review_required' and len({r['dataset'] for r in rs})>1
        assert all(r['name_key']==c['name_key'] and c['prefecture_code'] in r['prefecture_codes'] for r in rs)
    if a.verify_raw:
        zips={}
        for r in sources.values():
            p=root/r['archive'];assert p.resolve().is_relative_to(root/'data/archives')
            if p not in zips:zips[p]=zipfile.ZipFile(p)
            b=zips[p].read(r['archive_member']);assert len(b)==r['bytes'] and sha(b)==r['sha256']
        for z in zips.values():z.close()
    for k,v in s['datasets'].items():
        rs=[r for r in records.values() if r['dataset']==k]
        assert v['with_english_text']==sum('en' in texts.get(r['id'],{}).get('texts',{}) for r in rs)
        assert v['with_japanese_text']==sum('ja' in texts.get(r['id'],{}).get('texts',{}) for r in rs)
        assert v['with_address']==sum(bool(r['address_raw']) for r in rs)
        assert v['with_coordinate_references']==sum(bool(r['coordinates']) for r in rs)
    print(f'OK: {len(records)} records; {len(texts)} text rows; {len(sources)} sources; {len(candidates)} candidate groups; {len(all_paths)} verified ZIPs; raw verification={a.verify_raw}')
if __name__=='__main__':main()

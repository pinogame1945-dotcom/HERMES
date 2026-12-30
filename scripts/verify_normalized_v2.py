#!/usr/bin/env python3
"""Verify the additive v2 layer without modifying either source or v1."""
import argparse, collections, hashlib, json, math, re, zipfile
from pathlib import Path
from normalize_v1 import norm
import normalize_v2 as v2
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/v2'));p.add_argument('--verify-raw',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=(root/a.out).resolve();s=json.loads((out/'summary.json').read_text());v1=json.loads((root/s['base_layer']/'summary.json').read_text())
    assert s['base_records']==v1['records']
    ids=set();sources={};audit=[];candidates=[];paths=set();stats=collections.defaultdict(collections.Counter);types=collections.Counter();refs=set();counts=collections.Counter();municipal={};prefs=set()
    for f in s['artifacts']:
        path=out/f['path'];assert path.resolve().parent==out
        b=path.read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256'];assert path.name not in paths;paths.add(path.name)
        with zipfile.ZipFile(path) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(x) for x in z.read(f['member']).splitlines()]
        assert len(rows)==f['records']
        for r in rows:
            if f['member']=='sources.jsonl':
                k=r['source_key'];assert k not in sources and sha((r['resource_url']+'\n'+r['sha256']).encode())[:24]==k
                assert r['license_id'] and r['license_url'];sources[k]=r
            elif f['member']=='audit.jsonl':audit.append(r)
            elif f['member']=='candidates.jsonl':candidates.append(r)
            elif f['member']=='records.jsonl':
                k=r['id'];ds=r['dataset'];assert k not in ids and k==ds+':'+r['source_id'];ids.add(k)
                assert r['source_refs'] and r['category_codes'] and (r['name_ja'] or r['name_en'])
                assert r['name_key']==norm(r['name_ja'])
                assert all(re.fullmatch(r'0[1-9]|[1-3][0-9]|4[0-7]',c) for c in r['prefecture_codes']);prefs.update(r['prefecture_codes'])
                for ref in r['source_refs']:assert ref['locator'];refs.add(ref['source_key']);counts[ref['source_key']]+=1
                for pt in r['coordinates']:
                    assert pt['type']=='Point';x,y=pt['coordinates'];assert math.isfinite(x) and math.isfinite(y) and 20<=y<=46 and 122<=x<=154
                    assert pt['crs']==('EPSG:6668' if ds=='bus_stops' else None)
                if 'geometry' in r:
                    g=r['geometry'];assert ds.startswith('rail_') and g['crs']=='EPSG:6668'
                    assert g['type'] in ('LineString','MultiLineString')
                    pts=g['coordinates'] if g['type']=='LineString' else [p for l in g['coordinates'] for p in l]
                    assert pts and all(20<=p[1]<=46 and 122<=p[0]<=154 for p in pts)
                if ds=='municipal_csv':
                    assert r['metadata']['source_row']>=2 and r['metadata']['status_current']=='unverified'
                    municipal[k]=(r['name_key'],norm(r['address_raw']),r['source_refs'][0]['source_key'])
                ct=stats[ds];ct['records']+=1;ct['named_records']+=bool(r['name_ja'] or r['name_en']);ct['with_english_name']+=bool(r['name_en']);ct['with_address']+=bool(r['address_raw']);ct['with_coordinates']+=bool(r['coordinates']);ct['with_prefecture']+=bool(r['prefecture_codes']);ct['with_geometry']+=bool(r.get('geometry'));types[r['record_type']]+=1
            else:raise AssertionError(f)
    assert paths=={p.name for p in out.glob('*.zip')}
    assert dict(stats)==s['datasets'] and dict(types)==s['type_counts'] and sorted(prefs)==s['prefectures_present']
    assert len(ids)==s['new_records'] and len(ids)+v1['records']==s['combined_records']
    assert len(sources)==s['source_register_records'] and refs<=set(sources)
    assert len(audit)==s['csv_sources_reviewed'] and dict(collections.Counter(r['status'] for r in audit))==s['csv_audit_status']
    assert len(candidates)==s['exact_name_address_candidate_groups']
    for r in audit:
        assert r['source_key'] in sources
        if r['status']=='normalized':
            assert counts[r['source_key']]==r['normalized_records']
            assert r['nonempty_records']==r['normalized_records']+r['skipped_names']
            if 'count_difference' not in r and isinstance(r['declared_data_rows'],int):assert r['nonempty_records']==r['declared_data_rows']
        elif r['status']=='exact_duplicate_source':
            assert sources[r['source_key']]['sha256']==sources[r['same_as']]['sha256']
    for c in candidates:
        rs=[municipal[k] for k in c['record_ids']]
        assert c['status']=='review_required' and len({r[2] for r in rs})>1
        assert all(r[0]==c['name_key'] and r[1]==c['address_key'] for r in rs)
    if a.verify_raw:
        # Reread selected manifests and every original independently, including
        # exact duplicate bytes or catalog aliases that do not produce output.
        v2.ROOT=root;v2.ZIPS={};v2.VERIFIED=set()
        for family in v2.FAMILIES:
            for r in v2.manifest(family):
                if r.get('status')=='downloaded' and (family=='bodik' or r.get('format')=='CSV'):
                    v2.read(r)
        for r in v2.manifest('national'):
            if r.get('id') in ('rail','bus'):v2.read(r)
        assert len(v2.VERIFIED)==s['raw_members_sha256_verified']
        for z in v2.ZIPS.values():z.close()
    print('OK:',len(ids),'new records;',len(municipal),'municipal records;',len(sources),'source references;',len(audit),'CSV audit entries;',len(candidates),'candidate groups;',len(paths),'ZIPs;',f'raw verification={a.verify_raw}')
if __name__=='__main__':main()

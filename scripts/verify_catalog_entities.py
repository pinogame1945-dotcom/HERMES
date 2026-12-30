#!/usr/bin/env python3
"""Verify membership, quality evidence against archived bytes, and exact rebuild."""
import argparse, csv, io, json, re, tempfile, zipfile
from pathlib import Path
from resolve_catalog_entities import build
from resolve_row_entities import load_artifacts, sha, raw_verify, key

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--rebuild',action='store_true');a=p.parse_args();root=a.root.resolve()
    rel='data/normalized/entity-master-v3';d=root/rel;s=json.loads((d/'summary.json').read_text())
    def records(member):return list(load_artifacts(root,rel,member))
    for f in s['artifacts']:
        b=(d/f['path']).read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256']
    previous={};mapping={}
    for v in (1,2):
        q=f'data/normalized/entity-master-v{v}'
        previous.update({r['entity_id']:r for r in load_artifacts(root,q,'entities.jsonl')})
        mapping.update({r['record_id']:r['entity_id'] for r in load_artifacts(root,q,'membership.jsonl')})
    delta={r['record_id']:r['entity_id'] for r in records('membership.jsonl')}
    assert not set(delta)&set(mapping)
    entities={r['entity_id']:r for r in records('entities.jsonl')}
    assert len(entities)==s['new_entities']+s['extended_entities']
    assert len(delta)==s['added_member_records']
    for e,r in entities.items():
        assert set(r['added_member_ids'])=={i for i in r['member_ids'] if i not in mapping}
        assert all(delta.get(i,mapping.get(i))==e for i in r['member_ids'])
        if e in previous:assert set(previous[e]['member_ids'])<=set(r['member_ids'])
    assert len(set(previous)|set(entities))==s['cumulative_entities']
    assert len(delta)+len(mapping)==s['cumulative_member_records']
    assert s['cumulative_member_records']-s['cumulative_entities']==s['cumulative_redundant_observations']
    src={r['source_key']:r for r in records('sources.jsonl')}
    assert raw_verify(root,src,src)==s['raw_members_sha256_verified']
    flags=records('quality_flags.jsonl');assert len(flags)==s['quality_flags']
    flagged={r['record_id'] for r in flags};assert not flagged&set(delta)
    holds={r['entity_id'] for r in records('held_entities.jsonl')}
    assert holds=={mapping[i] for i in flagged if i in mapping} and len(holds)==s['held_prior_entities']
    assert not holds&set(entities)
    # Verify original row and worksheet directly, not only derived flag metadata.
    import openpyxl
    books={};blobs={}
    for r in flags:
        ref=r['source_ref'];sk=ref['source_key'];loc=src[sk]['storage']
        if sk not in blobs:
            if loc.get('archive'):
                with zipfile.ZipFile(root/loc['archive']) as z:blobs[sk]=z.read(loc['archive_member'])
            else:blobs[sk]=(root/loc['path']).read_bytes()
        m=re.fullmatch(r'Sheet (\d+) (.*?) row=(\d+)',ref['locator'])
        if m:
            if sk not in books:books[sk]=openpyxl.load_workbook(io.BytesIO(blobs[sk]),read_only=True,data_only=True)
            w=books[sk];ws=w.worksheets[int(m[1])-1];assert ws.title==m[2]
            row=next(ws.iter_rows(min_row=int(m[3]),max_row=int(m[3]),values_only=True))
            assert key(r['name_ja']) in [key(str(v)) for v in row if v is not None],r
        else:
            m=re.fullmatch(r'CSV record (\d+)',ref['locator']);assert m
            for enc in ('utf-8-sig','cp932'):
                try:t=blobs[sk].decode(enc);break
                except UnicodeDecodeError:continue
            else:raise ValueError(sk)
            rows=list(csv.reader(io.StringIO(t)))
            assert key(r['name_ja']) in [key(v) for v in rows[int(m[1])-1]],r
    for w in books.values():w.close()
    assert len(records('evidence.jsonl'))==s['evidence_links']
    if a.rebuild:
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);assert build(root,out)==s
            assert all((out/f['path']).read_bytes()==(d/f['path']).read_bytes() for f in s['artifacts'])
    print('Verified',len(flags),'original example rows,',len(src),'source keys,',len(delta),'new memberships; deterministic rebuild:',a.rebuild)
if __name__=='__main__':main()

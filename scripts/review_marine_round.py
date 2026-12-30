"""Apply an exact-SHA manual review exception for the tiny bracket in Kumamoto's PDF.
The 23x52 black raster (with transparency) is a table grouping mark, not a photo.
Run from repository root after marine_round. Refuse any changed source.
"""
import argparse,collections,json,pathlib,re,zipfile
import fitz
from collect_bodik import now,json_write
from collect_nature_round import fetch,sha
from finalize_municipal_batch import stable_write
MD=pathlib.Path('data/manifests');EXPECTED='95a5cafaadb2e081b047d15d1bf62bec1a975beac469cd0957b0c35fa7be3f1e'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--verified-local-copy');args=ap.parse_args()
    p=MD/'marine_round_records.zip';s=MD/'marine_round.json'
    with zipfile.ZipFile(p) as z:n=z.namelist()[0];d=json.loads(z.read(n))
    r=next(a for a in d['resources'] if a.get('prefecture')=='熊本県')
    if r['status']=='downloaded':return
    b,u=(pathlib.Path(args.verified_local_copy).read_bytes(),r['resource_url']) if args.verified_local_copy else fetch(r['resource_url'])
    assert sha(b)==EXPECTED,'Unreviewed changed PDF; do not bypass media check'
    with fitz.open(stream=b,filetype='pdf') as doc:
        ims=[im for p0 in doc for im in p0.get_images()]
        assert len(ims)==1 and ims[0][2:4]==(23,52)
        ids=sorted(set(re.findall(r'(?m)^\s*(\d{7})(?=\s|\D)','\n'.join(p0.get_text() for p0 in doc))))
        assert len(ids)==103
        pages=len(doc)
    # Copy previously verified source/rights evidence rather than retrieving a different edition.
    with zipfile.ZipFile('data/archives/marine_round/jfa-01.zip') as z:
        evidence={x:z.read(x) for x in z.namelist() if x.startswith('evidence/')}
    path=pathlib.Path('data/archives/marine_round/jfa-reviewed-kumamoto.zip');member='originals/'+r['resource_name']
    with zipfile.ZipFile(path,'w') as z:
        for x,data in evidence.items():stable_write(z,x,data)
        stable_write(z,member,b)
    with zipfile.ZipFile(path) as z:assert sha(z.read(member))==EXPECTED and not z.testzip()
    r.pop('error',None);r.update(status='downloaded',resolved_url=u,retrieved_at=now(),bytes=len(b),sha256=EXPECTED,pages=pages,embedded_images=1,manual_media_review='Exact SHA manually reviewed; tiny black raster and mask form table grouping bracket; no photograph.',fishing_port_ids=ids,catalog_items=len(ids),archive=path.as_posix(),archive_member=member,policy_sha256=sha(evidence['evidence/policy.html']),policy_archive_member='evidence/policy.html')
    ok=[a for a in d['resources'] if a['status']=='downloaded'];cnt=collections.Counter(i for a in ok for i in a.get('fishing_port_ids',[]))
    d.update(original_files=len(ok),original_bytes=sum(a['bytes'] for a in ok),fishing_port_unique_ids=len(cnt),fishing_port_duplicate_ids=sorted(k for k,v in cnt.items() if v>1),fishing_prefectures=len({a['prefecture'] for a in ok if a.get('series')=='fishing_pref'}),fishing_port_complete=(len(cnt)==d['fishing_port_source_reported_total'] and all(v==1 for v in cnt.values())),formats=dict(collections.Counter(a['format'] for a in ok)),series_counts=dict(collections.Counter(a['series'] for a in ok)),status_counts=dict(collections.Counter(a['status'] for a in d['resources'])))
    raw=json.dumps(d,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(p,'w') as z:stable_write(z,n,raw)
    su=dict({k:v for k,v in d.items() if k!='resources'},records_archive=p.as_posix(),records_member=n,records_sha256=sha(raw),record_count=len(d['resources']))
    json_write(s,su);cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes'):
        key='marine_round_'+k;c[k]+=su[k]-c[key];c[key]=su[k]
    for k in ('fishing_port_unique_ids','fishing_prefectures','fishing_port_complete'):c['marine_round_'+k]=su[k]
    json_write(cp,c);print('Verified:',len(cnt),'unique fishing-port IDs, complete',su['fishing_port_complete'])
if __name__=='__main__':main()

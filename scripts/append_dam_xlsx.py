"""Append the official 2026-10-01 dam-card spreadsheet to finalized water_heritage.
Exact original and policy evidence, no normalization. Idempotent by bytes.
Run from repository root after collect_water_heritage.py.
"""
import io,json,pathlib,zipfile
from openpyxl import load_workbook
from collect_bodik import now,json_write
from collect_nature_round import fetch,sha
from collect_candidate_round import validate
from finalize_municipal_batch import stable_write
from collect_water_heritage import rec,POLS
MD=pathlib.Path('data/manifests')
P=MD/'water_heritage_records.zip'
URL='https://www.mlit.go.jp/river/kankyo/campaign/shunnkan/damcard_261001_update_v2.xlsx'
PAGE='https://www.mlit.go.jp/river/kankyo/campaign/shunnkan/damcard.html'
def main():
    with zipfile.ZipFile(P) as z:d=json.loads(z.read('water_heritage_records.json'))
    if any(r.get('resource_url')==URL and r.get('status')=='downloaded' for r in d['resources']):return
    b,u=fetch(URL);extra=validate(b,'XLSX');policy,_=fetch(POLS['mlit'])
    w=load_workbook(io.BytesIO(b),read_only=True)
    extra['sheet_dimensions']=[dict(title=s.title,rows=s.max_row,columns=s.max_column) for s in w.worksheets]
    r=rec('mlit','ダムカード配布場所一覧 2026年10月 XLSX',URL,'XLSX',PAGE)
    a=pathlib.Path('data/archives/water_heritage/mlit-xlsx.zip');member='originals/'+r['resource_name']
    with zipfile.ZipFile(a,'w') as z:
        stable_write(z,member,b);stable_write(z,'evidence/policy.html',policy)
    with zipfile.ZipFile(a) as z:
        assert not z.testzip() and sha(z.read(member))==sha(b)
    r.update(status='downloaded',resolved_url=u,retrieved_at=now(),bytes=len(b),sha256=sha(b),policy_sha256=sha(policy),archive=a.as_posix(),archive_member=member,policy_archive_member='evidence/policy.html',**extra)
    d['resources'].append(r);d['original_files']+=1;d['original_bytes']+=len(b)
    for key,tag in [('formats','XLSX'),('source_counts','mlit'),('series_counts','mlit'),('status_counts','downloaded')]:d[key][tag]=d[key].get(tag,0)+1
    raw=json.dumps(d,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(P,'w') as z:stable_write(z,'water_heritage_records.json',raw)
    s=dict({k:v for k,v in d.items() if k!='resources'},records_archive=P.as_posix(),records_member='water_heritage_records.json',records_sha256=sha(raw),record_count=len(d['resources']))
    json_write(MD/'water_heritage.json',s)
    cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='water_heritage_'+k;c[k]+=s[k]-c.get(key,0);c[key]=s[k]
    json_write(cp,c);print('added',r['dataset_title'],r['bytes'],extra,flush=True)
if __name__=='__main__':main()

"""Add commercial redistribution-permitted MLIT W09 (2005) national lake archive.
Optional --verified-local uses the exact bytes fetched during this collection.
"""
import argparse,hashlib,io,json,pathlib,struct,zipfile
from collect_bodik import now,json_write
from collect_nature_round import fetch,sha
from finalize_municipal_batch import stable_write
PAGE='https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-W09-2005.html'
URL='https://nlftp.mlit.go.jp/ksj/gml/data/W09/W09-05/W09-05_GML.zip'
POL='https://nlftp.mlit.go.jp/ksj/other/agreement_02.html'
MD=pathlib.Path('data/manifests');P=MD/'water_heritage_records.zip'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--verified-local',type=pathlib.Path);args=ap.parse_args()
    with zipfile.ZipFile(P) as z:d=json.loads(z.read('water_heritage_records.json'))
    if any(r.get('resource_url')==URL and r.get('status')=='downloaded' for r in d['resources']):return
    if args.verified_local:
        b=args.verified_local.read_bytes();u=URL
        assert sha(b)=='e5d0f1bc77427c8c44a855ff361d3b9d94b76fe3c5e31a423ab9abc570950787'
    else:b,u=fetch(URL)
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert not z.testzip()
        names=[n for n in z.namelist() if n.lower().endswith('.dbf')]
        counts={n:struct.unpack_from('<I',z.read(n),4)[0] for n in names}
        assert names and all(n.lower().endswith('_lake.dbf') for n in names)
    n=sum(counts.values())
    pol,_=fetch(POL);page,_=fetch(PAGE)
    from lxml import html
    assert '複製物の再配布を含む' in html.fromstring(pol).text_content()
    assert '商用可' in html.fromstring(page).text_content()
    rawpath=pathlib.Path('data/raw/national/mlit/W09-05_GML.zip');rawpath.parent.mkdir(parents=True,exist_ok=True);rawpath.write_bytes(b)
    ev=pathlib.Path('data/archives/water_heritage/ksj-lake-evidence.zip')
    with zipfile.ZipFile(ev,'w') as z:
        stable_write(z,'evidence/policy.html',pol);stable_write(z,'evidence/source.html',page)
    with zipfile.ZipFile(ev) as z:assert not z.testzip()
    r=dict(source='mlit',publisher='国土交通省',dataset_title='国土数値情報 湖沼データ W09（2005年版）',dataset_url=PAGE,resource_url=URL,resource_name='W09-05_GML.zip',format='SHAPE_ZIP',status='downloaded',series='ksj_lake',edition='2005',license_id='国土数値情報旧利用約款 商用可（複製物の再配布含む）',license_url=POL,license_evidence_url=PAGE,policy_sha256=sha(pol),source_page_sha256=sha(page),attribution=f'出典：国土交通省「国土数値情報 湖沼データ（2005年版）」（{PAGE}）。国土地理院承認番号 平27情使、第585号。',retrieved_at=now(),resolved_url=u,bytes=len(b),sha256=sha(b),raw_path=rawpath.as_posix(),evidence_archive=ev.as_posix(),policy_archive_member='evidence/policy.html',source_archive_member='evidence/source.html',features=n,dbf_features=counts,caution='2005 edition; spatial and temporal errors, not public-access or navigation information. Transmit source terms and limitations to downstream users.')
    d['resources'].append(r);d['original_files']+=1;d['original_bytes']+=len(b);d['gis_features']+=n;d['gis_by_series']['ksj_lake']=n
    for key,tag in [('formats','SHAPE_ZIP'),('source_counts','mlit'),('series_counts','ksj_lake'),('status_counts','downloaded')]:d[key][tag]=d[key].get(tag,0)+1
    for x in d['resources']:
        if x.get('source')=='biodic' and x.get('series') in ('lake','wetland') and x['status']=='license_review':
            x['review_note']='Embedded 2005 Read_me.pdf observed in representative lake and wetland ZIPs refers to separate use/reproduction procedure. Procedure URL returned 404; current general PDL policy exists, but specific permission is not established. Original not published.'
            x['procedure_url']='https://www.biodic.go.jp/kiso/gisddl/steps.html'
    d['scope']='Official MLIT national lake GIS (2005), prefectural protected wetland name lists, public scenic registers and heritage catalog result pages; older Biodic lake/wetland ZIPs held for specific permission review. No photos or normalization. Geometry features are not unique attractions. Heritage properties include intangible items.'
    raw=json.dumps(d,ensure_ascii=False,indent=2).encode()
    with zipfile.ZipFile(P,'w') as z:stable_write(z,'water_heritage_records.json',raw)
    s=dict({k:v for k,v in d.items() if k!='resources'},records_archive=P.as_posix(),records_member='water_heritage_records.json',records_sha256=sha(raw),record_count=len(d['resources']))
    json_write(MD/'water_heritage.json',s)
    cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='water_heritage_'+k;c[k]+=s[k]-c.get(key,0);c[key]=s[k]
    for k in ('gis_features','gis_by_series','story_catalog_items','culture_catalog_items'):c['water_heritage_'+k]=s[k]
    json_write(cp,c);print('added',n,'lake features',len(b),sha(b),flush=True)
if __name__=='__main__':main()

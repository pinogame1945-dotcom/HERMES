"""Archive 2015 KSJ natural park polygon ZIPs except Okayama (non-commercial),
and 2021 KSJ airport ZIP (commercial-use older terms). Preserve ZIP bytes.
"""
import argparse,collections,concurrent.futures as cf,io,json,pathlib,re,struct,urllib.request,urllib.error,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
from collect_water_sites import get
PARK='https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-A10-2015.html'
AIRPORT='https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-C28-2021.html'
TERMS='https://nlftp.mlit.go.jp/ksj/other/agreement.html'
OLD='https://nlftp.mlit.go.jp/ksj/other/agreement_02.html'
def doc(b):return html.fromstring(b)
def text(e):return ' '.join(e.text_content().split())
def fetch_zip(u,p,lim):
 if not p.exists():
  lim.wait()
  try:
   with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/1.0'}),timeout=45) as f:
    if f.url!=u:raise ValueError('unexpected redirect')
    b=f.read(20_000_001)
    if not b.startswith(b'PK\x03\x04') or len(b)>20_000_000:raise ValueError('not ZIP or oversize')
   p.write_bytes(b)
  except urllib.error.HTTPError as e:
   if e.code in (403,429):lim.stop.set()
   raise
 return p.read_bytes(),stamp(p.stat().st_mtime)
def plans(b,page,series):
 h=doc(b);items=[]
 for tr in h.xpath('//table')[-1].xpath('.//tr'):
  cols=[text(c) for c in tr.xpath('./td')]
  if len(cols)<5:continue
  m=re.fullmatch(r'A10-15_(\d{2})_GML\.zip',cols[4]) if series=='natural_park' else re.fullmatch(r'C28-21_GML\.zip',cols[4])
  if not m:continue
  links=tr.xpath('.//a/@onclick');match=re.search(r"DownLd\('[^']+','[^']+','([^']+)'",links[0]);assert match
  u=urljoin(page,match[1]);assert u.startswith('https://nlftp.mlit.go.jp/ksj/gml/data/') and u.endswith('/'+cols[4])
  record=dict(series=series,resource_url=u,cache_key=cols[4],prefecture=cols[0],source_url=page,edition='2015' if series=='natural_park' else '2021',advertised_size=cols[3],publisher='国土交通省',format='SHAPE_ZIP')
  if series=='natural_park':
   record['prefecture_code']=m[1];record['license_id']='CC BY 4.0';record['license_url']='https://creativecommons.org/licenses/by/4.0/'
   if m[1]=='33':record.update(status='license_review',reason='source page explicitly states Okayama non-commercial; not fetched',license_id='non-commercial',license_url=page)
  else:record.update(license_id='国土数値情報 旧利用約款（商用可・複製物の再配布を含む）',license_url=OLD)
  record['attribution']=f'出典：国土交通省 国土数値情報（{page}、{record["edition"]}年版）'
  items.append(record)
 if series=='natural_park':assert {r['prefecture_code'] for r in items}=={f'{i:02}' for i in range(1,48)}
 else:assert len(items)==1
 return items
def validate(b,r):
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  assert z.testzip() is None
  names=[n for n in z.namelist() if not n.endswith('/')];assert all(pathlib.PurePosixPath(n).suffix.lower() in ('.shp','.shx','.prj','.dbf','.xml','.xsd','.geojson','.cpg','.txt') for n in names)
  if any('..' in pathlib.PurePosixPath(n).parts or n.startswith('/') for n in names):raise ValueError('unsafe path in source ZIP')
  counts={};fields={};by_layer={}
  for n in names:
   if n.lower().endswith('.txt'):
    t=z.read(n).decode('cp932','replace')
    if re.search('転載禁止|非商用|商用利用不可|許諾が必要',t):raise PermissionError('source-specific restriction')
   if not n.lower().endswith('.dbf'):continue
   b=z.read(n);num,header,record=struct.unpack_from('<IHH',b,4);assert len(b)>=header+record*num
   fs=[b[i:i+11].split(b'\0')[0].decode('cp932','replace') for i in range(32,header-1,32)]
   stem=n[:-4];shx=z.read(stem+'.shx');shp=z.read(stem+'.shp');assert len(shx)>=100 and (len(shx)-100)%8==0 and (len(shx)-100)//8==num
   assert struct.unpack_from('>I',shp,0)[0]==9994 and struct.unpack_from('>I',shp,24)[0]*2==len(shp)
   pos=100;count=0
   while pos<len(shp):
    assert pos+8<=len(shp);words=struct.unpack_from('>I',shp,pos+4)[0];pos+=8+words*2;count+=1
   assert pos==len(shp) and count==num
   counts[n]=num;fields[n]=fs
   if r['series']=='natural_park':
    assert 'OBJ_NAME' in fs and 'PREFEC_CD' in fs
    layer=stem[-2:]
    assert layer in ('11','12','13'),n
    by_layer[layer]=by_layer.get(layer,0)+num
   elif n.startswith('UTF-8/'):by_layer[pathlib.Path(n).stem.split('_')[-1]]=num
  assert counts
  if r['series']=='airport':
   a={pathlib.Path(k).name:v for k,v in counts.items() if k.startswith('Shift-JIS/')};u={pathlib.Path(k).name:v for k,v in counts.items() if k.startswith('UTF-8/')}
   assert a==u and set(by_layer)=={'Airport','AirportReferencePoint','SurveyContent','TerminalBuilding'}
  return dict(zip_members=names,dbf_features=counts,dbf_fields=fields,features_by_layer=by_layer,embedded_images=False)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=ap.parse_args();root=a.root;cache=root/'.ksj-park-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';name='park_airport_gis'
 if (m/(name+'.json')).exists():raise RuntimeError('already finalized')
 lim=RateLimiter(1.0);ev=[]
 for k,u in [('park',PARK),('airport',AIRPORT),('terms',TERMS),('old-terms',OLD)]:
  b,t=get(u,cache/(k+'.html'),lim);s=text(doc(b))
  if k=='park':assert 'CC_BY_4.0' in s and '岡山県のみ非商用' in s
  if k=='airport':assert '使用許諾条件 商用可' in s
  if k=='terms':assert '公共データ利用規約' in s
  if k=='old-terms':assert '複製物の再配布を含む' in s
  ev.append((dict(url=u,retrieved_at=t,sha256=sha(b),bytes=len(b),archive_member='evidence/'+k+'.html'),b))
 plan=plans(ev[0][1],PARK,'natural_park')+plans(ev[1][1],AIRPORT,'airport');old=prior_hashes([root]);records=[];saved=[]
 def one(r):
  r=dict(r);r['evidence']=[x[0] for x in ev if x[0]['url'] in (r['source_url'],TERMS,OLD)]
  if r.get('status')=='license_review':return r,None
  try:
   b,t=fetch_zip(r['resource_url'],cache/r['cache_key'],lim);r.update(bytes=len(b),sha256=sha(b),retrieved_at=t);r.update(validate(b,r));return r,b
  except PermissionError as e:r.update(status='license_review',reason=str(e))
  except Exception as e:r.update(status='failed',reason=str(e))
  return r,None
 target=root/'data/archives'/name;target.mkdir(parents=True,exist_ok=True)
 with cf.ThreadPoolExecutor(max_workers=4) as pool:
  for r,b in pool.map(one,plan):
   records.append(r)
   if b is not None:
    if r['sha256'] in old:r['status']='prior_exact_bytes'
    else:
     r['status']='downloaded';old.add(r['sha256']);f=target/r['cache_key'];f.write_bytes(b);assert f.read_bytes()==b
     r['raw_path']=f.relative_to(root).as_posix();saved.append(r)
   print(r['cache_key'],r['status'],r.get('features_by_layer',''),r.get('reason',''),flush=True)
 efile=target/'source-evidence.zip'
 with zipfile.ZipFile(efile,'w') as z:
  for e,b in ev:zwrite(z,e['archive_member'],b)
 for r in records:r['evidence_archive']=efile.relative_to(root).as_posix()
 good=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];p=[r for r in good if r['series']=='natural_park'];ac=[r for r in good if r['series']=='airport']
 layers=collections.Counter()
 for r in p:layers.update(r['features_by_layer'])
 summary=dict(scope='国土数値情報 自然公園地域2015・空港2021',original_files=len(saved),original_bytes=sum(r['bytes'] for r in saved),csv_rows=0,status_counts=dict(collections.Counter(r['status'] for r in records)),park_prefectures_saved=len(p),park_prefecture_codes=sorted(r['prefecture_code'] for r in p),park_features_by_layer=dict(layers),park_total_polygon_features=sum(layers.values()),airport_layer_features=ac[0]['features_by_layer'] if ac else {},okayama_excluded_noncommercial=True)
 write(root/'catalog'/(name+'_sources.json'),dict(scope=summary['scope'],policy=[x[0] for x in ev],resources=plan))
 with zipfile.ZipFile(m/(name+'_records.zip'),'w') as z:zwrite(z,name+'_records.json',json.dumps(dict(summary=summary,resources=records),ensure_ascii=False,indent=2).encode())
 write(m/(name+'.json'),summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

"""Fetch and archive industrial-tourism originals using a reviewed source plan.

Run from repository root. Requires lxml and PyMuPDF. --cache is for downloaded
responses from this round; --prior can be repeated for earlier repository snapshots.
No linked images are collected; XLS/PDF/GIS contents must pass format checks.
"""
import argparse,collections,concurrent.futures,datetime as dt,hashlib,json,pathlib,re,struct,urllib.request,zipfile
from lxml import html
import fitz
def sha(b):return hashlib.sha256(b).hexdigest()
def stamp(t=None):return (dt.datetime.fromtimestamp(t,dt.timezone.utc) if t is not None else dt.datetime.now(dt.timezone.utc)).isoformat()
def write(path,x):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def zwrite(z,n,b):
 i=zipfile.ZipInfo(n,(2026,12,30,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,b)
def txt(h):return ' '.join(h.text_content().split())
def retrieve(r,cache,key='resource_url'):
 u=r[key]
 if not u.startswith('https://'):raise ValueError('HTTPS required')
 if cache:
  p=cache/r['cache_key'];return p.read_bytes(),u,stamp(p.stat().st_mtime)
 with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.4'}),timeout=45) as f:
  b=f.read(12_000_001)
  if len(b)>12_000_000 or not f.url.startswith('https://'):raise ValueError('invalid redirect or size')
  return b,f.url,stamp()
def prior_hashes(roots):
 hashes=set()
 def scan(v):
  if isinstance(v,dict):
   if (v.get('sha256') and v.get('status','downloaded') not in ('failed','license_review','scope_deferred','candidate','excluded')):hashes.add(v['sha256'])
   for x in v.values():
    if isinstance(x,(dict,list)):scan(x)
  elif isinstance(v,list):
   for x in v:scan(x)
 for root in roots:
  for p in (root/'data/manifests').glob('*'):
   try:
    if p.suffix=='.json':scan(json.loads(p.read_bytes()))
    elif p.name.endswith('_records.zip'):
     with zipfile.ZipFile(p) as z:
      for n in z.namelist():
       if n.endswith('.json'):scan(json.loads(z.read(n)))
   except (OSError,ValueError,TypeError,KeyError):continue
  for p in (root/'data/raw').rglob('*'):
   if p.is_file():hashes.add(sha(p.read_bytes()))
  # Original files may also be packed in category archives.
  for p in (root/'data/archives').rglob('*.zip'):
   try:
    with zipfile.ZipFile(p) as z:
     for i in z.infolist():
      if not i.is_dir():hashes.add(sha(z.read(i)))
   except (OSError,ValueError,zipfile.BadZipFile):continue
 return hashes
RESTRICT=re.compile('無断転載|転載禁止|商用利用不可|写真提供|提供写真|写真：|写真:|資料提供|出典[:：]')
def verify_html(b,r):
 h=html.fromstring(b);s=txt(h);title=' '.join(h.xpath('//title/text()')).strip()
 if not title or re.search('404|ページが見つかりません|Access Denied',title,re.I):raise ValueError('invalid HTML title')
 if RESTRICT.search(s):raise PermissionError('specific third-party attribution or restriction signal: '+RESTRICT.search(s)[0])
 if re.search(rb'data:image/',b,re.I):raise PermissionError('embedded image data')
 if r['source']=='mlit' and 'インフラツーリズム' not in title:raise ValueError('unexpected MLIT page')
 if r['series']=='water_history_detail' and '農林水産省' not in title:raise ValueError('unexpected MAFF detail')
 info=dict(page_title=title,asset_policy='HTML response only; referenced images, styles, scripts, maps and linked documents not copied.')
 cards=h.xpath('//li[contains(@class,"bl_searchResultBlock_item")]')
 series=r['series']
 if series in ('infra_tour_listing','infra_facility_listing','meiji_civil_works_index'):
  if not cards:raise ValueError('listing not found')
  info['listing_rows']=len(cards)
  if series=='infra_tour_listing':
   def item(c,tag):return ' '.join(c.xpath('.//'+tag)[0].text_content().split()) if c.xpath('.//'+tag) else ''
   info['distinct_pref_title_subtitle']=len({(c.get('data-type'),item(c,'h3'),item(c,'h4')) for c in cards})
   info['prefecture_tags']=len({c.get('data-type') for c in cards if c.get('data-type')})
  elif series=='infra_facility_listing':
   info['distinct_detail_links']=len({a.get('href') for c in cards for a in c.xpath('.//a[@href]') if '/infralist/' in a.get('href')})
  else:info['distinct_pdf_links']=len({a.get('href') for c in cards for a in c.xpath('.//a[@href]') if a.get('href').endswith('.pdf')})
 if series=='water_history_index':
  info['detail_link_count']=len({a.get('href') for a in h.xpath('//a[contains(@href,"m_kakuti/")]')})
 if r['cache_key']=='irrigation_heritage.html':info['facility_pdf_links']=len({a.get('href') for a in h.xpath('//a[@href]') if a.get('href').endswith('.pdf')})
 if r['cache_key']=='irrigation_index.html':
  m=re.search(r'日本国内では、(\d+)施設が認定',s)
  if m:info['recognized_japan_facilities']=int(m[1])
 if r['cache_key']=='maff_discover13.html':
  tables=[t for t in h.xpath('//table') if '都道府県' in txt(t.xpath('.//tr')[0]) and '団体名' in txt(t.xpath('.//tr')[0])]
  info['national_selected_rows']=sum(len(t.xpath('.//tr'))-1 for t in tables)
 return info
def verify_gis(b):
 import io
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  assert not z.testzip()
  ext=collections.Counter(pathlib.Path(n).suffix.lower() for n in z.namelist())
  if ext!=collections.Counter({'.dbf':1,'.shp':1,'.shx':1,'.prj':1,'.txt':1}):raise ValueError('unexpected archive members')
  def byext(s):return z.read(next(n for n in z.namelist() if n.lower().endswith(s)))
  readme=byext('.txt').decode('cp932')
  if RESTRICT.search(readme):raise PermissionError('specific restriction in readme')
  dbf=byext('.dbf');n,hs,rs=struct.unpack_from('<IHH',dbf,4)
  fields=[]
  for i in range(32,hs-1,32):
   if dbf[i]==13:break
   fields.append(dbf[i:i+11].split(b'\0')[0].decode('cp932'))
  if any(re.search('氏名|電話|個人|メール|住所',x) for x in fields):raise PermissionError('personal information fields')
  shp=byext('.shp');pos=100;count=0
  while pos<len(shp):
   if pos+8>len(shp):raise ValueError('invalid shape record')
   _,words=struct.unpack_from('>II',shp,pos);pos+=8+2*words;count+=1
  if pos!=len(shp) or count!=n:raise ValueError('SHP/DBF record mismatch')
  return dict(gis_features=n,dbf_fields=fields,zip_members=z.namelist(),embedded_images=False,source_note='製造地は主な地域のみ、参考情報。データは現行の施設一覧や個別工房の位置情報ではない。')
def collect(r,cache,policies):
 r=dict(r)
 if 'status' in r:return r,None
 try:
  p,pb=policies[r['source']]
  b,u,t=retrieve(r,cache)
  if r['format']=='HTML':extra=verify_html(b,r)
  elif r['format']=='ZIP':extra=verify_gis(b)
  elif r['format']=='PDF':
   with fitz.open(stream=b,filetype='pdf') as d:
    if any(x.get_images() for x in d):raise PermissionError('embedded raster image')
    s=' '.join(x.get_text() for x in d)
    if RESTRICT.search(s):raise PermissionError('third-party material signal')
    extra=dict(pdf_pages=len(d),embedded_images=False)
  else:raise ValueError('unexpected format')
  r.update(status='downloaded',resolved_url=u,retrieved_at=t,bytes=len(b),sha256=sha(b),license_id=p['license_id'],license_url=p['license_url'],license_evidence_url=p['url'],policy_sha256=sha(pb),policy_retrieved_at=p['retrieved_at'],attribution='出典：'+r['publisher']+'「'+r['dataset_title']+'」（'+r['dataset_url']+'）、'+p['license_id']+'（'+p['license_url']+'）',**extra)
  return r,b
 except PermissionError as e:r.update(status='license_review',reason=str(e))
 except Exception as e:r.update(status='failed',reason=str(e))
 return r,None
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--prior',type=pathlib.Path,action='append',default=[]);ap.add_argument('--cache',type=pathlib.Path);a=ap.parse_args()
 root=a.out;md=root/'data/manifests';target=root/'data/archives/industry_supplement';target.mkdir(parents=True,exist_ok=True);raw=root/'data/raw/regional/okinawa_crafts';raw.mkdir(parents=True,exist_ok=True)
 if (md/'industry_supplement.json').exists():raise RuntimeError('round already finalized')
 plan=json.loads((root/'catalog/industry_supplement_sources.json').read_bytes());policies={};annex={}
 for k,p in plan['policies'].items():
  b,u,t=retrieve(p,a.cache,'url')
  if p['license_id']=='PDL1.0':
   if '公共データ利用規約' not in txt(html.fromstring(b)):raise ValueError('missing policy: '+k)
  else:
   with fitz.open(stream=b,filetype='pdf') as d:
    if '表示 4.0 国際' not in ' '.join(' '.join(x.get_text().split()) for x in d):raise ValueError('missing CC BY policy')
   (raw/p['cache_key']).write_bytes(b)
  policies[k]=(dict(p,retrieved_at=t,resolved_url=u),b)
  if 'annex' in p:
   ab,au,at=retrieve(p['annex'],a.cache,'url');annex[k]=(ab,au,at)
 prior=prior_hashes(a.prior or [root]);rs=[];batches=collections.defaultdict(list)
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as e:
  for r,b in e.map(lambda r:collect(r,a.cache,policies),plan['resources']):
   rs.append(r)
   if b is None:continue
   if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
   prior.add(r['sha256'])
   if r['source']=='okinawa':
    f=raw/r['cache_key'];f.write_bytes(b);r.update(path=f.relative_to(root).as_posix(),policy_path=(raw/policies['okinawa'][0]['cache_key']).relative_to(root).as_posix());assert sha(f.read_bytes())==r['sha256'];continue
   k=r['source']
   if not batches[k] or sum(len(x[1]) for x in batches[k][-1])+len(b)>700_000:batches[k].append([])
   batches[k][-1].append((r,b))
 for k,parts in sorted(batches.items()):
  p,pb=policies[k]
  for i,part in enumerate(parts,1):
   f=target/f'{k}-{i:02d}.zip'
   with zipfile.ZipFile(f,'w') as z:
    evidence='evidence/policy.html';zwrite(z,evidence,pb)
    if k in annex:zwrite(z,'evidence/policy-annex.html',annex[k][0])
    for j,(r,b) in enumerate(part,1):
     mem=f'originals/{j:03d}-{r["cache_key"]}';zwrite(z,mem,b)
     r.update(archive=f.relative_to(root).as_posix(),archive_member=mem,policy_archive_member=evidence)
     if k in annex:r.update(policy_annex_url=annex[k][1],policy_annex_sha256=sha(annex[k][0]),policy_annex_retrieved_at=annex[k][2],policy_annex_archive_member='evidence/policy-annex.html')
   with zipfile.ZipFile(f) as z:
    assert not z.testzip()
    for r,b in part:assert sha(z.read(r['archive_member']))==r['sha256']
 ok=[r for r in rs if r['status']=='downloaded'];allok=[r for r in rs if r['status'] in ('downloaded','prior_exact_bytes')]
 def metric(key):return sum(r.get(key,0) for r in allok)
 def listing(series,key):return next((r.get(key,0) for r in allok if r['series']==series),0)
 info=dict(retrieved_at=stamp(),scope=plan['scope'],original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=0,formats=dict(collections.Counter(r['format'] for r in ok)),status_counts=dict(collections.Counter(r['status'] for r in rs)),series_counts=dict(collections.Counter(r['series'] for r in ok)),infra_tour_listings=listing('infra_tour_listing','listing_rows'),infra_tour_distinct_pref_title_subtitle=listing('infra_tour_listing','distinct_pref_title_subtitle'),infra_tour_prefecture_tags=listing('infra_tour_listing','prefecture_tags'),infra_facility_listings=listing('infra_facility_listing','listing_rows'),infra_facility_detail_files=sum(r['series']=='infra_facility_detail' for r in allok),meiji_civil_works_listings=listing('meiji_civil_works_index','listing_rows'),irrigation_recognized_japan_facilities=metric('recognized_japan_facilities'),irrigation_facility_index_links=metric('facility_pdf_links'),water_history_index_links=metric('detail_link_count'),water_history_details=sum(r['series']=='water_history_detail' for r in allok),rural_treasure_13th_national_rows=metric('national_selected_rows'),okinawa_craft_gis_features=metric('gis_features'),resources=rs)
 data=(json.dumps(info,ensure_ascii=False,indent=2)+'\n').encode();m=md/'industry_supplement_records.zip'
 with zipfile.ZipFile(m,'w') as z:zwrite(z,'industry_supplement_records.json',data)
 summary={k:v for k,v in info.items() if k!='resources'};summary.update(records_archive=m.relative_to(root).as_posix(),records_member='industry_supplement_records.json',records_sha256=sha(data),record_count=len(rs));write(md/'industry_supplement.json',summary)
 cp=md/'coverage.json';c=json.loads(cp.read_bytes())
 for k in ('original_files','original_bytes','csv_rows'):
  key='industry_supplement_'+k;c[k]+=summary[k]-c.get(key,0)
 for k,v in summary.items():
  if isinstance(v,int) and k!='record_count':c['industry_supplement_'+k]=v
 write(cp,c);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

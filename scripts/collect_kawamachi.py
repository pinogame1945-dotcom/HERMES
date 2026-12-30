"""Archive MLIT nationwide kawamachi map and its regional/individual project HTML.
Original responses only: no referenced photos, maps, documents, scripts or external resources.
"""
import argparse,collections,concurrent.futures as cf,json,pathlib,re,unicodedata,zipfile
from urllib.parse import urljoin,urlsplit
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
from collect_water_sites import get,RIGHTS,MOBILE
BASE='https://www.mlit.go.jp/river/kankyo/main/kankyou/machizukuri/'
MAP=BASE+'map.html'
REGISTRATION=BASE+'registration/'
POL='https://www.mlit.go.jp/link.html'
ANNEX='https://www.mlit.go.jp/page/kanbo01_hy_003657.html'
REGIONS={'hokkaido','tohoku','kanto','hokuriku','chubu','kinki','chugoku','shikoku','kyushu_okinawa'}
def doc(b):return html.fromstring(b)
def text(e):return ' '.join(e.text_content().split())
def make(series,u,k,**kw):return dict(series=series,resource_url=u,cache_key=k,**kw)
def plan_map(b):
 h=doc(b);items={}
 for a in h.xpath('//a[@href]'):
  u=urljoin(MAP,a.get('href'));m=re.fullmatch(re.escape(BASE)+r'map/([a-z_]+)\.html',u)
  if m and m[1] in REGIONS:items[m[1]]=make('region',u,'region-'+m[1]+'.html',region=m[1],index_label=text(a))
 assert set(items)==REGIONS
 return list(items.values())
def plan_detail(b,r):
 h=doc(b);found={}
 for a in h.xpath('//a[@href]'):
  u=urljoin(r['resource_url'],a.get('href'));m=re.fullmatch(re.escape(BASE)+r'map/([a-z_]+)/([\w.-]+)\.html',u)
  if m and m[1] in REGIONS:
   d=found.setdefault(u,make('detail',u,'detail-'+m[1]+'-'+m[2]+'.html',region=r['region'],source_index=r['resource_url'],index_labels=[]))
   if text(a) and text(a) not in d['index_labels']:d['index_labels'].append(text(a))
 assert found
 return list(found.values())
def validate(b,r):
 h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip()
 if not title or re.search(r'404|Not Found|ページが見つかりません|Access Denied',title,re.I):raise ValueError('invalid page title')
 if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
 alts=h.xpath('//img/@alt|//img/@title')
 # Ordinary image alternative text beginning with 写真: is a caption, not a credit.
 # Actual credit/restriction text is still held; no image bytes are fetched.
 for alt in alts:
  if re.match(r'^\s*写真\s*[:：]',alt) and re.search(r'提供|撮影|著作権|転載|©|Copyright|Credit|\bby\b|協力',alt,re.I):raise PermissionError('photo attribution/credit wording')
 scope=' '.join([s,*[re.sub(r'^\s*写真\s*[:：]\s*','',x) for x in alts]])
 if m:=RIGHTS.search(scope):raise PermissionError('specific rights/credit notice: '+m[0])
 if MOBILE.search(s):raise PermissionError('possible personal mobile contact')
 info=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
 if r['series']=='detail':
  if '全国かわまちづくりMAP' not in title or not h.xpath('//h4'):raise ValueError('unexpected detail')
  back={urljoin(r['resource_url'],a.get('href')) for a in h.xpath('//a[@href]')}
  if MAP not in back:raise ValueError('no map backlink')
  coords=[]
  for lat,lon in re.findall(r'(?<![\d.])(\d{2}\.\d+)\s*[,，、]\s*(1\d{2}\.\d+)(?![\d.])',s):
   if 20<=float(lat)<=46 and 122<=float(lon)<=154:coords.append([lat,lon])
  info.update(heading=text(h.xpath('//h4')[0]),location_or_water_system_label=bool(re.search(r'水系|市\)|市）|町）|村）|区）',s)),access_label='アクセス' in s,coordinate_label=bool(re.search(r'緯度\s*[・／/、]?\s*経度',s)),coordinate_pairs=coords,experience_label='この空間を、ぜひ' in s,contact_label=bool(re.search(r'問い合わせ先|問合せ先|お問合せ',s)))
 elif r['series']=='region':
  info['indexed_detail_urls']=len(plan_detail(b,r))
 elif r['series']=='registration':
  x=re.search(r'全国で\s*(\d+)\s*箇所登録',s);info['reported_registration_count']=int(x[1]) if x else None
 elif r['series']=='latest_notice':
  x=re.search(r'合計\s*で\s*(\d+)\s*(?:か所|箇所|ヶ所)',unicodedata.normalize('NFKC',s));info['reported_total_registrations']=int(x[1]) if x else None
 return info

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=ap.parse_args()
 root=a.root;m=root/'data/manifests';name='kawamachi';cache=root/'.river-cache';cache.mkdir(exist_ok=True)
 if (m/(name+'.json')).exists():raise RuntimeError('already finalized')
 lim=RateLimiter(.65)
 evidence=[]
 for k,u in [('policy',POL),('annex',ANNEX)]:
  b,t=get(u,cache/(k+'.html'),lim);s=text(doc(b))
  if k=='policy' and '公共データ利用規約' not in s:raise ValueError('policy unavailable')
  if k=='annex' and ('別のルール' not in s or 'かわまちづくり' in s):raise ValueError('annex requires review')
  evidence.append((dict(url=u,retrieved_at=t,sha256=sha(b),bytes=len(b),archive_member='evidence/'+k+'.html'),b))
 ib,it=get(MAP,cache/'map.html',lim);rb,rt=get(REGISTRATION,cache/'registration.html',lim);regions=plan_map(ib)
 plans=[make('index',MAP,'map.html'),make('registration',REGISTRATION,'registration.html')]
 for a0 in doc(rb).xpath('//a[@href]'):
  u=urljoin(REGISTRATION,a0.get('href'))
  if re.fullmatch(r'https://www\.mlit\.go\.jp/report/press/mizukokudo04_hh_\d+\.html',u) and '新規登録' in text(a0):
   plans.append(make('latest_notice',u,'notice-'+u.rsplit('/',1)[-1],index_label=text(a0)))
 details={}
 for r in regions:
  b,t=get(r['resource_url'],cache/r['cache_key'],lim);plans.append(r)
  for d in plan_detail(b,r):
   if d['resource_url'] in details:
    details[d['resource_url']]['additional_index']=r['resource_url']
   else:details[d['resource_url']]=d
 plans+=list(details.values())
 print('planned',len(plans),'distinct details',len(details),'regional',collections.Counter(r['region'] for r in details.values()),flush=True)
 old=prior_hashes([root]);records=[];saved=[];held={}
 def one(r):
  r=dict(r);r.update(publisher='国土交通省',format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=POL,evidence=[x[0] for x in evidence],attribution=f'出典：国土交通省「かわまちづくり」（{r["resource_url"]}）');b=None
  try:
   b,t=get(r['resource_url'],cache/r['cache_key'],lim);r.update(retrieved_at=t,sha256=sha(b),bytes=len(b));r.update(validate(b,r));return r,b,True
  except PermissionError as e:r.update(status='license_review',reason=str(e))
  except Exception as e:r.update(status='failed',reason=str(e))
  return r,b,False
 with cf.ThreadPoolExecutor(max_workers=5) as pool:
  for r,b,ok in pool.map(one,plans):
   records.append(r)
   if ok:
    if r['sha256'] in old:r['status']='prior_exact_bytes'
    else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
   if b:
    for q in doc(b).xpath('//a[@href]'):
     u=urljoin(r['resource_url'],q.get('href'))
     if u.startswith('https://www.mlit.go.jp/') and urlsplit(u).path.lower().endswith(('.pdf','.zip','.xls','.xlsx','.docx')):
      held[u]=dict(resource_url=u,source_index=r['resource_url'],index_label=text(q),status='scope_deferred',reason='image/individual rights review; not fetched')
   if len(records)%20==0 or r['status'] not in ('downloaded','prior_exact_bytes'):print(len(records),'/',len(plans),r['series'],r['status'],r.get('reason',''),flush=True)
 write(root/'catalog'/(name+'_sources.json'),dict(scope='国土交通省 かわまちづくり 全国MAP',index_url=MAP,index_sha256=sha(ib),index_retrieved_at=it,policy=[x[0] for x in evidence],resources=plans,held_candidates=list(held.values())))
 target=root/'data/archives'/name;target.mkdir(parents=True,exist_ok=True);parts=[];part=[];size=0
 for r,b in saved:
  if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
  part.append((r,b));size+=len(b)
 if part:parts.append(part)
 for i,part in enumerate(parts,1):
  fp=target/f'originals-{i:02d}.zip'
  with zipfile.ZipFile(fp,'w') as z:
   for e,b in evidence:zwrite(z,e['archive_member'],b)
   for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
  with zipfile.ZipFile(fp) as z:
   assert z.testzip() is None
   for e,b in evidence:assert sha(z.read(e['archive_member']))==e['sha256']
   for r,b in part:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
 good=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];d=[r for r in good if r['series']=='detail']
 summary=dict(scope='国土交通省 かわまちづくり 全国MAP',original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),region_pages_saved=sum(r['series']=='region' for r in good),indexed_unique_detail_urls=len(details),details_saved=len(d),detail_region_counts=dict(collections.Counter(r['region'] for r in d)),registration_page_reported_count=next((r.get('reported_registration_count') for r in good if r['series']=='registration'),None),latest_notice_reported_total=next((r.get('reported_total_registrations') for r in good if r['resource_url'].endswith('000312.html')),None),detail_coordinates_present=sum(bool(r['coordinate_pairs']) for r in d),coordinate_pair_occurrences=sum(len(r['coordinate_pairs']) for r in d),deferred_document_urls=len(held))
 for k in ('location_or_water_system_label','access_label','coordinate_label','experience_label','contact_label'):summary['detail_'+k+'_count']=sum(r.get(k,False) for r in d)
 with zipfile.ZipFile(m/(name+'_records.zip'),'w') as z:zwrite(z,name+'_records.json',json.dumps(dict(summary=summary,resources=records+list(held.values())),ensure_ascii=False,indent=2).encode())
 write(m/(name+'.json'),summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

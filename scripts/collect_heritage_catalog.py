"""Preserve the public Japan Heritage cultural-property result pages, not photographs.
Resumable staging, moderate request pacing, stop on explicit denial/rate limit.
Raw HTML bytes and original IDs are verified. Run from repository root.
"""
import collections,concurrent.futures as cf,hashlib,json,math,pathlib,re,threading,time,urllib.error as ue,urllib.parse as up,urllib.request as ur,urllib.robotparser as rp,zipfile
from lxml import html
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
from collect_water_heritage import rec,CULTURE,T,POLS
MD=pathlib.Path('data/manifests');TARGET=pathlib.Path('data/archives/heritage_catalog')
STAGE=pathlib.Path('data/staging/heritage_catalog')
UA='HERMES-Tourism-Data/0.3'
POL=POLS['heritage'];ANNEX='https://www.mext.go.jp/b_menu/1366610.htm'
lock=threading.Lock();next_request=0.;stop=threading.Event()
def sha(b):return hashlib.sha256(b).hexdigest()
def fetch(url,paced=True):
    global next_request
    if stop.is_set():raise RuntimeError('collection stopped by source')
    if not url.startswith('https://'):raise ValueError('HTTPS required')
    if paced:
        with lock:
            delay=max(0,next_request-time.monotonic());next_request=max(time.monotonic(),next_request)+0.55
        if delay:time.sleep(delay)
    if stop.is_set():raise RuntimeError('collection stopped by source')
    try:
        with ur.urlopen(ur.Request(url,headers={'User-Agent':UA}),timeout=25) as r:
            if not r.url.startswith('https://'):raise ValueError('non-HTTPS redirect')
            b=r.read(3_000_001)
            if len(b)>3_000_000:raise ValueError('response size limit')
            return b,r.url
    except ue.HTTPError as e:
        if e.code in (401,403,429) and paced:stop.set()
        raise
def parse(b,i):
    t=html.fromstring(b);s=' '.join(t.text_content().split())
    if re.search('無断転載|転載禁止|商用利用不可|写真提供|写真：',s):raise PermissionError('possible rights exception')
    if re.search(rb'data:image/',b,re.I):raise PermissionError('inline image')
    m=re.search(r'([\d,]+)\s*[-–]\s*([\d,]+)\s*/\s*([\d,]+)件',s)
    if not m:raise ValueError('result count missing')
    start,end,total=map(lambda x:int(x.replace(',','')),m.groups())
    if start!=(i-1)*10+1 or end!=min(i*10,total):raise ValueError('pagination mismatch')
    ids=sorted({up.urlsplit(a.get('href')).path for a in t.xpath('//a[@href]') if re.search(r'/ja/culturalproperties/result/\d+/?$',a.get('href'))})
    if len(ids)!=end-start+1:raise ValueError('ID count does not match displayed page')
    return dict(source_reported_total=total,result_start=start,result_end=end,catalog_item_ids=ids,catalog_items=len(ids),asset_policy='Raw public result HTML only; linked photos and detail pages excluded.')
def acquire(i,expected):
    r=rec('heritage','日本遺産 構成文化財検索 '+str(i)+'ページ',CULTURE+'?page='+str(i),'HTML',CULTURE,list_type='culture',page_number=i)
    f=STAGE/f'{i:04}.html';m=STAGE/f'{i:04}.json'
    if f.exists() and m.exists():
        try:
            b=f.read_bytes();old=json.loads(m.read_text())
            if sha(b)==old['sha256'] and parse(b,i)['source_reported_total']==expected:return old
        except Exception:pass
    for retry in range(2):
        try:
            b,u=fetch(r['resource_url']);extra=parse(b,i)
            if extra['source_reported_total']!=expected:stop.set();raise RuntimeError('source total changed during collection')
            r.update(status='downloaded',resolved_url=u,retrieved_at=now(),bytes=len(b),sha256=sha(b),**extra)
            f.write_bytes(b);json_write(m,r)
            print('OK',i,len(b),extra['catalog_items'],flush=True);return r
        except PermissionError as e:
            r.update(status='license_review',error=str(e));print('HOLD',i,str(e),flush=True);return r
        except Exception as e:
            if retry==0 and not stop.is_set() and (isinstance(e,(TimeoutError,ue.URLError)) and not isinstance(e,ue.HTTPError) or isinstance(e,ue.HTTPError) and 500<=e.code<600):
                time.sleep(4);continue
            r.update(status='failed',error=str(e));print('FAIL',i,str(e),flush=True);return r
def main():
    if (MD/'heritage_catalog.json').exists():raise RuntimeError('Stage already finalized')
    STAGE.mkdir(parents=True,exist_ok=True);TARGET.mkdir(parents=True,exist_ok=True)
    # Existing 20 pages and their IDs are the baseline, not re-downloaded.
    with zipfile.ZipFile(MD/'water_heritage_records.zip') as z:d=json.loads(z.read('water_heritage_records.json'))
    prior=[r for r in d['resources'] if r.get('list_type')=='culture' and r['status']=='downloaded']
    prior_pages={r['page_number'] for r in prior}
    policy,_=fetch(POL,False);mext,_=fetch(T,False);annex,_=fetch(ANNEX,False)
    ptext=html.fromstring(policy).text_content();mtext=html.fromstring(mext).text_content()
    assert '文部科学省ウェブサイト利用規約' in ptext and '商用利用も可能' in mtext
    robot_status='unavailable'
    try:
        robot,_=fetch('https://japan-heritage.bunka.go.jp/robots.txt',False)
        parser=rp.RobotFileParser();parser.parse(robot.decode('utf-8','replace').splitlines())
        robot_status='retrieved';assert parser.can_fetch(UA,CULTURE+'?page=21'),'robots excludes result path'
    except ue.HTTPError as e:
        robot_status='HTTP '+str(e.code)+'; no robots instructions retrieved; do not circumvent content-level denial'
    b,u=fetch(CULTURE+'?page=1');expected=parse(b,1)['source_reported_total']
    if any(r.get('source_reported_total')!=expected for r in prior):raise RuntimeError('source count changed since baseline')
    first=math.ceil(expected/10);todo=[i for i in range(1,first+1) if i not in prior_pages]
    print('CANDIDATES',len(todo),'TOTAL',expected,'PAGES',first,'ROBOTS',robot_status,flush=True)
    with cf.ThreadPoolExecutor(max_workers=4) as ex:out=list(ex.map(lambda i:acquire(i,expected),todo))
    ok=[r for r in out if r['status']=='downloaded']
    # Mark verified old and new page IDs to detect omissions/drift.
    counts=collections.Counter(id for r in prior+ok for id in r['catalog_item_ids'])
    duplicates=sorted(k for k,v in counts.items() if v>1);done_pages=prior_pages|{r['page_number'] for r in ok}
    for k in range(0,len(ok),48):
        part=ok[k:k+48];a=TARGET/f'catalog-{k//48+1:02}.zip'
        with zipfile.ZipFile(a,'w') as z:
            stable_write(z,'evidence/policy.html',policy);stable_write(z,'evidence/mext-policy.html',mext);stable_write(z,'evidence/mext-annex.html',annex)
            for r in part:
                member=f"originals/page-{r['page_number']:04}.html";b=(STAGE/f"{r['page_number']:04}.html").read_bytes()
                assert sha(b)==r['sha256'];stable_write(z,member,b)
                r.update(archive=a.as_posix(),archive_member=member,policy_sha256=sha(policy),policy_archive_member='evidence/policy.html')
        with zipfile.ZipFile(a) as z:
            assert not z.testzip()
            for r in part:assert sha(z.read(r['archive_member']))==r['sha256']
    complete=len(done_pages)==first and len(counts)==expected and not duplicates
    info=dict(retrieved_at=now(),scope='Public official Japan Heritage cultural-property catalog result pages. No detail pages, photos, or normalization; many entries are intangible objects and not visitable sites.',original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=0,new_catalog_items=len({id for r in ok for id in r['catalog_item_ids']}),prior_catalog_items=len({id for r in prior for id in r['catalog_item_ids']}),unique_catalog_items=len(counts),source_reported_total=expected,expected_pages=first,new_pages=len(ok),total_verified_pages=len(done_pages),missing_pages=sorted(set(range(1,first+1))-done_pages),duplicate_ids=duplicates,complete=complete,robots_status=robot_status,status_counts=dict(collections.Counter(r['status'] for r in out)),resources=out)
    raw=json.dumps(info,ensure_ascii=False,indent=2).encode();p=MD/'heritage_catalog_records.zip'
    with zipfile.ZipFile(p,'w') as z:stable_write(z,'heritage_catalog_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=p.as_posix(),records_member='heritage_catalog_records.json',records_sha256=sha(raw),record_count=len(out))
    json_write(MD/'heritage_catalog.json',summary);cp=MD/'coverage.json';c=json.loads(cp.read_text())
    for k in ('original_files','original_bytes','csv_rows'):
        key='heritage_catalog_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    c['heritage_catalog_unique_items']=summary['unique_catalog_items'];c['heritage_catalog_verified_pages']=summary['total_verified_pages'];c['heritage_catalog_complete']=complete
    json_write(cp,c);print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()

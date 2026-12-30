"""Archive official MAFF agricultural heritage index and linked regional HTML.
No photographs, documents, video, third-party pages or embedded media.
"""
import argparse,collections,concurrent.futures as cf,json,pathlib,re,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_tagengo_details import RateLimiter
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
BASE='https://www.maff.go.jp/j/nousin/kantai/'
INDEX=BASE+'giahs_3.html';POL='https://www.maff.go.jp/j/use/link.html'
PAT=re.compile(re.escape(BASE)+r'giahs_3_[a-z0-9]+\.html\Z')
RIGHTS=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|資料提供|出典\s*[:：]|撮影\s*[:：]|写真\s*[:：]|写真協力|第三者の著作権|許諾を得|コピーライト[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©',re.I)
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def get(u,p,lim):
    if not p.exists():
        for n in range(2):
            lim.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=30) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response '+f.url)
                    b=f.read(3_000_001)
                    if not b or len(b)>3_000_000:raise ValueError('empty/oversize response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code in (403,429):lim.stop.set();raise
                if e.code in (500,502,503,504) and not n:lim.pause(7);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if not n:lim.pause(4);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip();main=h.xpath('//*[@id="main_content"]')
    if not title or '農林水産省' not in title or len(main)!=1:raise ValueError('unexpected title or main section')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    # Standard ministry footer only, not third-party notices.
    s=re.sub(r'Copyright\s*©?\s*(?:Ministry of Agriculture, Forestry and Fisheries(?:, Japan)?|農林水産省)[.,\s]*(?:All rights reserved\.?)?', '',s,flags=re.I)
    if m:=RIGHTS.search(s):raise PermissionError('individual rights/photo attribution signal: '+m[0])
    out=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if r['series']=='regional_detail':
        t=text(main[0])
        if '農林水産業システム名' not in t or ('世界農業遺産認定' not in t and '日本農業遺産認定' not in t):raise ValueError('regional heritage description missing')
        out.update(heritage_system_name_present=True,world_designation='世界農業遺産認定' in t,national_designation='日本農業遺産認定' in t)
    else:
        if '農業遺産' not in title:raise ValueError('heritage index missing')
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=p.parse_args();root=a.root
    cache=root/'.agri-heritage-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';sf=m/'agri_heritage.json'
    if sf.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(.8);pb,pt=get(POL,cache/'policy.html',lim);ps=text(doc(pb))
    if '公共データ利用規約' not in ps or '権利表記の記載がない限り' not in ps:raise ValueError('policy missing or changed')
    ev=dict(url=POL,sha256=sha(pb),bytes=len(pb),retrieved_at=pt,archive_member='evidence/policy.html')
    ib,it=get(INDEX,cache/'index.html',lim);main=doc(ib).xpath('//*[@id="main_content"]')[0];details={}
    for a in main.xpath('.//a[@href]'):
        u=urljoin(INDEX,a.get('href'));label=text(a)
        if label and PAT.fullmatch(u):details[u]=dict(series='regional_detail',resource_url=u,cache_key=u.rsplit('/',1)[-1],index_label=label,source_index=INDEX)
    if len(details)!=31:raise ValueError('regional index changed; review')
    plans=[dict(series=k,resource_url=u,cache_key=k+'.html') for k,u in [('index',INDEX),('top',BASE+'index.html'),('world',BASE+'giahs_1_1.html'),('national',BASE+'giahs_1_2.html')]]+list(details.values())
    old=prior_hashes([root]);records=[];saved=[];held={}
    def one(r):
        r=dict(r);r.update(publisher='農林水産省',format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=POL,evidence=[ev],attribution=f'出典：農林水産省「世界農業遺産・日本農業遺産」（{r["resource_url"]}）');b=None
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],lim);r.update(bytes=len(b),sha256=sha(b),retrieved_at=t);r.update(validate(b,r));return r,b,True
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
        return r,b,False
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        for r,b,ok in pool.map(one,plans):
            records.append(r)
            if ok:
                if r['sha256'] in old:r['status']='prior_exact_bytes'
                else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
            if b:
                for a in doc(b).xpath('//*[@id="main_content"]//a[@href]'):
                    u=urljoin(r['resource_url'],a.get('href'))
                    if u.startswith(BASE) and u.lower().endswith('.pdf'):held[u]=dict(resource_url=u,source_index=r['resource_url'],index_label=text(a),status='scope_deferred',reason='画像混在・個別権利確認待ち。原本未取得')
            print(r['series'],r.get('index_label',''),r['status'],r.get('reason',''),flush=True)
    plan=dict(scope='農林水産省 世界農業遺産・日本農業遺産',index_url=INDEX,index_sha256=sha(ib),index_retrieved_at=it,policy=ev,resources=plans,held_candidates=list(held.values()))
    write(root/'catalog/agri_heritage_sources.json',plan)
    if saved:
        target=root/'data/archives/agri_heritage';target.mkdir(parents=True,exist_ok=True);fp=target/'originals-01.zip'
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,ev['archive_member'],pb)
            for r,b in saved:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip() and sha(z.read(ev['archive_member']))==ev['sha256']
            for r,b in saved:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
    ok=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];regs=[r for r in ok if r['series']=='regional_detail']
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,status_counts=dict(collections.Counter(r['status'] for r in records)),indexed_regional_detail_urls=len(details),regional_details_saved=len(regs),regional_world_designation_fields=sum(r.get('world_designation',False) for r in regs),regional_national_designation_fields=sum(r.get('national_designation',False) for r in regs),overview_pages_saved=sum(r['series']!='regional_detail' for r in ok),deferred_pdf_urls=len(held))
    with zipfile.ZipFile(m/'agri_heritage_records.zip','w') as z:zwrite(z,'agri_heritage_records.json',json.dumps(dict(summary=summary,resources=records+list(held.values())),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

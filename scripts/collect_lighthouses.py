"""Archive Coast Guard official lighthouse historical/design and card-location lists.
HTML only; do not retrieve QR codes, card images, panoramic photos, external links,
or pages with potentially personal mobile numbers/individual restrictions.
"""
import argparse,collections,concurrent.futures as cf,json,pathlib,re,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
BASE='https://www.kaiho.mlit.go.jp/soshiki/koutsuu/'
POL='https://www.kaiho.mlit.go.jp/questions/post-1.html'
INDEX=BASE+'toudai/index.html'
RIGHTS=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|資料提供|出典\s*[:：]|撮影\s*[:：]|写真協力|第三者の著作権|許諾を得|コピーライト[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©',re.I)
MOBILE=re.compile(r'(?<!\d)0[789]0[\s-]?\d{4}[\s-]?\d{4}(?!\d)')
def doc(b):return html.fromstring(b)
def text(h):return ' '.join(h.text_content().split())
def get(u,p,lim):
    if not p.exists():
        for n in range(2):
            lim.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.9'}),timeout=25) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response '+f.url)
                    b=f.read(3_000_001)
                    if not b or len(b)>3_000_000:raise ValueError('empty/oversize response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code in (403,429):lim.stop.set();raise
                if e.code in (500,502,503,504) and not n:lim.pause(5);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if not n:lim.pause(4);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def plan(k,u,s):return dict(series=s,resource_url=u,cache_key=k+'.html')
def table_rows(h):
    return [[text(c) for c in tr.xpath('./td|./th')] for tr in h.xpath('//table//tr') if tr.xpath('./td')]
def validate(b,r):
    h=doc(b);s=text(h);title=' '.join(h.xpath('//title/text()')).strip()
    if '海上保安庁' not in title:raise ValueError('unexpected page')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    if m:=RIGHTS.search(s):raise PermissionError('specific source rights/credit signal: '+m[0])
    if MOBILE.search(s):raise PermissionError('possible personal mobile contact; hold for review')
    out=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    series=r['series']
    if series in ('meiji','meiji_legacy','design','visitable'):
        rows=table_rows(h)
        if not rows or not any(x in ''.join(rows[0]).replace(' ','') for x in ('標識名','施設名')):raise ValueError('list header absent')
        rows=[c for c in rows[1:] if c and any(re.search(r'灯台|灯標|照射灯|導灯|灯浮標',x) for x in c[:2])]
        if not rows:raise ValueError('missing lighthouse list rows')
        out['list_rows']=len(rows)
    elif series=='card_location':
        rows=table_rows(h);found=[]
        if not rows or '灯台名' not in rows[0]:raise ValueError('card header absent')
        rows=rows[1:]
        for c in rows:
            if len(c)<3:continue
            for j in range(min(2,len(c))):
                if re.search(r'(?:灯台|灯標|灯浮標|標識)[（(]',c[j]) and len(c)>j+2:
                    found.append((c[j],bool(c[j+1]),bool(c[j+2])));break
        # A few source names use no ruby punctuation. Audit unmatched data-like rows in the manifest.
        out.update(card_location_rows=len(found),card_address_fields=sum(x[1] for x in found),card_qr_location_fields=sum(x[2] for x in found),card_location_names=[x[0] for x in found],card_table_data_rows=len([c for c in rows if len(c)>=3 and any('灯台' in x or '灯標' in x for x in c[:2])]))
        if not found:raise ValueError('card addresses missing')
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=p.parse_args();root=a.root;cache=root/'.lighthouse-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';sf=m/'lighthouses.json'
    if sf.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(.8);pb,pt=get(POL,cache/'policy.html',lim);ps=text(doc(pb))
    if '公共データ利用規約' not in ps or '権利表記の記載がない限り' not in ps:raise ValueError('policy missing')
    ev=dict(url=POL,retrieved_at=pt,sha256=sha(pb),bytes=len(pb),archive_member='evidence/policy.html')
    ib,it=get(INDEX,cache/'index.html',lim);cardu=BASE+'toudai/card/info.html';cardb,ct=get(cardu,cache/'card-info.html',lim)
    cardlinks={urljoin(cardu,a.get('href')) for a in doc(cardb).xpath('//a[@href]') if re.fullmatch(re.escape(BASE)+r'toudai/card/map\d{2}\.html',urljoin(cardu,a.get('href')))}
    assert cardlinks=={BASE+f'toudai/card/map{i:02d}.html' for i in range(1,7)}
    plans=[plan('index',INDEX,'index'),plan('visit',BASE+'toudai/kengaku.html','visitable'),plan('meiji',BASE+'toudai/meiji/top.html','meiji'),plan('legacy',BASE+'top.html','meiji_legacy'),plan('design',BASE+'design-top.html','design'),plan('card-info',cardu,'card_info'),plan('onetap',BASE+'toudai/onetapview.html','panorama_index'),plan('anniversary',BASE+'lighthouse-anniversary.html','anniversary')]+[plan(u.rsplit('/',1)[-1][:-5],u,'card_location') for u in sorted(cardlinks)]
    legacy,_=get(BASE+'top.html',cache/'legacy.html',lim)
    for a in doc(legacy).xpath('//table//a[@href]'):
        u=urljoin(BASE+'top.html',a.get('href'))
        if u.startswith(BASE+'toudai/meiji/') and u.endswith('.html') and u!=BASE+'toudai/meiji/top.html':
            key='yakushima' if 'yakushima' in u else 'himeshima' if 'himeshima' in u else u.rsplit('/',1)[-1][:-5]
            plans.append(plan(key,u,'meiji_detail'))
    plans=list({r['resource_url']:r for r in plans}.values());old=prior_hashes([root]);saved=[];records=[];held={}
    def one(r):
        r=dict(r);r.update(publisher='海上保安庁',format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=POL,evidence=[ev],attribution=f'出典：海上保安庁「灯台」（{r["resource_url"]}）');b=None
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
                for a in doc(b).xpath('//a[@href]'):
                    u=urljoin(r['resource_url'],a.get('href'))
                    if u.startswith('https://www.kaiho.mlit.go.jp/') and u.lower().endswith('.pdf'):held[u]=dict(resource_url=u,source_index=r['resource_url'],index_label=text(a),status='scope_deferred',reason='image/individual rights review, not retrieved')
            print(r['series'],r['status'],r.get('list_rows',r.get('card_location_rows','')),r.get('reason',''),flush=True)
    write(root/'catalog/lighthouses_sources.json',dict(scope='海上保安庁 灯台公式一覧・灯台カード配布場所',index_url=INDEX,index_sha256=sha(ib),index_retrieved_at=it,card_index_url=cardu,card_index_sha256=sha(cardb),card_index_retrieved_at=ct,policy=ev,resources=plans,held_candidates=list(held.values())))
    target=root/'data/archives/lighthouses';target.mkdir(parents=True,exist_ok=True);fp=target/'originals-01.zip'
    if saved:
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,ev['archive_member'],pb)
            for r,b in saved:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip() and sha(z.read(ev['archive_member']))==ev['sha256']
            for r,b in saved:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
    ok=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];cards=[r for r in ok if r['series']=='card_location']
    summary=dict(scope='海上保安庁 灯台公式一覧・灯台カード配布場所',original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=1 if saved else 0,status_counts=dict(collections.Counter(r['status'] for r in records)),meiji_listings=sum(r.get('list_rows',0) for r in ok if r['series']=='meiji'),legacy_meiji_listings=sum(r.get('list_rows',0) for r in ok if r['series']=='meiji_legacy'),design_listings=sum(r.get('list_rows',0) for r in ok if r['series']=='design'),visitable_listings_saved=sum(r.get('list_rows',0) for r in ok if r['series']=='visitable'),card_location_pages=len(cards),card_location_rows=sum(r['card_location_rows'] for r in cards),card_table_data_rows=sum(r['card_table_data_rows'] for r in cards),card_unique_names=len({n for r in cards for n in r['card_location_names']}),card_address_fields=sum(r['card_address_fields'] for r in cards),card_qr_location_fields=sum(r['card_qr_location_fields'] for r in cards),meiji_detail_pages=sum(r['series']=='meiji_detail' for r in ok),deferred_pdf_urls=len(held))
    with zipfile.ZipFile(m/'lighthouses_records.zip','w') as z:zwrite(z,'lighthouses_records.json',json.dumps(dict(summary=summary,resources=records+list(held.values())),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

"""Archive official water-source forest and water-town HTML with source-specific policy checks.
No linked photographs, PDF, map or video files are retrieved. Historical pages are not current visitor information.
Run --series forest or --series water, separately, from the repository root.
"""
import argparse, collections, concurrent.futures as cf, json, pathlib, re, urllib.error, urllib.request, zipfile
from urllib.parse import urljoin
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter

FOREST='https://www.rinya.maff.go.jp/j/suigen/hyakusen/'
WATER='https://www.mlit.go.jp/tochimizushigen/mizsei/mizusato/'
SETTINGS={
    'forest':dict(name='water_source_forests',label='林野庁 水源の森百選',publisher='林野庁',index=FOREST+'index.html',policy='https://www.maff.go.jp/j/use/link.html',encoding='utf-8',interval=.8),
    'water':dict(name='water_towns',label='国土交通省 水の郷百選',publisher='国土交通省',index=WATER+'shichoson/ichiran.htm',policy='https://www.mlit.go.jp/link.html',encoding='cp932',interval=1.15),
}
RIGHTS=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真\s*[:：]|資料提供|情報提供\s*[:：]|出典\s*[:：]|撮影\s*[:：]|写真協力|第三者の著作権|許諾を得|コピーライト[:：]|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by|©|Copyright',re.I)
MOBILE=re.compile(r'(?<!\d)0[789]0[\s-]?\d{4}[\s-]?\d{4}(?!\d)')
def doc(b,enc):return html.fromstring(b,parser=html.HTMLParser(encoding=enc))
def text(h):return ' '.join(h.text_content().split())
def get(u,p,lim):
    if not p.exists():
        for n in range(2):
            lim.wait()
            try:
                with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/1.0'}),timeout=25) as f:
                    if f.url!=u or 'html' not in f.headers.get('Content-Type','').lower():raise ValueError('unexpected response '+f.url)
                    b=f.read(3_000_001)
                    if not b or len(b)>3_000_000:raise ValueError('empty or oversize response')
                p.write_bytes(b);break
            except urllib.error.HTTPError as e:
                if e.code in (403,429):lim.stop.set();raise
                if e.code in (500,502,503,504) and not n:lim.pause(7);continue
                raise
            except (TimeoutError,urllib.error.URLError):
                if not n:lim.pause(4);continue
                raise
    return p.read_bytes(),stamp(p.stat().st_mtime)

def forest_plan(b):
    h=doc(b,'utf-8');found={}
    for a in h.xpath('//a[@href]'):
        u=urljoin(FOREST,a.get('href'));m=re.fullmatch(r'(\d+)\s+(.+)',text(a))
        if m and re.fullmatch(re.escape(FOREST)+r'indivisual/\d+(?:_\d+)?\.html',u):
            i=int(m[1]);assert i not in found;tr=a.xpath('ancestor::tr[1]');pref=text(tr[0].xpath('./td|./th')[0]) if tr else ''
            found[i]=dict(series='detail',resource_url=u,cache_key=f'forest-{i:03}.html',index_id=i,index_label=m[2],index_prefecture=pref)
    assert set(found)==set(range(1,101)) and len({r['resource_url'] for r in found.values()})==100
    return list(found.values())
def water_plan(b):
    h=doc(b,'cp932');found={}
    for a in h.xpath('//a[@href]'):
        u=urljoin(WATER+'shichoson/ichiran.htm',a.get('href'))
        if not re.fullmatch(re.escape(WATER)+r'shichoson/[a-z]+/[^/]+\.htm',u):continue
        label=text(a);found.setdefault(u,[]).append(label)
    assert len(found)==107
    return [dict(series='detail',resource_url=u,cache_key='water-'+u.split('/')[-2]+'-'+u.split('/')[-1]+'l',index_labels=labels) for u,labels in found.items()]
def validate(b,r,kind):
    conf=SETTINGS[kind];h=doc(b,conf['encoding']);s=text(h);title=' '.join(h.xpath('//title/text()')).strip()
    if not title or re.search(r'404|Not Found|ページが見つかりません|Access Denied',title,re.I):raise ValueError('invalid title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    s2=' '.join([s,*h.xpath('//img/@alt'),*h.xpath('//img/@title')])
    s2=re.sub(r'Copyright\s*©?\s*[:：]?\s*Ministry of Agriculture, Forestry and Fisheries(?:[,.\s]*All Rights Reserved\.?)?','',s2,flags=re.I)
    if m:=RIGHTS.search(s2):raise PermissionError('rights/credit notice: '+m[0])
    if MOBILE.search(s):raise PermissionError('possible personal mobile contact')
    out=dict(page_title=title,original_response_unmodified=True,linked_assets_not_copied=True)
    if kind=='forest':
        if '林野庁' not in title:raise ValueError('unexpected publisher title')
        if r['series']=='detail':
            m=re.match(r'(\d+)\s+',title)
            if not m or int(m[1])!=r['index_id'] or '所在地' not in s or '水源' not in s:raise ValueError('incorrect forest ID or missing details')
            links=h.xpath('//a[@href]/@href')
            out.update(location_label=True,access_label='アクセス' in s,forest_condition_label='森林の状況' in s,water_condition_label='水源の状況' in s,region_overview_label='地域の概況' in s,map_link=any(re.search(r'(?:maps\.app\.goo\.gl|maps\.google\.|google\.[^/]+/maps|goo\.gl/maps)',x,re.I) for x in links))
    else:
        if r['series']=='detail':
            back={urljoin(r['resource_url'],a.get('href')) for a in h.xpath('//a[@href]')}
            if conf['index'] not in back or len(s)<250:raise ValueError('missing water-town detail or backlink')
            out.update(sightseeing_label=bool(re.search(r'(?:まち|町|街)のみどころ|見どころ|見所',s)),festival_label=bool(re.search(r'祭り|祭典|祭礼|イベント',s)),specialty_label='特産品' in s,access_label='アクセス' in s,contact_label=bool(re.search(r'問い合わせ|問合せ|問い合せ',s)))
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--series',choices=SETTINGS,required=True);ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=ap.parse_args();k=a.series;root=a.root;c=SETTINGS[k];name=c['name'];cache=root/'.water-sites-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';sf=m/(name+'.json')
    if sf.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(c['interval'])
    pb,pt=get(c['policy'],cache/(k+'-policy.html'),lim);ps=text(doc(pb,'utf-8'))
    if '公共データ利用規約' not in ps or ('第三者' not in ps and '権利' not in ps):raise ValueError('policy unavailable')
    ev=dict(url=c['policy'],retrieved_at=pt,sha256=sha(pb),bytes=len(pb),archive_member='evidence/policy.html');evidence=[(ev,pb)]
    if k=='water':
        au='https://www.mlit.go.jp/page/kanbo01_hy_003657.html';ab,at=get(au,cache/'water-annex.html',lim);ats=text(doc(ab,'utf-8'))
        if '著作権' not in ats and '利用' not in ats:raise ValueError('policy annex unavailable')
        evidence.append((dict(url=au,retrieved_at=at,sha256=sha(ab),bytes=len(ab),archive_member='evidence/annex.html'),ab))
    ib,it=get(c['index'],cache/(k+'-index.html'),lim);plans=[dict(series='index',resource_url=c['index'],cache_key=k+'-index.html')]+(forest_plan(ib) if k=='forest' else water_plan(ib))
    if k=='water':
        top=WATER+'index.htm';tb,_=get(top,cache/'water-top.html',lim);th=doc(tb,'cp932')
        assert c['index'] in {urljoin(top,a.get('href')) for a in th.xpath('//a[@href]')}
        plans.insert(0,dict(series='top',resource_url=top,cache_key='water-top.html'))
        for a0 in th.xpath('//a[@href]'):
            u=urljoin(top,a0.get('href'))
            if re.fullmatch(re.escape(WATER)+r'files/(?:abt100sen|bunka|nintei)\.html',u):plans.append(dict(series='program',resource_url=u,cache_key='water-'+u.rsplit('/',1)[-1]))
    old=prior_hashes([root]);records=[];saved=[];held={}
    def one(r):
        r=dict(r);r.update(publisher=c['publisher'],format='HTML',license_id='公共データ利用規約（第1.0版）',license_url=c['policy'],evidence=[x[0] for x in evidence],attribution=f'出典：{c["label"]}（{r["resource_url"]}）');b=None
        try:
            b,t=get(r['resource_url'],cache/r['cache_key'],lim);r.update(bytes=len(b),sha256=sha(b),retrieved_at=t);r.update(validate(b,r,k));return r,b,True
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
                for a0 in doc(b,c['encoding']).xpath('//a[@href]'):
                    u=urljoin(r['resource_url'],a0.get('href'))
                    if u.startswith((FOREST,WATER)) and u.lower().endswith(('.pdf','.zip','.xlsx','.docx')):
                        held[u]=dict(resource_url=u,source_index=r['resource_url'],index_label=text(a0),status='scope_deferred',reason='image/individual rights review; not fetched')
            print(len(records),k,r['series'],r.get('index_id',r.get('index_labels','')),r['status'],r.get('reason',''),flush=True)
    plan=dict(scope=c['label'],index_url=c['index'],index_sha256=sha(ib),index_retrieved_at=it,policy=[x[0] for x in evidence],resources=plans,held_candidates=list(held.values()));write(root/'catalog'/(name+'_sources.json'),plan)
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
            assert not z.testzip()
            for e,b in evidence:assert sha(z.read(e['archive_member']))==e['sha256']
            for r,b in part:assert z.read(r['archive_member'])==b and sha(b)==r['sha256']
    good=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes') and r['series']=='detail']
    summary=dict(scope=c['label'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),indexed_detail_urls=sum(r['series']=='detail' for r in plans),detail_urls_saved=len(good),deferred_document_urls=len(held))
    for key in ('location_label','access_label','forest_condition_label','water_condition_label','region_overview_label','map_link','sightseeing_label','festival_label','specialty_label','contact_label'):
        if any(key in r for r in good):summary['detail_'+key+'_count']=sum(r.get(key,False) for r in good)
    with zipfile.ZipFile(m/(name+'_records.zip'),'w') as z:zwrite(z,name+'_records.json',json.dumps(dict(summary=summary,resources=records+list(held.values())),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

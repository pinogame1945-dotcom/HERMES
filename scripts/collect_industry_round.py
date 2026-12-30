"""Archive official industrial-tourism source documents. Source plan is immutable for this round.
Use --cache DIRECTORY for verified downloads, otherwise retrieve the official URLs.
Run from repository root. Requires lxml. No linked image, brochure or map downloads.
"""
import argparse, collections, concurrent.futures, csv, datetime as dt, hashlib, io, json, pathlib, re, urllib.request, zipfile
from lxml import html
def sha(b):return hashlib.sha256(b).hexdigest()
def stamp(t=None):return dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat() if t is not None else dt.datetime.now(dt.timezone.utc).isoformat()
def write_json(path,val):path.write_text(json.dumps(val,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def stable(z,name,b):
    i=zipfile.ZipInfo(name,(2026,12,30,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;z.writestr(i,b)
def text(el):return ' '.join(el.text_content().split())
def previous(root):
    hashes=set()
    for p in sorted((root/'data/manifests').glob('*')):
        try:
            if p.suffix=='.json':d=json.loads(p.read_bytes())
            elif p.name.endswith('_records.zip'):
                with zipfile.ZipFile(p) as z:d=json.loads(z.read(z.namelist()[0]))
            else:continue
            for k in ('resources','records','files','members'):
                for r in d.get(k,[]):
                    if isinstance(r,dict) and r.get('sha256') and r.get('status') not in ('failed','license_review','scope_deferred','candidate','excluded'):
                        hashes.add(r['sha256'])
        except (ValueError,OSError,KeyError,TypeError):continue
    return hashes
def get(r,cache,urlkey='resource_url'):
    u=r[urlkey]
    if not u.startswith('https://'):raise ValueError('HTTPS only')
    if cache:
        p=cache/r['cache_key'];b=p.read_bytes();return b,u,stamp(p.stat().st_mtime)
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.3'}),timeout=30) as f:
        b=f.read(12_000_001)
        if len(b)>12_000_000 or not f.url.startswith('https://'):raise ValueError('size or redirect')
        return b,f.url,stamp()
def csv_meta(b,header_lines):
    for enc in ['utf-8-sig','cp932','utf-16']:
        try:
            rows=[r for r in csv.reader(io.StringIO(b.decode(enc))) if any(v.strip() for v in r)]
            if len(rows)<header_lines:continue
            # Mie has an additional title row before the column headings.
            return {'encoding':enc,'rows':max(0,len(rows)-header_lines),'header_lines':header_lines}
        except (UnicodeError,csv.Error):pass
    raise ValueError('unreadable CSV')
def farm_count(t,r):
    tables=t.xpath('//table')
    if r['region']=='中国四国':
        # Numbered regional list rows only; skip the unrelated guidebook table.
        count=0
        for table in tables:
            tr=table.xpath('.//tr')
            if tr and re.search(r'県\s*[（(]\d+地区[）)]',text(tr[0])):
                count+=sum(bool(re.fullmatch(r'\d+',text(x.xpath('./td|./th')[0]))) for x in tr if x.xpath('./td|./th'))
        return count
    if r['region']=='近畿':
        return sum(len(x.xpath('.//tr'))-1 for x in tables if '事業実施主体' in text(x.xpath('.//tr')[0]))
    return sum(len(x.xpath('.//tr'))-1 for x in tables if x.xpath('.//tr') and ('番号' in text(x.xpath('.//tr')[0])) and ('協議会' in text(x.xpath('.//tr')[0]) or '事業実施主体' in text(x.xpath('.//tr')[0]) or '団体名' in text(x.xpath('.//tr')[0])))
def collect(r,cache,policies):
    rr=dict(r)
    if 'status' in r:return rr,None
    try:
        src=r['source'];p,pb=policies[src]
        b,u,time=get(r,cache);extra={}
        if r['format']=='HTML':
            h=html.fromstring(b);title=' '.join(h.xpath('//title/text()'));s=text(h)
            if not title or '404' in title or 'ページが見つかりません' in title:raise ValueError('unexpected HTML')
            if re.search('無断転載|転載禁止|商用利用不可|写真提供|写真：|写真:',s):raise PermissionError('specific third-party / restriction signal')
            if h.xpath('//img[starts-with(@src,"data:")]') or re.search(rb'data:image/',b,re.I):raise PermissionError('embedded image')
            extra={'page_title':title,'asset_policy':'HTML response only; linked images, PDFs, maps, styles and third-party assets not copied.'}
            if r['series']=='agriculture_gi_detail':
                m=re.search(r'第\s*(\d+)\s*号',title)
                if not m or int(m[1])!=r['registration_number']:raise ValueError('registration mismatch')
            if r['series']=='agriculture_gi_index':
                items={int(x) for x in re.findall(r'第\s*(\d+)\s*号',s)}
                extra['registration_index_ids']=sorted(items)
            if r['series']=='farmstay_region_list':extra['catalog_rows']=farm_count(h,r)
            if r['cache_key']=='ntajp.html':
                rows=h.xpath('//table')[0].xpath('.//tr')
                extra['liquor_gi_designations']=len(rows)-1
                extra['liquor_gi_distinct_names']=sum(len(x.xpath('./td'))>=5 for x in rows[1:]) # counted labels separately below
            if r['series']=='brewery_company_list':
                extra['company_table_data_rows']=sum(len(t.xpath('.//tr'))-1 for t in h.xpath('//table') if t.xpath('.//tr'))
        elif r['format']=='CSV':
            if b.lstrip().startswith(b'<'):raise ValueError('HTML response instead of CSV')
            extra=csv_meta(b,r.get('header_lines',1))
        else:raise ValueError('unsupported format')
        if src.startswith('bodik_'):
            package=json.loads(pb)['result'];res=[x for x in package['resources'] if x['id']==r['resource_id']]
            if not res or 'Attribution' not in package.get('license_title','') or package.get('license_url')!=p['license_url']:raise PermissionError('catalog resource or license changed')
        rr.update(status='downloaded',resolved_url=u,retrieved_at=time,bytes=len(b),sha256=sha(b),license_id=p['license_id'],license_url=p['license_url'],license_evidence_url=p['url'],policy_sha256=sha(pb),attribution='出典：'+r['publisher']+'「'+r['dataset_title']+'」（'+r['dataset_url']+'）',**extra)
        return rr,b
    except PermissionError as e:rr.update(status='license_review',reason=str(e))
    except Exception as e:rr.update(status='failed',reason=str(e))
    return rr,None
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--prior',type=pathlib.Path);ap.add_argument('--cache',type=pathlib.Path);a=ap.parse_args()
    root=a.out;md=root/'data/manifests';target=root/'data/archives/industry_round';target.mkdir(parents=True,exist_ok=True)
    if (md/'industry_round.json').exists():raise RuntimeError('round already finalized')
    plan=json.loads((root/'catalog/industry_round_sources.json').read_bytes()); policies={}
    for src,p in plan['policies'].items():
        b,u,t=get(p,a.cache,'url')
        if p['license_id']=='PDL1.0' and '公共データ利用規約' not in text(html.fromstring(b)):raise ValueError('missing PDL evidence '+src)
        if src=='mie' and 'クリエイティブ・コモンズ表示4.0' not in text(html.fromstring(b)):raise ValueError('missing Mie terms')
        policies[src]=(dict(p,retrieved_at=t,resolved_url=u,sha256=sha(b)),b)
    prior=previous(a.prior or root);out=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as e:
        for r,b in e.map(lambda r:collect(r,a.cache,policies),plan['resources']):out.append((r,b))
    allr=[];parts=collections.defaultdict(list)
    for r,b in out:
        allr.append(r)
        if b is None:continue
        if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
        prior.add(r['sha256']);src=r['source']
        if not parts[src] or sum(len(x[1]) for x in parts[src][-1])+len(b)>650_000:parts[src].append([])
        parts[src][-1].append((r,b))
    for src,batches in sorted(parts.items()):
        for ix,part in enumerate(batches,1):
            path=target/(src+'-'+str(ix).zfill(2)+'.zip')
            policy,pb=policies[src];evidence='evidence/policy'+('.json' if src.startswith('bodik_') else '.html')
            with zipfile.ZipFile(path,'w') as z:
                stable(z,evidence,pb)
                for j,(r,b) in enumerate(part,1):
                    member='originals/'+str(j).zfill(3)+'-'+r['cache_key']
                    stable(z,member,b);r.update(archive=path.relative_to(root).as_posix(),archive_member=member,policy_archive_member=evidence,policy_retrieved_at=policy['retrieved_at'])
            with zipfile.ZipFile(path) as z:
                assert not z.testzip()
                for r,b in part:assert sha(z.read(r['archive_member']))==r['sha256']
    ok=[r for r in allr if r['status']=='downloaded'];allok=[r for r in allr if r['status'] in ('downloaded','prior_exact_bytes')]
    gi=[r for r in allok if r['series']=='agriculture_gi_detail'];gindex=next(r for r in allok if r['series']=='agriculture_gi_index')
    nums={r['registration_number'] for r in gi};expected=set(gindex['registration_index_ids']);f=[r for r in allok if r['series']=='farmstay_region_list']
    info=dict(retrieved_at=stamp(),scope=plan['scope'],original_files=len(ok),original_bytes=sum(r['bytes'] for r in ok),csv_rows=sum(r.get('rows',0) for r in ok),formats=dict(collections.Counter(r['format'] for r in ok)),series_counts=dict(collections.Counter(r['series'] for r in ok)),status_counts=dict(collections.Counter(r['status'] for r in allr)),gi_index_registration_ids=len(expected),gi_detail_ids=len(nums),gi_missing_ids=sorted(expected-nums),gi_eliminated_detail_ids=sum(r['registration_status']=='eliminated' for r in gi),farmstay_list_rows=sum(r.get('catalog_rows',0) for r in f),farmstay_rows_by_region={k:sum(r.get('catalog_rows',0) for r in f if r['region']==k) for k in sorted({r['region'] for r in f})},liquor_gi_designations=next(r['liquor_gi_designations'] for r in allok if r['cache_key']=='ntajp.html'),brewery_company_table_rows=sum(r.get('company_table_data_rows',0) for r in allok),resources=allr)
    raw=(json.dumps(info,ensure_ascii=False,indent=2)+'\n').encode();mp=md/'industry_round_records.zip'
    with zipfile.ZipFile(mp,'w') as z:stable(z,'industry_round_records.json',raw)
    summary=dict({k:v for k,v in info.items() if k!='resources'},records_archive=mp.relative_to(root).as_posix(),records_member='industry_round_records.json',records_sha256=sha(raw),record_count=len(allr));write_json(md/'industry_round.json',summary)
    cp=md/'coverage.json';c=json.loads(cp.read_bytes())
    for k in ('original_files','original_bytes','csv_rows'):
        key='industry_round_'+k;c[k]+=summary[k]-c.get(key,0);c[key]=summary[k]
    for k in ('gi_index_registration_ids','gi_detail_ids','gi_missing_ids','gi_eliminated_detail_ids','farmstay_list_rows','farmstay_rows_by_region','liquor_gi_designations','brewery_company_table_rows'):c['industry_round_'+k]=summary[k]
    write_json(cp,c);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

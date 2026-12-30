"""Archive unmodified official rural experience, local-food and market sources.
Requires lxml, PyMuPDF, openpyxl, xlrd. Run from repository root.
--cache selects already retrieved originals; --prior adds earlier repository snapshots.
"""
import argparse, collections, csv, hashlib, io, json, pathlib, re, struct, urllib.request, zipfile
import fitz, openpyxl, xlrd
from lxml import html
from collect_industry_supplement import sha, stamp, write, zwrite, prior_hashes
RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]')
def fetch(name,url,cache):
    if cache:
        p=cache/name
        return p.read_bytes(),stamp(p.stat().st_mtime),url
    if not url.startswith('https://'): raise ValueError('non-HTTPS source')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.5'}),timeout=45) as f:
        b=f.read(20_000_001)
        if len(b)>20_000_000 or not f.url.startswith('https://'): raise ValueError('size or redirect')
        return b,stamp(),f.url
def validate(b,r):
    typ=r['format']; key=r['key']; v={}
    if typ=='HTML':
        h=html.fromstring(b); s=' '.join(h.text_content().split()); title=' '.join(h.xpath('//title/text()')).strip()
        if not title or re.search('404|ページが見つかりません|Access Denied',title,re.I):raise ValueError('unexpected HTML')
        if RESTRICT.search(s):raise PermissionError('specific attribution/restriction: '+RESTRICT.search(s)[0])
        if re.search(rb'data:image/',b,re.I):raise PermissionError('embedded image')
        v.update(page_title=title,linked_assets_not_copied=True)
        buttons=h.xpath('//button[contains(@class,"accordion")]')
        if buttons:v['accordion_buttons']=len(buttons)
        if key=='forest_area':v['region_rows']=max(len(t.xpath('.//tr'))-1 for t in h.xpath('//table'))
    elif typ=='PDF':
        with fitz.open(stream=b,filetype='pdf') as d:
            if any(p.get_images() for p in d):
                if key=='sixth_cumulative' and '2,654' in '\n'.join(p.get_text() for p in d):r['source_reported_cumulative']=2654
                raise PermissionError('embedded raster image')
            s='\n'.join(p.get_text() for p in d)
            if RESTRICT.search(s):raise PermissionError('specific attribution/restriction: '+RESTRICT.search(s)[0])
            if not s.strip():raise ValueError('missing PDF text')
            v['pages']=len(d)
            if key=='sixth_list':v['date_lines']=len(re.findall(r'(?m)^[ \t]*20\d\d年[ \t]*\d{1,2}月',s))
            if key=='sixth_cumulative' and '2,654' in s:v['source_reported_cumulative']=2654
            count={'sea_districts':109,'sea_trial':10,'sea_model':12}.get(key)
            if count:
                nums={int(n) for n in re.findall(r'(?m)^\s*(\d+)\s*$',s)}
                if not set(range(1,count+1))<=nums:raise ValueError('numbered index incomplete')
                v['numbered_entries']=count
    elif typ=='CSV':
        for enc in ('utf-8-sig','cp932','shift_jis','shift_jisx0213','utf-16'):
            try:
                if enc=='utf-16' and not b.startswith((b'\xff\xfe',b'\xfe\xff')):continue
                s=b.decode(enc);break
            except UnicodeError:continue
        else: raise ValueError('strict text decoding failed')
        if '\x00' in s or s.lstrip().startswith('<'):raise ValueError('non CSV response')
        rows=list(csv.reader(io.StringIO(s),strict=True))
        rows=[x for x in rows if any(c.strip() for c in x)]
        if not rows or max(map(len,rows))<2:raise ValueError('missing table columns')
        v.update(encoding=enc,csv_rows=max(0,len(rows)-r.get('header_lines',1)),nonempty_rows=len(rows))
    elif typ=='XLSX':
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            if z.testzip():raise ValueError('damaged workbook')
            if any(re.search(r'(^|/)(media|embeddings|drawings)/',n,re.I) for n in z.namelist()):raise PermissionError('embedded image/drawing/object')
        wb=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=True)
        v['nonempty_sheet_rows']={s.title:sum(any(c is not None and str(c).strip() for c in row) for row in s.values) for s in wb}
        wb.close()
    elif typ=='XLS':
        from xlrd.compdoc import CompDoc
        d=CompDoc(b,logfile=io.StringIO())
        stream=d.get_named_stream('Workbook') or d.get_named_stream('Book')
        if not stream:raise ValueError('missing BIFF workbook stream')
        pos=0
        while pos+4<=len(stream):
            i,n=struct.unpack_from('<HH',stream,pos);pos+=4+n
            if i in (0xeb,0xec,0x7f):raise PermissionError('embedded drawing/object')
        wb=xlrd.open_workbook(file_contents=b)
        v['nonempty_sheet_rows']={s.name:sum(any(str(c).strip() for c in s.row_values(i)) for i in range(s.nrows)) for s in wb.sheets()}
    elif typ in ('JSON','GEOJSON'):
        x=json.loads(b)
        if re.search(rb'data:image/',b,re.I):raise PermissionError('embedded image data')
        if isinstance(x,list):v['json_entries']=len(x)
        elif isinstance(x,dict) and isinstance(x.get('features'),list):v['json_entries']=len(x['features'])
        elif isinstance(x,dict):v['json_keys']=list(x)
        else:raise ValueError('unexpected JSON structure')
    else:raise ValueError('unsupported format')
    return v
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache',type=pathlib.Path);p.add_argument('--prior',type=pathlib.Path,action='append',default=[]);a=p.parse_args()
    root=a.root; cache=a.cache
    plan=json.loads((root/'catalog/local_experience_sources.json').read_text())['resources']
    old=prior_hashes([*a.prior,root]); new=set(); records=[]; archived=[]; evidence_cache={}
    print('prior hashes',len(old),flush=True)
    for src in plan:
        r=dict(src);records.append(r)
        if 'status' in r:continue
        try:
            b,t,u=fetch(r['cache_key'],r['resource_url'],cache)
            if cache:u=r.get('resolved_url') or u
            digest=sha(b);r.update(sha256=digest,bytes=len(b),retrieved_at=t,resolved_url=u)
            if digest in old or digest in new:
                r.update(status='prior_exact_bytes' if digest in old else 'duplicate_exact_bytes');continue
            r.update(validate(b,r))
            if not r.get('license_id') or not r.get('license_url') or not r.get('evidence'):raise PermissionError('missing license evidence')
            evs=[]
            for ev in r['evidence']:
                k=(ev['file'],ev['url'])
                if k not in evidence_cache:evidence_cache[k]=fetch(*k,cache)
                eb,et,eu=evidence_cache[k]
                if not eb:raise ValueError('empty evidence')
                evs.append((dict(ev,sha256=sha(eb),bytes=len(eb),retrieved_at=et,resolved_url=eu,archive_member='evidence/'+sha(eb)[:16]+'-'+pathlib.Path(ev['file']).name),eb))
            r['evidence']=[e for e,_ in evs];r['status']='downloaded';new.add(digest);archived.append((r,b,evs))
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
    archive_dir=root/'data/archives/local_experience';archive_dir.mkdir(parents=True,exist_ok=True)
    # Split originals by size, preserving byte-for-byte source contents. Evidence is separate.
    parts=[];cur=[];sz=0;seen=set()
    for item in archived:
        n=len(item[1])+sum(len(b) for e,b in item[2] if e['archive_member'] not in seen)
        if cur and sz+n>1_500_000:
            parts.append(cur);cur=[];sz=0;seen=set();n=len(item[1])+sum(len(b) for e,b in item[2])
        cur.append(item);sz+=n;seen.update(e['archive_member'] for e,b in item[2])
    if cur:parts.append(cur)
    for idx,part in enumerate(parts,1):
        path=archive_dir/f'originals-{idx:02d}.zip';seen=set()
        with zipfile.ZipFile(path,'w') as z:
            for r,b,evs in part:
                r['archive']=str(path.relative_to(root));r['archive_member']='originals/'+str(r['key'])+'-'+pathlib.Path(r['cache_key']).name
                zwrite(z,r['archive_member'],b)
                for e,eb in evs:
                    if e['archive_member'] not in seen:zwrite(z,e['archive_member'],eb);seen.add(e['archive_member'])
    saved=[r for r in records if r.get('status')=='downloaded']
    by={r.get('key'):r for r in saved}
    summary=dict(original_files=len(saved),original_bytes=sum(r['bytes'] for r in saved),csv_rows=sum(r.get('csv_rows',0) for r in saved),status_counts=dict(collections.Counter(r.get('status') for r in records)),format_counts=dict(collections.Counter(r['format'] for r in saved)),series_counts=dict(collections.Counter(r['series'] for r in saved)),market_prefecture_pdfs=sum(bool(r.get('prefecture')) and r['series']=='wholesale_market' for r in saved),market_central_pdf=int('market_central_pdf' in by),forest_service_regions=by.get('forest_area',{}).get('region_rows'),sea_districts=by.get('sea_districts',{}).get('numbered_entries'),sea_trial_areas=by.get('sea_trial',{}).get('numbered_entries'),sea_model_areas=by.get('sea_model',{}).get('numbered_entries'),sixth_certified_cumulative_source_only=next((r.get('source_reported_cumulative') for r in records if r.get('key')=='sixth_cumulative'),None),kanto_experience_listings=sum(r.get('accordion_buttons',0) for r in saved if '関東農政局' in r.get('page_title','')),kanto_prefecture_pages=sum(bool(r.get('accordion_buttons')) for r in saved if '関東農政局' in r.get('page_title','')),sixth_listing_date_rows=by.get('sixth_list',{}).get('date_lines'),archive_parts=len(parts))
    m=root/'data/manifests';write(m/'local_experience.json',summary)
    with zipfile.ZipFile(m/'local_experience_records.zip','w') as z:zwrite(z,'local_experience_records.json',(json.dumps({'summary':summary,'resources':records},ensure_ascii=False,indent=2)+'\n').encode())
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    for r in records:
        if r.get('series') and r['status']!='downloaded':print(r.get('key'),r['status'],r.get('reason',''))
if __name__=='__main__':main()

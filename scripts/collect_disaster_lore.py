"""Archive GSI disaster memorial original CSV/GeoJSON ZIPs and public source pages.
Validate archive-supplied terms, official photo-rights column, identical source IDs
and coordinates, retain access restrictions. No photos, map tiles or linked media.
"""
import argparse,collections,csv,io,json,pathlib,re,subprocess,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
from lxml import html
import fitz
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes
from collect_tagengo_details import RateLimiter
BASE='https://www.gsi.go.jp/bousaichiri/'
INFO=BASE+'denshouhi_datainfo.html';DOWNLOAD=BASE+'denshouhi_download.html';CITY=BASE+'denshouhi_citylist.html'
POL='https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html';LINKPOL='https://www.gsi.go.jp/GSI/chosaku.htm'
def doc(b):return html.fromstring(b)
def text(h):return ' '.join(h.text_content().split())
def get(u,p,lim):
    if not p.exists():
        lim.wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.9'}),timeout=30) as f:
                if f.url!=u:raise ValueError('unexpected response '+f.url)
                b=f.read(8_000_001)
                if not b or len(b)>8_000_000:raise ValueError('empty/oversize response')
            p.write_bytes(b)
        except urllib.error.HTTPError as e:
            if e.code in (403,429):lim.stop.set()
            raise
    return p.read_bytes(),stamp(p.stat().st_mtime)
def decode(b):
    for e in ('utf-8-sig','cp932'):
        try:return b.decode(e)
        except UnicodeDecodeError:pass
    raise ValueError('unknown encoding')
def links(b,u):
    return [(text(a),urljoin(u,a.get('href'))) for a in doc(b).xpath('//a[@href]')]
def read_data(b,k):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert not z.testzip()
        files=[n for n in z.namelist() if not n.endswith('/')]
        if len(files)!=3 or not all(n.lower().endswith(('.txt','.'+k)) for n in files):raise ValueError('unexpected payload, media or document')
        ds=[n for n in files if n.lower().endswith('.'+k)];ts=[n for n in files if n.endswith('.txt')]
        if len(ds)!=1 or len(ts)!=2:raise ValueError('unexpected members')
        tt='\n'.join(decode(z.read(n)) for n in ts)
        if not all(q in tt for q in ('商用利用も可能','ご利用上の注意','写真の一部','制限事項')):raise ValueError('archive-specific terms changed')
        raw=z.read(ds[0])
        if k=='csv':
            rows=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
            assert all(x.get('ID') and x.get('碑名') for x in rows)
            ids=[x['ID'] for x in rows];coords={x['ID']:[float(x['経度']),float(x['緯度'])] for x in rows};restr={x['ID']:x['制限事項'].strip() for x in rows}
        else:
            feats=json.loads(raw)['features'];assert all(x['geometry']['type']=='Point' and x['properties']['ID'] and x['properties']['碑名'] for x in feats)
            ids=[x['properties']['ID'] for x in feats];coords={x['properties']['ID']:x['geometry']['coordinates'] for x in feats};restr={x['properties']['ID']:x['properties']['制限事項'].strip() for x in feats}
        if len(ids)!=len(set(ids)) or not ids:raise ValueError('duplicate/missing ID')
        if not all(-180<=x[0]<=180 and -90<=x[1]<=90 for x in coords.values()):raise ValueError('invalid coordinate value')
        return dict(original_members=files,data_member=ds[0],record_count=len(ids),edition=ds[0].rsplit('/',1)[-1].split('.')[0],data_sha256=sha(raw)),coords,restr
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));a=p.parse_args();root=a.root;cache=root/'.disaster-lore-cache';cache.mkdir(exist_ok=True);m=root/'data/manifests';sf=m/'disaster_lore.json'
    if sf.exists():raise RuntimeError('already finalized')
    lim=RateLimiter(.8);evidence=[]
    for u,f in [(LINKPOL,'linked-policy.html'),(POL,'policy.html')]:
        b,t=get(u,cache/f,lim);evidence.append((dict(url=u,bytes=len(b),sha256=sha(b),retrieved_at=t,archive_member='evidence/'+f),b))
    if '公共データ利用規約' not in text(doc(evidence[1][1])):raise ValueError('GSI terms missing')
    plans=[];payload={}
    def original(u,key,fmt,series):
        b,t=get(u,cache/key,lim);r=dict(resource_url=u,cache_key=key,format=fmt,series=series,bytes=len(b),sha256=sha(b),retrieved_at=t,publisher='国土地理院',dataset_title='自然災害伝承碑',license_id='国土地理院コンテンツ利用規約（PDL1.0）及び自然災害伝承碑個別利用条件',license_url=POL,license_evidence_url=INFO,evidence=[x[0] for x in evidence],attribution=f'出典：国土地理院「自然災害伝承碑」（{u}）',original_response_unmodified=True,linked_assets_not_copied=True)
        if fmt=='HTML' and re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
        plans.append(r);payload[key]=b;return r,b
    r,ib=original(INFO,'info.html','HTML','data_terms')
    s=text(doc(ib))
    if not all(q in s for q in ('オープンデータ','ご利用上の注意','写真のダウンロード提供は行っておりません','制限事項')) and not all(q in s for q in ('オープンデータ','ご利用上の注意','写真」のダウンロード提供は行っておりません','制限事項')):raise ValueError('individual terms changed')
    if DOWNLOAD not in {u for _,u in links(ib,INFO)}:raise ValueError('download link absent')
    r,db=original(DOWNLOAD,'download.html','HTML','download_index');r,cb=original(CITY,'citylist.html','HTML','city_index')
    if '伝承碑写真の二次利用について' not in text(doc(cb)):raise ValueError('photo-rights column explanation missing')
    zip_urls={}
    for label,u in links(db,DOWNLOAD):
        if u.startswith('https://www.gsi.go.jp/') and u.endswith('.zip'):
            if 'GeoJSON形式' in label:zip_urls['geojson']=u
            elif 'CSV形式' in label:zip_urls['csv']=u
    assert set(zip_urls)=={'geojson','csv'}
    pdfs={u for label,u in links(cb,CITY) if '掲載市区町村一覧' in label and u.startswith('https://www.gsi.go.jp/') and u.endswith('.pdf')}
    if len(pdfs)!=1:raise ValueError('city listing link changed')
    rr,pb=original(pdfs.pop(),'citylist.pdf','PDF','city_listing')
    with fitz.open(stream=pb,filetype='pdf') as pdf:
        images=sum(len(p.get_images(full=True)) for p in pdf)
        if images or pdf.embfile_count():raise PermissionError('PDF embedded media/attachment')
        rr.update(pdf_pages=len(pdf),image_objects=0,attachments=0)
    cs=subprocess.run(['pdftotext','-layout',str(cache/'citylist.pdf'),'-'],check=True,stdout=subprocess.PIPE).stdout.decode('utf-8')
    if '写真の二次利用について' not in cs or '2026年12月24日' not in cs:raise ValueError('city list edition/column changed')
    info={};coords={};restr={}
    for k,u in zip_urls.items():
        r,b=original(u,k+'.zip',k.upper()+'_ZIP',k)
        x,coords[k],restr[k]=read_data(b,k);r.update(x);info[k]=x
    if coords['csv']!=coords['geojson'] or restr['csv']!=restr['geojson']:raise ValueError('CSV/GeoJSON comparison mismatch')
    if {x['edition'] for x in info.values()}!={'20261224'}:raise ValueError('edition changed; review')
    nonempty=[x for x in restr['csv'].values() if x];generic=[x for x in nonempty if x.startswith('第三者が二次利用')]
    cities=['いわき市','玉村町','能美市','豊中市','神戸市','広島市']
    if not all(any(city in x and city in cs for city in cities) for x in generic):raise PermissionError('ambiguous reuse restriction not verified against city PDF photo-rights column')
    access=[x for x in nonempty if not x.startswith(('写真','第三者が二次利用'))]
    if any(not re.search(r'立ち?入|見学',x) for x in access):raise PermissionError('unverified non-photo restriction')
    plan=dict(scope='国土地理院 全国自然災害伝承碑 2026-12-24版',data_terms=INFO,download_index=DOWNLOAD,city_index=CITY,policies=[x[0] for x in evidence],resources=plans,rights_review='個別規約は写真の再利用条件を明示。市区町村一覧PDFの写真の二次利用欄で一般的な二次利用申請記載の自治体を照合。写真本体・地図タイルは取得せず、立入・見学条件は原文のまま保持。')
    write(root/'catalog/disaster_lore_sources.json',plan)
    old=prior_hashes([root]);saved=[]
    for r in plans:
        if r['sha256'] in old:r['status']='prior_exact_bytes'
        else:r['status']='downloaded';old.add(r['sha256']);saved.append(r)
    target=root/'data/archives/disaster_lore';target.mkdir(parents=True,exist_ok=True);fp=target/'originals-01.zip'
    if saved:
        with zipfile.ZipFile(fp,'w') as z:
            for e,b in evidence:zwrite(z,e['archive_member'],b)
            for r in saved:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],payload[r['cache_key']])
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip()
            for r in saved:assert z.read(r['archive_member'])==payload[r['cache_key']] and sha(z.read(r['archive_member']))==r['sha256']
            for e,b in evidence:assert z.read(e['archive_member'])==b
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(r['bytes'] for r in saved),csv_rows=info['csv']['record_count'] if any(r['series']=='csv' for r in saved) else 0,archive_parts=1 if saved else 0,status_counts=dict(collections.Counter(r['status'] for r in plans)),edition='2026-12-24',csv_record_count=info['csv']['record_count'],geojson_point_features=info['geojson']['record_count'],unique_ids=len(coords['csv']),id_coordinate_sets_match=True,restriction_fields=len(nonempty),photo_reuse_restriction_fields=len(nonempty)-len(access),generic_photo_reuse_fields_checked=len(generic),access_restriction_fields=len(access),city_pdf_image_objects=0)
    with zipfile.ZipFile(m/'disaster_lore_records.zip','w') as z:zwrite(z,'disaster_lore_records.json',json.dumps(dict(summary=summary,resources=plans),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

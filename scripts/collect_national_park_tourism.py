"""Archive original official national park tourism HTML, no linked media.

Use reviewed catalog/national_park_tourism_sources.json. Policy PDL1.0.
Model course pages retain only the verified inline navigation triangle; no
raster images, external maps, photos or assets are fetched into the archive.
"""
import argparse,collections,json,pathlib,re,time,urllib.request,zipfile
from urllib.parse import urljoin,urlsplit
import fitz
from lxml import html
from collect_industry_supplement import sha, stamp, zwrite, write, prior_hashes

RESTRICT=re.compile('無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得|Photo(?:graph)?s? (?:by|courtesy of)|Credit:|Image provided by',re.I)
MAP_CREDIT='出典：地理院地図を加工して作成'
BASE='https://www.env.go.jp/nature/nationalparks/list/'

def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def text(h):return ' '.join(h.text_content().split())
def byclass(h,c):return h.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," '+c+' ")]')
def retrieve(u,f,cache_only):
    if not f.exists():
        if cache_only:raise FileNotFoundError(f)
        if not u.startswith('https://www.env.go.jp/'):raise ValueError('unexpected URL')
        with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=25) as r:
            if not r.url.startswith('https://www.env.go.jp/'):raise ValueError('unexpected redirect')
            b=r.read(5_000_001)
            if not b or len(b)>5_000_000:raise ValueError('empty or oversized')
        f.write_bytes(b);time.sleep(.65)
    return f.read_bytes(),stamp(f.stat().st_mtime)

def validate(b,r):
    series=r['series']
    if r.get('defer_reason'):raise PermissionError(r['defer_reason'])
    if r['format']=='PDF':
        with fitz.open(stream=b,filetype='pdf') as d:
            if d.is_encrypted or d.embfile_count() or any(x.get_image_info() for x in d):raise PermissionError('画像・添付ファイルを内包するPDFにつき未保存')
            if RESTRICT.search(' '.join(x.get_text() for x in d)):raise PermissionError('third-party credit or restriction')
            return dict(pdf_pages=len(d))
    if r['format']!='HTML':raise ValueError('unexpected format')
    h=doc(b);title=' '.join(h.xpath('//title/text()')).strip();s=text(h)
    if not title or 'ページが見つかりません' in title or '404' in title:raise ValueError('unexpected page')
    if re.search(rb'data:image/',b,re.I):raise PermissionError('embedded raster image')
    svgs=h.xpath('//svg')
    if svgs:
        if series!='course_detail':raise PermissionError('unexpected inline SVG')
        # All permitted SVGs are exactly the decorative course timeline triangle.
        for a in svgs:
            children=list(a)
            if len(children)!=1 or children[0].tag!='path' or children[0].get('data-name')!='dayTriangleGreen' or children[0].get('d')!='M17.419,0l4.848,22.742L0,30Z' or set(children[0].attrib)-{'data-name','d','transform','fill'} or set(a.attrib)-{'xmlns','width','height','viewbox'}:raise PermissionError('unreviewed inline SVG or image content')
    # The map attribution applies to linked maps only, not downloaded maps.
    if series.startswith('park_') or series=='course_detail':s=s.replace(MAP_CREDIT,'')
    if m:=RESTRICT.search(s):raise PermissionError('third-party credit/restriction: '+m[0])
    info=dict(page_title=title,inline_navigation_triangles=len(svgs),linked_assets_not_copied=True)
    if series=='park_index':
        ids={m[1] for a in h.xpath('//a[@href]') if (m:=re.fullmatch(re.escape(BASE)+r'([a-z-]+)/',urljoin(r['resource_url'],a.get('href'))))}
        if len(ids)!=35:raise ValueError('unexpected official park count')
        info['park_ids']=sorted(ids);info['park_count']=len(ids)
    if series=='english_index':
        base='https://www.env.go.jp/en/nature/nps/park/';ids={m[1] for a in h.xpath('//a[@href]') if re.match(r'^\d+\s',text(a)) and (m:=re.fullmatch(re.escape(base)+r'([a-z]+)/index\.html',urljoin(r['resource_url'],a.get('href'))))}
        if len(ids)!=35:raise ValueError('English park count mismatch')
        info['park_ids']=sorted(ids);info['park_count']=len(ids)
    if series=='park_overview' and '国立公園' not in title:raise ValueError('park title mismatch')
    if series=='english_park' and 'National Park' not in title:raise ValueError('English park title mismatch')
    if series=='park_spot':
        entries=byclass(h,'p-spotModal');ids=[x.get('id') for x in entries];cats=collections.Counter();address=0
        if not ids or None in ids or len(ids)!=len(set(ids)):raise ValueError('missing/duplicate spot IDs')
        sliders=byclass(h,'p-spotSlider__item');refs=[];external=0
        for slider in sliders:
            targets=[a.get('href')[1:] for a in slider.xpath('.//a[@href]') if a.get('href').startswith('#PIN')]
            if not targets:external+=1
            refs.extend(targets)
        if set(refs)-set(ids):raise ValueError('slider refers to missing modal ID')
        info.update(slider_listings=len(sliders),slider_linked_modal_count=len(set(refs)),unlinked_modal_ids=sorted(set(ids)-set(refs)),nonmodal_slider_listings=external)
        for x in entries:
            c=x.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," p-spotModal__category ")]');q=text(c[0]) if c else '';cats[q]+=1
            if '所在地' in text(x):address+=1
            titles=x.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," p-spotModal__head__text ")]')
            if not titles or not text(titles[0]):raise ValueError('spot title absent')
        info.update(spot_listings=len(ids),spot_ids=sorted(ids),spot_categories=dict(cats),entries_with_location_label=address)
    if series=='scent_list':
        rows=h.xpath('//table//tr')[1:];ids=[]
        for tr in rows:
            cells=tr.xpath('./td|./th')
            if cells and text(cells[0]).isdigit():ids.append(int(text(cells[0])))
        if ids!=list(range(1,101)):raise ValueError('scent list IDs incomplete')
        info['scent_locations']=len(ids)
    return info

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));p.add_argument('--cache',type=pathlib.Path);p.add_argument('--prior',type=pathlib.Path,action='append',default=[]);p.add_argument('--cache-only',action='store_true');a=p.parse_args();root=a.root;cache=a.cache or root/'.national-parks-cache';cache.mkdir(parents=True,exist_ok=True)
    m=root/'data/manifests';m.mkdir(parents=True,exist_ok=True)
    if (m/'national_park_tourism.json').exists():raise RuntimeError('already finalized; refusing to overwrite originals')
    plan=json.loads((root/'catalog/national_park_tourism_sources.json').read_bytes());policy=plan['policy'];pb,pt=retrieve(policy['url'],cache/policy['file'],a.cache_only)
    if '公共データ利用規約' not in text(doc(pb)):raise ValueError('source policy missing')
    old=prior_hashes([*a.prior,root]);records=[];saved=[]
    evidence=dict(file=policy['file'],url=policy['url'],sha256=sha(pb),bytes=len(pb),retrieved_at=pt,archive_member='evidence/'+policy['file'])
    for src in plan['resources']:
        r=dict(src);records.append(r);r.update(publisher=policy['publisher'],license_id=policy['license_id'],license_url=policy['license_url'],attribution=f'出典：環境省ウェブサイト（{r["resource_url"]}）',evidence=[evidence])
        try:
            if a.cache_only and r['discovery_status']=='failed':r.update(status='failed');continue
            b,t=retrieve(r['resource_url'],cache/r['cache_key'],a.cache_only);r.update(retrieved_at=t,bytes=len(b),sha256=sha(b));r.update(validate(b,r));r['original_response_unmodified']=True
            if r['sha256'] in old:r['status']='prior_exact_bytes';continue
            old.add(r['sha256']);r['status']='downloaded';saved.append((r,b))
        except PermissionError as e:r.update(status='scope_deferred' if r.get('defer_reason') or r['format']=='PDF' else 'license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
    target=root/'data/archives/national_park_tourism';target.mkdir(parents=True,exist_ok=True);parts=[];part=[];size=0
    for r,b in saved:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        fp=target/f'originals-{i:02d}.zip'
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,evidence['archive_member'],pb)
            for r,b in part:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert z.testzip() is None and sha(z.read(evidence['archive_member']))==evidence['sha256']
            for r,b in part:assert b==z.read(r['archive_member']) and sha(b)==r['sha256']
    valid=[r for r in records if r['status'] in ('downloaded','prior_exact_bytes')];cats=collections.Counter();
    for r in valid:cats.update(r.get('spot_categories',{}))
    ind=next((r for r in valid if r['series']=='park_index'),{});en=next((r for r in valid if r['series']=='english_index'),{});jaids=set(ind.get('park_ids',[]));enids=set(en.get('park_ids',[]))
    def ids(s):return {r['park'] for r in valid if r['series']==s}
    def metric(s,k):return sum(r.get(k,0) for r in valid if r['series']==s)
    s=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=len(parts),status_counts=dict(collections.Counter(r['status'] for r in records)),series_counts=dict(collections.Counter(r['series'] for r,b in saved)),national_park_index_count=len(jaids),japanese_park_overview_count=len(ids('park_overview')),japanese_overview_missing_ids=sorted(jaids-ids('park_overview')),english_park_index_count=len(enids),english_park_overview_count=len(ids('english_park')),english_overview_missing_ids=sorted(enids-ids('english_park')),spot_pages=len(ids('park_spot')),spot_page_missing_ids=sorted(jaids-ids('park_spot')),spot_listings=metric('park_spot','spot_listings'),spot_categories=dict(cats),spot_entries_with_location_label=metric('park_spot','entries_with_location_label'),spot_slider_linked_modal_count=metric('park_spot','slider_linked_modal_count'),spot_unlinked_modal_count=sum(len(r.get('unlinked_modal_ids',[])) for r in valid if r['series']=='park_spot'),spot_nonmodal_slider_listings=metric('park_spot','nonmodal_slider_listings'),access_pages=len(ids('park_access')),access_missing_ids=sorted(jaids-ids('park_access')),activity_pages=len(ids('park_try')),activity_missing_ids=sorted(jaids-ids('park_try')),model_course_detail_urls=sum(r['series']=='course_detail' for r in valid),model_course_detail_distinct_titles=len({(r['park'],r['page_title']) for r in valid if r['series']=='course_detail'}),scent_locations=metric('scent_list','scent_locations'),photo_metadata_records_source_only=40,photo_metadata_parks_source_only=35)
    with zipfile.ZipFile(m/'national_park_tourism_records.zip','w') as z:zwrite(z,'national_park_tourism_records.json',json.dumps(dict(summary=s,resources=records),ensure_ascii=False,indent=2).encode())
    write(m/'national_park_tourism.json',s);print(json.dumps(s,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

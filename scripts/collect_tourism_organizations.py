"""Collect JTA registry PDF/HTML originals and official tourism-area indexes.

Only text/table registry PDF originals are admitted; linked formation plans,
other PDFs, photos and external tourism sites are recorded as candidates.
"""
import argparse,collections,json,pathlib,re,time,unicodedata,urllib.error,urllib.request,zipfile
from urllib.parse import urljoin
import fitz
from lxml import html
from collect_industry_supplement import sha,stamp,zwrite,write,prior_hashes

RESTRICT=re.compile(r'無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|撮影[:：]|第三者の著作権|許諾を得|コピーライト[:：]|©|Photo(?:graph)?s? (?:by|courtesy of)|Credit:',re.I)
def text(h):return ' '.join(h.text_content().split())
def doc(b):return html.fromstring(b,parser=html.HTMLParser(encoding='utf-8'))
def get(u,p):
    if not p.exists():
        if not u.startswith('https://www.mlit.go.jp/kankocho/'):raise ValueError('unexpected URL')
        with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=35) as f:
            if f.url!=u:raise ValueError('unexpected redirect')
            b=f.read(3_000_001)
            if not b or len(b)>3_000_000:raise ValueError('empty or oversized response')
        p.write_bytes(b);time.sleep(1.5)
    return p.read_bytes(),stamp(p.stat().st_mtime)
def validate(b,r):
    s=r['series'];u=r['resource_url'];extra={};candidates=[]
    if r['format']=='PDF':
        with fitz.open(stream=b,filetype='pdf') as f:
            if f.is_encrypted or f.embfile_count() or any(page.get_image_info() for page in f):raise PermissionError('PDF with image or embedded file')
            parts=[page.get_text() for page in f]
            if len(''.join(parts))<100 or RESTRICT.search(' '.join(parts)):raise PermissionError('PDF text absent or rights notice')
            ls=[unicodedata.normalize('NFKC',x).strip() for part in parts for x in part.splitlines()]
            categories=collections.Counter(x for x in ls if x in ('広域連携','都道府県','地域(単一)','地域(複数)'));repeated=sum('再掲' in x for x in ls)
            st=' '.join(ls);m=re.search(r'(?:登録|候補)DMO一覧\s*計\s*(\d+)法人',st)
            if not m or int(m[1])!=sum(categories.values())-repeated:raise ValueError('registry row count mismatch')
            if s=='registered_list' and (int(m[1])!=315 or categories['広域連携']!=10 or categories['都道府県']!=38):raise ValueError('unexpected registered DMO total')
            if s=='candidate_list' and int(m[1])!=18:raise ValueError('unexpected candidate DMO total')
            return dict(pdf_pages=len(f),embedded_images=0,registry_row_occurrences=sum(categories.values()),registry_relisted_rows=repeated,registry_unique_organizations=int(m[1]),row_categories=dict(categories),registry_source_as_of='2026-12-15'),[]
    h=doc(b);title=' '.join(h.xpath('//title/text()')).strip();raw=text(h);s1=re.sub(r'Copyright\s*©\s*Japan Tourism Agency\.\s*All Rights Reserved\.','',raw,flags=re.I)
    if not title or '404' in title:raise ValueError('invalid HTML title')
    if re.search(rb'data:image/|<svg(?:\s|>)',b,re.I):raise PermissionError('embedded image or SVG')
    if m:=RESTRICT.search(s1):raise PermissionError('third-party credit/restriction: '+m[0])
    main=h.xpath('//main');assert len(main)==1;main=main[0];t=text(main);extra['page_title']=title
    def plan_links(node):return [(urljoin(u,a.get('href')),text(a)) for a in node.xpath('.//a[@href]') if a.get('href').lower().endswith('.pdf') and text(a)]
    if s=='dmo_index':
        if not all(x in t for x in ('10法人','38法人','269法人','令和８年12月15日')):raise ValueError('DMO index counts changed')
        extra.update(wide_area_dmo_source_count=10,prefectural_dmo_source_count=38,regional_dmo_source_count=269)
    elif s=='dmo_registered':
        groups={};seen=set()
        for sec in main.xpath('.//div[contains(@class,"st-article__elm")]'):
            hd=sec.xpath('./h2')
            if not hd:continue
            title1=text(hd[0]);links=plan_links(sec)
            if not links:continue
            groups[title1]=len(links)
            for q,label in links:
                if q in seen:continue
                seen.add(q);candidates.append(dict(resource_url=q,index_label=label,source_index=u,series='dmo_formation_plan',status='scope_deferred',reason='個別PDFの画像・第三者権利・個人情報確認待ち'))
        if len(seen)!=319:raise ValueError('formation plan link count changed')
        extra.update(dmo_formation_plan_unique_links=len(seen),dmo_formation_plan_link_groups=groups)
    elif s=='area_cert':
        mm=re.search(r'(\d+)地域を観光圏として認定',t)
        if not mm or int(mm[1])!=11:raise ValueError('tourism area count changed')
        extra['certified_tourism_areas']=int(mm[1])
    elif s=='area_websites':
        # Only external websites in this official list; no external downloads.
        links=[(urljoin(u,a.get('href')),text(a)) for a in main.xpath('.//a[@href]') if a.get('href').startswith('https://') and 'mlit.go.jp' not in a.get('href') and text(a)]
        if len({q for q,_ in links})!=11:raise ValueError('tourism area website list changed')
        extra['tourism_area_website_links']=len(links)
        candidates.extend(dict(resource_url=q,index_label=l,source_index=u,series='tourism_area_website',status='license_review',reason='外部サイトの個別利用条件確認待ち') for q,l in links)
    elif s=='area_plan':
        links=plan_links(main)
        if len({q for q,_ in links})!=11:raise ValueError('tourism area plan count changed')
        extra['tourism_area_plan_pdf_links']=len(links)
        candidates.extend(dict(resource_url=q,index_label=l,source_index=u,series='tourism_area_plan',status='scope_deferred',reason='PDFの画像・第三者権利確認待ち') for q,l in links)
    extra.update(original_response_unmodified=True,linked_assets_not_copied=True)
    return extra,candidates

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--cache',type=pathlib.Path);a=ap.parse_args();root=a.root;cache=a.cache or root/'.dmo-cache';cache.mkdir(parents=True,exist_ok=True)
    m=root/'data/manifests';sf=m/'tourism_organizations.json'
    if sf.exists():raise RuntimeError('round already finalized')
    plan=json.loads((root/'catalog/tourism_organizations_sources.json').read_bytes());p=plan['policy'];pb,pt=get(p['url'],cache/'policy.html')
    if '公共データ利用規約' not in text(doc(pb)):raise ValueError('source policy changed')
    evidence=dict(url=p['url'],archive_member='evidence/policy.html',bytes=len(pb),sha256=sha(pb),retrieved_at=pt);old=prior_hashes([root]);records=[];candidates=[];saved=[]
    for src in plan['resources']:
        r=dict(src);r.update(publisher='観光庁',license_id=p['license_id'],license_url=p['license_url'],license_evidence_url=p['url'],evidence=[evidence],attribution=f'出典：観光庁ウェブサイト（{r["resource_url"]}）');records.append(r)
        try:
            b,t=get(r['resource_url'],cache/r['cache_key']);r.update(retrieved_at=t,bytes=len(b),sha256=sha(b));meta,c=validate(b,r);r.update(meta,original_response_unmodified=True,linked_assets_not_copied=True);candidates.extend(c)
            if r['sha256'] in old:r['status']='prior_exact_bytes'
            else:r['status']='downloaded';old.add(r['sha256']);saved.append((r,b))
        except PermissionError as e:r.update(status='license_review',reason=str(e))
        except urllib.error.HTTPError as e:
            r.update(status='failed',reason=str(e))
            if e.code==429:raise
        except Exception as e:r.update(status='failed',reason=str(e))
        print(r['series'],r['status'],r.get('reason',''),flush=True)
    target=root/'data/archives/tourism_organizations';target.mkdir(parents=True,exist_ok=True);fp=target/'originals-01.zip'
    if saved:
        with zipfile.ZipFile(fp,'w') as z:
            zwrite(z,evidence['archive_member'],pb)
            for r,b in saved:r.update(archive=str(fp.relative_to(root)),archive_member='originals/'+r['cache_key']);zwrite(z,r['archive_member'],b)
        with zipfile.ZipFile(fp) as z:
            assert not z.testzip() and sha(z.read(evidence['archive_member']))==evidence['sha256']
            for r,b in saved:assert b==z.read(r['archive_member']) and sha(b)==r['sha256']
    good={r['series']:r for r in records if r['status'] in ('downloaded','prior_exact_bytes')}
    def metric(series,k):return good.get(series,{}).get(k)
    summary=dict(scope=plan['scope'],original_files=len(saved),original_bytes=sum(len(b) for r,b in saved),csv_rows=0,archive_parts=int(bool(saved)),resource_status_counts=dict(collections.Counter(r['status'] for r in records)),registered_dmo_unique_organizations=metric('registered_list','registry_unique_organizations'),registered_dmo_row_occurrences=metric('registered_list','registry_row_occurrences'),registered_dmo_relisted_rows=metric('registered_list','registry_relisted_rows'),candidate_dmo_unique_organizations=metric('candidate_list','registry_unique_organizations'),dmo_formation_plan_unique_links=metric('dmo_registered','dmo_formation_plan_unique_links'),certified_tourism_areas=metric('area_cert','certified_tourism_areas'),tourism_area_website_links=metric('area_websites','tourism_area_website_links'),tourism_area_plan_pdf_links=metric('area_plan','tourism_area_plan_pdf_links'),held_candidates=len(candidates))
    with zipfile.ZipFile(m/'tourism_organizations_records.zip','w') as z:zwrite(z,'tourism_organizations_records.json',json.dumps(dict(summary=summary,resources=records+candidates),ensure_ascii=False,indent=2).encode())
    write(sf,summary);print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()

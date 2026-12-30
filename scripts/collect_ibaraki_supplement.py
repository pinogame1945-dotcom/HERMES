"""Archive original, individually CC BY 4.0-licensed Ibaraki municipal tourism datasets.

Run from HERMES root with --root .; use --cache for existing source responses.
Archive policy HTML as evidence, not as tourism originals. No linked assets fetched.
"""
import argparse, collections, csv, datetime as dt, io, json, pathlib, re, urllib.request, zipfile
from urllib.parse import urljoin, urlsplit
import fitz
from lxml import html
from collect_industry_supplement import sha, stamp, zwrite, write, prior_hashes

LICENSE='https://creativecommons.org/licenses/by/4.0/'
PUBLISHERS={'hitachi':'日立市','hitachinaka':'ひたちなか市','kamisu':'神栖市','tsukuba_tourism':'つくば市','tsukuba_parking':'つくば市','tsukuba_toilets':'つくば市','tsukuba_cultural':'つくば市'}

def fetch(url,p):
    if not p.exists():
        if not url.startswith('https://'):raise ValueError('HTTPS required')
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'HERMES-Tourism-Data/0.8'}),timeout=30) as r:
            if not r.url.startswith('https://') or urlsplit(r.url).hostname!=urlsplit(url).hostname:raise ValueError('unexpected redirect')
            b=r.read(2_000_001)
            if not b or len(b)>2_000_000:raise ValueError('empty/oversize')
        p.write_bytes(b)
    b=p.read_bytes();return b,stamp(p.stat().st_mtime)

def validate(b,r):
    if r['resource_url'].endswith('.csv'):
        for enc in ['utf-8-sig','cp932']:
            try:txt=b.decode(enc);break
            except UnicodeError:continue
        else:raise ValueError('invalid CSV encoding')
        rows=list(csv.reader(io.StringIO(txt)))
        if not rows or len(rows)<2 or len(set(map(len,rows)))!=1 or len(rows[0])<2:raise ValueError('invalid table')
        if r['source_key']=='kamisu':raise PermissionError('管理者欄に個人名があり、観光資源収集の対象として公開を保留')
        key=r['source_key'];pat=r'\d+' if key=='hitachi' else r'\d{4}'
        count=sum(bool(re.fullmatch(pat,x[0].strip())) for x in rows if x)
        if count<1:raise ValueError('no data rows')
        return dict(format='CSV',csv_rows=count,encoding=enc,csv_physical_records=len(rows),count_rule='施設番号または年次が数値の行。表題・注記・ヘッダー・空行を除外。')
    if r['resource_url'].endswith('.pdf'):
        with fitz.open(stream=b,filetype='pdf') as d:
            if d.is_encrypted or d.embfile_count() or any(p.get_image_info() for p in d):raise PermissionError('embedded asset/image')
            t='\n'.join(p.get_text() for p in d)
            if len(t)<50:raise ValueError('missing text')
            if re.search('無断転載|転載禁止|商用利用不可|写真提供|出典[:：]|撮影[:：]|資料提供|管理者|所有者|氏名|保持者',t):raise PermissionError('individual name or rights signal')
            return dict(format='PDF',csv_rows=0,pdf_pages=len(d),image_count=0)
    raise ValueError('unsupported resource type')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--cache',type=pathlib.Path);ap.add_argument('--prior',type=pathlib.Path,action='append',default=[]);a=ap.parse_args();root=a.root;cache=a.cache or root/'.ibaraki-cache';cache.mkdir(parents=True,exist_ok=True)
    m=root/'data/manifests';m.mkdir(parents=True,exist_ok=True)
    if (m/'ibaraki_supplement.json').exists():raise RuntimeError('supplement already finalized; refusing to overwrite original archive')
    plan=json.loads((root/'catalog/ibaraki_supplement_sources.json').read_bytes()); prior=prior_hashes([*a.prior,root]);records=[];accepted=[];policies={}
    for src in plan['resources']:
        r=dict(src);r['publisher']=PUBLISHERS[r['source_key']];r.update(license_id='CC BY 4.0',license_url=LICENSE,attribution=f'出典：{r["publisher"]}「{r["title"]}」（{r["source_url"]}）、CC BY 4.0（{LICENSE}）');records.append(r)
        try:
            if r['source_key'] not in policies:
                pb,pt=fetch(r['source_url'],cache/r['source_cache']);h=html.fromstring(pb)
                if not h.xpath('//a[contains(@href,"creativecommons.org/licenses/by/4.0")]'):raise PermissionError('CC BY 4.0 license missing')
                policies[r['source_key']]=(pb,pt,h)
            pb,pt,h=policies[r['source_key']]
            if r['resource_url'] not in {urljoin(r['source_url'],x.get('href')) for x in h.xpath('//a[@href]')}:raise ValueError('source link missing')
            b,t=fetch(r['resource_url'],cache/r['cache_key']);r.update(retrieved_at=t,bytes=len(b),sha256=sha(b),license_evidence_url=r['source_url'],policy_sha256=sha(pb),policy_retrieved_at=pt)
            r.update(validate(b,r))
            if r['sha256'] in prior:r['status']='prior_exact_bytes';continue
            prior.add(r['sha256']);r['status']='downloaded';accepted.append((r,b))
        except PermissionError as e:r.update(status='scope_deferred' if r['source_key']=='kamisu' else 'license_review',reason=str(e))
        except Exception as e:r.update(status='failed',reason=str(e))
    target=root/'data/archives/ibaraki_supplement/originals.zip';target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(target,'w') as z:
        for k in sorted({r['source_key'] for r,_ in accepted}):zwrite(z,f'evidence/{k}.html',policies[k][0])
        for r,b in accepted:
            r.update(archive=str(target.relative_to(root)),archive_member='originals/'+r['cache_key'],policy_archive_member='evidence/'+r['source_key']+'.html');zwrite(z,r['archive_member'],b)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        for r,b in accepted:assert z.read(r['archive_member'])==b and sha(z.read(r['policy_archive_member']))==r['policy_sha256']
    s=dict(scope='茨城県内自治体の観光・文化財・観光統計原本（多言語解説文DBの補完）',original_files=len(accepted),original_bytes=sum(len(b) for _,b in accepted),csv_rows=sum(r['csv_rows'] for r,b in accepted),formats=dict(collections.Counter(r['format'] for r,b in accepted)),status_counts=dict(collections.Counter(r['status'] for r in records)),publisher_counts=dict(collections.Counter(r['publisher'] for r,b in accepted)),pdf_pages=sum(r.get('pdf_pages',0) for r,b in accepted))
    with zipfile.ZipFile(m/'ibaraki_supplement_records.zip','w') as z:zwrite(z,'ibaraki_supplement_records.json',json.dumps(dict(summary=s,resources=records,candidates=plan['candidates']),ensure_ascii=False,indent=2).encode())
    write(m/'ibaraki_supplement.json',s);print(json.dumps(s,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

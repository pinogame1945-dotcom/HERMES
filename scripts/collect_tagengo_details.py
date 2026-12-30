"""Collect official multilingual tourism HTML originals without changing their bytes.

Use the archived historic_places_records.zip index, exclude all successfully
stored detail URLs, and close smaller prefectural index sets first. Requests
are throttled; only official detail HTML is fetched, never linked media.
Example: python3 scripts/collect_tagengo_details.py --root . --batch 01 --limit 800
Run with --download-only to checkpoint each response for a later --finalize-only.
"""
import argparse, collections, concurrent.futures, datetime as dt, hashlib, io, json, pathlib, random, re, threading, time, urllib.error, urllib.request, zipfile
from lxml import html
from collect_industry_supplement import sha, stamp, zwrite, write, prior_hashes

BASE="https://www.mlit.go.jp/tagengo-db/"
URL_RE=re.compile(r"https://www\.mlit\.go\.jp/tagengo-db/(?:H|R)\d+-\d+\.html\Z")
POLICIES=[("sitepolicy.html","policy"),("attention.html","source_usage_notice")]
LICENSE="観光庁多言語解説文DB利用規約（政府標準利用規約2.0準拠）"
RESTRICT=re.compile(r"無断転載|転載禁止|商用利用(?:不可|禁止)|写真提供|提供写真|写真[:：]|資料提供|出典[:：]|第三者の著作権|許諾を得")
def read_zip(path):
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(next(n for n in z.namelist() if n.endswith(".json"))))
def manifest_paths(roots):
    for root in roots:
        m=root/"data/manifests"
        yield from m.glob("historic_places_records.zip")
        yield from m.glob("tagengo_detail_*_records.zip")
def load_sources(roots):
    by_pref=collections.defaultdict(set);sources=collections.defaultdict(set)
    prior=set(); held=set(); index_seen=set()
    for path in manifest_paths(roots):
        d=read_zip(path)
        for r in d["resources"]:
            url=r.get("resource_url","")
            if r.get("series")=="multilingual_index" and r.get("status")=="downloaded" and r.get("detail_urls") is not None:
                pref=r["prefecture"]
                by_pref[pref].update(r["detail_urls"])
                for u in r["detail_urls"]:sources[u].add(url)
            if URL_RE.fullmatch(url):
                if r.get("status") in ("downloaded","prior_exact_bytes","duplicate_exact_bytes"):prior.add(url)
                elif r.get("status")=="license_review":held.add(url)
    all_urls=set().union(*by_pref.values())
    if len(all_urls)<9000 or any(not URL_RE.fullmatch(u) for u in all_urls):raise ValueError("historic index missing or malformed")
    return by_pref,sources,prior,held
def choose(by_pref,sources,prior,held,limit):
    selected=[]; seen=prior|held
    memberships=collections.defaultdict(set)
    for pref,urls in by_pref.items():
        for u in urls:memberships[u].add(pref)
    for pref,urls in sorted(by_pref.items(),key=lambda x:(len(x[1]-seen),x[0])):
        for u in sorted(urls-seen):
            selected.append(dict(record_id=u.rsplit("/",1)[-1][:-5],resource_url=u,index_prefectures=sorted(memberships[u]),selected_prefecture=pref,index_urls=sorted(sources[u])))
            seen.add(u)
            if len(selected)>=limit:return selected
    return selected
class RateLimiter:
    def __init__(self,interval):
        self.interval=interval;self.next=0.;self.lock=threading.Lock();self.stop=threading.Event()
    def pause(self,seconds):
        with self.lock:self.next=max(self.next,time.monotonic()+seconds)
    def wait(self):
        with self.lock:
            now=time.monotonic();at=max(now,self.next);self.next=at+self.interval
        self.stop.wait(max(0,at-time.monotonic()))
        if self.stop.is_set():raise InterruptedError("collection stopped after server rate limit")
def retrieve(url,limiter,max_bytes=2_000_000):
    for attempt in range(2):
        limiter.wait()
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"HERMES-Tourism-Data/0.7"})
            with urllib.request.urlopen(req,timeout=25) as f:
                if f.url!=url:raise ValueError("unexpected redirect: "+f.url)
                if "html" not in f.headers.get("Content-Type","").lower():raise ValueError("unexpected media type")
                b=f.read(max_bytes+1)
                if not b or len(b)>max_bytes:raise ValueError("empty or oversized response")
                return b,stamp()
        except urllib.error.HTTPError as exc:
            if exc.code==429:
                limiter.stop.set();raise
            if exc.code in (500,502,503,504) and attempt==0:
                limiter.pause(8);continue
            raise
        except (TimeoutError,urllib.error.URLError):
            if attempt==0:limiter.pause(4);continue
            raise

def detail_validation(b):
    if re.search(rb"data:image/|<svg(?:\s|>)",b,re.I):raise PermissionError("embedded image or SVG")
    h=html.fromstring(b)
    title=" ".join(h.xpath("//title/text()")).strip()
    if "検索詳細" not in title or "地域観光資源の多言語解説文データベース" not in title:raise ValueError("unexpected detail page")
    blocks=h.xpath('//div[contains(concat(" ",normalize-space(@class)," ")," section__detail ")]')
    if not blocks:raise ValueError("missing detail content")
    texts=[];english=[]
    for block in blocks:
        t=" ".join(block.text_content().split());texts.append(t)
        if b"commentary_en" in html.tostring(block):english.append(t)
    if not english or not any(len(t)>80 for t in english):raise ValueError("English commentary absent")
    content=" ".join(texts)
    if RESTRICT.search(content):raise PermissionError("specific attribution/restriction: "+RESTRICT.search(content)[0])
    # Check the visible text of the full page as well. A former index page
    # contained an image restriction notice; detail pages with such a notice
    # are held, rather than assuming the text is licensed.
    visible=" ".join(h.text_content().split())
    m=RESTRICT.search(visible)
    if m:raise PermissionError("specific attribution/restriction: "+m[0])
    return dict(page_title=title,english_commentary=True,language_sections=len(blocks),linked_assets_not_copied=True)

def prepare_policies(cache,limiter):
    evidence=[]
    for name,kind in POLICIES:
        url=BASE+name;p=cache/name
        if not p.exists():
            b,t=retrieve(url,limiter);p.write_bytes(b)
            write(cache/(name+".meta.json"),dict(retrieved_at=t,url=url))
        b=p.read_bytes();t=json.loads((cache/(name+".meta.json")).read_text())["retrieved_at"]
        s=" ".join(html.fromstring(b).text_content().split())
        if name=="sitepolicy.html" and not ("商用利用も可能" in s and "複製、公衆送信" in s and "第三者" in s):raise ValueError("license wording changed; review required")
        if name=="attention.html" and not ("観光庁" in s and "改変" in s):raise ValueError("usage notice missing")
        evidence.append(dict(file=name,url=url,kind=kind,sha256=sha(b),bytes=len(b),retrieved_at=t,archive_member="evidence/"+name))
    return evidence

def download(plan,cache,workers,interval):
    limiter=RateLimiter(interval);prepare_policies(cache,limiter)
    ledger=cache/"results.jsonl";known={}
    if ledger.exists():
        for line in ledger.read_text().splitlines():
            try:r=json.loads(line);known[r["resource_url"]]=r
            except ValueError:continue
    todo=[r for r in plan if known.get(r["resource_url"],{}).get("status") not in ("retrieved","license_review")]
    count=collections.Counter(x["status"] for x in known.values())
    def one(src):
        r=dict(src)
        try:
            b,t=retrieve(src["resource_url"],limiter)
            digest=sha(b);r.update(retrieved_at=t,sha256=digest,bytes=len(b),resolved_url=src["resource_url"])
            r.update(detail_validation(b))
            file=src["record_id"]+".html";(cache/file).write_bytes(b)
            r.update(status="retrieved",cache_key=file)
        except PermissionError as e:r.update(status="license_review",reason=str(e))
        except Exception as e:r.update(status="failed",reason=str(e))
        return r
    with ledger.open("a",encoding="utf-8") as out, concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(one,r):r for r in todo}
        for fut in concurrent.futures.as_completed(futures):
            r=fut.result();out.write(json.dumps(r,ensure_ascii=False)+"\n");out.flush();count[r["status"]]+=1
            n=sum(count.values())
            if n%25==0 or n==len(plan):print("progress",n,"/",len(plan),dict(count),flush=True)
    print("Download checkpoint:",dict(count),flush=True)
def finalize(root,cache,planned,by_pref,prior,held,roots,batch):
    ledger=cache/"results.jsonl";latest={}
    for line in ledger.read_text().splitlines():
        try:r=json.loads(line);latest[r["resource_url"]]=r
        except ValueError:continue
    evidence=prepare_policies(cache,RateLimiter(.4))
    old=prior_hashes(roots);new=set(); records=[]; accepted=[]
    for x in planned:
        r=dict(latest.get(x["resource_url"],dict(x,status="not_attempted")))
        r.update(publisher="観光庁",dataset_title=r.get("page_title","地域観光資源の多言語解説文"),format="HTML",series="multilingual_detail",license_id=LICENSE,license_url=BASE+"sitepolicy.html",evidence=evidence,attribution="出典：地域観光資源の多言語解説文データベース（観光庁） "+r["resource_url"],original_response_unmodified=True)
        records.append(r)
        if r["status"]!="retrieved":continue
        b=(cache/r["cache_key"]).read_bytes()
        if sha(b)!=r["sha256"] or len(b)!=r["bytes"]:raise ValueError("cache integrity failure")
        r.update(detail_validation(b))
        if r["sha256"] in old:r["status"]="prior_exact_bytes"
        elif r["sha256"] in new:r["status"]="duplicate_exact_bytes"
        else:r["status"]="downloaded";new.add(r["sha256"]);accepted.append((r,b))
    archive_dir=root/"data/archives/tagengo_details"/("batch-"+batch);archive_dir.mkdir(parents=True,exist_ok=True)
    # Raw HTML compresses well. Use ~5 MB uncompressed partitions to avoid
    # repository upload size limits, while keeping the original bytes intact.
    part=[];size=0;parts=[]
    for r,b in accepted:
        if part and size+len(b)>5_000_000:parts.append(part);part=[];size=0
        part.append((r,b));size+=len(b)
    if part:parts.append(part)
    for i,part in enumerate(parts,1):
        zp=archive_dir/f"originals-{i:02d}.zip"
        with zipfile.ZipFile(zp,"w") as z:
            for e in evidence:zwrite(z,e["archive_member"],(cache/e["file"]).read_bytes())
            for r,b in part:
                r["archive"]=str(zp.relative_to(root));r["archive_member"]="originals/"+r["record_id"]+".html"
                zwrite(z,r["archive_member"],b)
    completed=prior|{r["resource_url"] for r in records if r["status"] in ("downloaded","prior_exact_bytes","duplicate_exact_bytes")}
    union=set().union(*by_pref.values())
    counts={p:{"index_urls":len(u),"saved_urls":len(u&completed),"remaining_urls":len(u-completed)} for p,u in by_pref.items()}
    s=dict(batch=batch,original_files=len(accepted),original_bytes=sum(len(b) for r,b in accepted),csv_rows=0,archive_parts=len(parts),planned_urls=len(planned),status_counts=dict(collections.Counter(r["status"] for r in records)),prior_saved_detail_urls=len(prior&union),saved_detail_urls=len(completed&union),index_unique_detail_urls=len(union),remaining_detail_urls=len(union-completed),prefecture_counts=counts,completed_nonempty_prefectures=sorted(p for p,u in by_pref.items() if u and u<=completed),zero_result_prefectures=sorted(p for p,u in by_pref.items() if not u))
    m=root/"data/manifests";write(m/f"tagengo_detail_{batch}.json",s)
    with zipfile.ZipFile(m/f"tagengo_detail_{batch}_records.zip","w") as z:zwrite(z,f"tagengo_detail_{batch}_records.json",(json.dumps(dict(summary=s,resources=records),ensure_ascii=False,indent=2)+"\n").encode())
    print("Summary:",json.dumps({k:v for k,v in s.items() if k!="prefecture_counts"},ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=pathlib.Path,default=pathlib.Path("."));p.add_argument("--prior",type=pathlib.Path,action="append",default=[]);p.add_argument("--cache",type=pathlib.Path);p.add_argument("--batch",required=True);p.add_argument("--limit",type=int,default=800);p.add_argument("--workers",type=int,default=6);p.add_argument("--interval",type=float,default=.4);p.add_argument("--download-only",action="store_true");p.add_argument("--finalize-only",action="store_true");a=p.parse_args()
    if not re.fullmatch(r"\d{2,}",a.batch):raise ValueError("batch must be digits")
    if a.cache is None:a.cache=a.root/".tagengo-cache"/("batch-"+a.batch)
    if not 1<=a.workers<=8 or a.interval<.35:raise ValueError("requests must be throttled")
    roots=[*a.prior,a.root];by_pref,sources,prior,held=load_sources(roots)
    a.cache.mkdir(parents=True,exist_ok=True);planfile=a.cache/"plan.json"
    if planfile.exists():planned=json.loads(planfile.read_text())
    else:
        planned=choose(by_pref,sources,prior,held,a.limit);write(planfile,planned)
    print("planned",len(planned),"previously saved",len(prior),"prefecture priority",dict(collections.Counter(x["selected_prefecture"] for x in planned)),flush=True)
    if not a.finalize_only:download(planned,a.cache,a.workers,a.interval)
    if not a.download_only:
        # Do not rerun finalization with the same batch already archived.
        if (a.root/"data/manifests"/f"tagengo_detail_{a.batch}_records.zip").exists():raise ValueError("batch already finalized; choose a new batch")
        finalize(a.root,a.cache,planned,by_pref,prior,held,roots,a.batch)
if __name__=="__main__":main()

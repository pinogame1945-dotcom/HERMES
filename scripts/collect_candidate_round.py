"""Follow the current official source catalogues behind discovered tourism/culture candidates.
Use lxml for documented HTML catalogues. Raw bytes are unchanged; no map/photo material.
Run from repo root, one worker per catalogue, with per-host paced requests.
"""
import argparse,collections,concurrent.futures as cf,hashlib,io,json,pathlib,re,time,urllib.parse as up,urllib.request as ur,zipfile,threading
from lxml import html
from collect_bodik import now,json_write,csv_info
from collect_municipal import eligible,NOISE,RESTRICT,FORMAT,license_of,Q
from finalize_municipal_batch import stable_write

TERMS=["観光施設","文化財","観光スポット","温泉","博物館","美術館","道の駅","史跡"]
DATAEYE={
"saitama":"opendata.pref.saitama.lg.jp","miyagi":"miyagi.dataeye.jp","hiroshima":"hiroshima-opendata.dataeye.jp","okayama":"www.okayama-opendata.jp","shimane":"shimane-opendata.jp","iwate":"iwate.dataeye.jp"
}
CKAN={"ishikawa":"https://ckan.opendata.pref.ishikawa.lg.jp","hoda":"https://ckan.hoda.jp","machida":"https://opendata.city.machida.tokyo.jp","yokohama":"https://data.city.yokohama.lg.jp","imizu":"https://opendata.city.imizu.toyama.jp","odp":"https://ckan.odp.jig.jp"}
SHIRASAGI={"kagawa":"https://opendata.pref.kagawa.lg.jp"}
PDL="https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
PROVIDERS="https://data-n.jp/data/culture/providers.json"
MAX=10*1024*1024
MORE_NOISE=re.compile(r"無線LAN|無線ＬＡＮ|トイレ|包蔵地|埋蔵文化財地図|文化財件数|文化財所有者一覧|所有者名簿|位置図|航空写真|点群|統計|写真|画像|動画|マップ|ポスター|ガイドブック")
lock=threading.Lock()
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(s):return re.sub(r"\s+","",str(s or "")).lower()
def clean(s):return " ".join(str(s or "").split())
def hostkey(url):
    p=up.urlsplit(url or "")
    return (p.netloc.lower(),p.path.rstrip("/"),p.query)
def suitable(s):return eligible(s or "") and not MORE_NOISE.search(s or "")
def goodname(s):return not NOISE.search(s or "") and not MORE_NOISE.search(s or "")
def fetch(url,limit=MAX):
    if up.urlsplit(url).scheme!="https":raise ValueError("HTTPS required")
    req=ur.Request(url,headers={"User-Agent":"HERMES-Tourism-Data/0.2"})
    time.sleep(.22)
    with ur.urlopen(req,timeout=15) as r:
        if up.urlsplit(r.url).scheme!="https":raise ValueError("non-HTTPS redirect")
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError("size limit")
        return b,r.url
def parse(b):return html.fromstring(b)
def digest_evidence(b):return sha(b)
def table_fields(tree):
    ans={}
    for tr in tree.xpath("//tr"):
        tds=tr.xpath("./td|./th")
        if len(tds)>=2:ans[clean(tds[0].text_content())]=clean(tds[1].text_content())
    return ans
def license_label(label):
    n=norm(label).replace("cc-by","ccby").replace("cc-zero","cc0")
    if "ccby-n" in n or "ccby-sa" in n or "非営利" in n or "継承" in n or "改変禁止" in n:return None,None
    if "pdl1.0" in n or "公共データ利用規約第1.0版" in n or "公共データ利用規約（第1.0版）" in n:return "PDL1.0",PDL
    if "ccby4.0" in n or "表示4.0国際" in n:return "CC BY 4.0","https://creativecommons.org/licenses/by/4.0/"
    if "ccby2.1" in n or "ccby-2.1" in n:return "CC BY 2.1","https://creativecommons.org/licenses/by/2.1/"
    if "ccby" in n or "表示（ccby）" in n or n=="クリエイティブ・コモンズ表示":return "CC BY (version unspecified)",None
    if "cc0" in n:return "CC0","https://creativecommons.org/publicdomain/zero/1.0/"
    return None,None
def validate(data,fmt):
    extra={}
    if fmt=="CSV":
        enc,n,cols=csv_info(data)
        if RESTRICT.search(data.decode(enc,"replace")):raise PermissionError("restriction text in original")
        extra={"encoding":enc,"rows":n,"columns_count":len(cols)}
    elif fmt=="XLSX":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if "xl/workbook.xml" not in z.namelist() or z.testzip():raise ValueError("not valid XLSX")
            if any(n.startswith("xl/media/") or n.startswith("xl/embeddings/") for n in z.namelist()):raise PermissionError("embedded media review")
            for n in z.namelist():
                if n=="xl/sharedStrings.xml" or re.match(r"xl/worksheets/sheet\d+\.xml",n):
                    if RESTRICT.search(z.read(n).decode("utf-8","replace")):raise PermissionError("restriction text in original")
            extra["worksheets"]=sum(bool(re.match(r"xl/worksheets/sheet\d+\.xml$",n)) for n in z.namelist())
    elif fmt in {"JSON","GEOJSON"}:
        obj=json.loads(data)
        if not isinstance(obj,(dict,list)):raise ValueError("not structured JSON")
        if isinstance(obj,dict) and isinstance(obj.get("features"),list):extra["features"]=len(obj["features"])
        if RESTRICT.search(data.decode("utf-8","replace")):raise PermissionError("restriction text in original")
    elif fmt=="KML":
        import xml.etree.ElementTree as et
        if "kml" not in et.fromstring(data).tag.lower():raise ValueError("not KML")
    else:raise ValueError("unknown format")
    return extra
class Job:
    def __init__(self,root,providers,candidates,previous):
        self.root=root;self.providers=providers;self.candidates=candidates;self.prev=previous
        rs=[]
        for f in root.glob("data/manifests/*.json"):
            if f.stem.startswith("candidate_round"):continue
            try:
                d=json.loads(f.read_text());rs+=d.get("resources",[])+d.get("records",[])
            except Exception:pass
        zpath=root/"data/manifests/municipal_batch_records.zip"
        if zpath.exists():
            with zipfile.ZipFile(zpath) as z:rs+=json.loads(z.read("municipal_batch_records.json"))["resources"]
        rs+=previous
        rs=[r for r in rs if isinstance(r,dict) and r.get("status") in ("downloaded","saved")]
        self.hashes={r["sha256"] for r in rs if r.get("sha256")}
        self.ids={r["resource_id"] for r in rs if r.get("resource_id")}
        self.urls={hostkey(r.get(k)) for r in rs for k in ("resource_url","resolved_url","resource_page") if r.get(k)}
    def collect(self,r):
        if r.get("status")!="candidate":return r
        if r.get("resource_id") in self.ids or any(hostkey(r[k]) in self.urls for k in ("resource_url","resource_page") if r.get(k)):
            return dict(r,status="prior_resource")
        try:
            b,res=fetch(r["resource_url"])
            h=sha(b)
            with lock:
                if h in self.hashes:return dict(r,status="prior_exact_bytes",sha256=h,bytes=len(b))
            extra=validate(b,r["format"])
            with lock:
                if h in self.hashes:return dict(r,status="duplicate_exact_bytes",sha256=h,bytes=len(b))
                self.hashes.add(h)
            member=re.sub(r"[^a-zA-Z0-9_-]","_",str(r["resource_id"]))+"."+FORMAT[r["format"]]
            dest=self.root/"data/raw/candidate_round"/r["source"]/member
            dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
            out=dict(r,status="downloaded",resolved_url=res,retrieved_at=now(),bytes=len(b),sha256=h,raw_local=dest.relative_to(self.root).as_posix(),**extra)
            print("OK",r["source"],r["dataset_title"],r.get("resource_name"),extra.get("rows",len(b)),flush=True)
            return out
        except PermissionError as e:return dict(r,status="license_review",error=str(e))
        except Exception as e:
            print("FAIL",r["source"],r["dataset_title"],str(e),flush=True);return dict(r,status="failed",error=str(e))
    def eye(self,key,host):
        base="https://"+host;pages={};errors=[];records=[];seen=set();policy=None;policy_url=base+"/pages/terms"
        try:policy,_=fetch(policy_url)
        except Exception as e:errors.append({"url":policy_url,"error":str(e)})
        for p in self.providers:
            if p.get("host")==host and suitable(p.get("title")):pages[p["page"]]=(p["title"],p["name"])
        for term in TERMS:
            url=base+"/datasets?"+up.urlencode({"keyword":term})
            for i in range(5):
                try:
                    b,_=fetch(url);s=parse(b)
                    for a in s.xpath("//a[@href]"):
                        u=up.urljoin(base,a.get("href"))
                        if up.urlsplit(u).netloc!=host or not re.fullmatch(r"/datasets/\d+",up.urlsplit(u).path):continue
                        ts=a.xpath(".//dt");t=clean(ts[0].text_content()) if ts else ""
                        if suitable(t):pages.setdefault(u,(t,None))
                    nxt=s.xpath("//a[@rel='next']/@href")
                    if not nxt:break
                    url=up.urljoin(base,nxt[0])
                    if i==4:errors.append({"url":url,"error":"search page limit"})
                except Exception as e:errors.append({"url":url,"error":str(e)});break
        print("DISCOVER",key,len(pages),flush=True)
        for page,(title,pub) in pages.items():
            try:
                b,_=fetch(page);s=parse(b);links=[]
                for x in s.xpath("//a[@href]"):
                    u=up.urljoin(base,x.get("href"))
                    if up.urlsplit(u).netloc!=host or not re.fullmatch(r"/resources/\d+",up.urlsplit(u).path) or u in seen:continue
                    seen.add(u)
                    ts=x.xpath(".//dt")
                    rn=clean(ts[0].text_content()) if ts else ""
                    formats={clean(e.text_content()).upper() for e in x.xpath(".//span[contains(@class,'p-label')]")}
                    if rn and goodname(rn) and formats&set(FORMAT):links.append((u,rn))
                # Primary dataset heading and metadata give attribution, not the index.
                if not pub:
                    fields=table_fields(s);pub=next((v for k,v in fields.items() if k in {"提供元","データ提供元","提供団体","組織","所管部署","作成者","自治体"}),None)
                    if not pub:
                        # Dataset page title includes municipality, or use official catalog as publisher.
                        pub=title.split("】",1)[0].lstrip("【") if title.startswith("【") and "】" in title else key+" official open data catalog"
                for u,rn in links:
                    if hostkey(u) in self.urls:continue
                    rec={"source":key,"publisher":pub,"dataset_title":title,"dataset_url":page,"resource_page":u,"resource_id":key+"-"+u.rsplit("/",1)[1],"resource_name":rn,"policy_url":policy_url,"policy_sha256":sha(policy) if policy else None,"attribution":f"出典：{pub}「{title}」（{page}）"}
                    try:
                        rb,_=fetch(u);t=parse(rb);fields=table_fields(t)
                        label=fields.get("ライセンス","");fmt=(fields.get("ファイル形式") or fields.get("形式") or "").upper()
                        rec.update(license_label=label,format=fmt,resource_modified=fields.get("最終更新日") or fields.get("最終更新"),license_evidence_url=u,license_evidence_sha256=sha(rb))
                        lic,lu=license_label(label)
                        links2=t.xpath("//a[@id='download-link-file' or contains(@href,'/resource_download/')]")
                        ext=t.xpath("//a[@id='download-link-url' or contains(@href,'/resource_link/')]")
                        # External link: use the published destination instead of analytics redirect.
                        url=up.urljoin(u,links2[0].get("href")) if links2 else clean(ext[0].text_content()) if ext else None
                        rec.update(resource_url=url,license_id=lic,license_url=lu)
                        if not lic or not policy or fmt not in FORMAT or RESTRICT.search(" ".join(v for k,v in fields.items() if k not in {"ライセンス"})):rec["status"]="license_review"
                        elif not url or not url.startswith("https://"):rec["status"]="link_review"
                        else:rec["status"]="candidate"
                        records.append(self.collect(rec))
                    except Exception as e:records.append(dict(rec,status="failed",error=str(e)))
            except Exception as e:errors.append({"url":page,"error":str(e)})
        return records,{"candidate_datasets":len(pages),"errors":errors},policy,policy_url
    def ckan(self,key,base):
        errors=[];records=[];items=[];seen=set();names={}
        host=up.urlsplit(base).netloc
        # Cross-catalog and DATA-N locators are just discovery; always fetch live original metadata.
        for x in self.candidates+self.providers:
            u=x.get("dataset_url") or x.get("page") or ""
            t=x.get("title") or ""
            if up.urlsplit(u).netloc==host and suitable(t) and "/dataset/" in u and not (key=="odp" and "総務省公共クラウド" in t):
                slug=up.urlsplit(u).path.split("/dataset/",1)[1].strip("/")
                if slug and "/" not in slug:names[slug]=t
        known={}
        for term in TERMS:
            start=0
            while True:
                url=base+"/api/3/action/package_search?"+up.urlencode({"q":term,"rows":100,"start":start})
                try:
                    raw,_=fetch(url,30*1024*1024);d=json.loads(raw)["result"];a=d["results"]
                    for item in a:
                        if suitable(item.get("title","")):known[item["name"]]=item
                    start+=len(a)
                    if not a or start>=d["count"]:break
                    if start>=500:errors.append({"url":url,"error":"portal discovery page cap"});break
                except Exception as e:errors.append({"url":url,"error":str(e)});break
        for name,title in names.items():
            if name in known:continue
            url=base+"/api/3/action/package_show?id="+up.quote(name)
            try:
                raw,_=fetch(url,10*1024*1024);item=json.loads(raw)["result"];known[item["name"]]=item
            except Exception as e:errors.append({"url":url,"error":str(e)})
        items=list(known.values())
        print("DISCOVER",key,len(items),flush=True)
        for d in items:
            t=d.get("title","")
            if not suitable(t) or (key=="odp" and "総務省公共クラウド" in t):continue
            pub=(d.get("organization") or {}).get("title") or d.get("author") or key
            if key in {"hoda","odp"} and not re.search("道|都|府|県|市|町|村|区",pub):continue
            lic,lu=license_of(d)
            if not lic:lic,lu=license_label(d.get("license_id") or d.get("license_title") or "")
            page=base+"/dataset/"+d["name"]
            for x in d.get("resources",[]):
                fmt=(x.get("format") or "").upper().strip();rid=x.get("id")
                rn=x.get("name") or "";url=x.get("url")
                if fmt not in FORMAT or not rid or rid in seen or not goodname(rn):continue
                seen.add(rid)
                r={"source":key,"publisher":pub,"dataset_title":t,"dataset_url":page,"dataset_id":d["id"],"resource_id":rid,"resource_name":rn,"resource_url":url,"format":fmt,"license_label":d.get("license_title"),"catalog_license_id":d.get("license_id"),"catalog_license_url":d.get("license_url"),"license_id":lic,"license_url":lu,"license_evidence_url":base+"/api/3/action/package_show?id="+up.quote(d["name"]),"resource_modified":x.get("last_modified"),"attribution":f"出典：{pub}「{t}」（{page}）"}
                if not lic or RESTRICT.search((d.get("notes") or "")+" "+(x.get("description") or "")):r["status"]="license_review"
                elif not url or not url.startswith("https://"):r["status"]="link_review"
                else:r["status"]="candidate"
                records.append(self.collect(r))
        return records,{"candidate_datasets":len(items),"errors":errors},None,None
    def shira(self,key,base):
        errors=[];pages={};records=[];policy=None;policy_url=None
        for p in self.providers:
            if p.get("host")==up.urlsplit(base).netloc and suitable(p.get("title")):pages[p["page"]]=p["title"]
        for term in TERMS:
            url=base+"/dataset/search/?"+up.urlencode({"s[keyword]":term})
            for i in range(3):
                try:
                    b,_=fetch(url);s=parse(b)
                    for x in s.xpath("//h2/a[@href]"):
                        t=clean(x.text_content());u=up.urljoin(base,x.get("href"))
                        if suitable(t) and re.fullmatch(r"/dataset/\d+\.html",up.urlsplit(u).path):pages[u]=t
                    nxt=s.xpath("//a[@rel='next']/@href")
                    if not nxt:break
                    url=up.urljoin(base,nxt[0])
                    if i==2:errors.append({"url":url,"error":"search page limit"})
                except Exception as e:errors.append({"url":url,"error":str(e)});break
        print("DISCOVER",key,len(pages),flush=True)
        for page,title in pages.items():
            try:
                b,_=fetch(page);s=parse(b)
                aa=s.xpath("//a[contains(@href,'/api/package_show?')]/@href")
                if not aa:raise ValueError("API not found")
                api=up.urljoin(base,aa[0]);raw,_=fetch(api);d=json.loads(raw)["result"]
                pub=d.get("author") or key;title=d.get("name") or title
                for x in d.get("resources",[]):
                    fmt=(x.get("format") or "").upper();rn=x.get("name") or "";url=x.get("download_url")
                    if fmt not in FORMAT or not goodname(rn) or not x.get("uuid"):continue
                    label=(x.get("license") or {}).get("name");lic,lu=license_label(label)
                    r={"source":key,"publisher":pub,"dataset_title":title,"dataset_url":page,"resource_id":x["uuid"],"resource_name":rn,"resource_url":url,"format":fmt,"license_label":label,"license_id":lic,"license_url":lu,"license_evidence_url":api,"license_evidence_sha256":sha(raw),"resource_modified":x.get("updated"),"attribution":f"出典：{pub}「{title}」（{page}）"}
                    if not lic or RESTRICT.search((x.get("text") or "")+" "+(d.get("text") or "")):r["status"]="license_review"
                    elif not url or not url.startswith("https://"):r["status"]="link_review"
                    else:r["status"]="candidate"
                    records.append(self.collect(r))
            except Exception as e:errors.append({"url":page,"error":str(e)})
        return records,{"candidate_datasets":len(pages),"errors":errors},None,None

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");p.add_argument("--groups",default=",".join([*DATAEYE,*CKAN,*SHIRASAGI]));a=p.parse_args()
    root=pathlib.Path(a.out);snap=root/"data/candidate_round_stage";snap.mkdir(parents=True,exist_ok=True)
    provider_file=snap/"providers.json"
    if not provider_file.exists():
        b,_=fetch(PROVIDERS);provider_file.write_bytes(b)
    providers=json.loads(provider_file.read_text())
    with zipfile.ZipFile(root/"catalog/municipal_cross_discovery.zip") as z:candidates=json.loads(z.read(z.namelist()[0]))["candidates"]
    old=[];completed=set()
    for f in snap.glob("source-*.json"):
        d=json.loads(f.read_text());old+=d["resources"];completed.add(d["source"])
    j=Job(root,providers,candidates,old)
    def run(key):
        if key in completed:return
        try:
            if key in DATAEYE:r,d,policy,pu=j.eye(key,DATAEYE[key])
            elif key in CKAN:r,d,policy,pu=j.ckan(key,CKAN[key])
            else:r,d,policy,pu=j.shira(key,SHIRASAGI[key])
            if policy:(snap/(key+"-policy.html")).write_bytes(policy)
            json_write(snap/("source-"+key+".json"),{"source":key,"discovery":d,"policy_url":pu,"resources":r})
            print("SOURCE_COMPLETE",key,dict(collections.Counter(x["status"] for x in r)),flush=True)
        except Exception as e:print("SOURCE_CRASH",key,repr(e),flush=True)
    with cf.ThreadPoolExecutor(max_workers=10) as ex:list(ex.map(run,a.groups.split(",")))
if __name__=="__main__":main()

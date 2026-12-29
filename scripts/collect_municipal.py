"""Collect point/facility data from current municipal CKAN catalogs, preserving original bytes."""
import argparse,collections,concurrent.futures as cf,hashlib,io,json,pathlib,re,urllib.parse as up,zipfile
from collect_bodik import get,now,json_write,csv_info

PORTALS={
 "bodik":"https://data.bodik.jp",
 "nasu":"https://opendata-nasu.opendatastack.jp",
 "aizu":"https://data.data4citizen.jp",
 "utsunomiya":"https://catalog.city.utsunomiya.tochigi.jp",
 "sapporo":"https://ckan.pf-sapporo.jp",
 "minato":"https://opendata.city.minato.tokyo.jp",
 "tokyo":"https://catalog.data.metro.tokyo.lg.jp",
 "kanagawa":"https://catalog.opendata.pref.kanagawa.jp",
 "kanazawa":"https://catalog-data.city.kanazawa.ishikawa.jp",
 "gifu":"https://gifu-opendata.pref.gifu.lg.jp",
 "yamaguchi":"https://yamaguchi-opendata.jp/ckan",
 "takamatsu":"https://opendata.smartcity-takamatsu.jp/ckan",
 "shizuoka":"https://ckan.pref.shizuoka.jp",
 "niigata":"https://opendata.city.niigata.lg.jp",
}
Q=" OR ".join("title:"+x for x in ["観光","文化財","温泉","博物館","美術館","史跡","神社","仏閣","公園","名勝","資料館","道の駅","自然歩道"])
RELEVANT=re.compile("観光|文化財|温泉|博物館|美術館|史跡|神社|仏閣|公園|名勝|資料館|道の駅|自然歩道|景勝")
NOISE=re.compile("統計|利用者|入込|観光客|来訪|月報|年報|調査|予算|決算|計画|協議会|会議|広報|だより|写真|画像|動画|パンフ|入館|入場|アンケート|件数|開館日|行事|イベント|事業|地価|登記|航空|報告|条例|評価|構想|発掘|紀要|図書|収蔵|所蔵|管理|職員|助成|修繕|面積|整備状況|満足度|募集|公募|駐車場|アクセス解析|Wi-Fi|Ｗｉ|行政基礎資料|市勢要覧|観覧者|公衆トイレ|下水|乗降|航空レーザ|観光交流客|公園数|公園愛護|公園の状況|公園の概要|水質汚濁|水質検査|水質測定|観光ガイドブック|温泉規制|特別保護地域|保護地域|水道|ごみ|認可|許可|営業許可|許認可|料金表")
RESTRICT=re.compile(r"転載禁止|再配布禁止|二次利用禁止|商用利用禁止|営利目的.{0,12}禁止|無断転載|非商用|非営利|CC[ -]BY[ -]NC|CC[ -]BY[ -]ND",re.I)
FORMAT={"CSV":"csv","XLSX":"xlsx","GEOJSON":"geojson","JSON":"json","KML":"kml"}
def sha(b):return hashlib.sha256(b).hexdigest()
def eligible(t):return bool(RELEVANT.search(t) and not NOISE.search(t))
def license_of(d):
    id=(d.get("license_id") or "").lower().strip()
    url=(d.get("license_url") or "").lower()
    if re.search(r"creativecommons\.org/licenses/by/(4\.0|3\.0|2\.1|2\.0)(?:/|$)",url):
        return d.get("license_id") or "CC-BY",d["license_url"]
    if id in {"cc-by-40-intl","cc-by-4.0","cc-by4.0"}:return "CC-BY-4.0","https://creativecommons.org/licenses/by/4.0/"
    if id in {"cc-by-21-jp","cc-by-2.1","cc-by2.1"}:return "CC-BY-2.1-JP","https://creativecommons.org/licenses/by/2.1/jp/"
    if id=="cc-by" and (not url or "opendefinition.org/licenses/cc-by" in url):return "CC-BY (catalog label; version unspecified)",d.get("license_url")
    if id in {"cc0","cc-zero"}:return "CC0","https://creativecommons.org/publicdomain/zero/1.0/"
    return None,None
def page_search(base):
    p=[];start=0
    while True:
        uri=base+"/api/3/action/package_search?"+up.urlencode({"q":Q,"rows":100,"start":start,"sort":"name asc"})
        b,_=get(uri,40*1024*1024);d=json.loads(b)["result"];a=d["results"];p.extend(a);start+=len(a)
        if not a or start>=d["count"]:break
        if start>=3000:break
    return p
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",default=".");ap.add_argument("--workers",type=int,default=6);args=ap.parse_args()
    root=pathlib.Path(args.out);mfile=root/"data/manifests/municipal.json";prev=json.loads(mfile.read_text()) if mfile.exists() else {}
    prior_ids=set();prior_urls=set();prior_hash=set()
    for n in ("bodik","regional","regional_supplement"):
        m=json.loads((root/f"data/manifests/{n}.json").read_text())
        for r in m["resources"]:
            if r["status"] not in {"downloaded","saved"}:continue
            prior_ids.add(r.get("resource_id"));prior_urls.update([r.get("resource_url"),r.get("resolved_url")]);prior_hash.add(r.get("sha256"))
    # Reruns never discard valid existing data. Reuse the complete manifest unless explicitly replaced.
    if prev.get("complete"):
        print("Existing snapshot found; preserve originals",flush=True);return
    def discover(kv):
        key,base=kv
        try:
            rows=page_search(base)
            print("DISCOVER",key,len(rows),flush=True)
            return key,base,rows,None
        except Exception as e:print("DISCOVER_FAIL",key,str(e),flush=True);return key,base,[],str(e)
    with cf.ThreadPoolExecutor(max_workers=5) as pool:domains=list(pool.map(discover,PORTALS.items()))
    records=[];seen=set()
    for key,base,items,err in domains:
        for d in items:
            t=d.get("title","")
            if not eligible(t):continue
            lic,lu=license_of(d)
            org=d.get("organization") or {}
            pub=org.get("title") or d.get("author") or key
            if key=="sapporo" and not re.search("札幌市|札幌圏|自治体",pub):continue
            for r in d.get("resources",[]):
                fmt=(r.get("format") or "").upper().strip()
                url=r.get("url");id=r.get("id")
                if fmt not in FORMAT or not url or not id or id in seen:continue
                seen.add(id)
                if NOISE.search(r.get("name") or ""):continue
                page=base+"/dataset/"+d["name"]
                rec={"source":key,"publisher":pub,"dataset_title":t,"dataset_id":d["id"],"dataset_url":page,"catalog_api_url":base+"/api/3/action/package_show?id="+up.quote(d["name"]),"resource_id":id,"resource_name":r.get("name"),"resource_url":url,"format":fmt,"license_id":lic,"license_url":lu,"catalog_license_id":d.get("license_id"),"catalog_license_title":d.get("license_title"),"catalog_license_url":d.get("license_url"),"metadata_modified":d.get("metadata_modified"),"resource_modified":r.get("last_modified"),"attribution":f"出典：{pub}「{t}」（{page}）"}
                if id in prior_ids or url in prior_urls:rec["status"]="prior_resource"
                elif not lic or RESTRICT.search((d.get("notes") or "")+" "+(r.get("description") or "")):rec["status"]="license_review"
                elif not url.startswith("https://"):rec["status"]="link_review"
                else:rec["status"]="candidate"
                records.append(rec)
    print("CANDIDATES",collections.Counter(r["status"] for r in records),flush=True)
    cache=root/"data/raw/municipal";cache.mkdir(parents=True,exist_ok=True)
    def collect(r):
        if r["status"]!="candidate":return r
        try:
            data,resolved=get(r["resource_url"])
            h=sha(data)
            if h in prior_hash:return dict(r,status="prior_exact_bytes",sha256=h,bytes=len(data))
            extra={}
            fmt=r["format"]
            if fmt=="CSV":
                enc,n,header=csv_info(data)
                if RESTRICT.search(",".join(header)):return dict(r,status="license_review")
                extra=dict(encoding=enc,rows=n,columns_count=len(header))
            elif fmt=="XLSX":
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    if "xl/workbook.xml" not in z.namelist() or z.testzip():raise ValueError("not XLSX")
                    if "xl/sharedStrings.xml" in z.namelist() and RESTRICT.search(z.read("xl/sharedStrings.xml").decode("utf-8","replace")):return dict(r,status="license_review")
                    extra["worksheets"]=sum(n.startswith("xl/worksheets/sheet") and n.endswith(".xml") for n in z.namelist())
            elif fmt in {"GEOJSON","JSON"}:
                d=json.loads(data)
                if not isinstance(d,(dict,list)):raise ValueError("not structured JSON")
                if isinstance(d,dict) and isinstance(d.get("features"),list):extra["features"]=len(d["features"])
            else:
                import xml.etree.ElementTree as ET
                if "kml" not in ET.fromstring(data).tag.lower():raise ValueError("not KML")
            member=r["source"]+"/"+re.sub(r"[^a-zA-Z0-9_-]","_",r["resource_id"])+"."+FORMAT[fmt]
            dest=cache/member;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
            print("OK",r["source"],r["publisher"],r["dataset_title"],extra.get("rows",len(data)),flush=True)
            return dict(r,status="downloaded",resolved_url=resolved,retrieved_at=now(),bytes=len(data),sha256=h,member=member,**extra)
        except Exception as e:
            print("FAIL",r["source"],r["dataset_title"],str(e),flush=True)
            return dict(r,status="failed",error=str(e))
    with cf.ThreadPoolExecutor(max_workers=max(1,min(args.workers,6))) as pool:rs=list(pool.map(collect,records))
    # Deduplicate actual SHA-256 across the batch, keeping evidence for identical copies.
    unique={};saved=[]
    for r in rs:
        if r["status"]!="downloaded":continue
        if r["sha256"] in unique:
            r["status"]="duplicate_exact_bytes";r["duplicate_of"]=unique[r["sha256"]]["resource_id"];continue
        unique[r["sha256"]]=r;saved.append(r)
    out=root/"data/archives/municipal";out.mkdir(parents=True,exist_ok=True)
    for source in sorted({r["source"] for r in saved}):
        batch=[r for r in saved if r["source"]==source]
        batches=[[]];total=0
        for r in batch:
            if batches[-1] and total+r["bytes"]>1_200_000:batches.append([]);total=0
            batches[-1].append(r);total+=r["bytes"]
        for i,part in enumerate(batches,1):
            archive=out/f"{source}-{i:03}.zip"
            with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for r in part:
                    z.write(cache/r["member"],r["member"]);r["archive"]=archive.relative_to(root).as_posix();r["archive_member"]=r.pop("member")
            with zipfile.ZipFile(archive) as z:
                for r in part:assert sha(z.read(r["archive_member"]))==r["sha256"]
    m={"complete":True,"retrieved_at":now(),"source_errors":{key:err for key,_,_,err in domains if err},"status_counts":dict(collections.Counter(r["status"] for r in rs)),"original_files":len(saved),"original_bytes":sum(r["bytes"] for r in saved),"csv_rows":sum(r.get("rows",0) for r in saved),"publishers":len({r["publisher"] for r in saved}),"resources":rs}
    json_write(mfile,m)
    cp=root/"data/manifests/coverage.json";c=json.loads(cp.read_text())
    for field,key in [("original_files","municipal_originals"),("original_bytes","municipal_original_bytes"),("csv_rows","municipal_csv_rows")]:
        c[field]+=m[field]-c.get(key,0);c[key]=m[field]
    json_write(cp,c)
    print("SUMMARY",json.dumps({k:v for k,v in m.items() if k!="resources"},ensure_ascii=False),flush=True)
if __name__=="__main__":main()

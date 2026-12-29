"""Discover municipal tourism data in official SHIRASAGI portals, check resource licences, archive originals."""
import argparse,collections,concurrent.futures as cf,hashlib,html,io,json,pathlib,re,urllib.parse as up,zipfile
from collect_bodik import get,now,json_write,csv_info
from collect_municipal import eligible,NOISE,RESTRICT,FORMAT

PORTALS={
 "harp":("01","https://www.harp.lg.jp/opendata","https://www.harp.lg.jp/opendata/terms.html","https://creativecommons.org/licenses/by/4.0/"),
 "aomori":("02","https://opendata.pref.aomori.lg.jp","https://opendata.pref.aomori.lg.jp/privacy.html","https://creativecommons.org/licenses/by/4.0/"),
 "shizuoka":("22","https://opendata.pref.shizuoka.jp","https://opendata.pref.shizuoka.jp/faq/docs/4361.html","https://creativecommons.org/licenses/by/2.1/jp/"),
 "tottori":("31","https://odp-pref-tottori.tori-info.co.jp","https://odp-pref-tottori.tori-info.co.jp/license.html",None),
 "tokushima":("36","https://opendata.pref.tokushima.lg.jp","https://opendata.pref.tokushima.lg.jp/faq/docs/2270.html","https://creativecommons.org/licenses/by/4.0/"),
}
TERMS=["観光施設","文化財一覧","指定文化財","温泉施設","観光スポット","博物館一覧"]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");p.add_argument("--max-pages",type=int,default=4);p.add_argument("--refresh",action="store_true");p.add_argument("--portals",default=",".join(PORTALS));p.add_argument("--snapshot",default="shirasagi");a=p.parse_args()
    root=pathlib.Path(a.out);out=root/"data/archives"/a.snapshot;out.mkdir(parents=True,exist_ok=True)
    mfile=root/"data/manifests"/(a.snapshot+".json")
    if not a.refresh and mfile.exists() and json.loads(mfile.read_text()).get("complete"):print("Preserve prior snapshot");return
    known_hash=set();known_url=set()
    for n in ["bodik","regional","regional_supplement","municipal"]:
        m=root/f"data/manifests/{n}.json"
        if not m.exists():continue
        for r in json.loads(m.read_text()).get("resources",[]):
            if r.get("status")=="downloaded":known_hash.add(r.get("sha256"));known_url.update([r.get("resource_url"),r.get("resolved_url")])
    def one(kv):
        key,(pref,base,policy,lic_url)=kv;pages={};errors=[];truncated=[]
        for term in TERMS:
            url=base+"/dataset/search/?"+up.urlencode({"s[keyword]":term})
            for i in range(a.max_pages):
                try:
                    body,_=get(url);s=body.decode("utf-8","replace")
                    for path,title in re.findall(r'<h2>\s*<a\s+href="([^"]*/dataset/\d+\.html)"[^>]*>(.*?)</a>',s,re.S):
                        title=html.unescape(re.sub("<[^>]+>","",title)).strip()
                        if eligible(title) or ("自治体標準" in title and "データセット" in title):
                            pages[up.urljoin(base+"/",path)]=title
                    nxt=re.search(r'<a\s+rel="next"\s+href="([^"]+)"',s)
                    if not nxt:break
                    url=up.urljoin(base+"/",html.unescape(nxt.group(1)))
                    if i==a.max_pages-1:truncated.append(term)
                except Exception as e:errors.append({"query":term,"error":str(e)});break
        if key=="shizuoka":pages[base+"/dataset/9558.html"]="国・県指定文化財データ一覧"
        print("DISCOVER",key,len(pages),"truncated",truncated,flush=True)
        records=[];datafiles=[];policy_evidence=None
        try:policy_evidence=get(policy)[0]
        except Exception as e:errors.append({"policy":policy,"error":str(e)})
        for page,title in pages.items():
            try:
                pbody,_=get(page);s=pbody.decode("utf-8","replace")
                mt=re.search(r'href="([^"]*/api/package_show\?id=[^"]+)"',s)
                if not mt:raise ValueError("API link not found")
                api=up.urljoin(base+"/",html.unescape(mt.group(1)));raw,_=get(api);d=json.loads(raw)["result"]
                title=d.get("name",title);state=d.get("state")
                if state!="public":continue
                pub=d.get("author") or key
                for x in d.get("resources",[]):
                    fmt=(x.get("format") or "").upper()
                    if fmt not in ("CSV","XLSX","GEOJSON","JSON"):continue
                    rn=x.get("name") or x.get("filename") or "";candidate=title+" "+rn
                    if not eligible(candidate) and not eligible(rn):continue
                    if NOISE.search(rn):continue
                    # General municipal standard bundle only collect explicitly tourism/culture named resources.
                    if not eligible(title) and not eligible(rn):continue
                    license_label=(x.get("license") or {}).get("name","")
                    url=x.get("download_url") or x.get("url")
                    rec={"prefecture_code":pref,"source":key,"publisher":pub,"dataset_title":title,"dataset_url":page,"catalog_api_url":api,"resource_id":x.get("uuid"),"resource_name":rn,"resource_url":url,"format":fmt,"resource_modified":x.get("updated"),"license_label":license_label,"policy_url":policy,"attribution":f"出典：{pub}「{title}」（{page}）"}
                    if not re.fullmatch(r"表示[（(]CC BY[）)]",license_label) or RESTRICT.search((x.get("text") or "")+" "+(d.get("text") or "")) or not policy_evidence:
                        records.append(dict(rec,status="license_review"));continue
                    rec["license_url"]=lic_url;rec["license_id"]="CC BY" if not lic_url else "CC BY "+("4.0" if "4.0" in lic_url else "2.1 JP")
                    if url in known_url or x.get("url") in known_url:records.append(dict(rec,status="prior_resource"));continue
                    if not url or not url.startswith("https://"):records.append(dict(rec,status="link_review"));continue
                    try:
                        data,resolved=get(url);h=sha(data)
                        if h in known_hash:records.append(dict(rec,status="prior_exact_bytes",sha256=h));continue
                        extra={}
                        if fmt=="CSV":
                            enc,n,header=csv_info(data);extra={"encoding":enc,"rows":n,"columns_count":len(header)}
                        elif fmt=="XLSX":
                            with zipfile.ZipFile(io.BytesIO(data)) as z:
                                if z.testzip() or "xl/workbook.xml" not in z.namelist():raise ValueError("not XLSX")
                                if "xl/sharedStrings.xml" in z.namelist() and RESTRICT.search(z.read("xl/sharedStrings.xml").decode("utf-8","replace")):records.append(dict(rec,status="license_review"));continue
                        else:
                            obj=json.loads(data)
                            if not isinstance(obj,(dict,list)):raise ValueError("not structured JSON")
                        member=f"{x['uuid']}.{FORMAT[fmt]}"
                        rec.update(status="downloaded",resolved_url=resolved,retrieved_at=now(),bytes=len(data),sha256=h,archive_member=member,**extra)
                        datafiles.append((rec,data));records.append(rec)
                        print("OK",key,title,rn,extra.get("rows",len(data)),flush=True)
                    except Exception as e:records.append(dict(rec,status="failed",error=str(e)));print("FAIL",key,title,str(e),flush=True)
            except Exception as e:errors.append({"page":page,"error":str(e)})
        seen=set();dedup=[]
        for r,b in datafiles:
            if r["sha256"] in seen:r["status"]="duplicate_exact_bytes";continue
            seen.add(r["sha256"]);dedup.append((r,b))
        # Save source policy snapshot with each region; package raw bytes unmodified.
        batches=[[]];size=0
        for r,b in dedup:
            if batches[-1] and size+len(b)>1_200_000:batches.append([]);size=0
            batches[-1].append((r,b));size+=len(b)
        for i,part in enumerate(batches,1):
            if not part:continue
            archive=out/f"{key}-{i:03}.zip"
            with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                if policy_evidence:z.writestr("policy.html",policy_evidence)
                for r,b in part:
                    z.writestr(r["archive_member"],b);r["archive"]=archive.relative_to(root).as_posix();r["policy_sha256"]=sha(policy_evidence)
            with zipfile.ZipFile(archive) as z:
                for r,b in part:assert sha(z.read(r["archive_member"]))==r["sha256"]
        return key,records,{"discovered_datasets":len(pages),"search_page_cap":a.max_pages,"truncated_terms":truncated,"errors":errors}
    with cf.ThreadPoolExecutor(max_workers=5) as pool:results=list(pool.map(one,[(k,PORTALS[k]) for k in a.portals.split(",")]))
    rs=[r for _,rr,_ in results for r in rr];saved=[r for r in rs if r["status"]=="downloaded"]
    m={"complete":True,"retrieved_at":now(),"portals":{k:v for k,_,v in results},"status_counts":dict(collections.Counter(r["status"] for r in rs)),"original_files":len(saved),"original_bytes":sum(r["bytes"] for r in saved),"csv_rows":sum(r.get("rows",0) for r in saved),"resources":rs}
    json_write(mfile,m)
    # Coverage reconciled outside individual parallel jobs to avoid concurrent writers.
    print("SUMMARY",json.dumps({k:v for k,v in m.items() if k!="resources"},ensure_ascii=False),flush=True)
if __name__=="__main__":main()

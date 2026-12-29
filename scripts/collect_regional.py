"""Collect regional government data beyond BODIK, preserving raw bytes in per-region ZIPs."""
import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import pathlib
import re
import urllib.parse as up
import zipfile
from collections import Counter
from collect_bodik import get, now, json_write, csv_info

CC4 = "https://creativecommons.org/licenses/by/4.0/"
CC21 = "https://creativecommons.org/licenses/by/2.1/jp/"
PDL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
PORTALS = {
    "tokyo": ("13", "https://catalog.data.metro.tokyo.lg.jp/", None),
    "kanagawa": ("14", "https://catalog.opendata.pref.kanagawa.jp/", None),
    "toyama": ("16", "https://opdt.city.toyama.lg.jp/", "https://opdt.city.toyama.lg.jp/pages/faq"),
    "kanazawa": ("17", "https://catalog-data.city.kanazawa.ishikawa.jp/", "https://catalog-data.city.kanazawa.ishikawa.jp/ja/dataset/ishikawa-central-tourist"),
    "gifu": ("21", "https://gifu-opendata.pref.gifu.lg.jp/", "https://www.pref.gifu.lg.jp/page/75247.html"),
    "yamaguchi": ("35", "https://yamaguchi-opendata.jp/ckan/", "https://yamaguchi-opendata.jp/www/terms.html"),
    "takamatsu": ("37", "https://opendata.smartcity-takamatsu.jp/ckan/", "https://opendata.smartcity-takamatsu.jp/odp/tos/"),
}
QUERIES = ["title:観光", "title:文化財", 'title:"イベント一覧"']
FORMAT = {"CSV": "csv", "XLSX": "xlsx", "JSON": "json", "GEOJSON": "geojson"}
RESTRICTIONS = re.compile(r"転載禁止|再配布禁止|二次利用禁止|商用利用禁止|営利目的.*禁止|無断転載")
# Explicitly reviewed source pages; each entry is prefecture, publisher, dataset, resource, policy, license.
DIRECT = [
("01","苫小牧市","観光施設一覧","https://www.harp.lg.jp/opendata/dataset/1678.html","https://www.harp.lg.jp/opendata/dataset/1678/resource/4245/012131_tourism.csv","https://www.harp.lg.jp/opendata/terms.html","CC-BY-4.0"),
("02","青森市","観光施設一覧","https://www.city.aomori.aomori.jp/shisei/jouhokoukai/opendata/1006273/1006277.html","https://www.city.aomori.aomori.jp/_res/projects/default_project/_page_/001/006/277/tourist_facility.csv",CC4,"CC-BY-4.0"),
("03","奥州市","観光施設一覧","https://www.city.oshu.iwate.jp/opendata/3/3099.html","https://www.city.oshu.iwate.jp/material/files/group/3/032158_tourism.csv","https://www.city.oshu.iwate.jp/material/files/group/3/17210.pdf","CC-BY-4.0"),
("06","山形市","観光施設一覧","https://www.city.yamagata-yamagata.lg.jp/opendata/category/1007067/1002595.html","https://www.city.yamagata-yamagata.lg.jp/_res/projects/default_project/_page_/001/002/595/r7_062014_tourism.csv","https://www.city.yamagata-yamagata.lg.jp/_res/common/opendeta/1000082/opendeta_riyou.pdf","CC-BY-4.0"),
("08","日立市","観光施設一覧","https://www.city.hitachi.lg.jp/opendata/datalist/1009223.html","https://www.city.hitachi.lg.jp/_res/projects/default_project/_page_/001/009/223/082023_tourism2.csv",CC4,"CC-BY-4.0"),
("09","さくら市","観光施設一覧","https://www.city.tochigi-sakura.lg.jp/government/000052/000307/000476/p000109.html","https://www.city.tochigi-sakura.lg.jp/manage/contents/upload/61bb27e4f355d.csv",CC4,"CC-BY-4.0"),
("09","さくら市","温泉施設一覧","https://www.city.tochigi-sakura.lg.jp/government/000052/000307/000476/p000109.html","https://www.city.tochigi-sakura.lg.jp/manage/contents/upload/641152a7f3e01.csv",CC4,"CC-BY-4.0"),
("15","五泉市","観光施設一覧","https://www.city.gosen.lg.jp/organization/3/opendata/6403.html","https://www.city.gosen.lg.jp/material/files/group/1/152188_tourism_20260401.csv","https://www.city.gosen.lg.jp/material/files/group/1/gosenshiopendatariyokiyaku.pdf","CC-BY-4.0"),
("18","福井県","観光地一覧","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6.html","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6_d/fil/kankouti.csv","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/index.html#odl2","CC-BY-4.0"),
("18","福井県","福井ふるさと百景","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6.html","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6_d/fil/hyakkei.csv","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/index.html#odl2","CC-BY-4.0"),
("18","福井県","道の駅","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6.html","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/list_6_d/fil/mitinoeki.csv","https://www.pref.fukui.lg.jp/doc/dx-suishin/opendata/index.html#odl2","CC-BY-4.0"),
("22","静岡県","観光施設一覧","https://opendata.pref.shizuoka.jp/dataset/10451.html","https://opendata.pref.shizuoka.jp/dataset/10451/resource/75486/220001_tourism.csv","https://opendata.pref.shizuoka.jp/faq/docs/4361.html","CC-BY-2.1-JP"),
("31","鳥取市","観光施設一覧","https://odp-pref-tottori.tori-info.co.jp/dataset/1857.html","https://odp-pref-tottori.tori-info.co.jp/dataset/1857/resource/9559/312011_tourism.csv","https://www.city.tottori.lg.jp/uploaded/attachment/16861.pdf","CC-BY-4.0"),
("36","徳島県","公共施設一覧","https://opendata.pref.tokushima.lg.jp/dataset/4512.html","https://opendata.pref.tokushima.lg.jp/dataset/4512/resource/13648/360007_public_facility.csv","https://opendata.pref.tokushima.lg.jp/kiyaku.html","CC-BY"),
("39","高知市","観光施設一覧","https://www.city.kochi.kochi.jp/soshiki/39/tourism-opendata.html","https://www.city.kochi.kochi.jp/uploaded/attachment/143240.xlsx","https://www.city.kochi.kochi.jp/uploaded/attachment/97168.pdf","CC-BY-4.0"),
]
DATAEYE = [
("04","宮城県","https://miyagi.dataeye.jp/resources/368"),
("04","大和町","https://miyagi.dataeye.jp/resources/1466"),
("04","大衡村","https://miyagi.dataeye.jp/resources/1031"),
("04","塩竈市","https://miyagi.dataeye.jp/resources/867"),
("04","大崎市","https://miyagi.dataeye.jp/resources/883"),
("04","石巻市","https://miyagi.dataeye.jp/resources/927"),
("04","岩沼市","https://miyagi.dataeye.jp/resources/817"),
("34","広島市","https://hiroshima-opendata.dataeye.jp/resources/9858"),
("33","津山市","https://www.okayama-opendata.jp/resources/10001"),
("33","津山市","https://www.okayama-opendata.jp/resources/7007"),
("33","津山市","https://www.okayama-opendata.jp/resources/2874"),
]


def ckan(source, settings):
    pref, base, policy = settings
    entries = {}
    errors = []
    for q in QUERIES:
        try:
            start = 0
            while True:
                u = base + "api/3/action/package_search?" + up.urlencode({"q":q,"rows":100,"start":start,"sort":"name asc"})
                result = json.loads(get(u)[0])["result"]
                batch = result["results"]
                for p in batch:
                    entries[p["id"]] = p
                start += len(batch)
                if not batch or start >= result["count"]:
                    break
        except Exception as e:
            errors.append({"query":q,"error":str(e)})
    records = []
    for p in entries.values():
        lic_id = p.get("license_id") or ""
        lic_url = p.get("license_url") or ""
        license_key = None
        if re.search(r"creativecommons\.org/licenses/by/4\.0(?:/|$)", lic_url) or lic_id.lower() in {"cc-by-4.0","cc-by-40-intl"}:
            license_key = "CC-BY-4.0"
        elif lic_id.lower()=="cc-by" and policy:
            # Explicit CC BY catalog label; version supplied by reviewed portal policy only when supported.
            license_key = "CC-BY-4.0" if source in {"toyama","takamatsu","gifu"} else "CC-BY"
            if source=="yamaguchi":
                license_key = "CC-BY"
        for r in p.get("resources",[]):
            status = "candidate"
            if not license_key or RESTRICTIONS.search(p.get("notes") or "") or RESTRICTIONS.search(r.get("description") or ""):
                status="license_review"
            fmt=(r.get("format") or "").upper().strip()
            if status=="candidate" and fmt not in FORMAT:
                status="format_deferred"
            records.append({
                "prefecture_code":pref,"source":source,"publisher":(p.get("organization") or {}).get("title"),
                "title":p["title"],"dataset_url":base+"dataset/"+p["name"],"resource_id":r["id"],
                "resource_name":r.get("name"),"resource_url":r.get("url"),
                "format":fmt,"license_id":license_key or lic_id,"original_license_id":lic_id,
                "license_url":lic_url or (CC4 if license_key=="CC-BY-4.0" else None),
                "policy_url":policy,"status":status
            })
    return records, errors


def direct():
    for pref,publisher,title,page,url,policy,license_key in DIRECT:
        yield {"prefecture_code":pref,"source":"direct","publisher":publisher,"title":title,"dataset_url":page,
               "resource_url":url,"resource_name":up.urlsplit(url).path.rsplit("/",1)[-1],
               "resource_id":hashlib.sha256(url.encode()).hexdigest()[:24],
               "format":up.urlsplit(url).path.rsplit(".",1)[-1].upper(),"license_id":license_key,
               "license_url":CC4 if license_key=="CC-BY-4.0" else CC21 if license_key=="CC-BY-2.1-JP" else None,
               "policy_url":policy,"status":"candidate"}


def dataeye(pref,publisher,page):
    r={"prefecture_code":pref,"source":"dataeye","publisher":publisher,"title":"観光施設・位置情報","dataset_url":page,
       "resource_id":hashlib.sha256(page.encode()).hexdigest()[:24],"status":"license_review"}
    try:
        raw,_=get(page)
        s=raw.decode("utf-8")
        if "CC BY 4.0" in s and "CC BY-NC" not in s and "CC BY-SA" not in s:
            lic,lu="CC-BY-4.0",CC4
        elif "PDL1.0" in s or "公共データ利用規約第1.0版" in s:
            lic,lu="PDL1.0",PDL
        else:
            return r
        mt=re.search(r'<a[^>]+id="download-link-(?:file|url)"[^>]+href="([^"]+)"',s)
        if not mt:
            return dict(r,status="link_review",license_id=lic,license_url=lu)
        # DataEye resource page declares file format in metadata. Collect CSV only here.
        if not re.search(r'>\s*CSV\s*<',s,re.I):
            return dict(r,status="format_deferred",license_id=lic,license_url=lu)
        return dict(r,status="candidate",format="CSV",license_id=lic,license_url=lu,
                    resource_url=up.urljoin(page,mt.group(1)),resource_name=page.rsplit("/",1)[-1]+".csv",
                    policy_url=page)
    except Exception as e:
        return dict(r,status="failed",error=str(e))


def collect(out, r):
    if r["status"]!="candidate":
        return r
    try:
        data,resolved=get(r["resource_url"])
        ext=FORMAT[r["format"]]
        extra={}
        if ext=="csv":
            enc,rows,header=csv_info(data);extra={"encoding":enc,"rows":rows,"columns":header}
        elif ext=="xlsx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "xl/workbook.xml" not in z.namelist():raise ValueError("not XLSX")
                if "xl/sharedStrings.xml" in z.namelist() and RESTRICTIONS.search(z.read("xl/sharedStrings.xml").decode("utf-8","replace")):
                    return dict(r,status="restriction_review")
        else:
            obj=json.loads(data)
            if not isinstance(obj,(list,dict)):raise ValueError("unexpected JSON")
            if ext=="geojson" and isinstance(obj,dict):extra["features"]=len(obj.get("features",[]))
        ident=re.sub(r"[^a-zA-Z0-9_-]","_",r["resource_id"])
        path=pathlib.Path("data/raw/regional")/r["prefecture_code"]/r["source"]/(ident+"."+ext)
        target=out/path
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        return dict(r,status="downloaded",path=path.as_posix(),resolved_url=resolved,retrieved_at=now(),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),**extra)
    except Exception as e:
        return dict(r,status="failed",error=str(e))


def pack_archives(out, published, target_bytes=1_200_000):
    """Pack unchanged originals in bounded regional archives, preserving exact member names."""
    for pref in sorted({r["prefecture_code"] for r in published}):
        records=[r for r in published if r["prefecture_code"]==pref]
        batches=[]; batch=[]; n=0
        for r in records:
            if batch and n+r["bytes"]>target_bytes:
                batches.append(batch);batch=[];n=0
            batch.append(r);n+=r["bytes"]
        if batch:batches.append(batch)
        for i,batch in enumerate(batches,1):
            archive=pathlib.Path("data/archives/regional")/(pref+(".zip" if len(batches)==1 else f"-{i:03d}.zip"))
            dest=out/archive;dest.parent.mkdir(parents=True,exist_ok=True)
            with zipfile.ZipFile(dest,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for r in batch:
                    z.write(out/r["path"],r["path"]);r["archive"]=archive.as_posix();r["archive_member"]=r["path"]
            with zipfile.ZipFile(dest) as z:
                for r in batch:
                    assert hashlib.sha256(z.read(r["archive_member"])).hexdigest()==r["sha256"]


def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=pathlib.Path,default=pathlib.Path("."));ap.add_argument("--workers",type=int,default=6);args=ap.parse_args()
    out=args.out; records=list(direct());errors={}
    with cf.ThreadPoolExecutor(max_workers=5) as pool:
        for source,(r,e) in zip(PORTALS,pool.map(lambda it:ckan(*it),PORTALS.items())):
            records.extend(r)
            if e:errors[source]=e
        records.extend(pool.map(lambda a:dataeye(*a),DATAEYE))
    # Avoid duplicate resources within the same catalog; retain source-specific versions.
    records=list({(r["source"],r["resource_id"]):r for r in records}.values())
    json_write(out/"catalog/regional_discovery.json",{"retrieved_at":now(),"errors":errors,"resources":records})
    print("discovered",len(records),"errors",errors,flush=True)
    with cf.ThreadPoolExecutor(max_workers=max(1,min(args.workers,8))) as pool:
        results=[]
        for r in pool.map(lambda r:collect(out,r),records):
            results.append(r)
            if r["status"] in {"downloaded","failed"}:print(r["status"],r["prefecture_code"],r["publisher"],r["title"],r.get("rows",r.get("bytes",r.get("error"))),flush=True)
    published=[r for r in results if r["status"]=="downloaded"]
    pack_archives(out,published)
    m={"retrieved_at":now(),"search_errors":errors,"status_counts":dict(Counter(r["status"] for r in results)),
       "downloaded_rows":sum(r.get("rows",0) for r in published),"downloaded_bytes":sum(r["bytes"] for r in published),"resources":results}
    json_write(out/"data/manifests/regional.json",m)
    print("done",m["status_counts"],"rows",m["downloaded_rows"],flush=True)

if __name__=="__main__":main()

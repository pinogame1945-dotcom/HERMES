"""Archive the historical Ministry of Internal Affairs and Communications public cloud tourism CSVs."""
import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import pathlib
import re
import time
import urllib.parse as up
import zipfile
from collect_bodik import get, now, json_write, csv_info

HOST="https://ckan.odp.jig.jp"
LICENSE="https://creativecommons.org/licenses/by/2.1/jp/"
STAMP="2016-2017 catalogue metadata; individual observation/update dates may differ"
def digest(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");p.add_argument("--workers",type=int,default=4);a=p.parse_args()
    root=pathlib.Path(a.out);out=root/"data/archives/kcloud";out.mkdir(parents=True,exist_ok=True)
    mpath=root/"data/manifests/kcloud.json"
    old=json.loads(mpath.read_text()) if mpath.exists() else {}
    prior={x["resource_url"]:x for x in old.get("resources",[]) if x.get("status")=="downloaded"}
    def one(pref):
        name=f"jp-go-soumu-kcloud-kanko-{pref}-odp"
        page=f"{HOST}/dataset/{name}";api=f"{HOST}/api/3/action/package_show?id={name}"
        try:
            raw,_=get(api);pkg=json.loads(raw)["result"]
            if pkg.get("license_id")!="CC-BY-2.1" or pkg.get("organization",{}).get("name")!="jp-go-soumu-kcloud" or pkg.get("name")!=name:
                raise ValueError("source or license changed")
        except Exception as e:
            return pref,[],{"error":str(e),"dataset_url":page}
        rows=[];archive=out/f"{pref}.zip";tmp=archive.with_suffix(".tmp")
        existing=zipfile.ZipFile(archive) if archive.exists() else None
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            z.writestr("catalog-source.json",raw)
            for x in pkg["resources"]:
                if x.get("format","").upper()!="CSV":continue
                source=x.get("url","");match=re.fullmatch(r"https?://data\.odp\.jig\.jp/viewcsv/jp/go/soumu/kcloud/kanko_(\d{5})\.csv",source)
                r={"prefecture_code":pref,"publisher":"総務省公共クラウド","dataset_title":pkg["title"],"dataset_url":page,"catalog_api_url":api,"catalog_evidence":"catalog-source.json","catalog_evidence_sha256":digest(raw),"catalog_metadata_modified":pkg.get("metadata_modified"),"resource_id":x["id"],"resource_name":x.get("name"),"resource_url":source,"format":"CSV","license_id":"CC-BY-2.1-JP","license_url":LICENSE,"attribution":f"出典：総務省公共クラウド（{page}） / オープンデータプラットフォーム","source_period":STAMP}
                if not match or match.group(1)[:2]!=pref:
                    rows.append(dict(r,status="link_review"));continue
                code=match.group(1);r["municipality_code_5"]=code
                uri="https://"+source.split("://",1)[1];member=f"kanko_{code}.csv"
                try:
                    prev=prior.get(source)
                    if existing and prev and member in existing.namelist() and digest(existing.read(member))==prev["sha256"]:
                        data=existing.read(member);resolved=prev["resolved_url"];retrieved=prev["retrieved_at"]
                    else:
                        data,resolved=get(uri);retrieved=now();time.sleep(0.35)
                    enc,n,header=csv_info(data)
                    if not any("名称" in h for h in header) or not any("緯度" in h for h in header):
                        raise ValueError("not tourism CSV header")
                    z.writestr(member,data)
                    rows.append(dict(r,status="downloaded",archive=archive.relative_to(root).as_posix(),archive_member=member,resolved_url=resolved,retrieved_at=retrieved,bytes=len(data),sha256=digest(data),encoding=enc,rows=n,columns_count=len(header)))
                    print("OK",pref,code,n,flush=True)
                except Exception as e:
                    rows.append(dict(r,status="failed",error=str(e)));print("FAIL",pref,code,str(e),flush=True)
        if existing:existing.close()
        with zipfile.ZipFile(tmp) as z:
            if z.testzip():raise ValueError("archive CRC failed")
            for r in rows:
                if r["status"]=="downloaded" and digest(z.read(r["archive_member"]))!=r["sha256"]:raise ValueError("SHA mismatch")
        tmp.replace(archive)
        return pref,rows,{"dataset_url":page,"resources":len(rows),"saved":sum(r["status"]=="downloaded" for r in rows),"license":"CC BY 2.1 JP"}
    with cf.ThreadPoolExecutor(max_workers=max(1,min(a.workers,4))) as pool:
        results=list(pool.map(one,[f"{i:02}" for i in range(1,48)]))
    resources=[r for _,rs,_ in results for r in rs]
    records=[r for r in resources if r["status"]=="downloaded"]
    m={"retrieved_at":now(),"source_period":STAMP,"source":"Historical tourism datasets, not validated current opening status","catalogs":{pref:e for pref,_,e in results},"status_counts":dict(collections.Counter(r["status"] for r in resources)),"original_files":len(records),"original_bytes":sum(r["bytes"] for r in records),"csv_rows":sum(r["rows"] for r in records),"municipalities":len({r["municipality_code_5"] for r in records}),"prefectures":len({r["prefecture_code"] for r in records}),"resources":resources}
    json_write(mpath,m)
    cp=root/"data/manifests/coverage.json";c=json.loads(cp.read_text())
    for field,key in [("original_files","kcloud_originals"),("original_bytes","kcloud_original_bytes"),("csv_rows","kcloud_csv_rows")]:
        c[field]+=m[field]-c.get(key,0);c[key]=m[field]
    c["kcloud_municipalities"]=m["municipalities"];c["kcloud_prefectures"]=m["prefectures"];json_write(cp,c)
    print("SUMMARY",json.dumps({k:v for k,v in m.items() if k not in ("resources","catalogs")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()

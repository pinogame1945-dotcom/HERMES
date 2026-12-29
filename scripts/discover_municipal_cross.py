"""Index candidate source locators from the Japanese cross-catalog search API."""
import argparse,collections,concurrent.futures as cf,json,pathlib,urllib.parse as up,zipfile
from collect_bodik import get,now
BASE="https://search.ckan.jp/backend/api/package_search"
TERMS=["観光","文化財","温泉","博物館","美術館","神社","仏閣","史跡","名勝","景勝","資料館","公園","道の駅","登山","自然歩道"]
def query(term):
    found=[];start=0
    while True:
        url=BASE+"?"+up.urlencode({"q":"xckan_title:*"+term+"*","rows":100,"start":start})
        body,_=get(url,40*1024*1024);r=json.loads(body)["result"];page=r["results"];found.extend(page);start+=len(page)
        if not page or start>=r["count"]:break
        if start>=2000:raise RuntimeError(f"query {term} exceeds 2000 results; paginate or split")
    return term,found
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");a=p.parse_args()
    with cf.ThreadPoolExecutor(max_workers=4) as pool:raw=dict(pool.map(query,TERMS))
    unique={x["xckan_id"]:x for rows in raw.values() for x in rows}
    hosts=collections.Counter(up.urlsplit(x["xckan_site_url"]).netloc for x in unique.values())
    records=[dict(catalog_id=x["xckan_id"],title=x.get("xckan_title"),publisher_catalog=x.get("xckan_site_name"),dataset_url=x["xckan_site_url"],metadata_indexed_at=x.get("xckan_last_updated"),indexed_license_label=x.get("license_title") or x.get("license_id"),resource_formats=sorted({str(r.get("format","")).upper() for r in x.get("resources",[]) if r.get("format")})) for x in unique.values()]
    doc=dict(checked_at=now(),source_api=BASE,scope="Indexed candidates only. Verify current source terms and access before collection.",queries={q:len(v) for q,v in raw.items()},distinct_catalog_results=len(unique),distinct_catalog_hosts=len(hosts),host_counts=dict(hosts),candidates=sorted(records,key=lambda x:x["catalog_id"]))
    out=pathlib.Path(a.out)/"catalog/municipal_cross_discovery.zip";out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:z.writestr("municipal_cross_discovery.json",json.dumps(doc,ensure_ascii=False,indent=2).encode())
    print(len(unique),"catalog entries",len(hosts),"hosts")
if __name__=="__main__":main()

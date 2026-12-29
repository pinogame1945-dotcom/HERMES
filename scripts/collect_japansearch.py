"""Archive Japan Search CB1's public CC0 metadata API responses (no media files)."""
import argparse
import hashlib
import json
import pathlib
import time
import urllib.parse
import zipfile
from collect_bodik import get, now, json_write

DB = "https://jpsearch.go.jp/api/database/cb1"
ENDPOINT = "https://jpsearch.go.jp/api/item/scroll/jps-cross"
SOURCE = "https://jpsearch.go.jp/csearch/jps-cross?csid=jps-cross&f-db=cb1"
LICENSE = "https://creativecommons.org/publicdomain/zero/1.0/"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=".")
    args = parser.parse_args()
    root = pathlib.Path(args.out)
    target = root / "data/raw/japansearch/cb1"
    target.mkdir(parents=True, exist_ok=True)
    dp = root / "data/manifests/japansearch.json"
    if dp.exists():
        old = json.loads(dp.read_text())
        if old.get("complete") and all((root / r["path"]).is_file() and hashlib.sha256((root / r["path"]).read_bytes()).hexdigest() == r["sha256"] for r in old["files"]):
            print("Verified prior complete snapshot; no replacement", flush=True)
            return
    db, _ = get(DB)
    meta = json.loads(db)
    rights = meta.get("metadataRights", {})
    if meta.get("id")!="cb1" or meta.get("apiType")!="ok" or "creativecommons.org/publicdomain/zero/1.0" not in json.dumps(rights):
        raise RuntimeError("API scope or metadata licence changed")
    all_ids=set()
    pages=[]
    params={"f-db":"cb1"}
    expected=None
    for n in range(1,101):
        url=ENDPOINT+"?"+urllib.parse.urlencode(params)
        raw,_=get(url,30*1024*1024)
        d=json.loads(raw)
        hit=d["hit"]
        rows=d["list"]
        if expected is None: expected=hit
        if hit!=expected: raise RuntimeError("hit count changed during scroll")
        if not rows:
            if d.get("scrollId"): raise RuntimeError("unexpected empty page")
            break
        for item in rows:
            if item.get("common",{}).get("database")!="cb1" or not item.get("id","").startswith("cb1-"):
                raise RuntimeError("unexpected dataset")
            if item["id"] in all_ids: raise RuntimeError("duplicate API item")
            all_ids.add(item["id"])
        pages.append((f"page-{n:04}.json",raw,len(rows)))
        print(f"page {n}: {len(all_ids)}/{expected}",flush=True)
        if not d.get("scrollId"):
            break
        params={"scrollId":d["scrollId"]}
        time.sleep(0.6)
    if len(all_ids)!=expected:
        raise RuntimeError(f"incomplete collection: {len(all_ids)}/{expected}")
    # Preserve bytes provided by the API exactly, wrapping them in a local ZIP solely for storage.
    archive=target/"metadata-responses.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr("database.json",db)
        for name,raw,count in pages: z.writestr(name,raw)
    with zipfile.ZipFile(archive) as z:
        if z.testzip(): raise RuntimeError("archive CRC error")
    def record(name,raw,count,role):
        return {"archive_member":name,"path":str(archive.relative_to(root)),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"records":count,"role":role}
    members=[record("database.json",db,0,"license_evidence")]+[record(name,raw,count,"api_response") for name,raw,count in pages]
    gz=archive.read_bytes()
    result={"complete":True,"retrieved_at":now(),"publisher":"文化庁","service":"ジャパンサーチ","database_id":"cb1","source_url":SOURCE,"database_api_url":DB,"scroll_api_url":ENDPOINT,"metadata_license":"CC0 1.0","license_url":LICENSE,"contents_terms_url":"https://cb.bunka.go.jp/ja/pages/terms-of-use","media_files_downloaded":0,"source_reported_records":meta.get("recordCount"),"unique_metadata_records":len(all_ids),"api_response_pages":len(pages),"original_bytes":sum(r["bytes"] for r in members if r["role"]=="api_response"),"files":[{"path":str(archive.relative_to(root)),"bytes":len(gz),"sha256":hashlib.sha256(gz).hexdigest()}],"members":members,"notes":"Original API response bytes, including source text/coordinates and links (not the linked media). Item metadata count is not a count of distinct cultural sites. Content and thumbnail use have separate conditions."}
    json_write(dp,result)
    # Track API responses independently from downloadable files.
    cp=root/"data/manifests/coverage.json"
    c=json.loads(cp.read_text())
    c["japansearch_metadata_records"]=len(all_ids)
    c["japansearch_api_response_pages"]=len(pages)
    c["japansearch_api_original_bytes"]=result["original_bytes"]
    json_write(cp,c)
    print(json.dumps({k:result[k] for k in ["unique_metadata_records","api_response_pages","original_bytes"]}),flush=True)
if __name__=="__main__":
    main()

"""Archive explicitly open nationwide tourism / transportation reference originals."""
import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import pathlib
import shutil
import xml.etree.ElementTree as ET
import zipfile
from collect_bodik import get, now, json_write

def gis_counts(data, kind):
    counts = collections.Counter()
    def count(z, feature_names):
        if z.testzip() is not None:
            raise ValueError("corrupt ZIP")
        for filename in z.namelist():
            if not filename.endswith(".xml") or "META" in filename.upper():
                continue
            with z.open(filename) as f:
                for event, elem in ET.iterparse(f, events=["end"]):
                    tag = elem.tag.rsplit("}", 1)[-1]
                    if tag in feature_names:
                        counts[tag] += 1
                    elem.clear()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip() is not None:
            raise ValueError("corrupt ZIP")
        if kind == "rail":
            count(z, {"Station", "RailroadSection"})
        else:
            members = [n for n in z.namelist() if n.endswith(".zip")]
            if len(members) != 47:
                raise ValueError("expected 47 prefectural ZIPs")
            for n in members:
                with zipfile.ZipFile(io.BytesIO(z.read(n))) as nested:
                    count(nested, {"BusStop"})
            counts["prefecture_archives"] = len(members)
    if not counts:
        raise ValueError("no GIS features")
    return dict(counts)

def inspect(data, fmt, kind):
    if fmt == "zip":
        return gis_counts(data, kind)
    if fmt == "xlsx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.testzip() or "xl/workbook.xml" not in z.namelist():
                raise ValueError("not a valid XLSX")
            return {"worksheets": sum(n.startswith("xl/worksheets/sheet") and n.endswith(".xml") for n in z.namelist())}
    if fmt == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("not PDF")
    elif fmt == "html":
        if b"<html" not in data[:4096].lower() and b"<!doctype html" not in data[:4096].lower():
            raise ValueError("not HTML")
    return {}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=".")
    p.add_argument("--local-cache", help="Optional directory of exact already downloaded bytes named by source id")
    args = p.parse_args()
    out = pathlib.Path(args.out)
    discovery = json.loads((out / "catalog/national_discovery.json").read_text())
    path = out / "data/manifests/national.json"
    previous = json.loads(path.read_text()).get("records", []) if path.exists() else []
    previous = {r["id"]:r for r in previous if r["status"] == "saved"}
    def one(s):
        r = dict(s)
        dest = out / s["path"]
        try:
            cache = pathlib.Path(args.local_cache, s["id"]) if args.local_cache else None
            if dest.exists() and s["id"] in previous and hashlib.sha256(dest.read_bytes()).hexdigest() == previous[s["id"]]["sha256"]:
                return previous[s["id"]]
            data, url = (cache.read_bytes(), s["url"]) if cache and cache.is_file() else get(s["url"], 80 * 1024 * 1024)
            counts = inspect(data, s["format"], s.get("kind"))
            if not data:
                raise ValueError("empty response")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            r.update(status="saved", resolved_url=url, retrieved_at=now(), bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), counts=counts)
        except Exception as e:
            r.update(status="failed", error=str(e))
        print(s["id"], r["status"], r.get("bytes", r.get("error")), flush=True)
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        records = list(pool.map(one, discovery["sources"]))
    # Scope: dataset originals only; source/terms HTML snapshots are evidence, not extra data files.
    records_data = [r for r in records if r["status"] == "saved" and r.get("role") != "evidence"]
    originals = len(records_data)
    total_bytes = sum(r["bytes"] for r in records_data)
    features = collections.Counter()
    for r in records_data:
        features.update({k:v for k,v in r["counts"].items() if k in {"Station","RailroadSection","BusStop"}})
    m = {"generated_at":now(),"original_files":originals,"original_bytes":total_bytes,"gis_features":dict(features),"records":records,"failures":sum(r["status"] != "saved" for r in records)}
    json_write(path, m)
    coverage = out / "data/manifests/coverage.json"
    c = json.loads(coverage.read_text())
    c["original_files"] += originals - c.get("national_originals",0)
    c["original_bytes"] += total_bytes - c.get("national_original_bytes",0)
    c.update(national_originals=originals,national_original_bytes=total_bytes,national_gis_features=dict(features))
    json_write(coverage,c)
    print(json.dumps({k:v for k,v in m.items() if k!="records"},ensure_ascii=False),flush=True)

if __name__ == "__main__":
    main()

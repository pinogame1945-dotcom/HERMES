"""Find Japanese municipal tourism-related datasets and archive open CSV resources."""
import argparse
import concurrent.futures
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import re
import time
import urllib.parse
import urllib.error
import urllib.request

API = "https://data.bodik.jp/api/3/action/"
QUERIES = {
    "tourism_facilities": 'title:"観光施設一覧"',
    "tourist_attractions": 'title:"観光ポイント"',
    "cultural_properties": 'title:"文化財一覧"',
    "events": 'title:"イベント一覧"',
    "visitor_statistics": 'title:"観光入込客"',
}
MAX_BYTES = 20 * 1024 * 1024
LICENSE = "cc-by-40-intl"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
RESTRICTED = re.compile(r"転載禁止|再配布禁止|二次利用禁止|商用利用禁止|営利目的.*禁止|無断転載")
SAFE_ID = re.compile(r"^[a-zA-Z0-9_-]+$")


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def get(url, max_bytes=MAX_BYTES):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("HTTPS required")
    req = urllib.request.Request(url, headers={"User-Agent": "HERMES-Tourism-Data/0.1"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=35) as response:
                if urllib.parse.urlsplit(response.url).scheme != "https":
                    raise ValueError("insecure redirect")
                data = response.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise ValueError("file too large")
                return data, response.url
        except (OSError, TimeoutError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in {401, 403, 404, 410}:
                raise
            if attempt == 2:
                raise
            time.sleep(1 + attempt * 2)


def search(query):
    start = 0
    while True:
        url = API + "package_search?" + urllib.parse.urlencode(
            {"q": query, "rows": 100, "start": start, "sort": "name asc"}
        )
        payload = json.loads(get(url)[0])
        if not payload.get("success"):
            raise RuntimeError("CKAN search unsuccessful")
        result = payload["result"]
        batch = result["results"]
        yield from batch
        start += len(batch)
        if not batch or start >= result["count"]:
            return


def compact(p, category):
    org = p.get("organization") or {}
    return {
        "id": p["id"], "name": p["name"], "title": p["title"],
        "categories": [category],
        "publisher": org.get("title"), "publisher_id": org.get("name"),
        "source_url": "https://data.bodik.jp/dataset/" + p["name"],
        "license_id": p.get("license_id"), "license_title": p.get("license_title"),
        "license_url": p.get("license_url"), "modified": p.get("metadata_modified"),
        "restriction_hint": bool(RESTRICTED.search(p.get("notes") or "")),
        "resources": [
            {k: r.get(k) for k in ("id", "name", "url", "format", "size", "last_modified", "description")}
            for r in p.get("resources", [])
        ],
    }


def json_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def assess(p, r):
    if p["license_id"] != LICENSE:
        return "license_review"
    if not re.fullmatch(r"\d{6}", p.get("publisher_id") or ""):
        return "publisher_review"
    if p["restriction_hint"] or RESTRICTED.search(r.get("description") or ""):
        return "restriction_review"
    if (r.get("format") or "").upper() != "CSV":
        return "format_deferred"
    if not all(SAFE_ID.fullmatch(str(x or "")) for x in (p["id"], r["id"])):
        return "invalid_id"
    if not str(r.get("url") or "").startswith("https://"):
        return "url_review"
    return None


def csv_info(data):
    for encoding in ("utf-8-sig", "cp932", "shift_jis", "utf-16"):
        try:
            s = data.decode(encoding)
            # Reject HTML/error bodies or binary masquerading as CSV.
            if s.lstrip().startswith("<") or "\x00" in s:
                raise ValueError("not CSV")
            rows = csv.reader(io.StringIO(s, newline=""), strict=True)
            header = next(rows, [])
            if len(header) < 2:
                raise ValueError("not multi-column CSV")
            count = sum(1 for row in rows if any(cell.strip() for cell in row))
            return encoding, count, header
        except (UnicodeError, csv.Error, ValueError):
            continue
    raise ValueError("could not validate CSV")


def download(out, p, r):
    record = {
        "dataset_id": p["id"], "dataset_name": p["name"], "dataset_title": p["title"],
        "categories": p["categories"], "publisher": p["publisher"], "publisher_id": p["publisher_id"],
        "dataset_url": p["source_url"], "resource_id": r["id"], "resource_name": r["name"],
        "resource_url": r["url"], "license_id": p["license_id"],
        "license_url": p["license_url"] or (LICENSE_URL if p["license_id"] == LICENSE else None),
        "source_modified": r.get("last_modified"),
    }
    reason = assess(p, r)
    if reason:
        record["status"] = reason
        return record
    try:
        data, resolved_url = get(r["url"])
        encoding, rows, header = csv_info(data)
        path = pathlib.Path("data/raw/bodik") / p["publisher_id"] / p["id"] / (r["id"] + ".csv")
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        record.update(status="downloaded", path=path.as_posix(), retrieved_at=now(),
                      resolved_url=resolved_url, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                      encoding=encoding, rows=rows, columns=header)
    except Exception as e:
        record.update(status="failed", error=str(e))
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("."))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    datasets = {}
    search_errors = {}
    for category, query in QUERIES.items():
        try:
            for p in search(query):
                item = compact(p, category)
                previous = datasets.get(item["id"])
                if previous:
                    previous["categories"].append(category)
                else:
                    datasets[item["id"]] = item
        except Exception as e:
            search_errors[category] = str(e)
    entries = sorted(datasets.values(), key=lambda p: (p["publisher_id"] or "", p["id"]))
    json_write(args.out / "catalog/bodik_discovery.json", {
        "retrieved_at": now(), "api": API, "queries": QUERIES,
        "search_errors": search_errors, "datasets": entries,
    })
    pairs = [(p, r) for p in entries for r in p["resources"]]
    print(f"Discovered {len(entries)} datasets, {len(pairs)} resources; search errors: {search_errors}", flush=True)
    previous = {}
    manifest_path = args.out / "data/manifests/bodik.json"
    if manifest_path.exists():
        prior = json.loads(manifest_path.read_text(encoding="utf-8"))
        previous = {r["resource_id"]: r for r in prior["resources"] if r["status"] == "downloaded"}
    records = []
    seen = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.workers, 8))) as pool:
        for record in pool.map(lambda pair: download(args.out, *pair), pairs):
            seen.add(record["resource_id"])
            old = previous.get(record["resource_id"])
            # A temporary fetch failure must not erase a previously verified original.
            if record["status"] == "failed" and old and record["license_id"] == old["license_id"]:
                path = args.out / old["path"]
                if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == old["sha256"]:
                    record = dict(old, latest_attempt_status="failed", latest_attempt_error=record["error"],
                                  latest_attempt_at=now())
            records.append(record)
            if record["status"] in {"downloaded", "failed"}:
                print(record["status"], record["publisher"], record["resource_name"], record.get("rows", record.get("error")), flush=True)
    # Keep older originals that were no longer returned by the catalog, clearly marked.
    for rid, old in previous.items():
        if rid not in seen:
            path = args.out / old["path"]
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == old["sha256"]:
                records.append(dict(old, latest_attempt_status="not_listed", latest_attempt_at=now()))
    from collections import Counter
    json_write(args.out / "data/manifests/bodik.json", {
        "retrieved_at": now(), "search_errors": search_errors,
        "dataset_count": len(entries), "status_counts": dict(Counter(r["status"] for r in records)),
        "downloaded_rows": sum(r.get("rows", 0) for r in records),
        "downloaded_bytes": sum(r.get("bytes", 0) for r in records),
        "resources": records,
    })
    print("Done", Counter(r["status"] for r in records), flush=True)


if __name__ == "__main__":
    main()

"""Archive published aggregate data from Japan Tourism Agency's official statistics pages."""
import argparse
import concurrent.futures
import hashlib
import html.parser
import io
import pathlib
import re
import urllib.parse
import zipfile
from collections import Counter
from collect_bodik import get, now, json_write

BASE = "https://www.mlit.go.jp/kankocho/tokei_hakusyo/"
POLICY = "https://www.mlit.go.jp/kankocho/site-policy.html"
PDL = "https://www.digital.go.jp/resources/open_data/public_data_license_v1.0"
PAGES = {
    "inbound_spending": ("gaikokujinshohidoko.html", "インバウンド消費動向調査"),
    "domestic_spending": ("shohidoko.html", "旅行・観光消費動向調査"),
    "accommodation": ("shukuhakutokei.html", "宿泊旅行統計調査"),
    "visitor_statistics": ("irikomikyaku.html", "観光入込客統計に関する共通基準"),
}
REVIEW = re.compile(r"調査票|記入|個票|申請|入力|様式|テンプレート|転載禁止|商用利用禁止|再配布禁止|参考.*資料|正誤")


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.text = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join("".join(self.text).split())))
            self.href = None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def collect(out, record):
    if record["status"] != "candidate":
        return record
    try:
        data, resolved = get(record["resource_url"])
        if urllib.parse.urlsplit(resolved).hostname != "www.mlit.go.jp":
            raise ValueError("unexpected download host")
        ext = pathlib.PurePosixPath(urllib.parse.urlsplit(record["resource_url"]).path).suffix.lower()
        if ext == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "xl/workbook.xml" not in z.namelist():
                    raise ValueError("not an Excel workbook")
                if "xl/sharedStrings.xml" in z.namelist():
                    strings = z.read("xl/sharedStrings.xml").decode("utf-8", "replace")
                    if re.search(r"転載禁止|商用利用禁止|再配布禁止|二次利用禁止|無断転載", strings):
                        return dict(record, status="restriction_review")
        elif ext == ".xls":
            if not data.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
                raise ValueError("not an XLS workbook")
            # Legacy workbook rights notes need separate inspection.
            return dict(record, status="legacy_format_review", bytes=len(data), sha256=sha(data))
        else:
            raise ValueError("unsupported file format")
        name = pathlib.PurePosixPath(urllib.parse.urlsplit(record["resource_url"]).path).name
        if not re.fullmatch(r"[0-9]+\.xlsx", name, re.I):
            raise ValueError("unexpected resource name")
        path = pathlib.Path("data/raw/jta") / record["series"] / name
        target = out / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return dict(record, status="downloaded", path=path.as_posix(), bytes=len(data), sha256=sha(data),
                    resolved_url=resolved, retrieved_at=now())
    except Exception as e:
        return dict(record, status="failed", error=str(e))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("."))
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()
    out = args.out
    policy, _ = get(POLICY)
    if "PDL1.0" not in policy.decode("utf-8", "replace"):
        raise RuntimeError("site policy may have changed; review required")
    path = out / "catalog/jta_site_policy.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(policy)
    records, page_errors = [], {}
    for series, (slug, title) in PAGES.items():
        page = BASE + slug
        try:
            data, _ = get(page)
            parser = Links()
            parser.feed(data.decode("utf-8"))
            seen = set()
            for href, label in parser.links:
                url = urllib.parse.urljoin(page, href)
                parsed = urllib.parse.urlsplit(url)
                if parsed.scheme != "https" or parsed.hostname != "www.mlit.go.jp":
                    continue
                if not parsed.path.lower().endswith((".xlsx", ".xls")) or url in seen:
                    continue
                seen.add(url)
                records.append({
                    "series": series, "title": title, "label": label, "publisher": "観光庁",
                    "source_url": page, "resource_url": url, "license_id": "PDL1.0",
                    "policy_url": POLICY, "license_url": PDL,
                    "status": "content_review" if not label or REVIEW.search(label) else "candidate",
                })
        except Exception as e:
            page_errors[series] = str(e)
    json_write(out / "catalog/jta_discovery.json", {"collected_at": now(), "pages": PAGES,
               "page_errors": page_errors, "resources": records,
               "site_policy": {"url": POLICY, "snapshot": "catalog/jta_site_policy.html", "sha256": sha(policy)}})
    print("discovered", len(records), "page errors", page_errors, flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.workers, 8))) as pool:
        results = []
        for record in pool.map(lambda r: collect(out, r), records):
            results.append(record)
            if record["status"] in {"downloaded", "failed"}:
                print(record["status"], record["series"], record["label"], record.get("bytes", record.get("error")), flush=True)
    manifest = {"collected_at": now(), "page_errors": page_errors,
                "status_counts": dict(Counter(r["status"] for r in results)),
                "downloaded_bytes": sum(r.get("bytes", 0) for r in results if r["status"] == "downloaded"),
                "resources": results}
    json_write(out / "data/manifests/jta.json", manifest)
    print("done", manifest["status_counts"], flush=True)


if __name__ == "__main__":
    main()

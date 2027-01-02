#!/usr/bin/env python3
"""Build a local, non-deployable HERMES guide preview from existing archives."""
import argparse
import hashlib
import html
import json
import shutil
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
NORM = ROOT / "data/normalized"
ASSETS = ROOT / "web/preview"
PREFECTURES = (
    "Hokkaido Aomori Iwate Miyagi Akita Yamagata Fukushima Ibaraki Tochigi Gunma Saitama Chiba Tokyo Kanagawa "
    "Niigata Toyama Ishikawa Fukui Yamanashi Nagano Gifu Shizuoka Aichi Mie Shiga Kyoto Osaka Hyogo Nara "
    "Wakayama Tottori Shimane Okayama Hiroshima Yamaguchi Tokushima Kagawa Ehime Kochi Fukuoka Saga "
    "Nagasaki Kumamoto Oita Miyazaki Kagoshima Okinawa"
).split()
assert len(PREFECTURES) == 47

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def esc(value):
    return html.escape(str(value), quote=True)

def link(url, label):
    u = urlsplit(url)
    require(u.scheme == "https" and u.netloc, f"invalid source URL: {url}")
    return f'<a href="{esc(url)}">{esc(label)}</a>'

def read_archive(path):
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == 1, f"unexpected archive members {path}")
        return [json.loads(line) for line in z.read(z.namelist()[0]).splitlines()]

def checked_rows(layer, prefixes, deps):
    directory = NORM / layer
    manifest = directory / "summary.json"
    deps[str(manifest.relative_to(ROOT))] = sha(manifest.read_bytes())
    artifacts = [a for a in json.loads(manifest.read_bytes())["artifacts"] if a["path"].startswith(prefixes)]
    require(artifacts, f"no artifacts for {layer}")
    for a in artifacts:
        path = directory / a["path"]
        data = path.read_bytes()
        require(len(data) == a["bytes"] and sha(data) == a["sha256"], f"hash mismatch {path}")
        deps[str(path.relative_to(ROOT))] = a["sha256"]
        rows = read_archive(path)
        require(len(rows) == a["records"], f"count mismatch {path}")
        yield from rows

def keyed(rows):
    result = {}
    for r in rows:
        require(r["resource_id"] not in result, "duplicate resource ID")
        result[r["resource_id"]] = r
    return result

def layout(title, body, depth="", scripts=""):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive"><title>{esc(title)} | HERMES</title>
<link rel="stylesheet" href="{depth}style.css"></head><body>
<header><div class="shell"><a class="brand" href="{depth}index.html">HERMES</a><span class="preview">Editorial preview · Not for publication</span></div></header>
<main class="shell">{body}</main>
<footer><div class="shell">HERMES · Source-based travel guide preview</div></footer>{scripts}</body></html>"""

def detail(g):
    source = g["source_html"]
    address = ""
    if g["source_address"]:
        address = f'<dl class="meta"><dt>Source address</dt><dd lang="ja">{esc(g["source_address"])}</dd></dl>'
    photo = ""
    if g.get("photo"):
        ph = g["photo"]
        credit = ph["author"]
        if ph["requested_attribution"] and ph["requested_attribution"] != credit:
            credit += " / " + ph["requested_attribution"]
        scope = (" · " + ph["scope_note"]) if ph.get("scope_note") else ""
        asset_label = {"original": "Wikimedia original", "official_source_jpeg": "Official national park website photograph", "flickr_rendition": "Flickr source rendition"}.get(ph.get("rendered_asset_type"), "Wikimedia thumbnail")
        photo = (f'<figure class="place-photo"><img src="../photos/{esc(Path(ph["image_path"]).name)}" '
                 f'alt="{esc(g["title"])}" width="{ph["width"]}" height="{ph["height"]}">'
                 f'<figcaption>{esc(credit)} · {link(ph["file_page"], ph["file_title"])} · '
                 f'{link(ph["license_url"], ph["license_id"])} · {esc(asset_label)}, no local edits{esc(scope)}</figcaption></figure>')
    body = f"""<article class="detail"><a class="back" href="../index.html">All guides</a>
<p class="eyebrow">{esc(g["prefecture"])} · {esc(g["label"])}</p>
<h1>{esc(g["title"])}</h1><p class="ja" lang="ja">{esc(g["name_ja"])}</p>
{photo}<div class="description">{esc(g["description"])}</div>
{address}
<section class="source"><h2>Sources</h2>{source}</section>
<p class="note">Editorial preview. Current access, locations and item-specific rights have not been finally confirmed. This page is not a published visitor guide.</p></article>"""
    return layout(g["title"], body, "../")

def index(guides):
    opts = "".join(f'<option>{esc(p)}</option>' for p in PREFECTURES if any(g["prefecture"] == p for g in guides))
    body = f"""<h1>Explore Japan</h1>
<p class="intro">Browse {len(guides):,} English guide candidates from Japan's national parks and the Japan Tourism Agency.</p>
<div class="filters"><label for="search">Search<input type="search" id="search" placeholder="Place, park or prefecture"></label>
<label for="prefecture">Prefecture<select id="prefecture"><option value="">All prefectures</option>{opts}</select></label>
<label for="type">Guide source<select id="type"><option value="">All guides</option><option value="draft">HERMES drafts</option><option value="commentary">Japan Tourism Agency</option></select></label></div>
<p id="results" class="results" aria-live="polite"></p><div id="guide-grid" class="grid"></div>
<noscript>Enable JavaScript to search the guide list.</noscript><nav aria-label="Results pages" class="pager"><button id="prev" type="button">Previous</button><span id="page-number"></span><button id="next" type="button">Next</button></nav>"""
    return layout("Explore Japan", body, scripts='<script src="guides.js"></script><script src="index.js"></script>')

def build(out, include_photos=False):
    deps = {}
    release = keyed(checked_rows("tourism-release-v1", ("visitor-place-directory-", "visitor-experience-directory-"), deps))
    drafts = keyed(checked_rows("tourism-guide-v3", ("english-guide-drafts-",), deps))
    tagengo = keyed(checked_rows("tourism-tagengo-final-review-v5", ("conditional-guide-integration-",), deps))
    require(not drafts.keys() & tagengo.keys(), "overlapping guide source IDs")
    require((drafts.keys() | tagengo.keys()) <= release.keys(), "guide missing from directory")
    guides = []
    source_text_cache = {}
    for rid, d in sorted((drafts | tagengo).items()):
        r = release[rid]
        require(d["prefecture_code"] == r["prefecture_code"], f"prefecture mismatch: {rid}")
        pref = PREFECTURES[int(r["prefecture_code"])-1]
        g = dict(resource_id=rid, slug=sha(rid.encode())[:24], name_ja=r["name_ja"], prefecture=pref,
                 source_address=r.get("source_address"), publication_allowed=False)
        if rid in drafts:
            require(d["publication_status"] == "not_published", f"unexpected state {rid}")
            refs = d["evidence"]["sources"]
            require(refs and d["attribution_en"] and d["editing_notice_en"], f"missing draft source {rid}")
            credits = "".join("<p>"+link(s["source_url"], "Ministry of the Environment, Japan")+"</p>" for s in refs)
            g.update(kind="draft", title=d["name_en_draft"], description=d["description_en_draft"],
                     park=d["park_slug"], label="HERMES guide draft",
                     source_html=credits + f'<p>{esc(d["editing_notice_en"])}</p><p>{link(d["publisher_policy_url"], "Reuse policy")}</p>')
        else:
            require(d["final_review_state"] == "conditional_integration_candidate" and not d["publication_allowed"], f"unexpected state {rid}")
            path = ROOT / d["source_text_archive"]
            if path not in source_text_cache:
                deps[str(path.relative_to(ROOT))] = sha(path.read_bytes())
                source_text_cache[path] = {x["id"]: x["texts"].get("en") for x in read_archive(path)}
            original = source_text_cache[path][d["source_record_id"]]
            require(isinstance(original, str) and sha(original.encode()) == d["english_text_sha256_utf8"], f"original text mismatch {rid}")
            excerpt = original[d["excerpt_start_character"]:d["excerpt_end_character_exclusive"]]
            require(sha(excerpt.encode()) == d["excerpt_sha256_utf8"], f"excerpt mismatch {rid}")
            heading = original.splitlines()[0].strip()
            require(heading and d["program_notice_english"] and d["source_credit_label"], f"missing heading/credit {rid}")
            credit = link(d["source_url"], d["source_credit_label"])
            g.update(kind="commentary", title=heading, description=excerpt, park=None,
                     label="Japan Tourism Agency commentary",
                     source_html=f'<p>{credit}</p><p>{esc(d["program_notice_english"])}</p><p>Source creation year: {esc(d["source_creation_year"])}</p><p>{link(d["policy_urls"][0], "Reuse policy")} · {link(d["policy_urls"][1], "Usage notes")}</p>')
        require(g["title"] and g["description"], f"empty guide {rid}")
        guides.append(g)
    guides.sort(key=lambda g:(g["prefecture"],g["title"].casefold(),g["slug"]))
    require(len({g["slug"] for g in guides}) == len(guides), "duplicate page slug")
    out.mkdir(parents=True)
    (out/"guides").mkdir()
    photo_count = 0
    if include_photos:
        media = ROOT / "data/media"
        layers = sorted(media.glob("tourism-photo-v[0-9]*"))
        require(layers, "no photo layers")
        by_resource = {g["resource_id"]: g for g in guides}
        (out/"photos").mkdir()
        seen_photos = set()
        for layer in layers:
            manifest = layer / "manifest.json"
            deps[str(manifest.relative_to(ROOT))] = sha(manifest.read_bytes())
            photo_rows = json.loads(manifest.read_bytes())["photos"]
            for ph in photo_rows:
                g = by_resource[ph["resource_id"]]
                require(g["slug"] == ph["slug"] and "photo" not in g, "invalid or duplicate photo attachment")
                name = Path(ph["image_path"]).name
                require(name in {g["slug"]+".jpg",g["slug"]+".png"} and ph["image_path"] == "images/"+name, "unexpected image path")
                src = layer / "images" / name
                b = src.read_bytes()
                require(len(b) == ph["byte_size"] and sha(b) == ph["sha256"], f"photo hash mismatch: {src}")
                require(ph["sha256"] not in seen_photos, "duplicate photo content")
                seen_photos.add(ph["sha256"])
                require(bool(ph["author"] and ph["license_url"] and ph["file_page"]), "missing photo credit")
                deps[str(src.relative_to(ROOT))] = ph["sha256"]
                (out/"photos"/name).write_bytes(b)
                g["photo"] = ph
                photo_count += 1
    for g in guides:
        (out/"guides"/(g["slug"]+".html")).write_text(detail(g), encoding="utf-8")
    for asset in ["style.css", "index.js"]:
        src = ASSETS/asset
        deps[str(src.relative_to(ROOT))] = sha(src.read_bytes())
        shutil.copyfile(src, out/asset)
    # Index has no excerpts. Original commentary is reconstructed only in local preview detail pages.
    idx = [{k:g[k] for k in ("slug", "title", "name_ja", "prefecture", "kind", "park")} for g in guides]
    (out/"guides.js").write_text("window.HERMES_GUIDES="+json.dumps(idx,ensure_ascii=True,separators=(",",":"))+";\n",encoding="utf-8")
    (out/"index.html").write_text(index(guides), encoding="utf-8")
    summary = dict(schema_version="tourism-site-preview-v1", directory_candidates_preserved=len(release),
                   guide_candidates=len(guides), draft_guides=len(drafts), original_commentary_candidates=len(tagengo),
                   guide_prefectures=len({g["prefecture"] for g in guides}),
                   guide_pages=len(guides), html_pages=len(guides)+1, publication_allowed=0,
                   photographs_displayed=photo_count, map_pins_displayed=0, build_mode="local_editorial_preview_only",
                   prefecture_counts=dict(sorted(Counter(g["prefecture"] for g in guides).items())),
                   input_sha256=dict(sorted(deps.items())),
                   html_sha256={p.relative_to(out).as_posix():sha(p.read_bytes()) for p in sorted(out.rglob("*.html"))})
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return summary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new output directory outside the repository")
    parser.add_argument("--photos", action="store_true", help="include the collected photo layers in local preview")
    args = parser.parse_args()
    out = args.out.resolve()
    require(not out.is_relative_to(ROOT), "output must be outside repository to avoid unintentional publication")
    require(not out.exists(), "choose a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        result = build(Path(tmp)/"site", include_photos=args.photos)
        (Path(tmp)/"site").rename(out)
    print(json.dumps({k:v for k,v in result.items() if k not in ("input_sha256","html_sha256")},ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()

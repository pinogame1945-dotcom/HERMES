#!/usr/bin/env python3
"""Build append-only guide, reference and photo-preparation layers from checked inputs."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, csv, hashlib, io, json, unicodedata, zipfile

ROOT = Path(__file__).resolve().parents[1]
NORM = ROOT / "data/normalized"
EDITORIAL = ROOT / "data/editorial/tourism-guide-v1"
DEFAULT = NORM / "tourism-guide-v1"
EDITORIAL_V2 = ROOT / "data/editorial/tourism-guide-v2"
EDITORIAL_V3 = ROOT / "data/editorial/tourism-guide-v3"
PRIORITY = "editorial_preparation_source_evidence_corroborated"
REVIEW_DATE = "2026-12-31"
PARK_POLICY = "https://www.env.go.jp/mail.html"
TAGENGO_POLICY = "https://www.mlit.go.jp/tagengo-db/sitepolicy.html"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def dump(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

def require(condition, msg):
    if not condition:
        raise ValueError(msg)

def checked(root, prefixes, dependencies):
    path = root / "summary.json"
    manifest = path.read_bytes()
    dependencies[path.relative_to(ROOT).as_posix()] = sha(manifest)
    selected = [a for a in json.loads(manifest)["artifacts"] if a["path"].startswith(prefixes)]
    require(selected, f"no matching archives: {root} {prefixes}")
    for a in sorted(selected, key=lambda r: r["path"]):
        path = root / a["path"]
        data = path.read_bytes()
        require(len(data) == a["bytes"] and sha(data) == a["sha256"], f"hash mismatch {path}")
        rel = path.relative_to(ROOT).as_posix()
        dependencies[rel] = a["sha256"]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = z.namelist()
            require(len(members) == 1 and members[0] in ("records.jsonl", "texts.jsonl", "sources.jsonl", "directory.jsonl", "preparation.jsonl"), f"unexpected ZIP members {path}")
            require(not a.get("member") or a["member"] == members[0], f"manifest member mismatch {path}")
            rows = [json.loads(line) for line in z.read(members[0]).splitlines()]
        require(len(rows) == a["records"], f"count mismatch {path}")
        yield from ((row, rel) for row in rows)

def keyed(rows, key):
    out = {}
    for row, rel in rows:
        require(row[key] not in out, f"duplicate {key}: {row[key]}")
        out[row[key]] = (row, rel)
    return out

def tsv(path, dependencies):
    data = path.read_bytes()
    dependencies[path.relative_to(ROOT).as_posix()] = sha(data)
    return list(csv.DictReader(io.StringIO(data.decode("utf-8")), delimiter="\t"))

def norm(name):
    return unicodedata.normalize("NFKC", name or "").strip().casefold()

def counters(values):
    return dict(sorted(Counter(values).items()))

def emit(out, prefix, member, rows, artifacts, chunk=3000):
    for i in range(0, len(rows), chunk):
        part = rows[i:i+chunk]
        path = out / f"{prefix}-{i // chunk + 1:03d}.zip"
        raw = ("\n".join(map(dump, part)) + "\n").encode()
        zi = zipfile.ZipInfo(member, (1980, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.create_system = 3
        zi.external_attr = 0o100644 << 16
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            z.writestr(zi, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        data = path.read_bytes()
        artifacts.append(dict(path=path.name, member=member, records=len(part), bytes=len(data), sha256=sha(data)))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--version", choices=("v1", "v2", "v3"), default="v1")
    args = parser.parse_args()
    is_v2 = args.version in ("v2", "v3")
    is_v3 = args.version == "v3"
    out = args.out or (NORM / f"tourism-guide-{args.version}")
    for version in ("v1", "v2", "v3"):
        require(version == args.version or out.resolve() != (NORM / f"tourism-guide-{version}").resolve(), f"{args.version} must not overwrite {version}")
    out.mkdir(parents=True, exist_ok=True)
    deps = {}
    rel = keyed(checked(NORM / "tourism-release-v1", ("visitor-place-directory-", "visitor-experience-directory-"), deps), "resource_id")
    prep = keyed(checked(NORM / "tourism-readiness-v1", ("editorial-preparation-",), deps), "resource_id")
    require(rel.keys() == prep.keys(), "release and readiness candidate IDs differ")
    base = NORM / "v1"
    recs = keyed(checked(base, ("national_park_spots-records-", "forest_recreation-records-", "tagengo-records-"), deps), "id")
    texts = keyed(checked(base, ("national_park_spots-texts-", "forest_recreation-texts-", "tagengo-texts-"), deps), "id")
    src = keyed(checked(base, ("sources-",), deps), "source_key")
    require(recs.keys() == texts.keys(), "record/text IDs differ")

    def evidence(rid):
        rec, rec_path = recs[rid]
        tx, text_path = texts[rid]
        txts = {lang: {"characters": len(value), "sha256_utf8": sha(value.encode("utf-8"))}
                for lang, value in sorted(tx["texts"].items()) if isinstance(value, str) and value.strip()}
        links = []
        for rr in rec["source_refs"]:
            s, source_path = src[rr["source_key"]]
            links.append(dict(source_key=rr["source_key"], locator=rr["locator"], source_url=s["resource_url"],
                              publisher=s["publisher"], license_id=s["license_id"], license_url=s["license_url"],
                              source_sha256=s["sha256"], source_register_archive=source_path))
        require(links and txts, f"missing evidence: {rid}")
        return dict(record_id=rid, record_archive=rec_path, text_archive=text_path,
                    original_name_ja=rec["name_ja"], original_name_en=rec["name_en"],
                    text_languages=txts, sources=links)

    idx = defaultdict(set)
    directory_idx = defaultdict(set)
    for rid, (r, _) in recs.items():
        if r["dataset"] in ("tagengo", "forest_recreation") and norm(r["name_ja"]):
            for pref in r["prefecture_codes"]:
                idx[(r["dataset"], pref, norm(r["name_ja"]))].add(rid)
    for resource_id, (r, _) in rel.items():
        directory_idx[(r["prefecture_code"], norm(r["name_ja"]))].add(resource_id)

    guide_rows, links, photo_rows, queue = [], [], [], []
    draft_map = {}
    prior_drafts = tsv(EDITORIAL / "national-park-drafts.tsv", deps)
    new_drafts = tsv(EDITORIAL_V2 / "national-park-drafts-batch02.tsv", deps) if is_v2 else []
    holds = {}
    hold_inputs = []
    if is_v2:
        hold_inputs.extend(tsv(EDITORIAL_V2 / "source-review-holds.tsv", deps))
    if is_v3:
        prior_drafts += new_drafts
        new_drafts = tsv(EDITORIAL_V3 / "national-park-drafts-batch03.tsv", deps)
        hold_inputs.extend(tsv(EDITORIAL_V3 / "source-review-holds.tsv", deps))
    if is_v2:
        for hold in hold_inputs:
            rid = hold["record_id"]
            require(rid in recs and rid not in holds and rid.startswith("national_park_spots:"), f"invalid hold: {rid}")
            require(hold["review_reason"] in {"address_only_no_descriptive_content", "external_website_explicitly_cited_in_source_description", "source_description_subject_mismatch_exact_duplicate"}, f"unknown hold reason {rid}")
            require(hold["review_action"].strip(), f"missing review action {rid}")
            holds[rid] = hold
        for d in new_drafts:
            require(d["subject_kind"] in {"place", "area", "route", "theme", "facility", "organization"}, f"invalid subject kind {d['record_id']}")
    for d in prior_drafts + new_drafts:
        rid = d["record_id"]
        require(rid not in draft_map, f"duplicate draft: {rid}")
        require(rid.startswith("national_park_spots:") and rid in recs, f"unexpected draft source {rid}")
        require(d["description_en_draft"].strip() and d["name_en_draft"].strip(), f"empty draft {rid}")
        require(rid not in holds, f"held source cannot be drafted: {rid}")
        draft_map[rid] = d
    photo_map = defaultdict(list)
    for ph in tsv(EDITORIAL / "photo-candidates.tsv", deps):
        require(ph["record_id"] in draft_map, f"photo without guide: {ph}")
        require(ph["file_page"].startswith("https://commons.wikimedia.org/wiki/File:"), f"invalid file URL {ph}")
        require(ph["license_url"] in {"https://creativecommons.org/licenses/by/4.0/",
                                    "https://creativecommons.org/licenses/by/3.0/",
                                    "https://creativecommons.org/licenses/by/2.0/",
                                    "https://creativecommons.org/licenses/by-sa/4.0/",
                                    "https://creativecommons.org/licenses/by-sa/3.0/"}, f"unsupported license: {ph}")
        require(ph["creator"].strip() and ph["subject_evidence"].strip(), f"missing photo evidence {ph}")
        photo_map[ph["record_id"]].append(ph)
    seen_drafts, photo_pages = set(), set()
    seen_holds = set()
    hold_rows = []

    for resource_id, (r, _) in sorted(rel.items()):
        p = prep[resource_id][0]
        is_priority = p["preparation_state"] == PRIORITY
        require(r["prefecture_code"] == p["prefecture_code"], f"pref mismatch: {resource_id}")
        rid = r["display_record_id"]
        key = (r["prefecture_code"], norm(r["name_ja"]))
        direct = None
        if rid in recs and recs[rid][0]["dataset"] in ("national_park_spots", "forest_recreation"):
            rec = recs[rid][0]
            if (norm(rec["name_ja"]) == norm(r["name_ja"]) and r["prefecture_code"] in rec["prefecture_codes"]
                and set(r["source_keys"]) & {s["source_key"] for s in rec["source_refs"]}):
                direct = evidence(rid)

        candidate_links = []
        for dataset in ("tagengo", "forest_recreation"):
            candidates = sorted(idx[(dataset, *key)] - {rid})
            for candidate in candidates:
                ev = evidence(candidate)
                match = ("unique_exact_name_prefecture_both_sides" if len(candidates) == 1 and len(directory_idx[key]) == 1
                         else "ambiguous_exact_name_prefecture")
                link = dict(resource_id=resource_id, resource_scope=r["resource_scope"], priority=is_priority, dataset=dataset,
                            match_basis="NFKC_casefold_trim_name_and_prefecture_only", match_status=match,
                            identity_status="unverified_not_merged", directory_name_ja=r["name_ja"],
                            prefecture_code=r["prefecture_code"], candidate_count=len(candidates),
                            matching_directory_count=len(directory_idx[key]), candidate_evidence=ev,
                            source_subject_location_status=("associated_location_not_subject_confirmed" if dataset == "tagengo" else "unverified"),
                            publisher_terms_url=TAGENGO_POLICY if dataset == "tagengo" else None,
                            editorial_use_status="pending_identity_and_rights_review")
                links.append(link)
                candidate_links.append(dict(dataset=dataset, record_id=candidate, match_status=match,
                                            has_original_en="en" in ev["text_languages"]))

        draft = draft_map.get(rid)
        hold = holds.get(rid)
        if hold:
            require(is_priority and direct and "ja" in direct["text_languages"], f"hold must be an exact priority observation: {rid}")
            require(rid not in seen_holds, f"hold mapped to multiple resources: {rid}")
            seen_holds.add(rid)
            tx = texts[rid][0]["texts"]["ja"]
            if hold["review_reason"] == "address_only_no_descriptive_content":
                require(tx.strip().startswith("〒") and len(tx) < 100, f"address-only hold fails source-text test: {rid}")
            elif hold["review_reason"] == "source_description_subject_mismatch_exact_duplicate":
                conflicting = hold["conflicting_record_id"]
                require(conflicting in recs and conflicting != rid and conflicting.startswith("national_park_spots:"), f"invalid conflict record {rid}")
                require(tx == texts[conflicting][0]["texts"]["ja"], f"duplicate source description mismatch {rid}")
                require(norm(recs[conflicting][0]["name_ja"]) != norm(recs[rid][0]["name_ja"]), f"conflicting names not distinct {rid}")
                hold = dict(hold, conflicting_evidence=evidence(conflicting))
            else:
                require(hold["third_party_source_url"] and hold["third_party_source_url"] in tx, f"third-party URL not present in source: {rid}")
            hold_rows.append(dict(hold, resource_id=resource_id, name_ja=r["name_ja"],
                                  evidence=direct, status="additional_source_review_pending", publication_status="not_published"))
        photo_ids = []
        if draft:
            require(is_priority and direct, f"draft must attach to priority exact display observation: {rid}")
            require(rid not in seen_drafts, f"draft mapped to multiple resources {rid}")
            seen_drafts.add(rid)
            require("ja" in direct["text_languages"], f"no Japanese text: {rid}")
            park = recs[rid][0]["metadata"]["park_slug"]
            for ph in photo_map[rid]:
                require(ph["file_page"] not in photo_pages, f"duplicate photo URL {ph}")
                photo_pages.add(ph["file_page"])
                pid = "hermes:photo-candidate:" + sha(ph["file_page"].encode())[:24]
                photo_ids.append(pid)
                photo_rows.append(dict(ph, photo_candidate_id=pid, resource_id=resource_id,
                                       width=int(ph["width"]), height=int(ph["height"]),
                                       media_type="image/jpeg", metadata_review_date=REVIEW_DATE,
                                       attribution=f'{ph["file_title"]} / {ph["creator"]} / {ph["license_id"]} / {ph["file_page"]}',
                                       share_alike_on_adaptations=ph["license_id"].startswith("CC BY-SA"),
                                       file_page_license_status="explicit_cc_license_recorded",
                                       actual_image_status="not_downloaded_not_visually_reviewed",
                                       binary_sha256=None, local_asset_path=None,
                                       current_rights_clearance="pending_final_file_and_third_party_review",
                                       publication_status="not_published"))
            guide_rows.append(dict(resource_id=resource_id, record_id=rid, prefecture_code=r["prefecture_code"],
                                   park_slug=park, name_ja=r["name_ja"], name_en_source=r["name_en_source"],
                                   name_en_draft=draft["name_en_draft"], description_en_draft=draft["description_en_draft"],
                                   english_name_status="editorial_proposal_not_official_name",
                                   translation_status="source_based_editorial_draft_pending_review",
                                   editorial_subject_type_review=("theme_not_single_visitable_point" if rid in
                                       {"national_park_spots:kerama-shoto:PIN001", "national_park_spots:kerama-shoto:PIN002"} else "pending"),
                                   evidence=direct, publisher_policy_url=PARK_POLICY, policy_review_date=REVIEW_DATE,
                                   attribution_en="Source: Ministry of the Environment, Japan — " + direct["sources"][0]["source_url"],
                                   editing_notice_en="English guide drafted and adapted by HERMES from cited source facts.",
                                   text_rights_status="publisher_policy_consistent_pending_item_review",
                                   current_visitability="unverified", map_status=p["map_status"],
                                   photo_candidate_ids=photo_ids, publication_status="not_published"))
            if draft.get("subject_kind"):
                kind = draft["subject_kind"]
                guide_rows[-1]["editorial_subject_kind"] = kind
                guide_rows[-1]["editorial_subject_type_review"] = {
                    "theme": "theme_not_single_visitable_point", "route": "route_not_single_visitable_point",
                    "area": "area_or_multi_feature_not_single_visitable_point",
                    "organization": "organization_not_confirmed_visitable_attraction",
                    "facility": "facility_access_and_current_operation_pending",
                    "place": "place_identity_and_access_pending",
                }[kind]
        method = ("english_guide_draft" if draft else "direct_original_source_additional_review" if hold else "direct_original_en_review" if direct and "en" in direct["text_languages"]
                  else "direct_original_ja_translation" if direct and "ja" in direct["text_languages"]
                  else "cross_source_text_identity_review" if candidate_links else
                  "source_name_en_only_needs_research" if r["name_en_source"] else "research_required")
        queue.append(dict(resource_id=resource_id, resource_scope=r["resource_scope"], prefecture_code=r["prefecture_code"],
                          category_codes=r["category_codes"], name_ja=r["name_ja"], source_name_en=r["name_en_source"],
                          source_address=r["source_address"], source_keys=r["source_keys"],
                          readiness_state=p["preparation_state"], priority=is_priority, guide_work_state=method,
                          direct_text_evidence=direct, cross_source_text_candidates=candidate_links,
                          draft_guide_record_id=rid if draft else None,
                          photo_search_terms_ja=[r["name_ja"], r["source_address"]] if r["source_address"] else [r["name_ja"]],
                          photo_candidate_ids=photo_ids,
                          media_state="file_page_metadata_recorded_binary_pending" if photo_ids else "photo_research_required",
                          current_visitability="unverified", rights_clearance="not_determined", map_status=p["map_status"],
                          publication_status="not_published"))
        if hold:
            queue[-1]["source_description_review_reason"] = hold["review_reason"]
    require(seen_drafts == set(draft_map), "unattached guide drafts")
    require(seen_holds == set(holds), "unattached source holds")
    require(len(photo_pages) == sum(map(len, photo_map.values())), "unattached photo candidate")
    require(len(queue) == len(rel), "queue coverage mismatch")
    pqueue = [r for r in queue if r["priority"]]
    artifacts = []
    emit(out, "guide-work-queue", "queue.jsonl", queue, artifacts)
    emit(out, "cross-source-text-links", "links.jsonl", links, artifacts)
    emit(out, "english-guide-drafts", "guides.jsonl", guide_rows, artifacts)
    emit(out, "photo-candidates", "photos.jsonl", photo_rows, artifacts)
    if hold_rows:
        emit(out, "source-review-holds", "holds.jsonl", hold_rows, artifacts)
    summary = dict(schema_version=f"tourism-guide-{args.version}", review_date=REVIEW_DATE, initial_directory_candidates=len(queue),
                   priority_candidates=len(pqueue), prefectures=len({r["prefecture_code"] for r in queue}),
                   priority_prefectures=len({r["prefecture_code"] for r in pqueue}),
                   priority_work_states=counters(r["guide_work_state"] for r in pqueue),
                   all_work_states=counters(r["guide_work_state"] for r in queue),
                   source_english_names_initial=sum(bool(r["source_name_en"]) for r in queue),
                   source_english_names_priority=sum(bool(r["source_name_en"]) for r in pqueue),
                   direct_original_text_initial=sum(bool(r["direct_text_evidence"]) for r in queue),
                   direct_original_text_priority=sum(bool(r["direct_text_evidence"]) for r in pqueue),
                   direct_original_english_priority=sum(bool(r["direct_text_evidence"] and "en" in r["direct_text_evidence"]["text_languages"]) for r in pqueue),
                   cross_source_candidate_links=len(links),
                   priority_cross_source_candidate_links=sum(r["priority"] for r in links),
                   priority_cross_source_candidates_with_original_en=sum(r["priority"] and "en" in r["candidate_evidence"]["text_languages"] for r in links),
                   priority_tagengo_unique_both_sides=sum(r["priority"] and r["dataset"] == "tagengo" and r["match_status"] == "unique_exact_name_prefecture_both_sides" for r in links),
                   priority_resources_with_cross_source_candidates=sum(bool(r["cross_source_text_candidates"]) for r in pqueue),
                   guide_drafts=len(guide_rows), guide_draft_prefectures=len({r["prefecture_code"] for r in guide_rows}),
                   guide_draft_national_parks=len({r["park_slug"] for r in guide_rows}),
                   photo_metadata_candidates=len(photo_rows), downloaded_photo_binaries=0, published_resources=0,
                   source_policy_review={"environment_ministry":{"url":PARK_POLICY,"scope":"general_site_policy_requires_attribution_and_edit_notice_item_exceptions_pending"},
                                         "tourism_agency":{"url":TAGENGO_POLICY,"scope":"general_site_policy_allows_commercial_reuse_under_conditions_identity_and_item_review_pending"}},
                   source_identity_merges=0, input_sha256=deps, artifacts=artifacts)
    if is_v2:
        summary.update(previous_guide_drafts=len(prior_drafts), new_guide_drafts=len(new_drafts),
                       direct_original_source_additional_review=len(hold_rows),
                       new_guide_subject_kinds=counters(d["subject_kind"] for d in new_drafts),
                       new_guide_national_parks=len({recs[d["record_id"]][0]["metadata"]["park_slug"] for d in new_drafts}))
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k,v in summary.items() if k not in ("input_sha256", "artifacts")}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

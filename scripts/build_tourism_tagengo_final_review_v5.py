#!/usr/bin/env python3
"""Build an append-only 130-excerpt final editorial review queue; no public content."""
import argparse
import html
from html.parser import HTMLParser
import io
import json
from pathlib import Path
from urllib.parse import urlparse
import zipfile
from build_tourism_guide_v1 import ROOT, NORM, sha, require, emit, counters, tsv

PRIOR = NORM / "tourism-tagengo-readiness-v3"
FIRST = NORM / "tourism-tagengo-readiness-v1"
DEFAULT = NORM / "tourism-tagengo-final-review-v5"
PREVIOUS = NORM / "tourism-tagengo-final-review-v4"
EDITORIAL = ROOT / "data/editorial/tourism-tagengo-final-review-v5"
DATE = "2026-12-31"

def manifest(path, deps):
    b = path.read_bytes()
    deps[path.relative_to(ROOT).as_posix()] = sha(b)
    return json.loads(b)

def read_archives(root, m, prefix, member, deps):
    rows = []
    for a in sorted(m["artifacts"], key=lambda a: a["path"]):
        if not a["path"].startswith(prefix):
            continue
        p = root / a["path"]
        b = p.read_bytes()
        require(sha(b) == a["sha256"] and len(b) == a["bytes"], f"archive hash {p}")
        deps[p.relative_to(ROOT).as_posix()] = sha(b)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            require(z.namelist() == [member] and a["member"] == member, f"member {p}")
            data = [json.loads(l) for l in z.read(member).splitlines()]
        require(len(data) == a["records"], f"record count {p}")
        rows.extend(data)
    require(rows, f"empty archives {prefix}")
    return rows

class FixtureParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tag = None
        self.text = {"body": "", "credit": "", "notice": ""}
        self.link = None
    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        self.tag = fields.get("id")
        if tag == "a":
            self.link = fields.get("href")
    def handle_endtag(self, tag):
        self.tag = None
    def handle_data(self, text):
        if self.tag in self.text:
            self.text[self.tag] += text

def render_fixture(r, excerpt):
    # A local string/HTML parse roundtrip, not a browser or final-site rendering test.
    e = html.escape
    markup = ('<p id="body">' + e(excerpt) + '</p><a id="credit" href="' +
              e(r["source_url"], quote=True) + '">' + e(r["source_credit_label"]) +
              '</a><p id="notice">' + e(r["program_notice_english"]) + '</p>')
    parser = FixtureParser()
    parser.feed(markup)
    parser.close()
    require(parser.text == {"body": excerpt, "credit": r["source_credit_label"],
                            "notice": r["program_notice_english"]}, "render content drift")
    require(parser.link == r["source_url"], "render link drift")
    return {"exact_excerpt_after_html_parse": True, "source_link_matches": True,
            "credit_and_program_notice_match": True, "fixture_sha256_utf8": sha(markup.encode()),
            "actual_site_render_verified": False}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=DEFAULT)
    out = ap.parse_args().out
    require(out.resolve() == DEFAULT.resolve() or not (ROOT.resolve() in out.resolve().parents or
            out.resolve() in ROOT.resolve().parents or out.resolve() == ROOT.resolve()), "do not overwrite another layer")
    deps = {}
    prior = manifest(PRIOR / "summary.json", deps)
    first = manifest(FIRST / "summary.json", deps)
    excerpts = read_archives(PRIOR, prior, "verbatim-excerpt-candidates-", "excerpts.jsonl", deps)
    initial = read_archives(FIRST, first, "verbatim-excerpt-candidates-", "excerpts.jsonl", deps)
    queue = read_archives(PRIOR, prior, "guide-rights-currentness-queue-", "queue.jsonl", deps)
    flags = read_archives(PRIOR, prior, "additional-passage-screen-", "flags.jsonl", deps)
    by_id = {x["resource_id"]: x for x in excerpts}
    initial_ids = {x["resource_id"] for x in initial}
    q_by_id = {r["resource_id"]: r for r in queue}
    flagged_ids = {r["resource_id"] for r in flags}
    require(len(excerpts) == len(by_id) == 130 and len(initial) == len(initial_ids) == 31 and
            all(x["priority"] for x in initial), "excerpt baseline drift")
    require(len(queue) == len(q_by_id) == 168 and len(set(q_by_id) - set(by_id)) == 38,
            "prior holds baseline drift")
    require(initial_ids <= by_id.keys() and by_id.keys() <= q_by_id.keys(), "candidate identity drift")
    require(all(x == by_id[x["resource_id"]] for x in initial), "initial excerpt changed")
    preceding = manifest(PREVIOUS / "summary.json", deps)
    previous_rows = read_archives(PREVIOUS, preceding, "publication-review-queue-", "queue.jsonl", deps)
    previous_integration = read_archives(PREVIOUS, preceding, "conditional-guide-integration-", "candidates.jsonl", deps)
    previous_by_id = {r["resource_id"]: r for r in previous_rows}
    require(len(previous_rows) == len(previous_by_id) == 130 and previous_by_id.keys() == by_id.keys(), "previous queue mismatch")
    previous_reviewed_ids = {r["resource_id"] for r in previous_rows if r["final_review"] is not None}
    require(len(previous_reviewed_ids) == 107 and initial_ids <= previous_reviewed_ids and
            all(rid in previous_reviewed_ids for rid, r in by_id.items() if r["priority"]), "prior reviewed mismatch")
    pending = [r for r in excerpts if r["resource_id"] not in previous_reviewed_ids]
    require(len(pending) == 23 and all(not r["priority"] for r in pending), "nonpriority baseline mismatch")
    # Preserve the readiness-v3 archive order, not a new alphabetical order.
    batch_ids = {r["resource_id"] for r in pending}
    review = {}
    for r in tsv(EDITORIAL / "individual-review.tsv", deps):
        rid = r["resource_id"]
        require(rid in batch_ids and rid not in review, "unexpected review")
        review[rid] = r
    require(review.keys() == batch_ids, "fifth batch reviews incomplete")
    policy = manifest(EDITORIAL / "policy-review.json", deps)
    require(policy["review_date"] == DATE and policy["publication_authorized"] is False and
            policy["individual_third_party_rights_cleared"] is False, "policy gate drift")
    base = manifest(NORM / "v1" / "summary.json", deps)
    base_index = {(NORM / "v1" / a["path"]).relative_to(ROOT).as_posix(): a for a in base["artifacts"]}
    cache = {}
    def original(r):
        rel = r["source_text_archive"]
        require(rel in base_index, "source archive absent")
        if rel not in cache:
            a = base_index[rel]
            b = (ROOT / rel).read_bytes()
            require(len(b) == a["bytes"] and sha(b) == a["sha256"], "original archive hash")
            deps[rel] = sha(b)
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                require(z.namelist() == ["texts.jsonl"], "original archive member")
                items = [json.loads(l) for l in z.read("texts.jsonl").splitlines()]
            require(len(items) == a["records"], "original archive count")
            cache[rel] = {x["id"]: x["texts"]["en"] for x in items}
            require(len(cache[rel]) == len(items), "duplicate source text")
        en = cache[rel][r["source_record_id"]]
        require(sha(en.encode()) == r["english_text_sha256_utf8"], "original text changed")
        a, b = r["excerpt_start_character"], r["excerpt_end_character_exclusive"]
        require(0 <= a < b <= len(en) and b-a == r["excerpt_characters"], "invalid character offsets")
        selected = en[a:b]
        require(sha(selected.encode()) == r["excerpt_sha256_utf8"] ==
                q_by_id[r["resource_id"]]["excerpt_sha256_utf8"], "excerpt hash mismatch")
        require(r["publication_status"] == "not_published" and
                r["rights_status"] == "third_party_item_confirmation_pending", "prior rights drift")
        return selected
    output, integration = [], []
    for rid, r in sorted(by_id.items(), key=lambda kv: (not kv[1]["priority"], kv[1]["prefecture_code"], kv[0])):
        selected = original(r)
        old = previous_by_id[rid]
        require(all(old[k] == value for k, value in r.items()), "base record changed")
        require(old["prior_additional_passage_flag"] == (rid in flagged_ids), "prior flag changed")
        require(old["publication_allowed"] is False, "previous publication drift")
        row = dict(old)
        if rid not in review:
            if row["final_review_state"] == "conditional_integration_candidate":
                integration.append(row)
            output.append(row)
            continue
        require(old["final_review"] is None and old["final_review_state"] == "not_individually_reviewed", "cannot overwrite review")
        if rid in review:
            v = review[rid]
            for field in ("source_record_id", "source_url", "excerpt_sha256_utf8"):
                require(v[field] == r[field], f"review identity mismatch {rid} {field}")
            require(v["creation_year"] == r["source_creation_year"] and v["year_display_match"] == "matched"
                    and v["source_page_match"] == "selected_paragraph_match", "source recheck mismatch")
            require(v["rights_marker_screen"] == "no_explicit_marker_detected" and v["rights_note"], "rights screen mismatch")
            require(v["source_page_marker_scope"] in {"none_detected", "rendered_link_exclusion_outside_selected"}, "unexpected page marker scope")
            if v["source_page_marker_scope"] != "none_detected":
                require(rid in flagged_ids and v["decision"] == "hold", "outside marker must preserve manual flag and hold")
            evidence = v["evidence_urls"].split(" | ")
            require(evidence and len(evidence) == len(set(evidence)) and all(
                urlparse(u).scheme == "https" and urlparse(u).netloc and u != r["source_url"] for u in evidence), "evidence links")
            require(v["claim_review_note"] and v["visitability_note"] and v["visitability_state"], "empty decision rationale")
            passed = v["decision"] == "pass"
            require(v["decision"] in ("pass", "hold") and (v["issue_code"] == "none") == passed, "decision mismatch")
            if passed:
                require(v["visitability_state"] != "temporary_closure" and set(r["selected_keyword_cues"]) <= {"variable_count"}, "blocked excerpt")
            state = "conditional_integration_candidate" if passed else "editorial_hold"
            row["final_review_state"] = state
            row["final_review"] = {
                "review_date": DATE, "original_page_selected_paragraph_match": True,
                "comparison_scope": "rendered_english_whitespace_normalized_not_raw_http",
                "source_creation_year_display_matches": True,
                "rights_marker_screen": v["rights_marker_screen"],
                "source_page_marker_scope": v["source_page_marker_scope"],
                "rights_note_ja": v["rights_note"], "item_rights_clearance": False,
                "evidence_urls": evidence, "evidence_method": "operator_public_authority_research_page_views_and_search_excerpts; no on-site verification",
                "claim_review_state": "editorial_corroboration_sufficient_for_conditional_integration" if passed else "additional_claim_or_context_review_required",
                "claim_review_note_ja": v["claim_review_note"], "issue_code": None if passed else v["issue_code"],
                "visitability_state": v["visitability_state"], "visitability_note_ja": v["visitability_note"],
                "current_visitability_guaranteed": False,
            }
            row["next_gates"] = (["resolve_editorial_hold"] if not passed else []) + [
                "item_specific_rights_verification", "actual_site_render_credit_notice",
                "recheck_source_and_visitability_before_release"]
            if passed:
                row["final_review"]["local_render_fixture"] = render_fixture(r, selected)
                integration.append(row)
        output.append(row)
    require(len(output) == 130 and len(integration) == 40 and len(review) == 23, "final review count drift")
    require([r for r in integration if r["resource_id"] in previous_reviewed_ids] == previous_integration, "previous integration changed")
    require(all(r == previous_by_id[r["resource_id"]] for r in output if r["resource_id"] not in review), "nonbatch row modified")
    require(sum(r["final_review"] is not None for r in output) == 130, "total reviewed drift")
    require(sum(r["priority"] for r in output) == 84 and
            all(r["final_review"] is not None for r in output if r["priority"]), "priority completion drift")
    require(sum(r["final_review"] is None and not r["priority"] for r in output) == 0, "remaining nonpriority drift")
    require(sum(v["decision"] == "pass" for v in review.values()) == 10, "new pass drift")
    require(all(not r["publication_allowed"] for r in output), "publication gate")
    out.mkdir(parents=True, exist_ok=True)
    artifacts = []
    emit(out, "publication-review-queue", "queue.jsonl", output, artifacts, 60)
    emit(out, "conditional-guide-integration", "candidates.jsonl", integration, artifacts, 60)
    guide = manifest(NORM / "tourism-guide-v3" / "summary.json", deps)
    drafts = read_archives(NORM / "tourism-guide-v3", guide, "english-guide-drafts-", "guides.jsonl", deps)
    holds = read_archives(NORM / "tourism-guide-v3", guide, "source-review-holds-", "holds.jsonl", deps)
    require(len(drafts) == guide["guide_drafts"] == 613 and len(holds) == guide["direct_original_source_additional_review"] == 3, "guide baseline drift")
    require(not set(by_id).intersection(r["resource_id"] for r in drafts + holds), "existing guide or hold overlaps candidates")
    summary = {
        "schema_version": "tourism-tagengo-final-review-v5", "review_date": DATE,
        "prior_source_candidates": 168, "prior_individual_holds_preserved": 38,
        "excerpt_candidates": len(output), "original_excerpt_hashes_verified": len(output),
        "individual_reviewed": 130, "reviewed_priority": 84, "reviewed_nonpriority": 46,
        "selected_paragraph_rendered_match": 130, "source_creation_year_matched": 130,
        "prior_individual_reviews_preserved": 107, "new_individual_reviewed": len(review),
        "new_conditional_integration_candidates": 10, "new_editorial_holds": 13,
        "remaining_priority": 0, "remaining_nonpriority": 0,
        "priority_review_complete": True,
        "all_excerpt_editorial_review_complete": True,
        "additional_rendered_link_exclusion_outside_selected": 1,
        "additional_interview_quote_scope_flag_outside_selected": 1,
        "explicit_rights_marker_hits_outside_selected_reviewed": 1,
        "additional_attributed_precepts_scope_flag_outside_selected": 1,
        "additional_subject_scope_flag_outside_selected": 1,
        "additional_poem_scope_flag_outside_selected": 1,
        "explicit_rights_marker_hits_reviewed": 0, "third_party_rights_cleared": 0, "published": 0,
        "review_state_counts": counters(r["final_review_state"] for r in output),
        "reviewed_visitability_states": counters(r["final_review"]["visitability_state"] for r in output if r["final_review"]),
        "editorial_hold_issue_counts": counters(r["final_review"]["issue_code"] for r in output if r["final_review_state"] == "editorial_hold"),
        "local_html_parse_fixtures_passed": len(integration),
        "actual_site_render_verified": 0, "existing_guide_drafts_changed": 0, "existing_guide_holds_changed": 0,
        "policy_review": policy, "artifacts": artifacts, "dependencies": dict(sorted(deps.items())),
        "limitations": ["not_legal_clearance", "no_rightsholder_contact_or_permission_record", "visitor_information_not_live_access_guarantee",
                        "rendered_page_match_not_byte_match", "search_snippets_and_rendered_pages_not_independent_audit",
                        "html_parser_fixture_not_actual_site_or_visual_rendering", "no_new_excerpt_body_storage", "no_address_coordinate_photo_or_site_updates"],
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("dependencies", "artifacts", "policy_review")}, ensure_ascii=False))

if __name__ == "__main__":
    main()

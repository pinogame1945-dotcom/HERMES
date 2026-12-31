#!/usr/bin/env python3
"""Prepare unchanged English excerpt pointers from the JTA review queue, never publish."""
import argparse
from collections import Counter
import io
import json
from pathlib import Path
import re
import zipfile
from build_tourism_guide_v1 import ROOT, NORM, checked, keyed, sha, require, emit, counters, tsv
from build_tourism_tagengo_review_v1 import read_guide, REVIEW_DATE
from build_tourism_tagengo_review_v2 import prior
from build_tourism_tagengo_review_v3 import v2_artifact, pairkey

V3 = NORM / "tourism-tagengo-review-v3"
DEFAULT = NORM / "tourism-tagengo-readiness-v1"
EDITORIAL = ROOT / "data/editorial/tourism-tagengo-readiness-v1"
ACTION = "prepare_verbatim_english_use_pending_item_and_currentness_review"
# Conservative keyword indicators only; misses paraphrases and contextual claims.
PATTERNS = {
    "fee": r"\b(?:yen|admission|entrance fee|insurance fee|free of charge|free entry|ticket prices?)\b|[¥￥]",
    "schedule": r"\b(?:opening hours|open from|closed on|daily|every (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)|a\.m\.|p\.m\.|weekdays|weekends)\b",
    "booking": r"\b(?:reservations?|book(?:ing)? in advance|advance booking|appointment)\b",
    "route_transport": r"\b(?:bus stop|train station|minute[s]? (?:walk|ride|drive)|ferr(?:y|ies)|shuttle|parking|access(?:ible)? by)\b",
    "service_facility": r"\b(?:rentals?|gift shop|souvenir shop|guided tours?|available|restrooms?|wheelchair|onsite|on-site|restaurant|currently|temporary)\b",
    "season_event": r"\b(?:festival|seasonal|season|bloom(?:ing|s)?|annual event|held every)\b",
    "variable_count": r"\b(?:currently|today|now|around|approximately|about|more than|over)\s+(?:[\d,]+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
    "safety_claim": r"\b(?:safe to (?:drink|swim|enter)|drinking water|potable|dangerous|hazard|unsafe|safety|swimming permitted)\b",
    "explicit_third_party_credit": r"©|\bcopyright\b|\bcourtesy of\b|\breproduced with permission\b|\bquoted from\b|\bcredit(?:ed)? to\b|\bphoto(?:graph)? (?:credit|by)\b",
}
COMPILED = {k: re.compile(v, re.I) for k,v in PATTERNS.items()}

def v3_artifact(prefix, member, deps):
    manifest = (V3 / "summary.json").read_bytes()
    deps[(V3 / "summary.json").relative_to(ROOT).as_posix()] = sha(manifest)
    entries = [e for e in json.loads(manifest)["artifacts"] if e["path"].startswith(prefix)]
    require(entries, f"missing v3 artifact {prefix}")
    for e in sorted(entries,key=lambda x:x["path"]):
        p = V3 / e["path"]
        b = p.read_bytes()
        require(sha(b)==e["sha256"] and len(b)==e["bytes"],f"input hash {p}")
        deps[p.relative_to(ROOT).as_posix()] = sha(b)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            require(z.namelist()==[member] and e["member"]==member,"member mismatch")
            rows=[json.loads(line) for line in z.read(member).splitlines()]
        require(len(rows)==e["records"],"record count mismatch")
        yield from rows

def cues(lines):
    return {k:[i for i,line in enumerate(lines,1) if rx.search(line)] for k,rx in COMPILED.items() if any(rx.search(line) for line in lines)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEFAULT)
    out=parser.parse_args().out
    require(out.resolve()==DEFAULT.resolve() or not (ROOT.resolve() in out.resolve().parents or out.resolve() in ROOT.resolve().parents or out.resolve()==ROOT.resolve()),"do not overwrite input layers")
    deps={}
    pf=EDITORIAL/"policy-review.json"
    raw=pf.read_bytes(); deps[pf.relative_to(ROOT).as_posix()]=sha(raw)
    policy=json.loads(raw); require(policy["review_date"]==REVIEW_DATE,"policy date mismatch")
    d=keyed(checked(NORM/"tourism-release-v1",("visitor-place-directory-","visitor-experience-directory-"),deps),"resource_id")
    r=keyed(checked(NORM/"v1",("tagengo-records-",),deps),"id")
    t=keyed(checked(NORM/"v1",("tagengo-texts-",),deps),"id")
    s=keyed(checked(NORM/"v1",("sources-",),deps),"source_key")
    q=keyed(((x,None) for x in read_guide("guide-work-queue-","queue.jsonl",deps)),"resource_id")
    require(d.keys()==q.keys() and r.keys()==t.keys(),"input coverage drift")
    pairs={}
    for row in list(prior("tagengo-pair-review-","reviews.jsonl",deps))+list(v2_artifact("tagengo-pair-review-delta-","reviews.jsonl",deps))+list(v3_artifact("tagengo-pair-review-delta-","reviews.jsonl",deps)):
        k=pairkey(row);require(k not in pairs,"duplicate pair");pairs[k]=row
    require(len(pairs)==1608,"pair review coverage drift")
    roster=[x for x in v3_artifact("resource-reference-preparation-","references.jsonl",deps) if x["next_editorial_action"]==ACTION]
    require(len(roster)==168 and sum(x["priority"] for x in roster)==100,"candidate roster changed")
    ids={x["resource_id"] for x in roster}; require(len(ids)==len(roster),"duplicate roster")
    decisions={}
    for e in tsv(EDITORIAL/"individual-review.tsv",deps):
        rid=e["resource_id"];require(rid in ids and rid not in decisions,"unexpected or duplicate editorial decision")
        decisions[rid]=e
    require(len(decisions)==40,"unexpected individual review coverage")
    queue=[]; excerpts=[]
    for x in sorted(roster,key=lambda x:(not x["priority"],x["prefecture_code"],x["name_ja"],x["resource_id"])):
        rid=x["resource_id"]; source_ids=x["subject_supported_source_ids"]
        require(len(source_ids)==1 and not x["held_source_ids"] and not x["multiple_supported_directory_source_ids"],"ambiguous or held source")
        sid=source_ids[0]; pair=pairs[(rid,sid)]; rec,ra=r[sid]; text,ta=t[sid]; directory=d[rid][0]; base=q[rid][0]
        require(pair["review_status"]=="subject_supported" and pair["priority"]==x["priority"]==base["priority"],"prior decision drift")
        require(base["guide_work_state"] not in ("english_guide_draft","direct_original_source_additional_review") and not base["draft_guide_record_id"],"cannot overwrite existing draft or hold")
        require(directory["name_ja"]==x["name_ja"]==pair["directory_name_ja"] and rec["name_ja"]==pair["source_name_ja"],"name drift")
        require(pair["source_record_archive"]==ra and pair["source_text_archive"]==ta,"archive drift")
        for lang,ev in pair["text_languages"].items():
            txt=text["texts"][lang];require(len(txt)==ev["characters"] and sha(txt.encode())==ev["sha256_utf8"],"source text drift")
        refs=pair["source_references"]; require(len(refs)==1,"ambiguous original reference")
        ref=refs[0]; src,sa=s[ref["source_key"]]
        require(src["publisher"]==policy["publisher"] and src["sha256"]==ref["source_sha256"] and src["resource_url"]==ref["source_url"] and sa==ref["source_register_archive"],"source reference drift")
        en=text["texts"]["en"]; lines=en.splitlines(keepends=True)
        require(en=="".join(lines) and len(lines)>1,"invalid English body")
        year=pair["source_creation_year"]; require(year in [f"{y}年" for y in range(2018,2025)] and year==rec["metadata"]["creation_year_raw"],"unknown or changed source year")
        media=pair["source_media"]; require(media==rec["metadata"]["media"],"source medium drift")
        notice=policy["program_notice_english_fy2024"] if year=="2024年" else policy["program_notice_english_default"]
        state="not_individually_reviewed"; web=None; excerpt=None
        flags=cues(lines)
        if rid in decisions:
            e=decisions[rid]; require(x["priority"] and e["source_record_id"]==sid and e["original_url"]==ref["source_url"],"review source drift")
            require(e["rendered_page_observed"] in ("true","false") and e["creation_year_shown"] in ("true","false"),"invalid web evidence")
            page=e["rendered_page_observed"]=="true"; year_ok=e["creation_year_shown"]=="true"; matches=[int(v) for v in e["matched_line_numbers"].split(",") if v]
            require(int(e["rendered_line_count"])==len(lines) and matches==sorted(set(matches)) and all(1<=i<=len(lines) for i in matches),"line evidence mismatch")
            require((page and year_ok and matches) or (not page and not year_ok and not matches),"unobserved source cannot support matching text")
            uris=e["current_evidence_urls"].split(";");require(uris and all(u.startswith("https://") for u in uris) and e["currentness_note"].strip(),"current evidence missing")
            web=dict(review_date=REVIEW_DATE,source_page_observed=page,source_creation_year_display_corroborated=year_ok,comparison_scope="rendered_english_lines_whitespace_normalized_not_raw_http",matched_source_line_numbers=matches,source_line_count=len(lines),source_page_status=("not_retrieved" if not page else "all_saved_lines_matched_in_rendered_view" if len(matches)==len(lines) else "partial_saved_lines_matched_in_rendered_view"),current_evidence_urls=uris,currentness_note=e["currentness_note"],issue_code=e["issue_code"] or None,subject_and_selected_claims_only=True,all_claims_verified=False)
            if e["decision"]=="excerpt_candidate":
                a,b=int(e["selected_start_line"]),int(e["selected_end_line"])
                require(2<=a<=b<=len(lines) and all(i in matches for i in range(a,b+1)),"excerpt must be fully matched whole source lines after title")
                start=sum(map(len,lines[:a-1])); end=sum(map(len,lines[:b]))
                # Remove only line boundary delimiters, preserving every character inside the passage.
                while end>start and en[end-1] in "\r\n":end-=1
                selected=en[start:end];require(selected and selected==''.join(lines[a-1:b]).rstrip("\r\n"),"invalid passage span")
                flags_selected={k:[i for i in nums if a<=i<=b] for k,nums in flags.items() if any(a<=i<=b for i in nums)}
                require(not any(k in flags_selected for k in ("explicit_third_party_credit","safety_claim","fee","booking","schedule")),"selected passage includes hard review cue")
                state="verbatim_excerpt_candidate_final_gate_pending"
                excerpt=dict(resource_id=rid,source_record_id=sid,name_ja=x["name_ja"],prefecture_code=x["prefecture_code"],priority=x["priority"],source_title_ja=pair["source_name_ja"],source_creation_year=year,source_media=media,source_url=ref["source_url"],source_record_archive=ra,source_text_archive=ta,source_reference=ref,english_text_sha256_utf8=sha(en.encode()),excerpt_start_character=start,excerpt_end_character_exclusive=end,source_line_start=a,source_line_end=b,excerpt_characters=len(selected),excerpt_sha256_utf8=sha(selected.encode()),selected_keyword_cues=flags_selected,source_credit_label="Japan Tourism Agency – Multilingual Commentary Database",program_notice_english=notice,policy_urls=[policy["policy_url"],policy["specific_attention_url"]],currentness_evidence=web,source_usage_scope=pair.get("source_usage_scope","subject_supported_reference_only"),rights_status="third_party_item_confirmation_pending",publication_status="not_published",required_final_gates=["review_all_selected_claims_and_current_visitability","verify_third_party_rights","render_source_credit_and_program_notice","confirm_web_context_and_unchanged_excerpt","recheck_source_and_current_evidence"])
                excerpts.append(excerpt)
            else:
                require(e["decision"]=="individual_hold" and not e["selected_start_line"] and not e["selected_end_line"] and e["issue_code"],"invalid hold")
                state="individual_hold"
        queue.append(dict(resource_id=rid,source_record_id=sid,name_ja=x["name_ja"],prefecture_code=x["prefecture_code"],priority=x["priority"],source_title_ja=pair["source_name_ja"],source_creation_year=year,source_media=media,web_page_original_intended_medium="Webページ" in media,source_reference=ref,source_record_archive=ra,source_text_archive=ta,english_text_sha256_utf8=sha(en.encode()),english_characters=len(en),source_line_count=len(lines),source_usage_scope=pair.get("source_usage_scope","subject_supported_reference_only"),source_keyword_cues=flags,program_notice_english=notice,policy_urls=[policy["policy_url"],policy["specific_attention_url"]],publisher_policy_status="conditional_unchanged_text_use_reviewed",rights_status="third_party_item_confirmation_pending",currentness_review_state=state,individual_review_evidence=web,excerpt_sha256_utf8=excerpt["excerpt_sha256_utf8"] if excerpt else None,current_visitability=base["current_visitability"],map_status=base["map_status"],media_state=base["media_state"],publication_status="not_published"))
    require(len(excerpts)==31 and len(queue)==168,"unexpected output coverage")
    out.mkdir(parents=True,exist_ok=True); artifacts=[]
    emit(out,"guide-rights-currentness-queue","queue.jsonl",queue,artifacts,chunk=60)
    emit(out,"verbatim-excerpt-candidates","excerpts.jsonl",excerpts,artifacts,chunk=60)
    observed=[x for x in queue if x["individual_review_evidence"]]; pending=[x for x in queue if not x["individual_review_evidence"]]
    summary=dict(schema_version="tourism-tagengo-readiness-v1",review_date=REVIEW_DATE,source_candidates=len(queue),priority_candidates=sum(x["priority"] for x in queue),individual_reviewed=len(observed),individual_reviewed_priority=sum(x["priority"] for x in observed),source_page_retrieved=sum(x["individual_review_evidence"]["source_page_observed"] for x in observed),rendered_source_match_counts=counters(x["individual_review_evidence"]["source_page_status"] for x in observed),candidate_state_counts=counters(x["currentness_review_state"] for x in queue),unreviewed_priority=sum(x["priority"] for x in pending),source_creation_year_counts=counters(x["source_creation_year"] for x in queue),web_page_original_intended_medium_count=sum(x["web_page_original_intended_medium"] for x in queue),keyword_cue_record_counts=counters(k for x in queue for k in x["source_keyword_cues"]),verbatim_excerpt_candidates=len(excerpts),excerpt_prefecture_counts=counters(x["prefecture_code"] for x in excerpts),third_party_rights_cleared=0,current_visitability_confirmed_by_this_layer=0,published=0,existing_drafts_changed=0,existing_holds_changed=0,policy_review=policy,limitations=["keyword_cues_are_incomplete_heuristics_not_rights_or_currentness_clearance","rendered_view_comparison_not_raw_http_or_byte_match","individual_review_checks_selected_subject_and_claims_not_all_claims","no_new_body_text_storage_or_publication","no_translated_or_rewritten_text","no_map_photo_address_updates"],dependencies=dict(sorted(deps.items())),artifacts=artifacts)
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("dependencies","policy_review","artifacts")},ensure_ascii=False,indent=2))

if __name__=="__main__":main()

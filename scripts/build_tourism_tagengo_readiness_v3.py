#!/usr/bin/env python3
"""Extend v2 with the remaining 68 nonpriority reviews; preserve all prior decisions."""
import argparse
import io
import json
from pathlib import Path
import re
import zipfile
from build_tourism_guide_v1 import ROOT,NORM,sha,require,emit,counters,tsv
from build_tourism_tagengo_readiness_v1 import cues, REVIEW_DATE

V2=NORM/"tourism-tagengo-readiness-v2"
DEFAULT=NORM/"tourism-tagengo-readiness-v3"
EDITORIAL=ROOT/"data/editorial/tourism-tagengo-readiness-v3"
ADDITIONAL=re.compile(r"\b(?:translated by|translation by|english translation by|adapted from|excerpt(?:ed)? from|reprinted from|with permission|courtesy of|used by permission)\b",re.I)
HARD_CUES={"explicit_third_party_credit","safety_claim","fee","booking","schedule"}

def read_manifest(path,deps):
    b=path.read_bytes(); deps[path.relative_to(ROOT).as_posix()]=sha(b)
    return json.loads(b)

def read_artifacts(prefix,member,m,deps):
    out=[]
    for a in sorted(m["artifacts"],key=lambda a:a["path"]):
        if not a["path"].startswith(prefix): continue
        p=V2/a["path"]; b=p.read_bytes();require(sha(b)==a["sha256"] and len(b)==a["bytes"],f"prior artifact hash {p}")
        deps[p.relative_to(ROOT).as_posix()]=sha(b)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            require(z.namelist()==[member] and a["member"]==member,"prior member mismatch")
            rows=[json.loads(l) for l in z.read(member).splitlines()]
        require(len(rows)==a["records"],"prior count mismatch");out.extend(rows)
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,default=DEFAULT);out=p.parse_args().out
    require(out.resolve()==DEFAULT.resolve() or not(ROOT.resolve() in out.resolve().parents or out.resolve() in ROOT.resolve().parents or out.resolve()==ROOT.resolve()),"do not overwrite input layers")
    deps={}; prior=read_manifest(V2/"summary.json",deps)
    queue=read_artifacts("guide-rights-currentness-queue-","queue.jsonl",prior,deps)
    old_excerpts=read_artifacts("verbatim-excerpt-candidates-","excerpts.jsonl",prior,deps)
    old_flags=read_artifacts("additional-passage-screen-","flags.jsonl",prior,deps)
    prior_flag_by_id={r["resource_id"]:r for r in old_flags}
    require(len(prior_flag_by_id)==len(old_flags),"duplicate prior flag")
    by_id={r["resource_id"]:r for r in queue}
    require(len(queue)==len(by_id)==168 and sum(r["priority"] for r in queue)==100 and len(old_excerpts)==84,"prior baseline drift")
    pending={r["resource_id"] for r in queue if not r["priority"] and r["currentness_review_state"]=="not_individually_reviewed"}
    require(len(pending)==68,"nonpriority queue drift")
    reviews={}
    for r in tsv(EDITORIAL/"individual-review.tsv",deps):
        rid=r["resource_id"];require(rid in pending and rid not in reviews,"unexpected review");reviews[rid]=r
    require(reviews.keys()==pending,"nonpriority review incomplete")
    exclusions={}
    for r in tsv(EDITORIAL/"passage-exclusions.tsv",deps):
        rid=r["resource_id"];require(rid in pending and rid in by_id and r["source_record_id"]==by_id[rid]["source_record_id"],"exclusion source drift")
        a,b=int(r["start_line"]),int(r["end_line"])
        require(1<=a<=b<=by_id[rid]["source_line_count"] and r["reason"] and r["note"],"invalid exclusion")
        exclusions.setdefault(rid,[]).append(dict(start_line=a,end_line=b,reason=r["reason"],note=r["note"]))
    base=read_manifest(NORM/"v1"/"summary.json",deps)
    index={(NORM/"v1"/a["path"]).relative_to(ROOT).as_posix():a for a in base["artifacts"]}
    cache={}
    def get_text(r):
        rel=r["source_text_archive"];require(rel in index,"original archive missing")
        if rel not in cache:
            a=index[rel];b=(ROOT/rel).read_bytes();require(sha(b)==a["sha256"] and len(b)==a["bytes"],"source archive changed")
            deps[rel]=sha(b)
            with zipfile.ZipFile(io.BytesIO(b)) as z:
                require(z.namelist()==["texts.jsonl"],"original text member")
                items=[json.loads(l) for l in z.read("texts.jsonl").splitlines()]
            require(len(items)==a["records"],"source count drift")
            cache[rel]={v["id"]:v["texts"]["en"] for v in items}
        en=cache[rel][r["source_record_id"]]
        require(sha(en.encode())==r["english_text_sha256_utf8"] and len(en)==r["english_characters"],"source body drift")
        lines=en.splitlines(keepends=True);require(len(lines)==r["source_line_count"] and cues(lines)==r["source_keyword_cues"],"prior lines or cues drift")
        return en,lines
    old_x={x["resource_id"]:x for x in old_excerpts};require(len(old_x)==len(old_excerpts),"duplicate old excerpts")
    new_excerpts=[];new_queue=[];flags=[]
    for r in queue:
        rid=r["resource_id"];sid=r["source_record_id"];en,lines=get_text(r)
        credit_cues=[i for i,line in enumerate(lines,1) if ADDITIONAL.search(line)]
        previous_flag=prior_flag_by_id.get(rid)
        if previous_flag:
            require(previous_flag["additional_keyword_cue_lines"]==credit_cues,"prior additional credit cue drift")
        excluded=list(previous_flag["manual_excluded_ranges"] if previous_flag else [])+exclusions.get(rid,[])
        if rid not in reviews and previous_flag:
            flags.append(previous_flag)
        elif credit_cues or excluded:
            flags.append(dict(resource_id=rid,source_record_id=sid,name_ja=r["name_ja"],review_date=REVIEW_DATE,additional_keyword_cue_lines=credit_cues,manual_excluded_ranges=excluded,rights_status="individual_rights_confirmation_pending",note="Keyword hits do not prove third-party rights; original passage context must distinguish historical adaptations from contemporary translations."))
        if rid in old_x:
            x=old_x[rid];a,b=x["excerpt_start_character"],x["excerpt_end_character_exclusive"]
            require(sha(en[a:b].encode())==x["excerpt_sha256_utf8"]==r["excerpt_sha256_utf8"],"prior excerpt drift")
            require(not any(x["source_line_start"]<=i<=x["source_line_end"] for i in credit_cues),"new rights cue overlaps prior excerpt: manual re-review required")
        if rid not in reviews:
            new_queue.append(r);continue
        e=reviews[rid];require(not r["priority"] and e["source_record_id"]==sid and e["original_url"]==r["source_reference"]["source_url"],"review source drift")
        matches=[int(v) for v in e["matched_line_numbers"].split(",") if v]
        page=e["rendered_page_observed"]=="true";year=e["creation_year_shown"]=="true"
        require(e["rendered_page_observed"] in ("true","false") and e["creation_year_shown"] in ("true","false"),"invalid source observation state")
        require(page and year and int(e["rendered_line_count"])==len(matches) and matches==sorted(set(matches)) and all(1<=i<=len(lines) for i in matches),"invalid source line comparison")
        status="all_saved_lines_matched_in_rendered_view" if matches==list(range(1,len(lines)+1)) else "partial_saved_lines_matched_in_rendered_view"
        uris=e["current_evidence_urls"].split(";")
        require(uris and all(u.startswith("https://") and not u.startswith("https://www.mlit.go.jp/tagengo-db/") for u in uris) and e["currentness_note"].strip(),"missing independent current evidence")
        evidence=dict(review_date=REVIEW_DATE,source_page_observed=page,source_creation_year_display_corroborated=year,comparison_scope="rendered_english_lines_whitespace_normalized_not_raw_http",matched_source_line_numbers=matches,source_line_count=len(lines),source_page_status=status,current_evidence_urls=uris,currentness_note=e["currentness_note"],issue_code=e["issue_code"] or None,subject_and_selected_claims_only=True,all_claims_verified=False)
        excerpt=None
        if e["decision"]=="excerpt_candidate":
            a,b=int(e["selected_start_line"]),int(e["selected_end_line"])
            require(2<=a<=b<=len(lines) and all(i in matches for i in range(a,b+1)),"invalid or unmatched excerpt boundaries")
            require(not any(not(b<x["start_line"] or a>x["end_line"]) for x in excluded),"excerpt overlaps manual rights/scope exclusion")
            require(not any(a<=i<=b for i in credit_cues),"excerpt overlaps extra credit cue")
            start=sum(map(len,lines[:a-1]));end=sum(map(len,lines[:b]))
            while end>start and en[end-1] in "\r\n":end-=1
            selected=en[start:end];require(selected and selected=="".join(lines[a-1:b]).rstrip("\r\n"),"invalid excerpt span")
            selected_cues={k:[i for i in nums if a<=i<=b] for k,nums in r["source_keyword_cues"].items() if any(a<=i<=b for i in nums)}
            require(not HARD_CUES.intersection(selected_cues),f"selected hard cue {rid}: {selected_cues}")
            state="verbatim_excerpt_candidate_final_gate_pending"
            excerpt={k:r[k] for k in ("resource_id","source_record_id","name_ja","prefecture_code","priority","source_title_ja","source_creation_year","source_media","source_record_archive","source_text_archive","source_reference","english_text_sha256_utf8","program_notice_english","policy_urls","source_usage_scope","rights_status","publication_status")}
            excerpt.update(source_url=e["original_url"],excerpt_start_character=start,excerpt_end_character_exclusive=end,source_line_start=a,source_line_end=b,excerpt_characters=len(selected),excerpt_sha256_utf8=sha(selected.encode()),selected_keyword_cues=selected_cues,source_credit_label="Japan Tourism Agency – Multilingual Commentary Database",currentness_evidence=evidence,required_final_gates=["review_all_selected_claims_and_current_visitability","verify_third_party_rights","render_source_credit_and_program_notice","confirm_web_context_and_unchanged_excerpt","recheck_source_and_current_evidence"])
            new_excerpts.append(excerpt)
        else:
            require(e["decision"]=="individual_hold" and not e["selected_start_line"] and not e["selected_end_line"] and e["issue_code"],"invalid hold")
            state="individual_hold"
        nr=dict(r);nr.update(currentness_review_state=state,individual_review_evidence=evidence,excerpt_sha256_utf8=excerpt["excerpt_sha256_utf8"] if excerpt else None)
        new_queue.append(nr)
    excerpts=old_excerpts+new_excerpts
    require(len(new_excerpts)==46 and len(excerpts)==130 and len(new_queue)==168,"review outcome drift")
    require(all(next(f for f in flags if f["resource_id"]==x["resource_id"])==x for x in old_flags),"prior passage flag changed")
    require(all(new_queue[i]==r for i,r in enumerate(queue) if r["resource_id"] not in pending),"prior decision modified")
    require(all(x["publication_status"]=="not_published" for x in excerpts+new_queue),"unexpected publication")
    require(set(x["resource_id"] for x in excerpts)==set(x["resource_id"] for x in new_queue if x["currentness_review_state"]=="verbatim_excerpt_candidate_final_gate_pending"),"excerpt projection mismatch")
    out.mkdir(parents=True,exist_ok=True);artifacts=[]
    emit(out,"guide-rights-currentness-queue","queue.jsonl",new_queue,artifacts,chunk=60)
    emit(out,"verbatim-excerpt-candidates","excerpts.jsonl",excerpts,artifacts,chunk=60)
    emit(out,"additional-passage-screen","flags.jsonl",flags,artifacts,chunk=60)
    observed=[r for r in new_queue if r["individual_review_evidence"]]
    remaining=[r for r in new_queue if r["currentness_review_state"]=="not_individually_reviewed"]
    require(len(observed)==168 and not remaining,"individual review not complete")
    summary=dict(schema_version="tourism-tagengo-readiness-v3",review_date=REVIEW_DATE,source_candidates=len(queue),priority_candidates=sum(r["priority"] for r in queue),prior_individual_reviewed=prior["individual_reviewed"],new_individual_reviewed=len(reviews),individual_reviewed=len(observed),individual_reviewed_priority=sum(r["priority"] for r in observed),new_source_page_retrieved=sum(r["individual_review_evidence"]["source_page_observed"] for r in observed if r["resource_id"] in pending),source_page_retrieved=sum(r["individual_review_evidence"]["source_page_observed"] for r in observed),rendered_source_match_counts=counters(r["individual_review_evidence"]["source_page_status"] for r in observed),candidate_state_counts=counters(r["currentness_review_state"] for r in new_queue),unreviewed_priority=sum(r["priority"] for r in remaining),unreviewed_nonpriority=sum(not r["priority"] for r in remaining),prior_verbatim_excerpt_candidates=len(old_excerpts),new_verbatim_excerpt_candidates=len(new_excerpts),verbatim_excerpt_candidates=len(excerpts),new_individual_holds=len(reviews)-len(new_excerpts),excerpt_prefecture_counts=counters(r["prefecture_code"] for r in excerpts),source_creation_year_counts=prior["source_creation_year_counts"],web_page_original_intended_medium_count=prior["web_page_original_intended_medium_count"],keyword_cue_record_counts=prior["keyword_cue_record_counts"],additional_passage_screened_records=len(queue),additional_passage_flagged_records=len(flags),manual_exclusion_resources=sum(bool(f["manual_excluded_ranges"]) for f in flags),new_manual_exclusion_resources=len(exclusions),prior_passage_flags_preserved=len(old_flags),individual_reviewed_nonpriority=sum(not r["priority"] for r in observed),new_individual_hold_issue_counts=counters(reviews[r["resource_id"]]["issue_code"] for r in new_queue if r["resource_id"] in pending and r["currentness_review_state"]=="individual_hold"),prior_excerpts_preserved=len(old_excerpts),third_party_rights_cleared=0,current_visitability_confirmed_by_this_layer=0,published=0,existing_drafts_changed=0,existing_holds_changed=0,policy_review=prior["policy_review"],limitations=prior["limitations"]+["all_168_individually_screened_not_finally_cleared","one_source_has_partial_rendered_line_match_selected_span_confirmed","current_evidence_includes_search_rendered_views_and_third_party_closure_reports_not_live_visitability_guarantees"],dependencies=dict(sorted(deps.items())),artifacts=artifacts)
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("dependencies","policy_review","artifacts")},ensure_ascii=False,indent=2))

if __name__=="__main__":main()

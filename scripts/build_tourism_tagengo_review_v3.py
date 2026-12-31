#!/usr/bin/env python3
"""Finish the v2 address-only screening queue; preserve earlier review decisions."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import zipfile
from build_tourism_guide_v1 import ROOT,NORM,checked,keyed,sha,require,emit,counters,tsv
from build_tourism_tagengo_review_v1 import read_guide,REVIEW_DATE
from build_tourism_tagengo_review_v2 import keyaddr,prior,V1

V2=NORM/"tourism-tagengo-review-v2"
DEFAULT=NORM/"tourism-tagengo-review-v3"
EDITORIAL=ROOT/"data/editorial/tourism-tagengo-review-v3"
CLASSES={
    "primary_subject_supported":"subject_supported",
    "same_subject_detail_candidate":"context_only",
    "related_area_or_theme_or_scope_review":"context_or_scope_review",
    "other_named_subject_no_auto_link":"context_or_scope_review",
    "navigation_not_general_guide":"context_or_scope_review",
}

def v2_artifact(prefix, member, deps):
    raw=(V2/"summary.json").read_bytes()
    deps[(V2/"summary.json").relative_to(ROOT).as_posix()]=sha(raw)
    items=[a for a in json.loads(raw)["artifacts"] if a["path"].startswith(prefix)]
    require(items, "missing prior artifact")
    for a in sorted(items,key=lambda x:x["path"]):
        p=V2/a["path"]; data=p.read_bytes()
        require(len(data)==a["bytes"] and sha(data)==a["sha256"],f"prior hash mismatch {p}")
        deps[p.relative_to(ROOT).as_posix()]=sha(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(z.namelist()==[member] and a["member"]==member,"prior member mismatch")
            rows=[json.loads(line) for line in z.read(member).splitlines()]
        require(len(rows)==a["records"],"prior record count mismatch")
        yield from rows

def pairkey(x): return (x["resource_id"],x["source_record_id"])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEFAULT)
    out=parser.parse_args().out
    require(out.resolve()==DEFAULT.resolve() or not (ROOT.resolve() in out.resolve().parents or out.resolve() in ROOT.resolve().parents or out.resolve()==ROOT.resolve()),"do not overwrite input layers")
    deps={}
    d=keyed(checked(NORM/"tourism-release-v1",("visitor-place-directory-","visitor-experience-directory-"),deps),"resource_id")
    r=keyed(checked(NORM/"v1",("tagengo-records-",),deps),"id")
    t=keyed(checked(NORM/"v1",("tagengo-texts-",),deps),"id")
    src=keyed(checked(NORM/"v1",("sources-",),deps),"source_key")
    q=keyed(((x,None) for x in read_guide("guide-work-queue-","queue.jsonl",deps)),"resource_id")
    require(d.keys()==q.keys() and r.keys()==t.keys(),"source or directory coverage mismatch")
    old={}
    for row in list(prior("tagengo-pair-review-","reviews.jsonl",deps))+list(v2_artifact("tagengo-pair-review-delta-","reviews.jsonl",deps)):
        k=pairkey(row)
        require(k not in old,"duplicate prior pair")
        old[k]=row
    prior_res={}
    for row in v2_artifact("resource-reference-preparation-","references.jsonl",deps):
        require(row["resource_id"] not in prior_res,"duplicate prior projection")
        prior_res[row["resource_id"]]=row
    pending={}
    for row in v2_artifact("address-only-review-queue-","pending.jsonl",deps):
        k=pairkey(row)
        require(k not in old and k not in pending and row["review_status"]=="address_only_pending_review","pending duplicate or status mismatch")
        require(row["review_tier"]=="address_only_pending" and row["match_basis"]=="address_only","unexpected pending tier")
        pending[k]=row
    require(len(old)==728 and len(pending)==880,"unexpected prior review coverage")
    # Verify original reference pointers, content hashes, directory evidence, and priority.
    for (rid,sid),row in {**old,**pending}.items():
        require(rid in d and sid in r,"missing directory/source")
        directory=d[rid][0]; rec,ra=r[sid]; tx,ta=t[sid]
        require(row["directory_name_ja"]==directory["name_ja"] and row["source_name_ja"]==rec["name_ja"],"name drift")
        require(row["directory_source_address"]==directory["source_address"] and row["source_associated_address"]==rec["address_raw"],"address drift")
        require(row["prefecture_code"]==directory["prefecture_code"] and row["prefecture_code"] in rec["prefecture_codes"],"prefecture drift")
        require(row["priority"]==q[rid][0]["priority"],"priority drift")
        require(row["source_record_archive"]==ra and row["source_text_archive"]==ta,"archive drift")
        require(all(lang in row["text_languages"] for lang in ("ja","en")), "missing language")
        for lang,ev in row["text_languages"].items():
            text=tx["texts"][lang]
            require(len(text)==ev["characters"] and sha(text.encode())==ev["sha256_utf8"],"text evidence changed")
        for ref in row["source_references"]:
            s,sa=src[ref["source_key"]]
            require(s["publisher"]=="観光庁" and s["sha256"]==ref["source_sha256"] and s["resource_url"]==ref["source_url"] and sa==ref["source_register_archive"],"source drift")
        if (rid,sid) in pending:
            require(keyaddr(directory["source_address"],directory["prefecture_code"])==row["matched_address_key"]==keyaddr(rec["address_raw"],directory["prefecture_code"]) and row["matched_address_key"],"address key drift")
    decisions={}
    for row in tsv(EDITORIAL/"pair-review.tsv",deps):
        k=pairkey(row);cl=row["scope_class"]
        require(k in pending and k not in decisions and cl in CLASSES and row["review_status"]==CLASSES[cl] and row["subject_evidence_note"].strip(),"invalid decision")
        require(row["review_method"] in ("title_scope_review","selected_source_body_review"),"invalid review method")
        require(cl!="primary_subject_supported" or row["review_method"]=="selected_source_body_review","title alone cannot support a primary reference")
        require(row["source_usage_scope"] in (("subject_overview_or_history_review","relevant_self_contained_passage_only") if cl=="primary_subject_supported" else ("not_general_guide",)),"usage scope error")
        require(all(u.startswith("https://") for u in row["external_corroboration_urls"].split(";") if u),"invalid corroboration URL")
        decisions[k]=row
    require(decisions.keys()==pending.keys(),"every pending pair must have a screening decision")
    delta=[]; supplementary=[]
    by_res=defaultdict(list);by_source_supported=defaultdict(set)
    for k,row in sorted(old.items()):
        by_res[k[0]].append(row)
        if row["review_status"]=="subject_supported": by_source_supported[k[1]].add(k[0])
    for k,previous in sorted(pending.items()):
        x=decisions[k];row=dict(previous)
        row.update(previous_review_status=previous["review_status"],review_status=x["review_status"],scope_class=x["scope_class"],review_method=x["review_method"],
            source_usage_scope=x["source_usage_scope"],subject_evidence_note=x["subject_evidence_note"],
            external_corroboration_urls=[u for u in x["external_corroboration_urls"].split(";") if u],
            editorial_screening_date=REVIEW_DATE)
        delta.append(row);by_res[k[0]].append(row)
        if row["review_status"]=="subject_supported": by_source_supported[k[1]].add(k[0])
        if row["scope_class"]=="same_subject_detail_candidate":
            supplementary.append(dict(resource_id=k[0],source_record_id=k[1],prefecture_code=row["prefecture_code"],priority=row["priority"],directory_name_ja=row["directory_name_ja"],source_name_ja=row["source_name_ja"],source_text_archive=row["source_text_archive"],source_references=row["source_references"],text_languages=row["text_languages"],review_method=row["review_method"],review_note=row["subject_evidence_note"],
                state="supplementary_title_candidate_body_scope_rights_currentness_pending",publication_status="not_published"))
    require(by_res.keys()==prior_res.keys(),"prior resource coverage changed")
    resource_rows=[]
    for rid,rows in sorted(by_res.items()):
        group=sorted(rows,key=lambda x:x["source_record_id"])
        directory=d[rid][0];prev=q[rid][0];p2=prior_res[rid]
        supported=[x for x in group if x["review_status"]=="subject_supported"]
        held=[x for x in group if x["review_status"]=="conflicting_source_metadata_hold"]
        context=[x for x in group if x["review_status"] in ("context_only","context_or_scope_review")]
        share=[x["source_record_id"] for x in supported if len(by_source_supported[x["source_record_id"]])>1]
        if share or p2["reference_state"]=="shared_source_multiple_directory_candidates_review": state="shared_source_multiple_directory_candidates_review"
        elif len(supported)>1: state="multiple_subject_supported_versions_review"
        elif len(supported)==1: state="single_subject_supported_original_en_reference"
        elif held: state="conflicting_metadata_review"
        elif context: state="context_or_scope_review"
        else: state="no_supported_source"
        if prev["guide_work_state"]=="english_guide_draft": action="retain_existing_draft_reference_only"
        elif prev["guide_work_state"]=="direct_original_source_additional_review": action="retain_original_hold_alternate_source_review"
        elif state=="single_subject_supported_original_en_reference" and not held: action="prepare_verbatim_english_use_pending_item_and_currentness_review"
        elif supported or held: action="review_versions_or_directory_scope_before_selection"
        elif context: action="research_general_guide_separately"
        else: action="research_identity_or_alternate_source"
        resource_rows.append(dict(resource_id=rid,prefecture_code=directory["prefecture_code"],name_ja=directory["name_ja"],priority=prev["priority"],
            previous_guide_work_state=prev["guide_work_state"],prior_reference_state=p2["reference_state"],reference_state=state,next_editorial_action=action,
            subject_supported_source_ids=[x["source_record_id"] for x in supported],contextual_or_scope_review_source_ids=[x["source_record_id"] for x in context],
            held_source_ids=[x["source_record_id"] for x in held],different_subject_source_ids=[x["source_record_id"] for x in group if x["review_status"]=="different_subject_or_locality"],
            new_supplementary_candidate_source_ids=[x["source_record_id"] for x in group if x.get("scope_class")=="same_subject_detail_candidate"],
            new_relevant_section_only_source_ids=[x["source_record_id"] for x in supported if x.get("source_usage_scope")=="relevant_self_contained_passage_only"],
            address_only_pending_source_ids=[],multiple_supported_directory_source_ids=share,
            selected_source_id=None,publication_status="not_published"))
    out.mkdir(parents=True,exist_ok=True)
    artifacts=[]
    emit(out,"tagengo-pair-review-delta","reviews.jsonl",delta,artifacts,chunk=250)
    emit(out,"supplementary-reference-queue","supplementary.jsonl",supplementary,artifacts,chunk=250)
    emit(out,"resource-reference-preparation","references.jsonl",resource_rows,artifacts)
    cum=list(old.values())+delta;pri=[x for x in resource_rows if x["priority"]]
    summary=dict(schema_version="tourism-tagengo-review-v3",review_date=REVIEW_DATE,directory_candidates=len(d),
        priority_candidates=sum(x[0]["priority"] for x in q.values()),tagengo_bilingual_source_records=len(r),
        prior_reviewed_pairs=len(old),screened_address_only_pairs=len(delta),
        screened_address_only_resources=len({x["resource_id"] for x in delta}),
        screened_address_only_source_records=len({x["source_record_id"] for x in delta}),
        new_review_method_counts=counters(x["review_method"] for x in delta),
        new_scope_class_counts=counters(x["scope_class"] for x in delta),new_review_status_counts=counters(x["review_status"] for x in delta),
        new_priority_scope_class_counts=counters(x["scope_class"] for x in delta if x["priority"]),
        remaining_unscreened_v2_address_only_pairs=0,cumulative_screened_pairs=len(cum),cumulative_pair_review_states=counters(x["review_status"] for x in cum),
        cumulative_screened_resources=len(resource_rows),resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in resource_rows),
        newly_supported_resources=sum(bool(x["subject_supported_source_ids"]) and not prior_res[x["resource_id"]]["subject_supported_source_ids"] for x in resource_rows),
        priority_resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in pri),
        supplementary_title_candidates=len(supplementary),supplementary_candidate_resources=len({x["resource_id"] for x in supplementary}),
        priority_supplementary_title_candidates=sum(x["priority"] for x in supplementary),
        resource_reference_states=counters(x["reference_state"] for x in resource_rows),resource_next_actions=counters(x["next_editorial_action"] for x in resource_rows),
        priority_resource_next_actions=counters(x["next_editorial_action"] for x in pri),
        existing_drafts_unchanged=sum(x[0]["guide_work_state"]=="english_guide_draft" for x in q.values()),
        existing_source_holds_unchanged=sum(x[0]["guide_work_state"]=="direct_original_source_additional_review" for x in q.values()),
        original_english_bodies_republished=0,source_identity_merges=0,coordinates_updated=0,published_resources=0,
        prior_policy_review_reused=json.loads((V2/"summary.json").read_bytes())["prior_policy_review_reused"],input_sha256=deps,artifacts=artifacts)
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("input_sha256","artifacts","prior_policy_review_reused")},ensure_ascii=False,indent=2))

if __name__=="__main__": main()

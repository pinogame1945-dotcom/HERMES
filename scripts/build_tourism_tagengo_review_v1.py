#!/usr/bin/env python3
"""Build a separate, conservative editorial cross-reference review of JTA text assets."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import re
import unicodedata
import zipfile
from build_tourism_guide_v1 import ROOT, NORM, checked, keyed, sha, require, emit, counters, tsv

DEFAULT = NORM / "tourism-tagengo-review-v1"
EDITORIAL = ROOT / "data/editorial/tourism-tagengo-review-v1"
G3 = NORM / "tourism-guide-v3"
REVIEW_DATE = "2026-12-31"
STATUSES = {"subject_supported", "context_only", "different_subject_or_locality", "conflicting_source_metadata_hold"}

def norm(s):
    return unicodedata.normalize("NFKC", s or "").strip().casefold()

def compact_name(s):
    return re.sub(r"[\s・･‐‑–—―−－-]+", "", norm(s))

def stem(s):
    return re.sub(r"\([^()]{1,100}\)$", "", compact_name(s))

def addr(s):
    # Display evidence only; never use as the subject location or a match gate.
    s=norm(s)
    s=re.sub(r"^〒\s*\d{3}[-―－]\d{4}\s*", "", s)
    s=re.sub(r"[\s‐‑–—―−－]", lambda m: "-" if m[0].strip() else "", s)
    s=re.sub(r"(?<=\d)丁目", "-", s)
    s=re.sub(r"(?<=\d)番地の?", "-", s)
    s=s.rstrip("-")
    return s

def address_comparison(a,b):
    if not a or not b: return "missing"
    a,b=addr(a),addr(b)
    if a==b: return "format_equal"
    if a in b or b in a: return "substring_only"
    return "different_source_strings"

def read_guide(prefix, member, deps):
    manifest=(G3/"summary.json").read_bytes()
    deps[(G3/"summary.json").relative_to(ROOT).as_posix()]=sha(manifest)
    found=[x for x in json.loads(manifest)["artifacts"] if x["path"].startswith(prefix)]
    require(found, f"no guide input {prefix}")
    for x in sorted(found,key=lambda x:x["path"]):
        p=G3/x["path"]; data=p.read_bytes()
        require(sha(data)==x["sha256"] and len(data)==x["bytes"],f"guide hash mismatch {p}")
        deps[p.relative_to(ROOT).as_posix()]=sha(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(z.namelist()==[member] and x["member"]==member,f"wrong member {p}")
            rows=[json.loads(line) for line in z.read(member).splitlines()]
        require(len(rows)==x["records"],f"wrong count {p}")
        yield from rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=DEFAULT)
    args=p.parse_args()
    require(not any(args.out.resolve()==x.resolve() or x.resolve() in args.out.resolve().parents or args.out.resolve() in x.resolve().parents for x in (NORM/"v1", NORM/"tourism-release-v1", NORM/"tourism-readiness-v1", *(NORM/f"tourism-guide-{v}" for v in ("v1","v2","v3")))), "do not overwrite input layers")
    require(not args.out.exists() or args.out.is_dir(),"invalid output")
    deps={}
    d=keyed(checked(NORM/"tourism-release-v1",("visitor-place-directory-","visitor-experience-directory-"),deps),"resource_id")
    r=keyed(checked(NORM/"v1",("tagengo-records-",),deps),"id")
    t=keyed(checked(NORM/"v1",("tagengo-texts-",),deps),"id")
    sources=keyed(checked(NORM/"v1",("sources-",),deps),"source_key")
    require(r.keys()==t.keys(),"JTA text and record IDs differ")
    require(all(all(isinstance(t[k][0]["texts"].get(lang),str) and t[k][0]["texts"][lang].strip() for lang in ("ja","en")) for k in r),"expected bilingual sources")
    q=keyed(((x,None) for x in read_guide("guide-work-queue-","queue.jsonl",deps)),"resource_id")
    require(d.keys()==q.keys(),"guide and directory coverage differ")
    old={}
    for x in read_guide("cross-source-text-links-","links.jsonl",deps):
        k=(x["resource_id"],x["candidate_evidence"]["record_id"])
        require(k not in old and x["dataset"]=="tagengo" and k[0] in d and k[1] in r,"unexpected previous link")
        require(x["priority"]==q[k[0]][0]["priority"],"previous priority mismatch")
        for lang,ev in x["candidate_evidence"]["text_languages"].items():
            text=t[k[1]][0]["texts"][lang]
            require(sha(text.encode())==ev["sha256_utf8"] and len(text)==ev["characters"],"previous text evidence differs")
        old[k]=x
    index=defaultdict(set)
    for sid,(row,_) in r.items():
        k=stem(row["name_ja"])
        if len(k)>=3:
            for pref in row["prefecture_codes"]:
                index[(pref,k)].add(sid)
    pairs={k:"prior_exact_name_prefecture" for k in old}
    for rid,(row,_) in d.items():
        k=stem(row["name_ja"])
        for sid in sorted(index[(row["prefecture_code"],k)]):
            if (rid,sid) in pairs: continue
            pairs[(rid,sid)]="spacing_punctuation_variant" if compact_name(row["name_ja"])==compact_name(r[sid][0]["name_ja"]) else "trailing_parenthesis_stem_variant"
    reviews={}
    for x in tsv(EDITORIAL/"pair-review.tsv",deps):
        k=(x["resource_id"],x["source_record_id"])
        require(k in pairs and k not in reviews and x["review_status"] in STATUSES and x["subject_evidence_note"].strip(),"invalid or duplicate review")
        require(all(u.startswith("https://") for u in x["external_corroboration_urls"].split(";") if u),"invalid evidence URL")
        reviews[k]=x
    require(pairs.keys()==reviews.keys(),f"review coverage mismatch {len(pairs)} vs {len(reviews)}")
    policy_path=EDITORIAL/"policy-review.json"; raw=policy_path.read_bytes()
    deps[policy_path.relative_to(ROOT).as_posix()]=sha(raw)
    policy=json.loads(raw)
    require(policy["review_date"]==REVIEW_DATE,"wrong policy review date")
    by_res=defaultdict(list);by_source=defaultdict(set);by_source_not_rejected=defaultdict(set)
    for rid,sid in pairs:
        by_source[sid].add(rid)
        if reviews[(rid,sid)]["review_status"]!="different_subject_or_locality":
            by_source_not_rejected[sid].add(rid)
    rows=[]
    for (rid,sid),basis in sorted(pairs.items()):
        directory=d[rid][0]; rec,ra=r[sid]; tx,ta=t[sid]; decision=reviews[(rid,sid)]
        require(directory["prefecture_code"] in rec["prefecture_codes"],"pref mismatch")
        if basis=="prior_exact_name_prefecture":
            require(norm(directory["name_ja"])==norm(rec["name_ja"]),"old exact name mismatch")
        sr=[]
        for ref in rec["source_refs"]:
            s,sa=sources[ref["source_key"]]
            require(s["publisher"]=="観光庁" and s["resource_url"].startswith("https://www.mlit.go.jp/tagengo-db/"),"unexpected JTA source")
            sr.append(dict(source_key=ref["source_key"],locator=ref["locator"],source_url=s["resource_url"],source_sha256=s["sha256"],source_register_archive=sa,license_id=s["license_id"],license_url=s["license_url"]))
        require(sr,"missing source evidence")
        txt={lang:dict(characters=len(val),sha256_utf8=sha(val.encode())) for lang,val in sorted(tx["texts"].items()) if isinstance(val,str) and val.strip()}
        row=dict(resource_id=rid,record_id=directory["display_record_id"],directory_name_ja=directory["name_ja"],
                 prefecture_code=directory["prefecture_code"],directory_source_address=directory["source_address"],resource_scope=directory["resource_scope"],
                 priority=q[rid][0]["priority"],match_basis=basis,previous_match_status=old.get((rid,sid),{}).get("match_status"),
                 source_record_id=sid,source_name_ja=rec["name_ja"],source_associated_address=rec["address_raw"],source_prefecture_codes=rec["prefecture_codes"],
                 source_creation_year=rec["metadata"]["creation_year_raw"],source_media=rec["metadata"]["media"],
                 source_record_archive=ra,source_text_archive=ta,source_references=sr,text_languages=txt,
                 address_comparison=address_comparison(directory["source_address"],rec["address_raw"]),
                 review_status=decision["review_status"],subject_evidence_note=decision["subject_evidence_note"],
                 external_corroboration_urls=[u for u in decision["external_corroboration_urls"].split(";") if u],
                 source_candidate_directory_count=len(by_source[sid]),
                 source_not_rejected_directory_count=len(by_source_not_rejected[sid]),
                 source_direct_body_publication_status="not_published",
                 identity_status="editorial_subject_review_only_no_entity_merge",
                 location_status="associated_address_never_transferred",
                 rights_status="publisher_policy_reviewed_item_specific_rights_pending",
                 currentness_status="historical_text_current_conditions_unverified",
                 policy_review_date=REVIEW_DATE,
                 policy_urls=[policy["general_terms_url"],policy["specific_usage_guidance_url"]])
        rows.append(row);by_res[rid].append(row)
    resource_rows=[]
    for rid,group in sorted(by_res.items()):
        previous=q[rid][0]
        supported=[x for x in group if x["review_status"]=="subject_supported"]
        blocked=[x for x in group if x["review_status"]=="conflicting_source_metadata_hold"]
        if any(len(by_source_not_rejected[x["source_record_id"]])>1 for x in supported):
            status="shared_source_multiple_directory_candidates_review"
        elif len(supported)>1: status="multiple_subject_supported_versions_review"
        elif len(supported)==1: status="single_subject_supported_original_en_reference"
        elif blocked: status="conflicting_metadata_review"
        elif any(x["review_status"]=="context_only" for x in group): status="context_only_not_general_guide"
        else: status="no_supported_source"
        if previous["guide_work_state"]=="english_guide_draft":
            action="retain_existing_draft_reference_only"
        elif previous["guide_work_state"]=="direct_original_source_additional_review":
            action="retain_original_hold_alternate_source_review"
        elif status=="single_subject_supported_original_en_reference":
            action="prepare_verbatim_english_use_pending_item_and_currentness_review"
        elif status in ("multiple_subject_supported_versions_review","shared_source_multiple_directory_candidates_review"):
            action="review_versions_or_directory_scope_before_selection"
        elif status=="context_only_not_general_guide":
            action="research_general_guide_separately"
        else: action="research_identity_or_alternate_source"
        resource_rows.append(dict(resource_id=rid,prefecture_code=group[0]["prefecture_code"],name_ja=group[0]["directory_name_ja"],priority=group[0]["priority"],
                                  previous_guide_work_state=previous["guide_work_state"],reference_state=status,next_editorial_action=action,
                                  subject_supported_source_ids=[x["source_record_id"] for x in supported],
                                  contextual_source_ids=[x["source_record_id"] for x in group if x["review_status"]=="context_only"],
                                  held_source_ids=[x["source_record_id"] for x in blocked],
                                  different_subject_source_ids=[x["source_record_id"] for x in group if x["review_status"]=="different_subject_or_locality"],
                                  selected_source_id=None,publication_status="not_published"))
    require(len(rows)==len(pairs)==len(reviews) and len(resource_rows)==len(by_res),"output coverage mismatch")
    args.out.mkdir(parents=True,exist_ok=True)
    artifacts=[]
    emit(args.out,"tagengo-pair-review","reviews.jsonl",rows,artifacts)
    emit(args.out,"resource-reference-preparation","references.jsonl",resource_rows,artifacts)
    pri=[x for x in resource_rows if x["priority"]]
    summary=dict(schema_version="tourism-tagengo-review-v1",review_date=REVIEW_DATE,
                 directory_candidates=len(d),priority_candidates=sum(x[0]["priority"] for x in q.values()),
                 tagengo_bilingual_source_records=len(r),tagengo_source_prefectures=len({pref for x,_ in r.values() for pref in x["prefecture_codes"]}),
                 tagengo_source_creation_years=counters(x["metadata"]["creation_year_raw"] for x,_ in r.values()),
                 prior_exact_pairs=len(old),new_variant_pairs=len(pairs)-len(old),reviewed_pairs=len(rows),
                 match_basis_counts=counters(x["match_basis"] for x in rows),pair_review_states=counters(x["review_status"] for x in rows),
                 priority_pairs=sum(x["priority"] for x in rows),priority_pair_review_states=counters(x["review_status"] for x in rows if x["priority"]),
                 reviewed_resources=len(resource_rows),priority_reviewed_resources=len(pri),reviewed_resource_prefectures=len({x["prefecture_code"] for x in resource_rows}),
                 resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in resource_rows),
                 priority_resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in pri),
                 resource_reference_states=counters(x["reference_state"] for x in resource_rows),
                 resource_next_actions=counters(x["next_editorial_action"] for x in resource_rows),
                 priority_resource_next_actions=counters(x["next_editorial_action"] for x in pri),
                 existing_drafts_unchanged=sum(x[0]["guide_work_state"]=="english_guide_draft" for x in q.values()),
                 existing_source_holds_unchanged=sum(x[0]["guide_work_state"]=="direct_original_source_additional_review" for x in q.values()),
                 original_english_bodies_republished=0,source_identity_merges=0,coordinates_updated=0,published_resources=0,
                 policy_review=policy,input_sha256=deps,artifacts=artifacts)
    (args.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("input_sha256","artifacts","policy_review")},ensure_ascii=False,indent=2))
if __name__=="__main__": main()

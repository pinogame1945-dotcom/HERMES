#!/usr/bin/env python3
"""Expand JTA reference screening using address/alias leads; never transfer addresses or text."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import re
import zipfile
from build_tourism_guide_v1 import ROOT, NORM, checked, keyed, sha, require, emit, counters, tsv
from build_tourism_tagengo_review_v1 import norm, compact_name, address_comparison, read_guide, REVIEW_DATE, STATUSES

V1 = NORM / "tourism-tagengo-review-v1"
DEFAULT = NORM / "tourism-tagengo-review-v2"
EDITORIAL = ROOT / "data/editorial/tourism-tagengo-review-v2"
PREFS = "北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 富山県 石川県 福井県 山梨県 長野県 岐阜県 静岡県 愛知県 三重県 滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県".split()
REVIEW_STATES = STATUSES | {"context_or_scope_review"}

def keyaddr(s, p):
    s = norm(s)
    s = re.sub(r"^〒?\s*\d{3}[-－]\d{4}\s*", "", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[‐‑–—―−－]", "-", s)
    pref = PREFS[int(p)-1]
    if s.startswith(pref): s = s[len(pref):]
    s = re.sub(r"(?<=\d)(丁目|番地の?|番|号)(?=\d)", "-", s)
    s = re.sub(r"(?<=\d)(丁目|番地|番|号)$", "", s)
    s = re.sub(r"大字|小字", "", s)
    if not re.search(r"[市区町村]", s) or not re.search(r"\d$", s) or len(s)<5 or re.search(r"[、,/()~〜～]", s):
        return None
    return s

def aliases(s):
    s = compact_name(s)
    parts = [s] + re.findall(r"\(([^()]+)\)", s) + re.split(r"[/:：、,／]", s)
    variants = str.maketrans({"ヶ":"ケ","ヵ":"カ","髙":"高","﨑":"崎","澤":"沢","神":"神","龍":"竜","邊":"辺","濱":"浜","嶋":"島","國":"国","樂":"楽","櫻":"桜","壱":"一","參":"参","寶":"宝","條":"条","佛":"仏"})
    out = {re.sub(r"\([^()]+\)", "", x).translate(variants) for x in parts}
    return {x for x in out if len(x)>=3}

def tier(d, s, texts, basis):
    dn = re.sub(r"\([^()]+\)", "", compact_name(d["name_ja"]))
    sn = re.sub(r"\([^()]+\)", "", compact_name(s["name_ja"]))
    if basis != "address_only": return "alias_evidence"
    if (len(dn)>=3 and dn in sn) or (len(sn)>=3 and sn in dn): return "address_name_containment"
    if len(dn)>=3 and dn in compact_name(texts["ja"][:100]): return "address_body_opening_mention"
    if re.search(r"概要|施設紹介|全体説明|全体概要|全体紹介|総合案内|総合紹介|^歴史$", s["name_ja"]): return "address_overview_title"
    return "address_only_pending"

def prior(prefix, member, deps):
    manifest = (V1/"summary.json").read_bytes()
    deps[(V1/"summary.json").relative_to(ROOT).as_posix()] = sha(manifest)
    items = [a for a in json.loads(manifest)["artifacts"] if a["path"].startswith(prefix)]
    require(items, "no prior input")
    for a in sorted(items, key=lambda x:x["path"]):
        p = V1/a["path"]; raw = p.read_bytes()
        require(len(raw)==a["bytes"] and sha(raw)==a["sha256"], f"prior artifact mismatch {p}")
        deps[p.relative_to(ROOT).as_posix()] = sha(raw)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            require(z.namelist()==[member] and a["member"]==member,"prior member mismatch")
            rows = [json.loads(line) for line in z.read(member).splitlines()]
        require(len(rows)==a["records"],"prior count mismatch")
        yield from rows

def discover(d,r,t,old):
    adx=defaultdict(set); anx=defaultdict(set)
    for sid,(s,_) in r.items():
        for p in s["prefecture_codes"]:
            a=keyaddr(s["address_raw"],p)
            if a: adx[p,a].add(sid)
            for al in aliases(s["name_ja"]): anx[p,al].add(sid)
    for rid,(x,_) in sorted(d.items()):
        p=x["prefecture_code"]; a=keyaddr(x["source_address"],p); al=aliases(x["name_ja"])
        sids=set(adx[p,a]) if a else set()
        for name in al: sids |= anx[p,name]
        for sid in sorted(sids):
            if (rid,sid) in old: continue
            s=r[sid][0]; a2=keyaddr(s["address_raw"],p); common=sorted(al & aliases(s["name_ja"]))
            basis=("address_and_alias" if common else "address_only") if a and a2==a else "alias_only"
            yield (rid,sid),basis,common,a if a and a2==a else "",tier(x,s,t[sid][0]["texts"],basis)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=DEFAULT)
    out=parser.parse_args().out
    require(out.resolve()==DEFAULT.resolve() or not (ROOT.resolve() in out.resolve().parents or out.resolve() in ROOT.resolve().parents or out.resolve()==ROOT.resolve()),"do not overwrite input layers")
    deps={}
    d=keyed(checked(NORM/"tourism-release-v1",("visitor-place-directory-","visitor-experience-directory-"),deps),"resource_id")
    r=keyed(checked(NORM/"v1",("tagengo-records-",),deps),"id")
    t=keyed(checked(NORM/"v1",("tagengo-texts-",),deps),"id")
    sources=keyed(checked(NORM/"v1",("sources-",),deps),"source_key")
    q=keyed(((x,None) for x in read_guide("guide-work-queue-","queue.jsonl",deps)),"resource_id")
    require(r.keys()==t.keys() and d.keys()==q.keys(),"coverage mismatch")
    require(all(all(isinstance(t[k][0]["texts"].get(lang),str) and t[k][0]["texts"][lang].strip() for lang in ("ja","en")) for k in r),"expected bilingual sources")
    old={}
    for row in prior("tagengo-pair-review-","reviews.jsonl",deps):
        k=(row["resource_id"],row["source_record_id"])
        require(k not in old and k[0] in d and k[1] in r,"invalid prior pair")
        require(q[k[0]][0]["priority"]==row["priority"],"prior priority mismatch")
        for lang,ev in row["text_languages"].items():
            val=t[k[1]][0]["texts"][lang]
            require(len(val)==ev["characters"] and sha(val.encode())==ev["sha256_utf8"],"prior text hash mismatch")
        old[k]=row
    prior_res={x["resource_id"]:x for x in prior("resource-reference-preparation-","references.jsonl",deps)}
    policy=json.loads((V1/"summary.json").read_bytes())["policy_review"]
    reviews={}
    for x in tsv(EDITORIAL/"pair-review.tsv",deps):
        k=(x["resource_id"],x["source_record_id"])
        require(k not in reviews and x["review_status"] in REVIEW_STATES and x["subject_evidence_note"].strip(),"invalid review")
        require(all(u.startswith("https://") for u in x["external_corroboration_urls"].split(";") if u),"invalid URL")
        reviews[k]=x
    results=[]; pending=[]; by_res=defaultdict(list); by_source_supported=defaultdict(set); pending_by_res=defaultdict(list)
    for k,row in old.items():
        by_res[k[0]].append(row)
        if row["review_status"]=="subject_supported": by_source_supported[k[1]].add(k[0])
    seen=set()
    for (rid,sid),basis,common,address,review_tier in discover(d,r,t,old):
        k=(rid,sid)
        directory=d[rid][0]; rec,ra=r[sid]; tx,ta=t[sid]
        decision=reviews.get(k)
        is_pending=review_tier=="address_only_pending"
        require((decision is None)==is_pending,"review and screening tier coverage mismatch")
        if decision: seen.add(k)
        ref=[]
        for pointer in rec["source_refs"]:
            source,sa=sources[pointer["source_key"]]
            require(source["publisher"]=="観光庁" and source["resource_url"].startswith("https://www.mlit.go.jp/tagengo-db/"),"unexpected JTA source")
            ref.append(dict(source_key=pointer["source_key"],locator=pointer["locator"],source_url=source["resource_url"],source_sha256=source["sha256"],source_register_archive=sa,license_id=source["license_id"],license_url=source["license_url"]))
        require(ref,"missing source ref")
        row=dict(resource_id=rid,record_id=directory["display_record_id"],directory_name_ja=directory["name_ja"],
                 prefecture_code=directory["prefecture_code"],directory_source_address=directory["source_address"],resource_scope=directory["resource_scope"],
                 priority=q[rid][0]["priority"],match_basis=basis,review_tier=review_tier,common_normalized_aliases=common,matched_address_key=address,
                 source_record_id=sid,source_name_ja=rec["name_ja"],source_associated_address=rec["address_raw"],source_prefecture_codes=rec["prefecture_codes"],
                 source_creation_year=rec["metadata"]["creation_year_raw"],source_media=rec["metadata"]["media"],
                 source_record_archive=ra,source_text_archive=ta,source_references=ref,
                 text_languages={lang:dict(characters=len(val),sha256_utf8=sha(val.encode())) for lang,val in sorted(tx["texts"].items()) if isinstance(val,str) and val.strip()},
                 address_comparison=address_comparison(directory["source_address"],rec["address_raw"]),
                 review_status=decision["review_status"] if decision else "address_only_pending_review",
                 subject_evidence_note=decision["subject_evidence_note"] if decision else "Address-only candidate; no editorial subject determination.",
                 external_corroboration_urls=[u for u in decision["external_corroboration_urls"].split(";") if u] if decision else [],
                 source_direct_body_publication_status="not_published",identity_status="no_entity_merge",
                 location_status="associated_address_never_transferred",rights_status="publisher_policy_reviewed_item_specific_rights_pending",
                 currentness_status="historical_text_current_conditions_unverified",policy_review_date=policy["review_date"],
                 policy_urls=[policy["general_terms_url"],policy["specific_usage_guidance_url"]])
        if is_pending:
            pending.append(row); pending_by_res[rid].append(row)
        else:
            results.append(row); by_res[rid].append(row)
            if row["review_status"]=="subject_supported": by_source_supported[sid].add(rid)
    require(seen==reviews.keys(),"unmatched review keys")
    resource_rows=[]
    for rid in sorted(by_res.keys() | pending_by_res.keys()):
        group=sorted(by_res[rid],key=lambda x:x["source_record_id"])
        wait=pending_by_res[rid]; previous=q[rid][0]
        supported=[x for x in group if x["review_status"]=="subject_supported"]
        held=[x for x in group if x["review_status"]=="conflicting_source_metadata_hold"]
        context=[x for x in group if x["review_status"] in ("context_only","context_or_scope_review")]
        shared=any(len(by_source_supported[x["source_record_id"]])>1 for x in supported)
        if shared or prior_res.get(rid,{}).get("reference_state")=="shared_source_multiple_directory_candidates_review":
            state="shared_source_multiple_directory_candidates_review"
        elif len(supported)>1: state="multiple_subject_supported_versions_review"
        elif len(supported)==1: state="single_subject_supported_original_en_reference"
        elif held: state="conflicting_metadata_review"
        elif context: state="context_or_scope_review"
        elif wait: state="address_only_unreviewed"
        else: state="no_supported_source"
        if previous["guide_work_state"]=="english_guide_draft": action="retain_existing_draft_reference_only"
        elif previous["guide_work_state"]=="direct_original_source_additional_review": action="retain_original_hold_alternate_source_review"
        elif state=="single_subject_supported_original_en_reference" and not held:
            action="prepare_verbatim_english_use_pending_item_and_currentness_review"
        elif supported or held: action="review_versions_or_directory_scope_before_selection"
        elif wait: action="screen_address_only_candidates"
        elif context: action="research_general_guide_separately"
        else: action="research_identity_or_alternate_source"
        directory=d[rid][0]
        resource_rows.append(dict(resource_id=rid,prefecture_code=directory["prefecture_code"],name_ja=directory["name_ja"],priority=previous["priority"],
            previous_guide_work_state=previous["guide_work_state"],prior_reference_state=prior_res.get(rid,{}).get("reference_state"),
            reference_state=state,next_editorial_action=action,
            subject_supported_source_ids=[x["source_record_id"] for x in supported],contextual_or_scope_review_source_ids=[x["source_record_id"] for x in context],
            held_source_ids=[x["source_record_id"] for x in held],different_subject_source_ids=[x["source_record_id"] for x in group if x["review_status"]=="different_subject_or_locality"],
            address_only_pending_source_ids=sorted(x["source_record_id"] for x in wait),
            multiple_supported_directory_source_ids=[x["source_record_id"] for x in supported if len(by_source_supported[x["source_record_id"]])>1],
            selected_source_id=None,publication_status="not_published"))
    out.mkdir(parents=True,exist_ok=True)
    artifacts=[]
    emit(out,"tagengo-pair-review-delta","reviews.jsonl",results,artifacts,chunk=250)
    emit(out,"address-only-review-queue","pending.jsonl",pending,artifacts,chunk=250)
    emit(out,"resource-reference-preparation","references.jsonl",resource_rows,artifacts)
    cum=list(old.values())+results
    pri=[x for x in resource_rows if x["priority"]]
    summary=dict(schema_version="tourism-tagengo-review-v2",review_date=REVIEW_DATE,directory_candidates=len(d),
        priority_candidates=sum(x[0]["priority"] for x in q.values()),tagengo_bilingual_source_records=len(r),
        prior_reviewed_pairs=len(old),new_candidate_pairs=len(results)+len(pending),new_reviewed_pairs=len(results),
        new_pending_pairs=len(pending),new_candidate_resources=len({x["resource_id"] for x in results+pending}),
        new_candidate_sources=len({x["source_record_id"] for x in results+pending}),new_candidate_basis_counts=counters(x["match_basis"] for x in results+pending),
        new_review_tier_counts=counters(x["review_tier"] for x in results),new_pair_review_states=counters(x["review_status"] for x in results),
        new_priority_pair_review_states=counters(x["review_status"] for x in results if x["priority"]),
        cumulative_reviewed_pairs=len(cum),cumulative_pair_review_states=counters(x["review_status"] for x in cum),
        cumulative_reviewed_resources=len({x["resource_id"] for x in cum}),cumulative_candidate_resources=len(resource_rows),
        resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in resource_rows),
        newly_supported_resources=sum(bool(x["subject_supported_source_ids"]) and not prior_res.get(x["resource_id"],{}).get("subject_supported_source_ids") for x in resource_rows),
        priority_resources_with_supported_reference=sum(bool(x["subject_supported_source_ids"]) for x in pri),
        resource_reference_states=counters(x["reference_state"] for x in resource_rows),
        resource_next_actions=counters(x["next_editorial_action"] for x in resource_rows),priority_resource_next_actions=counters(x["next_editorial_action"] for x in pri),
        existing_drafts_unchanged=sum(x[0]["guide_work_state"]=="english_guide_draft" for x in q.values()),
        existing_source_holds_unchanged=sum(x[0]["guide_work_state"]=="direct_original_source_additional_review" for x in q.values()),
        original_english_bodies_republished=0,source_identity_merges=0,coordinates_updated=0,published_resources=0,
        prior_policy_review_reused=policy,input_sha256=deps,artifacts=artifacts)
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("input_sha256","artifacts","prior_policy_review_reused")},ensure_ascii=False,indent=2))
if __name__=="__main__": main()

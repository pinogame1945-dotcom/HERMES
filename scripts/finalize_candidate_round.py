"""Archive verified originals from completed source snapshots, preserve earlier archive counts.
Use a public manifest with all decisions and an attribution/policy evidence archive.
"""
import argparse,collections,hashlib,json,pathlib,re,zipfile
from collect_bodik import now,json_write
from finalize_municipal_batch import stable_write
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");a=p.parse_args();root=pathlib.Path(a.out)
    stage=root/"data/candidate_round_stage";md=root/"data/manifests";target=root/"data/archives/candidate_round";target.mkdir(parents=True,exist_ok=True)
    # Refuse to replace a published snapshot with incomplete local state.
    existing=md/"candidate_round_records.zip"
    old_hashes=set()
    if existing.exists():
        with zipfile.ZipFile(existing) as z:old=json.loads(z.read("candidate_round_records.json"))["resources"]
        old_hashes={r["sha256"] for r in old if r["status"]=="downloaded"}
        stage_hashes={r["sha256"] for f in stage.glob("source-*.json") for r in json.loads(f.read_text())["resources"] if r["status"]=="downloaded"}
        if not old_hashes<=stage_hashes:raise RuntimeError("Existing archived originals are absent from local staging; preserve current archive and use a new round.")
    pri=[]
    for name in ["bodik","regional","regional_supplement","kcloud","national","jta"]:
        path=md/(name+".json")
        if path.exists():
            d=json.loads(path.read_text())
            for k in ("resources","records"):
                if isinstance(d.get(k),list):pri.extend(d[k])
    with zipfile.ZipFile(md/"municipal_batch_records.zip") as z:pri+=json.loads(z.read("municipal_batch_records.json"))["resources"]
    prior={r.get("sha256") for r in pri if isinstance(r,dict) and r.get("status") in {"downloaded","saved"} and r.get("sha256")}
    seen=set(prior);allr=[];sources={}
    for path in sorted(stage.glob("source-*.json")):
        d=json.loads(path.read_text());source=d["source"];sources[source]=d["discovery"];saved=[]
        policy_path=stage/(source+"-policy.html")
        evidence=policy_path.read_bytes() if policy_path.exists() else None
        for r0 in d["resources"]:
            r=dict(r0);allr.append(r)
            if r["status"]!="downloaded":continue
            file=root/r.pop("raw_local");b=file.read_bytes()
            if sha(b)!=r["sha256"] or len(b)!=r["bytes"]:raise ValueError("digest mismatch")
            if r["sha256"] not in old_hashes and re.search(r"修学旅行|学校数|目的別利用状況|施設利用状況|入館者数|来館者数|利用人数|観光客数|観光統計",r["dataset_title"]+" "+str(r.get("resource_name") or "")):
                r["status"]="scope_deferred"
                continue
            if r["sha256"] in seen:
                r["status"]="prior_exact_bytes" if r["sha256"] in prior else "duplicate_exact_bytes"
                continue
            if r.get("policy_sha256") and (not evidence or sha(evidence)!=r["policy_sha256"]):raise ValueError("policy mismatch")
            seen.add(r["sha256"]);saved.append((r,b,file.name))
        batches=[];size=0
        for r,b,name in saved:
            if not batches or (batches[-1] and size+len(b)>850_000):batches.append([]);size=0
            batches[-1].append((r,b,name));size+=len(b)
        for i,part in enumerate(batches,1):
            path=target/f"{source}-{i:03}.zip"
            with zipfile.ZipFile(path,"w") as z:
                if evidence:stable_write(z,"evidence/policy.html",evidence)
                for r,b,name in part:
                    member="originals/"+name;stable_write(z,member,b)
                    r.update(archive=path.relative_to(root).as_posix(),archive_member=member)
                    if evidence:r["policy_archive_member"]="evidence/policy.html"
            with zipfile.ZipFile(path) as z:
                assert not z.testzip()
                for r,b,name in part:assert sha(z.read(r["archive_member"]))==r["sha256"]
    ok=[r for r in allr if r["status"]=="downloaded"]
    # Leave every failed, license-held, and prior duplicate resource visible by status.
    info={"retrieved_at":now(),"scope":"Direct original-source catalogues and official lodging registers; DATA-N is a locator only, not the original data source. Files can be historical, duplicate places are not normalized. Some portal searches capped. Only rows of CSV are counted; XLSX/PDF/GeoJSON not included in CSV record count.","sources":sources,"status_counts":dict(collections.Counter(r["status"] for r in allr)),"original_files":len(ok),"original_bytes":sum(r["bytes"] for r in ok),"csv_rows":sum(r.get("rows",0) for r in ok if r["format"]=="CSV"),"formats":dict(collections.Counter(r["format"] for r in ok)),"source_counts":dict(collections.Counter(r["source"] for r in ok)),"publisher_labels":len({r["publisher"] for r in ok}),"resources":allr}
    content=json.dumps(info,ensure_ascii=False,indent=2).encode()
    archive=md/"candidate_round_records.zip"
    with zipfile.ZipFile(archive,"w") as z:stable_write(z,"candidate_round_records.json",content)
    json_write(md/"candidate_round.json",dict({k:v for k,v in info.items() if k!="resources"},records_archive=archive.relative_to(root).as_posix(),records_member="candidate_round_records.json",records_sha256=sha(content),record_count=len(allr)))
    cp=md/"coverage.json";c=json.loads(cp.read_text())
    for key in ["original_files","original_bytes","csv_rows"]:
        k="candidate_round_"+key
        c[key]+=info[key]-c.get(k,0);c[k]=info[key]
    json_write(cp,c)
    print(json.dumps({k:v for k,v in info.items() if k not in {"resources","sources"}},ensure_ascii=False))
if __name__=="__main__":main()

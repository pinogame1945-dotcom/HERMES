"""Consolidate independently collected municipal snapshots; retain only verified, in-scope original bytes."""
import argparse,collections,hashlib,io,json,pathlib,re,zipfile
from collect_bodik import now,json_write
from collect_municipal import NOISE
def sha(b):return hashlib.sha256(b).hexdigest()
def stable_write(z,name,data):
    info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data,compresslevel=6)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");p.add_argument("--snapshots",default="municipal,shirasagi,shirasagi3");a=p.parse_args()
    root=pathlib.Path(a.out);sets=a.snapshots.split(",");loaded={s:json.loads((root/"data/manifests"/(s+".json")).read_text()) for s in sets}
    seen=set();saved=[];rs=[]
    for s in sets:
        for r0 in loaded[s]["resources"]:
            r=dict(r0,snapshot=s);rs.append(r)
            if r["status"]!="downloaded":continue
            file=root/r["archive"]
            with zipfile.ZipFile(file) as z:
                b=z.read(r["archive_member"])
                evidence=z.read("policy.html") if "policy.html" in z.namelist() else None
            if sha(b)!=r["sha256"]:raise ValueError("source digest mismatch")
            if NOISE.search(r.get("dataset_title") or "") or NOISE.search(r.get("resource_name") or ""):
                r["status"]="scope_deferred"
            elif r.get("format")=="XLSX" and any(x.startswith("xl/media/") for x in zipfile.ZipFile(io.BytesIO(b)).namelist()):
                r["status"]="embedded_media_review"
            elif r["sha256"] in seen:
                r["status"]="duplicate_exact_bytes"
            else:
                seen.add(r["sha256"]);saved.append((r,b,evidence));continue
            r.pop("archive",None);r.pop("archive_member",None)
    target=root/"data/archives/municipal_batch";target.mkdir(parents=True,exist_ok=True)
    for source in sorted({r["source"] for r,_,_ in saved}):
        batches=[[]];size=0
        for r,b,e in saved:
            if r["source"]!=source:continue
            if batches[-1] and size+len(b)>1_200_000:batches.append([]);size=0
            batches[-1].append((r,b,e));size+=len(b)
        for i,part in enumerate(batches,1):
            archive=target/f"{source}-{i:03}.zip"
            with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                policies=set()
                for r,b,e in part:
                    filename=r["archive_member"].rsplit("/",1)[-1]
                    member=f"{r['snapshot']}/{filename}"
                    stable_write(z,member,b);r["archive"]=archive.relative_to(root).as_posix();r["archive_member"]=member
                    if e:
                        h=sha(e);ev=f"evidence/policy-{h[:16]}.html"
                        if ev not in policies:stable_write(z,ev,e);policies.add(ev)
                        r["policy_archive_member"]=ev
            with zipfile.ZipFile(archive) as z:
                if z.testzip():raise ValueError("CRC error")
                for r,b,e in part:assert sha(z.read(r["archive_member"]))==r["sha256"]
    ok=[r for r,_,_ in saved]
    m={"complete":True,"retrieved_at":now(),"scope":"Current catalog snapshots; source data may be historical. Exact duplicate bytes and obvious non-POI/statistical material deferred; embedded spreadsheet media held for separate rights evaluation.","source_discovery":{s:{k:v for k,v in d.items() if k not in {"resources","status_counts","original_files","original_bytes","csv_rows"}} for s,d in loaded.items()},"status_counts":dict(collections.Counter(r["status"] for r in rs)),"original_files":len(ok),"original_bytes":sum(r["bytes"] for r in ok),"csv_rows":sum(r.get("rows",0) for r in ok),"formats":dict(collections.Counter(r["format"] for r in ok)),"publishers":len({r["publisher"] for r in ok}),"resources":rs}
    # Keep a small readable summary, with all resource-level entries in a lossless ZIP.
    manifest_dir=root/"data/manifests"
    full=json.dumps(m,ensure_ascii=False,indent=2).encode("utf-8")
    bundle=manifest_dir/"municipal_batch_records.zip"
    with zipfile.ZipFile(bundle,"w") as z:stable_write(z,"municipal_batch_records.json",full)
    summary={k:v for k,v in m.items() if k!="resources"}
    summary.update(records_archive=bundle.relative_to(root).as_posix(),records_member="municipal_batch_records.json",records_sha256=sha(full),record_count=len(rs))
    json_write(manifest_dir/"municipal_batch.json",summary)
    cp=root/"data/manifests/coverage.json";c=json.loads(cp.read_text())
    for field,key,old_key in [("original_files","municipal_batch_originals","municipal_originals"),("original_bytes","municipal_batch_original_bytes","municipal_original_bytes"),("csv_rows","municipal_batch_csv_rows","municipal_csv_rows")]:
        c[field]+=m[field]-c.get(key,0)-c.pop(old_key,0);c[key]=m[field]
    json_write(cp,c)
    print(json.dumps({k:v for k,v in m.items() if k not in ("resources","source_discovery")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()

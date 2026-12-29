"""Collect reviewed supplementary municipal and prefectural sources."""
import argparse
import hashlib
import pathlib
import zipfile
from collections import Counter
from collect_bodik import get, now, json_write
from collect_regional import dataeye, collect

YAMANASHI = [
    ("山梨県公共温泉利用施設一覧", "https://www.pref.yamanashi.jp/documents/6051/h3012012.pdf"),
    ("山梨県温泉利用施設一覧（公共施設）", "https://www.pref.yamanashi.jp/documents/6051/h3012011.pdf"),
]
PAGE = "https://www.pref.yamanashi.jp/taiki-sui/50295382321.html"


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=pathlib.Path,default=pathlib.Path("."));out=p.parse_args().out
    records=[collect(out,dataeye("11","川口市","https://opendata.pref.saitama.lg.jp/resources/2057"))]
    for title,url in YAMANASHI:
        r={"prefecture_code":"19","source":"direct","publisher":"山梨県","title":title,
           "dataset_url":PAGE,"resource_url":url,"resource_name":url.split("/")[-1],
           "license_id":"CC-BY-2.1-JP","license_url":"https://creativecommons.org/licenses/by/2.1/jp/",
           "policy_url":PAGE,"format":"PDF","status":"candidate"}
        try:
            data,resolved=get(url)
            if not data.startswith(b"%PDF-"):
                raise ValueError("not a PDF")
            path=pathlib.Path("data/raw/regional/19/direct")/r["resource_name"]
            dest=out/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
            r.update(status="downloaded",path=path.as_posix(),resolved_url=resolved,retrieved_at=now(),
                     bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        except Exception as e:
            r.update(status="failed",error=str(e))
        records.append(r)
    for pref in sorted({r["prefecture_code"] for r in records if r["status"]=="downloaded"}):
        archive=pathlib.Path("data/archives/regional")/(pref+"-supplement.zip")
        path=out/archive;path.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
            for r in records:
                if r["prefecture_code"]==pref and r["status"]=="downloaded":
                    z.write(out/r["path"],r["path"]);r.update(archive=archive.as_posix(),archive_member=r["path"])
        with zipfile.ZipFile(path) as z:
            for r in records:
                if r.get("archive")==archive.as_posix():
                    assert hashlib.sha256(z.read(r["archive_member"])).hexdigest()==r["sha256"]
    m={"retrieved_at":now(),"status_counts":dict(Counter(r["status"] for r in records)),
       "downloaded_rows":sum(r.get("rows",0) for r in records),"downloaded_bytes":sum(r.get("bytes",0) for r in records),
       "resources":records}
    json_write(out/"data/manifests/regional_supplement.json",m);print(m["status_counts"])
if __name__=="__main__":main()

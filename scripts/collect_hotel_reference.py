"""Archive the MLIT lodging-register reference CSVs (2018) and current official PDFs."""
import argparse,pathlib,json,urllib.parse as up,re
from collect_candidate_round import Job,fetch,parse,sha,PDL,clean
from collect_bodik import json_write,now
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");a=p.parse_args();root=pathlib.Path(a.out);stage=root/"data/candidate_round_stage";stage.mkdir(parents=True,exist_ok=True)
    if not (stage/"source-lodging2018.json").exists():
        job=Job(root,[],[],[]);records=[];errors=[];base="https://www.hokoukukan.go.jp";policy_url=base+"/tos.html"
        policy,_=fetch(policy_url);(stage/"lodging2018-policy.html").write_bytes(policy)
        if "公共データ利用規約（第1.0版）" not in parse(policy).text_content():raise RuntimeError("policy changed")
        for rid in range(80,84):
            page=base+"/metadata/resource/"+str(rid)
            try:
                b,_=fetch(page);s=parse(b);links=s.xpath("//a[contains(@href,'/uploads/30/"+str(rid)+"/') and contains(@href,'.csv')]/@href")
                if len(set(links))!=1:raise ValueError("CSV ambiguous")
                url=up.urljoin(base,links[0]);name={80:"登録ホテル（日本語）",81:"登録旅館（日本語）",82:"登録ホテル（英語）",83:"登録旅館（英語）"}[rid]
                r=dict(source="lodging2018",publisher="観光庁（国土交通省）",dataset_title="国際観光ホテル整備法に基づいて登録されたホテル・旅館（2018年12月末）",dataset_url=base+"/metadata/detail/30",resource_id="mlit-hokou-"+str(rid),resource_name=name,resource_page=page,resource_url=url,format="CSV",license_id="PDL1.0",license_url=PDL,policy_url=policy_url,policy_sha256=sha(policy),license_evidence_url=page,license_evidence_sha256=sha(b),resource_modified="2018-12-31",attribution=f"出典：歩行者移動支援サービスに関するデータサイト（{page}）",status="candidate")
                records.append(job.collect(r))
            except Exception as e:errors.append(dict(page=page,error=str(e)))
        json_write(stage/"source-lodging2018.json",dict(source="lodging2018",discovery=dict(candidate_datasets=1,errors=errors),policy_url=policy_url,resources=records))
    records=[];errors=[];page="https://www.mlit.go.jp/kankocho/seisaku_seido/kokusaikankohotel/index.html"
    policy_url="https://www.mlit.go.jp/link.html";policy,_=fetch(policy_url);(stage/"lodging_current-policy.html").write_bytes(policy)
    if "公共データ利用規約" not in parse(policy).text_content():raise ValueError("policy changed")
    b,_=fetch(page);s=parse(b)
    for t in ["登録ホテル一覧","登録旅館一覧"]:
        try:
            matches=[x for x in s.xpath("//a[@href]") if clean(x.text_content()).startswith(t) and ".pdf" in x.get("href").lower()]
            if len(matches)!=1:raise ValueError("published list not unique")
            url=up.urljoin(page,matches[0].get("href"));data,res=fetch(url);h=sha(data)
            if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:raise ValueError("not PDF")
            rid="mlit-"+up.urlsplit(url).path.rsplit("/",1)[-1].split(".")[0]
            dest=root/"data/raw/candidate_round/lodging_current"/(rid+".pdf");dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
            records.append(dict(source="lodging_current",publisher="観光庁",dataset_title="国際観光ホテル整備法",dataset_url=page,resource_id=rid,resource_name=t,resource_url=url,resolved_url=res,format="PDF",license_id="PDL1.0",license_url=PDL,policy_url=policy_url,policy_sha256=sha(policy),license_evidence_url=page,license_evidence_sha256=sha(b),attribution=f"出典：観光庁「{t}」（{page}）",status="downloaded",retrieved_at=now(),bytes=len(data),sha256=h,raw_local=dest.relative_to(root).as_posix()))
        except Exception as e:errors.append(dict(page=page,title=t,error=str(e)))
    json_write(stage/"source-lodging_current.json",dict(source="lodging_current",discovery=dict(candidate_datasets=1,errors=errors),policy_url=policy_url,resources=records))
if __name__=="__main__":main()

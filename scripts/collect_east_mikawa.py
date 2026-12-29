"""Collect resources explicitly marked CC BY on East Mikawa municipal open-data pages."""
import argparse,json,pathlib,zipfile,urllib.parse as up,re
from collect_candidate_round import Job,fetch,parse,clean,suitable,goodname,sha
from collect_bodik import json_write
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",default=".");a=p.parse_args();root=pathlib.Path(a.out);stage=root/"data/candidate_round_stage"
    base="https://opendata-east-mikawa.jp";policy_url=base+"/"+up.quote("ライセンス");policy,_=fetch(policy_url)
    (stage/"east_mikawa-policy.html").write_bytes(policy)
    with zipfile.ZipFile(root/"catalog/municipal_cross_discovery.zip") as z:candidates=json.loads(z.read(z.namelist()[0]))["candidates"]
    old=[r for f in stage.glob("source-*.json") for r in json.loads(f.read_text())["resources"]]
    j=Job(root,[],[],old);records=[];errors=[];count=0
    for x in candidates:
        page=x.get("dataset_url","");title=x.get("title") or ""
        if up.urlsplit(page).netloc!=up.urlsplit(base).netloc or not suitable(title):continue
        count+=1
        try:
            b,_=fetch(page);s=parse(b)
            for item in s.xpath("//a[@property='dcat:accessURL'][@href]"):
                url=up.urljoin(base,item.get("href"));t=clean(item.get("title") or item.text_content())
                fmt=clean(" ".join(item.xpath(".//*[@property='dc:format']/text()"))).upper()
                if fmt not in {"CSV","XLSX","JSON","GEOJSON","KML"} or not goodname(t):continue
                r={"source":"east_mikawa","publisher":title.split()[0],"dataset_title":title,"dataset_url":page,"resource_id":"mikawa-"+up.urlsplit(url).path.rsplit("/",1)[-1],"resource_name":t,"resource_page":url,"format":fmt,"policy_url":policy_url,"policy_sha256":sha(policy),"attribution":f"出典：東三河オープンデータ「{title}」（{page}）"}
                try:
                    raw,_=fetch(url);tree=parse(raw);ls=tree.xpath("//a[contains(@href,'creativecommons.org/licenses/')]/@href")
                    allowed=[l for l in ls if re.search(r"/licenses/by/(4\.0|3\.0|2\.1|2\.0)/",l)]
                    other=[l for l in ls if re.search(r"/licenses/by-(nc|sa|nd)",l)]
                    links=tree.xpath("//a[contains(@href,'/download')]/@href")
                    if not allowed or other or not links:r["status"]="license_review"
                    else:r.update(license_id="CC BY",license_url=allowed[0],license_evidence_url=url,license_evidence_sha256=sha(raw),resource_url=up.urljoin(base,links[0]),status="candidate")
                    records.append(j.collect(r))
                except Exception as e:records.append(dict(r,status="failed",error=str(e)))
        except Exception as e:errors.append(dict(page=page,error=str(e)))
    json_write(stage/"source-east_mikawa.json",dict(source="east_mikawa",discovery={"candidate_datasets":count,"errors":errors},policy_url=policy_url,resources=records))
if __name__=="__main__":main()

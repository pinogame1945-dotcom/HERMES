#!/usr/bin/env python3
"""Candidate-only nationwide exact-name blocking across all normalized source layers.

No automatic identity decisions, no geocoding, no name/coordinate inference.
The name is a blocking key, including for interpretive text, not proof of a POI.
"""
import argparse,collections,json,re,unicodedata,zipfile,hashlib
from pathlib import Path

# Objects that could denote a location, regional resource or associated content.
# Routes, bus-stop and rail-line features, administrative plans, products,
# events and large environmental polygons are deliberately not in this pass.
ELIGIBLE={'place','park_listing','heritage_listing','heritage_component','municipal_listing',
'historical_listing','historical_region','natural_feature','natural_feature_listing',
'natural_site','natural_survey_feature','natural_area_feature','designated_natural_area',
'designated_historic_area','designated_area','designated_region_listing',
'designated_region_geometry','area','region','interpretive_text','interpretive_information',
'cultural_content_metadata','experience_listing','business_listing','market_listing',
'museum_listing','transport_station_feature','transport_port','transport_airport_feature',
'transport_listing','infrastructure_listing','amenity','archaeological_feature'}
ADDRESS_ROLES={'source_listed_address','historical_catalog_address','source_listed_location','source_location'}
POINT_ROLES={'source_monument_point','source_municipal_geometry','source_shape_point','source_listed_point','source_catalog_coordinate','historical_source_coordinate'}
def key(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).casefold()
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
    with zipfile.ZipFile(p) as z:
        assert z.namelist()==['records.jsonl']
        for l in z.open('records.jsonl'):yield json.loads(l)
def evidence_buckets(items,field):
    b=collections.defaultdict(list)
    for r in items:
        for x in r[field]:b[x].append(r['id'])
    return sorted([sorted(v) for v in b.values() if len(v)>1])
def emit(p,rows):
    b=''.join(json.dumps(r,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)+'\n' for r in rows).encode()
    zi=zipfile.ZipInfo('candidates.jsonl',(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(p,'w') as z:z.writestr(zi,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=8)
    return {'path':p.name,'records':len(rows),'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    groups=collections.defaultdict(list);coverage=collections.Counter();types=collections.Counter();layer_counts={};artifact_count=0
    ids=set()
    for i in range(1,8):
        layer=root/'data/normalized'/f'v{i}';count=0
        s=json.loads((layer/'summary.json').read_text())
        artifacts=[f for f in s['artifacts'] if f.get('member')=='records.jsonl' or (i==1 and '-records-' in f['path'])]
        for f in artifacts:
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];artifact_count+=1
            n=0
            for r in read(p):
                n+=1;count+=1
                assert r['id'] not in ids;ids.add(r['id'])
                t=r['record_type'];types[t]+=1
                if t not in ELIGIBLE:coverage['excluded_record_type']+=1;continue
                if not r['name_ja'] or not key(r['name_ja']):coverage['excluded_no_japanese_name']+=1;continue
                prefs=sorted(set(r['prefecture_codes']))
                if not prefs:coverage['excluded_no_prefecture']+=1;continue
                assert all(re.fullmatch(r'0[1-9]|[1-3][0-9]|4[0-7]',pr) for pr in prefs)
                coverage['eligible_records']+=1
                # Full-address agreement is secondary evidence: require an explicit
                # address role and a number. Exclude administrative-only region fields.
                raw=r.get('address_raw') or '';addr=key(raw)
                address=[addr] if r.get('address_role') in ADDRESS_ROLES and len(addr)>=6 and re.search(r'\d',addr) else []
                # Only identical direct point coordinates within an explicitly equal CRS.
                # Map centers, route/access references and unspecified CRS cannot qualify.
                pts=sorted(set((p['crs'],*p['coordinates']) for p in r.get('coordinates',[]) if p.get('crs') and p.get('role') in POINT_ROLES and p.get('type')=='Point' and len(p.get('coordinates',[]))==2))
                item={'id':r['id'],'dataset':r['dataset'],'type':t,'address':address,'points':pts,'multi_prefecture':len(prefs)>1}
                for pr in prefs:groups[(pr,key(r['name_ja']))].append(item)
            assert n==f['records'],p
        assert count==s.get('new_records',s.get('records'))
        layer_counts[f'v{i}']=count;print('scanned',i,count,flush=True)
    assert len(ids)==sum(layer_counts.values())==sum(coverage.values())
    stats=collections.Counter();members=set();cross_members=set();rows=[];arts=[]
    for (pr,name),items in sorted(groups.items()):
        if len(items)<2:continue
        items=sorted(items,key=lambda x:x['id'])
        ds=sorted({r['dataset'] for r in items})
        addr=evidence_buckets(items,'address');pts=evidence_buckets(items,'points')
        cross=len(ds)>1
        field='cross_dataset_groups' if cross else 'within_dataset_only_groups';stats[field]+=1
        stats['candidate_groups']+=1;stats['group_member_occurrences']+=len(items)
        stats['groups_with_exact_address_evidence']+=bool(addr);stats['groups_with_exact_coordinate_evidence']+=bool(pts)
        stats['groups_with_multiple_record_types']+=len({r['type'] for r in items})>1
        stats['groups_with_multi_prefecture_members']+=any(r['multi_prefecture'] for r in items)
        member_ids=[r['id'] for r in items];members.update(member_ids)
        if cross:cross_members.update(member_ids)
        rows.append({'group_id':sha((pr+'\n'+name).encode())[:24],'prefecture_code':pr,'normalized_name_key':name,'member_ids':member_ids,'datasets':ds,'record_types':sorted({r['type'] for r in items}),'cross_dataset':cross,'shared_address_member_buckets':addr,'shared_direct_point_member_buckets':pts,'decision':'unreviewed_candidate'})
        if len(rows)==2000:arts.append(emit(out/f'candidates-{len(arts)+1:03}.zip',rows));rows=[]
    if rows:arts.append(emit(out/f'candidates-{len(arts)+1:03}.zip',rows))
    result={'schema_version':'match-candidate-v1','input_layers':layer_counts,'input_records':len(ids),'input_record_artifacts_sha256_verified':artifact_count,'scope_record_types':sorted(ELIGIBLE),'coverage':dict(coverage),'input_record_types':dict(types),'candidate_stats':dict(stats),'unique_candidate_member_records':len(members),'unique_cross_dataset_member_records':len(cross_members),'automatic_merges':0,'artifacts':arts}
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('input_records','coverage','candidate_stats','unique_candidate_member_records','unique_cross_dataset_member_records')},ensure_ascii=False))
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/matching-v1'));a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())
if __name__=='__main__':main()

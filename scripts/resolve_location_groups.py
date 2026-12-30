#!/usr/bin/env python3
"""Raw-feature reconciliation of v2's remaining exact address/explicit-point pairs.

Location/listed-resource grouping is separate from the source-listing entity
master. No catalogue listing is deleted, and a compound label stays compound.
"""
import argparse,json,re,zipfile
from pathlib import Path
from urllib.parse import urlsplit
from build_match_index import sha,key
from resolve_parallel_entities import sources,raw_verify,emit
from resolve_row_entities import load_artifacts

def webkey(url):
    if not url:return ''
    q=urlsplit(url)
    if q.scheme not in ('http','https') or not q.hostname:return ''
    path=q.path.rstrip('/')
    if path.endswith('/index.html'):path=path[:-11].rstrip('/')
    return (q.hostname.lower(),path,q.query)

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    base='data/normalized/entity-master-v1';v2='data/normalized/entity-master-v2'
    original={r['entity_id']:r for r in load_artifacts(root,base,'entities.jsonl')}
    original.update({r['entity_id']:r for r in load_artifacts(root,v2,'entities.jsonl')})
    review=list(load_artifacts(root,v2,'location_review.jsonl'))
    src,_=sources(root);used=set();rows=[];membership=[];audit=[]
    for r in review:
        if r['catalog_relations']!=['different_catalog']:continue
        geo=[e for e in r['evidence'] if e['source_record_a'].startswith('municipal_geojson:') and e['source_record_b'].startswith('municipal_geojson:')]
        if len(geo)!=1 or not r['same_type_evidence']:continue
        e=geo[0];node_ids=sorted([r['node_a'],r['node_b']])
        if not all(n in original for n in node_ids):continue
        ee=[original[n] for n in node_ids]
        if any(x['record_type']!='municipal_listing' or x['prefecture_codes']!=['09'] for x in ee):continue
        rr=[]
        for suf in ('a','b'):
            rid=e['source_record_'+suf];sk,=e['source_keys_'+suf];s=src[sk]
            # Specific reviewed city catalogues; no assumption this rule applies to any municipality.
            assert s['publisher'].startswith('大田原市 ') and '/dataset/' in s['dataset_url']
            loc=s['storage'];assert loc['archive_member'].endswith('.geojson')
            with zipfile.ZipFile(root/loc['archive']) as z:data=z.read(loc['archive_member'])
            assert len(data)==s['bytes'] and sha(data)==s['sha256']
            index=int(rid.rsplit(':',1)[1]);obj=json.loads(data);f=obj['features'][index-1];p=f['properties']
            c=f['geometry'];assert c['type']=='Point' and len(c['coordinates'])>=2
            rr.append({'record_id':rid,'source_key':sk,'locator':f'Feature {index}','catalog_url':s['dataset_url'],'publisher':s['publisher'],'name_ja':p['名称'],'address':p['住所'],'postal_code':p['郵便番号'],'point':[float(v) for v in c['coordinates'][:2]],'category':p['施設カテゴリ'],'website_source_value':p.get('関連HP') or None})
            used.add(sk)
        a,b=rr
        assert a['catalog_url']!=b['catalog_url']
        assert all(a[k]==b[k] and a[k] for k in ('name_ja','address','postal_code','point'))
        assert re.fullmatch(r'\d{3}-\d{4}',a['postal_code'])
        rawcat=a['category']==b['category']
        wa,wb=webkey(a['website_source_value']),webkey(b['website_source_value'])
        website=bool(wa and wb and wa==wb)
        assert rawcat or website
        for x in ee:
            assert key(x['name_ja'])==key(a['name_ja'])
            assert a['address'] in x['address_source_variants']
            assert any(c['crs']=='EPSG:4326' and c['coordinates']==a['point'] for c in x['coordinate_source_observations'])
        assert {t['record_id'] for t in rr}<={m for x in ee for m in x['member_ids']}
        lid='hermes:location:'+sha(('\n'.join(node_ids)).encode())[:24]
        row={'location_id':lid,'candidate_group_id':r['group_id'],'listing_entity_ids':node_ids,'source_observation_ids':sorted({m for x in ee for m in x['member_ids']}),'name_ja':a['name_ja'],'prefecture_codes':['09'],'address':a['address'],'postal_code':a['postal_code'],'coordinates':{'type':'Point','coordinates':a['point'],'crs':'EPSG:4326','role':'source_municipal_geometry'},'source_category_variants':sorted({a['category'],b['category']}),'website_source_values':sorted({x['website_source_value'] for x in rr if x['website_source_value']}),'raw_evidence':rr,'evidence_checks':{'exact_name_address_postal_point':True,'same_source_category':rawcat,'equivalent_website_host_path':website},'decision':'verified_shared_listed_location','scope':'compound_resource_listing' if '/' in key(a['name_ja']) else 'named_location_listing','current_status':'unverified','public_access':'unverified'}
        rows.append(row);membership.extend({'listing_entity_id':n,'location_id':lid} for n in node_ids)
        audit.append({'group_id':r['group_id'],'location_id':lid,'decision':'shared_location_grouped_keep_source_listings','raw_source_keys':sorted([a['source_key'],b['source_key']])})
    assert len(rows)==len(review)==5 and len({x['location_id'] for x in rows})==5
    assert len({x['listing_entity_id'] for x in membership})==len(membership)==10
    assert len(used)==4 and raw_verify(root,src,used)==4
    artifacts=[]
    emit(out,'locations','locations.jsonl',sorted(rows,key=lambda r:r['location_id']),artifacts)
    emit(out,'location-membership','membership.jsonl',sorted(membership,key=lambda r:r['listing_entity_id']),artifacts)
    emit(out,'location-review','review.jsonl',sorted(audit,key=lambda r:r['group_id']),artifacts)
    emit(out,'source-register','sources.jsonl',[src[k] for k in sorted(used)],artifacts)
    s={'schema_version':'location-master-v1','base_listing_layers':[base,v2],'cross_catalog_location_groups':len(rows),'linked_listing_entities':len(membership),'source_observations':len({i for r in rows for i in r['source_observation_ids']}),'compound_resource_groups':sum(r['scope']=='compound_resource_listing' for r in rows),'raw_geojson_sources_sha256_verified':len(used),'remaining_v2_strong_location_groups':len(review)-len(rows),'listing_entity_ids_modified':0,'listing_entities_deleted':0,'artifacts':artifacts}
    (out/'summary.json').write_text(json.dumps(s,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in s.items() if k!='artifacts'},ensure_ascii=False))
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/location-master-v1'));a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Build an additive, factual first directory projection; never publish a site.
Source-license metadata screen is not a legal clearance or a claim of access.
All excluded listings remain in tourism-master-v1; no identities are merged.
"""
import argparse, collections, json, re, zipfile, math
from pathlib import Path
from urllib.parse import urlsplit
from build_match_index import key, sha
from resolve_parallel_entities import emit

ROOT=Path('data/normalized')
PRE=ROOT/'tourism-master-v1'
OUT=ROOT/'tourism-release-v1'
PREFS={f'{i:02}' for i in range(1,48)}
CC4={'cc-by-40-intl','CC-BY-4.0','CC BY 4.0','cc-by','CC BY'}
CC21={'CC BY 2.1 JP','CC-BY-2.1-JP','cc-by-21-jp','CC-BY-2.1'}
PDL={'PDL1.0','PDL 1.0','公共データ利用規約（第1.0版）'}
# Explicitly reviewed mixed catalogues. Examples retained in the evidence
# register; a catalogue title is not proof of row-level visitor eligibility.
MIXED={
 '29b665046897e576f07e63e2':('takamatsu_mixed_cultural_objects','鶴尾神社４号墳出土獣帯方格規矩四神鏡'),
 '34b5f0693d5131a32fcc10d5':('takamatsu_mixed_cultural_objects','山内村史'),
 'b94b79f3e420de061f1452b2':('osaka_mixed_landscape_awards','八尾市立病院'),
}
# Review flags, not assertions a named place cannot be visited.
NAME_REVIEW=re.compile(r'病院|診療所|クリニック|障害者支援施設|特別養護老人ホーム|老人ホーム|(?:市民|町民|区民)農園|(?:公園|園内).*(?:トイレ|便所)|景観建築(?:知事)?賞.*受賞|○○|〇〇|□□|××')
PLACEHOLDER=re.compile(r'^(?:なし|不明|未定|その他|名称|施設名|サンプル|記載例|作成例|[-ー―・\s]+)$')
def read_layer(root):
    p=root/PRE;s=json.loads((p/'summary.json').read_text())
    content=collections.defaultdict(list)
    for f in s['artifacts']:
        b=(p/f['path']).read_bytes()
        assert len(b)==f['bytes'] and sha(b)==f['sha256'], f['path']
        with zipfile.ZipFile(p/f['path']) as z:
            assert z.namelist()==[f['member']]
            rows=[json.loads(l) for l in z.open(f['member'])]
        assert len(rows)==f['records'];content[f['member']].extend(rows)
    assert sha((p/'statistics.json').read_bytes())==s['statistics_sha256']
    return s,content

def http(u):
    if not u:return False
    try:
        p=urlsplit(u)
        return p.scheme in ('http','https') and bool(p.hostname) and not p.username and not p.password
    except ValueError:return False

def license_gate(s):
    """Explicit version and matching recorded URL only; no generic terms inference."""
    lic=s.get('license_id');u=s.get('license_url','')
    p=urlsplit(u)
    if p.hostname in ('creativecommons.org','www.creativecommons.org') and p.scheme in ('http','https'):
        if lic in CC4 and re.fullmatch(r'/licenses/by/4\.0(?:/|/(?:deed(?:\.[\w-]+)?|legalcode(?:\.[\w-]+)?)/?)?',p.path):
            return 'cc_by_4_0'
        if lic in CC21 and re.fullmatch(r'/licenses/by/2\.1/jp(?:/|/(?:deed(?:\.[\w-]+)?|legalcode(?:\.[\w-]+)?)/?)?',p.path):
            return 'cc_by_2_1_jp'
    if lic in PDL and p.scheme=='https' and p.hostname=='www.digital.go.jp' and p.path.rstrip('/')=='/resources/open_data/public_data_license_v1.0':
        return 'pdl_1_0'
    return 'terms_or_version_review'

def source_row(s):
    k=s['source_key'];gate=license_gate(s)
    # Use separately labelled, mechanically generated attribution only if
    # the original register does not supply one. No copied/invented title.
    original=s.get('attribution')
    cite=next((s.get(f) for f in ('dataset_url','source_url','resource_url') if http(s.get(f))),None)
    errors=[]
    if gate=='terms_or_version_review':errors.append('source_terms_or_version_review')
    if not http(s.get('resource_url')) or not cite or not s.get('publisher') or not re.fullmatch('[0-9a-f]{64}',s.get('sha256','')):
        errors.append('source_provenance_incomplete')
    if k in MIXED:errors.append('mixed_catalogue_row_scope_review')
    return {**s,'license_metadata_gate':gate,'source_review_reasons':errors,
            'attribution_for_projection':original or (f"出典：{s['publisher']}（{cite}）" if cite and s.get('publisher') else None),
            'attribution_basis':'source_register_verbatim' if original else 'generated_from_publisher_and_source_url',
            'source_page_for_review':cite,
            'mixed_scope_evidence':{'review_reason':MIXED[k][0],'example_name':MIXED[k][1]} if k in MIXED else None,
            'legal_clearance':'not_determined'}

def map_gate(r):
    # Never infer CRS from a coordinate's numerical range or file extension.
    points=r['explicit_point_observations']
    if r['point_status']=='single_explicit_point' and len(points)==1:
        p=points[0]['source_point'];c=p['coordinates']
        if p['crs']=='EPSG:4326' and len(c)==2 and all(isinstance(x,(float,int)) and math.isfinite(x) for x in c) and 122<=c[0]<=154 and 20<=c[1]<=46:
            return 'explicit_epsg4326_source_point',c
    if r['point_status']=='no_source_point':return 'no_source_point',None
    return 'source_point_requires_crs_or_role_review',None

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    s,c=read_layer(root);resources=c['resources.jsonl'];original_holds=c['withheld.jsonl']
    assert len(resources)==s['staged_candidates']==46586
    src={x['source_key']:source_row(x) for x in c['sources.jsonl']}
    assert len(src)==s['screened_candidate_source_keys']
    groups=collections.defaultdict(set);names=collections.defaultdict(set)
    quality={x['group_id'] for x in c['quality.jsonl']}
    for r in resources:
        gid=r['resource_id'];assert gid not in quality
        for g in r['unresolved_candidate_group_ids']:groups[g].add(gid)
        for p in r['prefecture_codes']:names[(p,key(r['display_name_ja']))].add(gid)
    selected=[];review=[];used=set();reasons_count=collections.Counter();primary=collections.Counter();maps=collections.Counter();pref=collections.defaultdict(collections.Counter);cat=collections.defaultdict(collections.Counter);by_scope=collections.Counter();identity=collections.Counter()
    all_review_sources=collections.Counter()
    for r in sorted(resources,key=lambda x:x['resource_id']):
        sk=sorted({x['source_key'] for x in r['source_refs']})
        assert sk and all(k in src for k in sk)
        issues=set().union(*(src[k]['source_review_reasons'] for k in sk))
        if len(r['prefecture_codes'])!=1:issues.add('multiple_prefectures_review')
        if len(r['name_ja_source_variants'])!=1:issues.add('name_variants_review')
        if not key(r['display_name_ja']) or PLACEHOLDER.fullmatch(r['display_name_ja'].strip()) or NAME_REVIEW.search(r['display_name_ja']):issues.add('name_scope_review')
        if 'event' in r['category_codes']:issues.add('event_currentness_and_scope_review')
        if any(len(groups[g])>1 for g in r['unresolved_candidate_group_ids']):issues.add('unresolved_candidate_peer')
        if any(len(names[(p,key(r['display_name_ja']))])>1 for p in r['prefecture_codes']):issues.add('same_name_prefecture_peer')
        ms,point=map_gate(r)
        if issues:
            reasons=sorted(issues)
            review.append({'resource_id':r['resource_id'],'resource_scope':r['resource_scope'],'review_reasons':reasons,'source_keys':sk,'point_review_status':ms,'unresolved_candidate_group_ids':r['unresolved_candidate_group_ids']})
            reasons_count.update(reasons);primary[reasons[0]]+=1
            for k in sk:all_review_sources[k]+=1
            continue
        p=r['prefecture_codes'][0];scope=r['resource_scope']
        # No editorial prose or invented English names. A source address is
        # not guaranteed a street address and is not an access instruction.
        address=r['address_source_variants'][0] if len(r['address_source_variants'])==1 else None
        en=r['name_en_source_variants'][0] if len(r['name_en_source_variants'])==1 else None
        ident='reference_relationship_review_no_staged_peer' if r['unresolved_candidate_group_ids'] else r['identity_status']
        selected.append({'resource_id':r['resource_id'],'resource_scope':scope,'prefecture_code':p,
          'name_ja':r['display_name_ja'],'name_en_source':en,'source_address':address,
          'address_status':'single_source_value_not_verified' if address else ('variant_review' if r['address_source_variants'] else 'not_present'),
          'category_codes':r['category_codes'],'source_keys':sk,'display_record_id':r['display_record_id'],
          'source_point_epsg4326':point,'map_status':ms,'identity_status':ident,
          'current_status':'unverified','public_access':'unverified','publication_status':'initial_directory_candidate_not_published'})
        used.update(sk);maps[ms]+=1;identity[ident]+=1;by_scope[scope]+=1;pref[scope][p]+=1
        cat[scope].update(r['category_codes'])
    assert len(selected)+len(review)==len(resources)
    assert len({x['resource_id'] for x in selected+review})==len(resources)
    art=[]
    for scope in ('visitor_place','visitor_experience'):
        emit(out,scope.replace('_','-')+'-directory','directory.jsonl',[r for r in selected if r['resource_scope']==scope],art,size=4000)
    emit(out,'editorial-review','review.jsonl',review,art,size=5000)
    emit(out,'source-review','sources.jsonl',[{**src[k],'used_in_initial_projection':k in used,'held_candidate_references':all_review_sources[k]} for k in sorted(src)],art,size=1000)
    stats={'prefecture_memberships':{k:dict(sorted(v.items())) for k,v in sorted(pref.items())},
           'category_memberships':{k:dict(sorted(v.items())) for k,v in sorted(cat.items())},
           'note':'Initial directory listings, not verified unique physical attractions; category memberships nonexclusive.'}
    (out/'statistics.json').write_text(json.dumps(stats,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    summary={'schema_version':'tourism-release-v1','input_tourism_master_summary_sha256':sha((root/PRE/'summary.json').read_bytes()),
       'input_artifact_count':len(s['artifacts']),'input_staged_candidates':len(resources),'prior_withheld_candidates':len(original_holds),
       'initial_directory_candidates':len(selected),'initial_directory_by_scope':dict(by_scope),'new_editorial_review_candidates':len(review),
       'all_nonselected_tourism_candidates':len(review)+len(original_holds),'review_reason_memberships':dict(reasons_count),
       'review_primary_reason_counts':dict(primary),'map_status_counts':dict(maps),'identity_status_counts':dict(identity),
       'prefectures_represented':len({r['prefecture_code'] for r in selected}),
       'source_register_entries':len(src),'selected_source_keys':len(used),'source_license_metadata_gate_counts':dict(collections.Counter(x['license_metadata_gate'] for x in src.values())),
       'mixed_scope_source_keys':len(MIXED),'source_attribution_basis_counts_selected':dict(collections.Counter(src[k]['attribution_basis'] for k in used)),
       'source_english_names_present':sum(bool(r['name_en_source']) for r in selected),
       'source_address_present':sum(bool(r['source_address']) for r in selected),
       'existing_ids_modified':0,'website_publication':'not_published','legal_clearance':'not_determined',
       'statistics_sha256':sha((out/'statistics.json').read_bytes()),'artifacts':art}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='artifacts'},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=OUT);a=p.parse_args()
    build(a.root.resolve(),(a.root/a.out).resolve())

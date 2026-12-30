#!/usr/bin/env python3
"""Build additive HERMES tourism-candidate master from v1-v7.

One row is a source-listing group, not an asserted distinct/visitable POI.
Unresolved match candidates/rights and reference data remain separate.
No original byte, record, listing ID, or source value is overwritten.
"""
import argparse, collections, json, re, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from build_match_index import sha, read, POINT_ROLES, key
from resolve_parallel_entities import emit
from resolve_row_entities import load_artifacts
from resolve_address_candidates import ROOT, MASTER

PRE='tourism-master-v1'
PREFS={f'{i:02}' for i in range(1,48)}
# Explicitly staged factual metadata only, not a legal determination.
LICENSES={'PDL1.0','PDL 1.0','公共データ利用規約（第1.0版）',
 'CC-BY-4.0','cc-by-40-intl','CC BY 4.0','CC-BY-2.1-JP','CC BY 2.1 JP','cc-by-21-jp',
 'CC-BY-2.1','CC-BY-2.0','CC0','CC0 1.0',
 'MEXT PDL1.0-compatible terms','文部科学省ウェブサイト利用規約（PDL1.0準拠）',
 '文部科学省ウェブサイト利用規約（商用利用可）',
 '徳島県Our Open Data利用規約（政府標準利用規約1.0準拠）',
 'KSJ commercial-use OK (legacy terms)','国土数値情報旧利用約款 商用可（複製物の再配布含む）',
 '国土数値情報 旧利用約款（商用可・複製物の再配布を含む）'}
CANDIDATE={'visitor_place','visitor_experience'}
TOUR_TITLE=re.compile(r'観光|見どころ|見所|百景|名所|名勝|景勝|展望|博物館|美術館|資料館|道の駅|温泉|史跡|神社|寺院|文化施設|観光資源')
TOUR_EXCLUDE=re.compile(r'バリアフリー観光ルート|観光ルート|駅・電停|バス停|協会会員|協会.*会員|イベント|観光物産振興協会|公共施設一覧|2018年12月末')
PARK_SUPPORT=re.compile(r'遊具|トイレ|園内設置物|公園別施設|公園施設別|遊戯施設|便所')
TEMPLATE=re.compile(r'(^|[\s(（_])(?:記載例|作成例|入力例|記入例|サンプル)(?:$|[\s)）_])')
EXAMPLE_MARK=re.compile(r'[○〇◯□△×]{2,}')

def classify(r):
    """Source-scope heuristic, not access/operation verification."""
    t=r['record_type'];ds=r['dataset'];cats=r.get('categories') or []
    title=cats[0] if cats else ''
    if t=='park_listing':
        if ds=='national_park_spots':
            if title in {'海や川、水のある風景を楽しむ','山や植物を楽しむ','施設の場所を確認する'}:
                return 'visitor_place','national_park_listed_spot'
            if '体験例' in title:return 'experience_reference','national_park_example_activity'
            return 'nature_reference','national_park_nonplace_subject'
        if PARK_SUPPORT.search(title):return 'supporting_amenity','park_equipment_or_toilet_catalogue'
        return 'visitor_place','listed_park_or_open_space'
    if t=='municipal_listing':
        if '2018年12月末' in title:return 'historical_reference','historical_hotel_catalogue'
        if TOUR_EXCLUDE.search(title):return 'municipal_reference','ambiguous_or_supporting_tourism_catalogue'
        if TOUR_TITLE.search(title):return 'visitor_place','municipal_tourism_catalogue'
        return 'municipal_reference','general_municipal_listing'
    if t=='place':return 'visitor_place','source_listed_place'
    if t=='museum_listing':return 'visitor_place','listed_museum'
    if t=='infrastructure_listing':return 'visitor_place','listed_infrastructure_tour_facility'
    if t=='experience_listing':return 'visitor_experience','listed_experience_not_necessarily_physical_site'
    if t in {'heritage_listing','heritage_component','archaeological_feature'}:return 'heritage_reference',t
    if t in {'interpretive_text','interpretive_information','cultural_content_metadata','food_culture'}:return 'content_reference',t
    if t in {'historical_listing','historical_region','historical_change_listing'}:return 'historical_reference',t
    if t in {'natural_feature','natural_feature_listing','natural_site','natural_survey_feature','natural_area_feature',
             'designated_natural_area','environmental_geometry','protected_area_geometry'}:return 'nature_reference',t
    if t.startswith('transport_'):return 'transport_reference',t
    if t in {'route','route_segment','route_listing'}:return 'route_reference',t
    if t in {'amenity','land_parcel_listing','distribution_listing'}:return 'supporting_amenity',t
    if t in {'area','region','designated_area','designated_historic_area','designated_region_geometry',
             'designated_region_listing','craft_region_geometry'}:return 'area_reference',t
    if t in {'business_listing','market_listing','regional_product','regional_product_standard','organization_listing',
             'regional_organization'}:return 'business_reference',t
    if t=='event_listing':return 'event_reference',t
    return 'administrative_or_other_reference',t

def source_register(root):
    src={};checked=0
    for i in range(1,8):
        layer=root/ROOT/f'v{i}';sm=json.loads((layer/'summary.json').read_text())
        for f in sm['artifacts']:
            if f.get('member')!='sources.jsonl' and not (i==1 and f['path'].startswith('sources-')):continue
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];checked+=1
            with zipfile.ZipFile(p) as z:
                assert z.namelist()==['sources.jsonl']
                rows=[json.loads(l) for l in z.open('sources.jsonl')]
            assert len(rows)==f['records']
            for r in rows:
                k=r['source_key']
                if k in src:
                    assert all(src[k].get(f)==r.get(f) for f in ('sha256','resource_url','license_id','license_url')),k
                    # Preserve earlier provenance; use nonempty attribution
                    # from another identical source register if needed.
                    if not src[k].get('attribution') and r.get('attribution'):src[k]=r
                else:src[k]=r
    return src,checked

def rights(s):
    # License label alone without a source URL is insufficient. Generic
    # CC BY labels only pass when the actual stored license URL is versioned.
    if not s or not s.get('publisher') or not s.get('resource_url') or not s.get('license_url'):
        return 'missing_source_or_license_metadata'
    lic=s.get('license_id') or ''
    if lic in LICENSES:return 'explicit_license_metadata'
    url=urlsplit(s['license_url'])
    if (url.hostname in {'creativecommons.org','www.creativecommons.org'} and
        re.match(r'^/licenses/by/(?:4\.0|3\.0|2\.1|2\.0|1\.0)(?:/|$)',url.path) and
        'cc' in lic.casefold() and 'by' in lic.casefold() and
        not any(x in lic.casefold() for x in ('nc','nd','noncommercial'))):
        return 'explicit_versioned_cc_by_url'
    return 'license_or_special_conditions_review'

def record_rights(r,src):
    refs=r.get('source_refs') or []
    if not refs:return False,['missing_source_reference']
    states={rights(src.get(x['source_key'])) for x in refs}
    good={'explicit_license_metadata','explicit_versioned_cc_by_url'}
    return states<=good,sorted(states)

def source_points(r):
    return [p for p in r.get('coordinates',[]) if p.get('type')=='Point' and
            p.get('role') in POINT_ROLES and len(p.get('coordinates',[]))==2]

def explicit_points(r):
    return [p for p in source_points(r) if p.get('crs')]

def example_reason(r):
    loc=' '.join(str(x.get('locator','')) for x in r.get('source_refs',[]))
    # Only explicit example-sheet tokens or simultaneous placeholder
    # name/address. Do not quarantine a real name merely containing サンプル.
    if loc.startswith('Sheet ') and TEMPLATE.search(loc):return 'explicit_example_sheet_token'
    if EXAMPLE_MARK.search(r.get('name_ja') or '') and EXAMPLE_MARK.search(r.get('address_raw') or ''):
        return 'placeholder_name_and_address'
    return None

def in_scope(r):return bool(r.get('name_ja') and key(r['name_ja']) and r.get('prefecture_codes'))

def build(root,out):
    out.mkdir(parents=True,exist_ok=True)
    src,source_checked=source_register(root)
    mapping={}
    for layer in MASTER:
        for m in load_artifacts(root,layer,'membership.jsonl'):
            assert m['record_id'] not in mapping;mapping[m['record_id']]=m['entity_id']
    assert len(mapping)==34021 and len(set(mapping.values()))==16293
    node=lambda i:mapping.get(i,i)
    copy={}
    for layer,field in [(ROOT+'address-review-v1','resource_copy_id'),(ROOT+'candidate-review-v2','correspondence_id')]:
        for m in load_artifacts(root,layer,'membership.jsonl'):
            assert m['source_node_id'] not in copy;copy[m['source_node_id']]=m[field]
    assert len(copy)==4002 and len(set(copy.values()))==2001
    group=lambda i:copy.get(node(i),node(i))
    known_flags={r['record_id']:r['reason'] for r in load_artifacts(root,MASTER[2],'quality_flags.jsonl')}
    held_nodes={r['entity_id'] for r in load_artifacts(root,MASTER[2],'held_entities.jsonl')}
    held_nodes.update(node(i) for i in known_flags)
    assert len(known_flags)==34
    locations={}
    for layer,member in [(ROOT+'location-master-v1','membership.jsonl'),(ROOT+'candidate-review-v2','location_membership.jsonl')]:
        for r in load_artifacts(root,layer,member):
            assert r['listing_entity_id'] not in locations;locations[r['listing_entity_id']]=r['location_id']
    assert len(locations)==14 and len(set(locations.values()))==7
    # Attach unresolved candidate evidence, never treat same name as proof.
    reviews={r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[1],'review.jsonl')}
    reviews.update({r['group_id']:r['decision'] for r in load_artifacts(root,MASTER[2],'review.jsonl')})
    addr={r['group_id']:r for r in load_artifacts(root,ROOT+'candidate-review-v2','address_review.jsonl')}
    point={r['group_id']:r for r in load_artifacts(root,ROOT+'candidate-review-v2','point_review.jsonl')}
    group_review=collections.defaultdict(set);unresolved_count=0
    for g in load_artifacts(root,ROOT+'matching-v1','candidates.jsonl'):
        gid=g['group_id'];status=reviews[gid]
        if status=='review_same_address' and addr[gid]['remaining_node_count']==1:continue
        if status in {'resolved_same_catalog','held_or_single_remaining_observation'}:continue
        if status=='review_same_explicit_point':
            # Review resolved as keep-separate or shared-location relation,
            # not as automatic listing identity.
            assert gid in point
            continue
        if status=='review_same_address_and_explicit_point':
            # location-master-v1 verifies these five relationships separately.
            continue
        if len({group(i) for i in g['member_ids'] if node(i) not in held_nodes})<2:continue
        unresolved_count+=1
        for i in g['member_ids']:
            if node(i) not in held_nodes:group_review[group(i)].add(gid)
    assert len(reviews)==38113 and len(addr)==5006 and len(point)==450
    # First pass includes all derived source records. Only the source
    # listing group roots with multiple observations need to be aggregated
    # for reference counts; visitor candidates retain factual fields.
    multi=set(mapping.values())|set(copy)
    multi={copy.get(n,n) for n in multi}
    grouproles=collections.defaultdict(set);groupprefs=collections.defaultdict(set)
    node_roles=collections.Counter();node_pref=collections.defaultdict(collections.Counter)
    all_candidates=collections.defaultdict(list);candidate_quality=collections.defaultdict(set)
    seen=set();seen_sources=set();missing_sources=set()
    partition_records=collections.Counter();scope_reasons=collections.Counter();rights_states=collections.Counter()
    partitions=[];layer_counts={};record_count=0;record_checked=0
    quality_observations=[];known_seen=set();additional_held=set()
    # A quality marker in any member holds the whole correspondence group.
    # Record classification is initially recorded before dynamic quality holds;
    # a second pass over affected IDs updates group release decisions.
    for vi in range(1,8):
        layer=root/ROOT/f'v{vi}';summary=json.loads((layer/'summary.json').read_text());nlayer=0
        for f in summary['artifacts']:
            if f.get('member')!='records.jsonl' and not (vi==1 and '-records-' in f['path']):continue
            p=layer/f['path'];assert sha(p.read_bytes())==f['sha256'];record_checked+=1
            local=collections.Counter();n=0
            for r in read(p):
                n+=1;nlayer+=1;record_count+=1
                i=r['id'];assert i not in seen;seen.add(i);g=group(i);nd=node(i)
                prefs=set(r.get('prefecture_codes') or []);assert prefs<=PREFS
                for ref in r.get('source_refs',[]):
                    k=ref['source_key'];seen_sources.add(k)
                    if k not in src:missing_sources.add(k)
                role,why=classify(r)
                if i in known_flags:known_seen.add(i)
                if nd in held_nodes:
                    role='quality_hold';why=known_flags.get(i,'held_entity_membership')
                    quality_observations.append({'record_id':i,'source_node_id':nd,'group_id':g,'reason':why})
                elif role in CANDIDATE:
                    reason=example_reason(r)
                    if reason:
                        candidate_quality[g].add(reason);additional_held.add(g)
                        quality_observations.append({'record_id':i,'source_node_id':nd,'group_id':g,'reason':reason})
                    # All potential candidate records (even rights-incomplete
                    # or nameless ones) remain traceable in withheld index.
                    ok,states=record_rights(r,src)
                    for v in states:rights_states[v]+=1
                    all_candidates[g].append((r,role,why,ok,states))
                local[role]+=1;partition_records[role]+=1;scope_reasons[(role,why)]+=1
                if g in multi:
                    grouproles[g].add(role);groupprefs[g].update(prefs)
                else:
                    node_roles[role]+=1
                    for pref in prefs:node_pref[role][pref]+=1
            assert n==f['records']
            partitions.append({'layer':f'v{vi}','archive_path':f['path'],'sha256':f['sha256'],'records':n,
                               'source_record_roles':dict(sorted(local.items()))})
        assert nlayer==summary.get('new_records',summary.get('records'));layer_counts[f'v{vi}']=nlayer
    assert record_count==len(seen)==755779 and record_checked==289
    assert len(known_seen)==len(known_flags) and not missing_sources,sorted(missing_sources)
    existing_entities=set(mapping.values());correspondence_ids=set(copy.values())
    assert set(mapping)<=seen and all(n in existing_entities or n in seen for n in copy)
    for g,roles in grouproles.items():
        if 'quality_hold' in roles:role='quality_hold'
        elif 'visitor_place' in roles:role='visitor_place'
        elif 'visitor_experience' in roles:role='visitor_experience'
        elif len(roles)==1:role=next(iter(roles))
        else:role='mixed_reference'
        node_roles[role]+=1
        for pref in groupprefs[g]:node_pref[role][pref]+=1
    assert sum(node_roles.values())==record_count-(34021-16293)-2001
    released=[];withheld=[];used_sources=set();release_status=collections.Counter();candidate_pref=collections.defaultdict(collections.Counter)
    candidate_cat=collections.defaultdict(collections.Counter);map_counts=collections.Counter();identity_counts=collections.Counter()
    for g,entries in sorted(all_candidates.items()):
        eligible=[(r,role,why) for r,role,why,ok,_ in entries if ok and in_scope(r)]
        quality=bool(g in additional_held or 'quality_hold' in grouproles.get(g,set()))
        if quality:reason='quality_hold'
        elif not eligible:
            reason='license_review' if any(in_scope(r) for r,_,_,_,_ in entries) else 'name_or_prefecture_missing'
        else:reason=None
        primary='visitor_place' if any(x[1]=='visitor_place' for x in entries) else 'visitor_experience'
        if reason:
            withheld.append({'resource_id':g,'resource_scope':primary,'reason':reason,
               'candidate_record_ids':sorted(r['id'] for r,_,_,_,_ in entries),
               'source_keys':sorted({x['source_key'] for r,_,_,_,_ in entries for x in r.get('source_refs',[])}),
               'rights_states':sorted({v for _,_,_,_,states in entries for v in states}),
               'quality_reasons':sorted(candidate_quality.get(g,set()))})
            release_status[reason]+=1
            continue
        er=[r for r,_,_ in eligible]
        # Representative chosen deterministically from screened source facts.
        # This is not an authoritative/current canonical name or address.
        chosen=min(er,key=lambda r:(-bool(explicit_points(r)),-bool(r.get('name_en')),-bool(r.get('address_raw')),r['id']))
        points={};unresolved_points={}
        for r in er:
            for p in source_points(r):
                k=json.dumps(p,sort_keys=True,ensure_ascii=False,separators=(',',':'))
                target=points if p.get('crs') else unresolved_points
                target.setdefault(k,{'source_point':p,'record_ids':[]})['record_ids'].append(r['id'])
        pvalues={(p['source_point']['crs'],tuple(p['source_point']['coordinates'])) for p in points.values()}
        map_status=('multiple_explicit_points_review' if len(pvalues)>1 else
                    'single_explicit_point_with_unknown_crs_review' if len(pvalues)==1 and unresolved_points else
                    'single_explicit_point' if len(pvalues)==1 else
                    'unresolved_crs_point_values' if unresolved_points else 'no_source_point')
        pref=sorted({p for r in er for p in r['prefecture_codes']})
        cat=sorted({c for r in er for c in r.get('category_codes',[])})
        refs=[{'record_id':r['id'],**ref} for r in sorted(er,key=lambda x:x['id']) for ref in r.get('source_refs',[])]
        used_sources.update(ref['source_key'] for ref in refs)
        prevnodes=sorted({node(r['id']) for r,_,_,_,_ in entries})
        loc=sorted({locations[n] for n in prevnodes if n in locations})
        match_ids=sorted(group_review.get(g,set()))
        if match_ids:identity='unresolved_candidate_relationship'
        elif g in correspondence_ids:identity='verified_catalogue_correspondence'
        elif g in existing_entities:identity='verified_same_catalogue_entity'
        else:identity='single_source_observation'
        role='visitor_place' if any(t=='visitor_place' for _,t,_ in eligible) else 'visitor_experience'
        item={'resource_id':g,'resource_scope':role,'display_record_id':chosen['id'],
              'display_name_ja':chosen['name_ja'],'name_ja_source_variants':sorted({r['name_ja'] for r in er}),
              'name_en_source_variants':sorted({r['name_en'] for r in er if r.get('name_en')}),
              'prefecture_codes':pref,'record_types':sorted({r['record_type'] for r in er}),
              'category_codes':cat,'scope_basis':sorted({why for _,_,why in eligible}),
              'address_source_variants':sorted({r['address_raw'] for r in er if r.get('address_raw')}),
              'explicit_point_observations':[points[k] for k in sorted(points)],
              'unresolved_crs_point_observations':[unresolved_points[k] for k in sorted(unresolved_points)],
              'point_status':map_status,'source_refs':refs,'included_record_ids':sorted(r['id'] for r in er),
              'other_candidate_record_ids':sorted({r['id'] for r,_,_,_,_ in entries}-{r['id'] for r in er}),
              'listing_node_ids':prevnodes,'shared_location_ids':loc,
              'unresolved_candidate_group_ids':match_ids,'identity_status':identity,
              'rights_status':'source_metadata_screened_not_final_clearance','current_status':'unverified',
              'public_access':'unverified','publication_status':'staged_for_editorial_review'}
        released.append(item)
        release_status[role]+=1;map_counts[map_status]+=1;identity_counts[identity]+=1
        for p in pref:candidate_pref[role][p]+=1
        for c in cat:candidate_cat[role][c]+=1
    # Scope counts are mutually exclusive per listed group; prefecture and
    # category counts are membership counts (a group may have >1).
    assert len(released)+len(withheld)==len(all_candidates)
    assert len({r['resource_id'] for r in released})==len(released)
    assert len(quality_observations)>=len(known_flags)
    arts=[]
    # Separate place and experience files; no GIS/administrative records
    # or culturally sensitive heritage objects are materialized as places.
    for kind in sorted(CANDIDATE):
        emit(out,kind.replace('_','-')+'-candidates','resources.jsonl',
             [r for r in released if r['resource_scope']==kind],arts,2000)
    emit(out,'withheld-candidates','withheld.jsonl',withheld,arts,3000)
    emit(out,'quality-review','quality.jsonl',sorted(quality_observations,key=lambda x:x['record_id']),arts)
    emit(out,'screened-source-register','sources.jsonl',[src[k] for k in sorted(used_sources)],arts,3000)
    emit(out,'source-partition-manifest','partitions.jsonl',partitions,arts,3000)
    stats={'source_record_counts_by_role':dict(sorted(partition_records.items())),
           'source_record_counts_by_role_and_basis':[{'role':a,'basis':b,'source_records':n} for (a,b),n in sorted(scope_reasons.items())],
           'listing_group_counts_by_primary_role':dict(sorted(node_roles.items())),
           'listing_group_prefecture_memberships_by_role':{k:dict(sorted(v.items())) for k,v in sorted(node_pref.items())},
           'candidate_prefecture_memberships':{k:dict(sorted(v.items())) for k,v in sorted(candidate_pref.items())},
           'candidate_category_memberships':{k:dict(sorted(v.items())) for k,v in sorted(candidate_cat.items())},
           'note':'Counts are source-listed group projections, not distinct physical tourist destinations. Prefecture and category memberships are nonexclusive. Record role counts precede additional group quality screening.'}
    p=out/'statistics.json';p.write_text(json.dumps(stats,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    summary={'schema_version':PRE,'input_normalized_records':record_count,'input_layers':layer_counts,
             'normalized_record_archives_sha256_verified':record_checked,'source_register_archives_sha256_verified':source_checked,
             'source_register_entries':len(src),'source_keys_referenced':len(seen_sources),'missing_source_keys':len(missing_sources),
             'source_listing_groups_all_roles':sum(node_roles.values()),'existing_same_catalogue_entities':len(set(mapping.values())),
             'verified_catalogue_correspondences_and_copies':len(set(copy.values())),'verified_shared_listed_locations':len(set(locations.values())),
             'candidate_groups_before_screening':len(all_candidates),'staged_candidates':len(released),'withheld_candidates':len(withheld),
             'candidate_status_counts':dict(sorted(release_status.items())),'candidate_point_status_counts':dict(sorted(map_counts.items())),
             'candidate_identity_status_counts':dict(sorted(identity_counts.items())),'candidate_source_license_evidence_counts':dict(sorted(rights_states.items())),
             'unresolved_match_candidate_groups':unresolved_count,
             'known_quality_flagged_records':len(known_flags),'quality_observation_holds':len(quality_observations),
             'additional_quality_group_holds':len(additional_held),'screened_candidate_source_keys':len(used_sources),
             'candidate_places_prefectures_with_memberships':len(candidate_pref['visitor_place']),
             'statistics_sha256':sha(p.read_bytes()),'source_record_roles':dict(sorted(partition_records.items())),
             'actual_publication_status':'not_published_to_website','existing_ids_modified':0,'artifacts':arts}
    (out/'summary.json').write_text(json.dumps(summary,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k!='artifacts'},ensure_ascii=False,indent=2))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path(ROOT+PRE))
    a=p.parse_args();root=a.root.resolve();build(root,(root/a.out).resolve())

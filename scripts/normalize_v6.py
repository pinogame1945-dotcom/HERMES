#!/usr/bin/env python3
"""Curated residual conversion from the pinned v5 audit. No original modifications."""
import argparse,collections,csv,io,json,re,unicodedata,zipfile
from pathlib import Path
from urllib.parse import urljoin
from lxml import etree
import xlrd,fitz
from openpyxl import load_workbook
import normalize_v2 as v
import normalize_v4 as n
import normalize_v5 as p
from normalize_v1 import pref,classify,PC
PIN='389b632f08801b6c11817e22240b83b331908efa21884c619c6c6bb9890cdfcc'
PENDING={'manual_semantic_adapter_pending','reference_index_or_policy_review','historical_edition_review'}
OUT=collections.defaultdict(list)
p.OUT=OUT
def tx(x):return n.text(unicodedata.normalize('NFKC',str(x or '')))
def h(x):return re.sub(r'\s+','',tx(x))
def number(x):return bool(re.fullmatch(r'\d+(?:\.0)?',h(x)))
def nonblank(x):return bool(h(x)) and h(x) not in ('〃','同上','計','合計','小計','総計','-','―','－')
def placepref(x):
    codes=pref(tx(x))
    if codes:return codes
    for a in re.split(r'[、・,／/\s]+',tx(x)):
        for name,code in PC.items():
            if a==name or (name!='北海道' and a==name[:-1]):codes.append(code)
    return sorted(set(codes))
def add(ds,kind,cat,sk,loc,name=None,addr=None,pr=None,meta=None,geometry=None,lat=None,lon=None):
    name=tx(name);addr=tx(addr);pr=tx(pr)
    if name and re.search(r'^(?:合計|小計|総計|計$|計\d|\d+箇所$|※|注[:：]|名称$|未定$)',h(name)):return 0
    if name and len(name)>500:return 0
    if not name and not geometry and not (lat and lon) and not (meta or {}).get('listing_id'):return 0
    coord=v.coord(lat,lon,'source_listed_point') if lat is not None and lon is not None else None
    if (lat is not None or lon is not None) and not coord:return 0
    key=v.sha((sk+'\n'+loc).encode())[:24]
    m={'status_current':'unverified',**(meta or {})}
    if not name:m['name_status']='not supplied or unrecoverable in original'
    rec=v.rec(ds,key,name or None,kind,[{'source_key':sk,'locator':loc}],prefecture_codes=sorted(set(placepref(addr) or placepref(pr))),address_raw=addr or None,address_role='source_listed_region_or_location' if addr else None,coordinates=[coord] if coord else [],categories=[cat],category_codes=classify(ds,[cat]),metadata=m)
    if geometry:rec['geometry']=geometry
    OUT[ds].append(rec);return 1
def table_rows(b):
    q=n.v3.parse_html(b)
    for ti,t,rr in n.tables(q):
        if rr:yield q,ti,t,rr
def linksafe(a,url):return n.website(a,url)
def loc(t,r):return f'table={t};row={r}'
def forest(i,b,sk,x):
    c=0
    for q,ti,t,rr in table_rows(b):
        hd=[h(z) for z in rr[0][1]]
        cat=next((s for s in ['自然休養林','自然観察教育林','森林スポーツ林','野外スポーツ地域','風致探勝林','風景林'] if s in h(x['title'])),None)
        if not cat:
            heads=t.xpath('preceding::h2[1]|preceding::h3[1]|preceding::h4[1]|preceding::h5[1]')
            cat=next((s for s in ['自然休養林','自然観察教育林','森林スポーツ林','野外スポーツ地域','風致探勝林','風景林'] if heads and s in h(heads[-1].text_content())),None)
        for j,row in rr[1:]:
            name=addr=pr=area=''
            if 1018<=i<=1023 and hd[:3]==['名称','面積(ha)','所在地'] and len(row)>=3:
                name,area,addr=row[:3];pr='北海道'
            elif i==1030 and hd[:5]==['','名称','面積(ha)','県名','市町村名'] and len(row)>=6:
                name,area,pr,addr=row[1:5]
            elif 1025<=i<=1030 and hd[:4]==['名称','面積(ha)','県名','市町村名'] and len(row)>=4:
                name,area,pr,addr=row[:4]
            elif 1032<=i<=1040 and hd[:5]==['名称']*3+['所在']*2 and len(row)>=6:
                name,addr=row[0],row[3];pr=x['title'].split()[-1]
            elif i==1041 and hd==['箇所数','面積(ha)','名称','面積'] and len(row)==4:
                name,area=row[2:4]
            elif i==1043 and hd[:4]==['府県','レクリエーションの森','管轄森林管理署等','面積(ha)'] and len(row)>=4:
                pr,name,_,area=row[:4]
            elif i==1044 and hd[:5]==['名称','管轄森林管理署','県','所在地','面積'] and len(row)>=5:
                name,_,pr,addr,area=row[:5]
            elif i==1045 and hd[:6]==['地図内番号','名称','県','市町村','森林管理署','面積'] and len(row)>=6:
                _,name,pr,addr,_,area=row[:6]
            else:continue
            if not nonblank(name) or (not addr and not area):continue
            if area and not re.fullmatch(r'[\d,.]+',h(area)):continue
            # Nested outer tables repeat all cells; only the exact headers above qualify.
            c+=add('recreation_forest_designations','designated_natural_area',cat or 'レクリエーションの森',sk,loc(ti,j),name,addr,pr,{'area_ha_raw':area or None,'listing_region':x['title']})
    return c
def html(i,b,sk,x):
    if 1018<=i<=1045:return forest(i,b,sk,x)
    q=n.v3.parse_html(b);c=0
    if i==275:
        for _,ti,t,rr in table_rows(b):
            if [h(z) for z in rr[0][1]]!=['都市名','事業No','事業名','事業手法','事業の目的','事業進捗']:continue
            for j,row in rr[1:]:
                if len(row)==6 and pref(row[0]) and nonblank(row[2]):
                    c+=add('historic_conservation_projects','project_listing','歴史的風致維持向上事業',sk,loc(ti,j),row[2],row[0],meta={'project_id':row[1],'method':row[3],'purpose':row[4],'progress_raw':row[5]})
    elif i==276:
        for j,e in enumerate(q.xpath('//table//h4'),1):
            c+=add('historic_conservation_organizations','organization_listing','歴史的風致維持向上支援法人',sk,f'table;h4={j}',e.text_content())
    elif i==640:
        for j,e in enumerate(q.xpath('//h3'),1):
            hs=e.xpath('preceding::h2[1]')
            if not hs or not placepref(tx(hs[0].text_content())):continue
            name=re.sub(r'【東海食育ネットワーク会員】','',tx(e.text_content()))
            c+=add('agri_factory_experience_details','experience_listing','農林漁業体験・工場見学',sk,f'h3={j}',name,pr=hs[0].text_content())
    elif i in {641,642,643,644,645,646,660,661,662,663}:
        for j,e in enumerate(q.xpath('//h2'),1):
            table=e.getnext()
            if table is None or table.tag!='table':continue
            body=tx(table.text_content())
            if '所在地・連絡先' not in body:continue
            # Address before the public telephone label, or before a telephone number.
            segment=body.split('所在地・連絡先',1)[1].strip()
            addr=re.split(r'\s+(?:[【（(]|0\d{1,4}[-ー]\d{1,4}[-ー]|ホームページ|電話|TEL|※)|\n',segment,maxsplit=1)[0].strip()
            if not re.search(r'[市町村区]',addr) or len(addr)>120:addr=''
            c+=add('agri_factory_experience_details','experience_listing','工場見学' if i>=660 else '農林漁業体験',sk,f'h2={j}',e.text_content(),addr,pr=x['title'],meta={'source_status_explicitly_suspended':'休止中' in body or '中止' in body})
    elif i==757:
        pr=''
        for _,ti,t,rr in table_rows(b):
            for j,row in rr:
                if row and placepref(row[0]) and len(h(row[0]))<=4:pr=row[0];continue
                if not pr:continue
                for k,name in enumerate(row[1:],2):
                    m=re.fullmatch(r'(.+港(?:・.+港)?)【(重|避|国際拠点港湾|国際戦略港湾)】',h(name))
                    if m:c+=add('port_directory','transport_listing','港湾',sk,f'table={ti};row={j};col={k}',m[1],pr,pr,{'designation':m[2]})
    elif i==1153:
        # Main content only, anchored between region h3 elements and the next heading.
        for j,e in enumerate(q.xpath('//h3[contains(@class,"c-ttl-03")]'),1):
            reg=tx(e.text_content())
            for k,sib in enumerate(e.itersiblings(),1):
                if sib.tag in ('h1','h2','h3'):break
                for l,a in enumerate(sib.xpath('.//a[@href]'),1):
                    name=tx(a.text_content())
                    if '観光圏' in name:c+=add('tourism_area_directory','regional_organization','観光圏',sk,f'h3={j};sibling={k};link={l}',name,reg,reg,{'website':linksafe(a,x['url'])})
    elif i in {656,657,658,659}:
        city='';pr={656:'新潟県',657:'富山県',658:'石川県',659:'福井県'}[i]
        for j,e in enumerate(q.xpath('//h2'),1):
            name=tx(e.text_content());sib=e.getnext()
            if sib is not None and sib.tag=='h2' and re.fullmatch(r'[一-龯ぁ-んァ-ヶ]+[市町村]',name):city=name;continue
            if city and name and sib is not None and sib.tag in ('div','p','table') and len(tx(sib.text_content()))>20:
                c+=add('agri_education_case_studies','case_study_listing','農林漁業体験活動事例',sk,f'h2={j}',name,pr+city,pr,{'public_access_not_established':True})
    elif i in {550,554,557}:
        for _,ti,t,rr in table_rows(b):
            hd=[h(z) for z in rr[0][1]]
            for j,row in rr[1:]:
                if i==550 and hd[:4]==['県名','市町村名','団体名・個人名','キャッチフレーズ'] and len(row)==4:
                    pr,city,name,tag=row
                elif i==554 and hd==['No.','府県/市町村','団体名/氏名'] and len(row)==3 and number(row[0]):
                    pr=city=row[1];name=row[2];tag=''
                elif i==557 and hd[:3]==['No.','県名','市町村名'] and len(row)>=4 and number(row[0]):
                    pr,city,name=row[1:4];tag=''
                else:continue
                if placepref(pr) and re.search(r'会社|法人|組合|協議会|協会|学校|プロジェクト|ファーム|農園|実行委員会|研究会|商店|振興会|クラブ|ネットワーク|団体|グループ|の会|NPO|センター',name):
                    c+=add('rural_award_regions','award_listing','ディスカバー農山漁村の宝',sk,loc(ti,j),name,city if i==554 else pr+city,pr,{'source_edition':x['title'],'tagline':tag})
    elif i==560:
        for j,e in enumerate(q.xpath('//h2'),1):
            name=tx(e.text_content())
            if name.startswith(('晴れの国おかやま館','JR岡山駅')):
                c+=add('okayama_craft_exhibits','place','伝統的工芸品展示・販売',sk,f'h2={j}',name,pr='岡山県')
    elif i==549:
        for _,ti,t,rr in table_rows(b):
            if ti!=1:continue
            for j,row in rr:
                for k,cell in enumerate(row,1):
                    m=re.search(r'^\(\d+\)\s*(.+?)\s*【(.+?)】',tx(cell))
                    if m:c+=add('rural_landscape_projects','project_listing','農村景観保全事例',sk,f'table={ti};row={j};col={k}',m[1],m[2])
    return c
def spa_designations(b,sk):
    # Table columns in the pinned source page: both sides have identical widths.
    # Use physical baselines, not uneven line counts in merged PDF cells.
    with fitz.open(stream=b,filetype='pdf') as d:
        pg=d[1];assert 840<pg.rect.width<844
        records=[]
        for side,offset in enumerate((0,390.9),1):
            buckets=collections.defaultdict(lambda:[[],[],[],[]])
            for w in pg.get_text('words'):
                xx=w[0]-offset
                if not 20<=xx<414 or w[1]<90 or w[1]>580:continue
                k=round((w[1]-91.3)/10.8)
                if abs(w[1]-(91.3+k*10.8))>1.3:continue
                col=0 if xx<170 else 1 if xx<210 else 2 if xx<350 else 3
                buckets[k][col].append((xx,w[4]))
            pr=city='';last=None
            for k,columns in sorted(buckets.items()):
                nm,prefraw,ct,date=[''.join(t for _,t in sorted(z)) for z in columns]
                if h(prefraw) not in ('','〃'):
                    pc=placepref(prefraw)
                    if pc:pr=next((name for name,code in PC.items() if code==pc[0]),h(prefraw))
                if ct and ct!='〃':city=ct.replace('〃','')
                if nm and (re.search(r'温泉',nm) or '保養' in nm) and pr and city and re.fullmatch(r'[SHR](?:元|\d+)\.\d+\.\d+|〃',h(date)):
                    if date=='〃' and last:date=last['date']
                    last={'side':side,'row':k+1,'name':nm,'pr':pr,'city':city,'date':date,'additional':[]};records.append(last)
                elif last and not nm and prefraw and ct and placepref(prefraw):
                    last['additional'].append({'prefecture':next((name for name,code in PC.items() if code==placepref(prefraw)[0]),h(prefraw)),'municipality':ct})
                elif last and not date and nm and (nm.startswith(('(','（')) or nm.endswith((')','）'))):
                    last['name']+=nm
        # Do not count a partial or ambiguous table as fully converted.
        if len(records)!=79:
            print('onsen parsed',len(records),'of 79',flush=True)
        c=0
        for z in records:
            extra='・'.join(a['prefecture']+a['municipality'] for a in z['additional'])
            c+=add('national_health_onsen_areas','designated_area','国民保養温泉地',sk,f"page=2;side={z['side']};row={z['row']}",z['name'],z['pr']+z['city']+('・'+extra if extra else ''),z['pr'],{'designation_date_raw':z['date'],'additional_locations':z['additional'],'as_of':'2025-12'})
        return c

def pdf(i,b,sk,x):
    if i==896:return spa_designations(b,sk)
    c=0
    with fitz.open(stream=b,filetype='pdf') as doc:
        for pi,page in enumerate(doc,1):
            for ti,t in enumerate(page.find_tables().tables,1):
                rr=t.extract()
                if not rr:continue
                hd=[h(z) for z in rr[0]]
                lastpark=lastpr=lastcity=''
                for j,row0 in enumerate(rr,1):
                    row=[tx(z) for z in row0];l=f'page={pi};table={ti};row={j}'
                    if i in {416,417,418}:
                        if i==416 and hd[:3]==['施設名','利用可能時間','住所'] and len(row)>=3 and 'つくば市' in row[2]:
                            c+=add('tsukuba_visitor_facilities','place','観光施設',sk,l,row[0],row[2],pr='茨城県',meta={'hours_raw':row[1]})
                        elif i==417 and hd[:4]==['施設名','利用料','利用可能時間','住所'] and len(row)>=4 and 'つくば市' in row[3]:
                            c+=add('tsukuba_visitor_facilities','amenity','観光駐車場',sk,l,row[0],row[3],pr='茨城県',meta={'fee_raw':row[1],'hours_raw':row[2]})
                        elif i==418 and hd[:3]==['設置場所','場所の詳細','利用可能時間'] and len(row)>=7 and 'トイレ' in row[0] and row[1] and row[0]!='設置場所':
                            c+=add('tsukuba_visitor_facilities','amenity','公衆トイレ',sk,l,row[0],row[1],pr='茨城県',meta={'hours_raw':row[2],'accessible_raw':row[3]})
                    elif i in {419,420,421,422,423,424} and len(row)>=5 and h(row[0]) in {'国','県','市'} and number(row[1]):
                        name=row[3] if i==419 else row[2]
                        addr=row[5] if i==419 else row[4] if i in {420,421} else row[3] if i!=423 else ''
                        cat={419:'指定文化財',420:'登録有形文化財',421:'認定地域文化財',422:'ふるさと文化財の森',423:'選定保存技術',424:'無形民俗文化財'}[i]
                        c+=add('tsukuba_heritage','heritage_listing',cat,sk,l,name,addr,'茨城県',{'designation_level':row[0],'listing_number':row[1],'designation_date_raw':row[4] if i==423 else row[-1],'source_category':row[2] if i==419 else cat})
                    elif i==278 and len(row)==15 and number(row[0]) and placepref(row[1]):
                        c+=add('cultural_landscape_designation_details','designated_historic_area','重要文化的景観',sk,l,row[3],row[1]+row[2],row[1],{'designation_dates_raw':row[4],'area_ha_raw':row[-1],'listing_id':row[0]})
                    elif i in {1090,1091} and hd[:4]==['市町村名','利用施設名称・屋号','利用施設所在地','現在の利用状況/泉質'] and len(row)==4 and row[2] and re.search(r'[市町村]',row[0]) and row[0]!='市町村名':
                        c+=add('yamanashi_onsen_registry','historical_listing','温泉利用施設',sk,l,row[1],row[2],'山梨県',{'spring_quality_or_usage_raw':row[3],'source_edition_filename':x['url'].split('/')[-1],'public_access_not_established':True})
                    elif i in {690,691,700,701} and hd[:6]==['都道府県名','開設者の名称','住所','地方卸売市場の名称','位置','取扱品目'] and len(row)==6 and placepref(row[0]) and j>1:
                        c+=add('wholesale_market_supplement','business_listing','地方卸売市場',sk,l,row[3],row[4],row[0],{'products_raw':row[5]})
                    elif i==712 and hd[:3]==['都道府県名','市町村名','水浴場名'] and len(row)==4 and placepref(row[0]):
                        c+=add('bathing_water_quality_selected','monitoring_listing','特に水質良好な水浴場',sk,l,row[2],row[0]+row[1],row[0],{'cod_mg_l_raw':row[3],'survey_edition':'令和8年度開設前'})
                    elif i==559 and hd[:4]==['年度','選定地区','県','市町村'] and len(row)==5 and j>1:
                        if row[0]:lastpark=row[0]
                        if placepref(row[2]) and row[1]:c+=add('rural_award_regions','award_listing','ディスカバー農山漁村の宝',sk,l,row[1],row[2]+row[3],row[2],{'award_year_raw':lastpark,'category_raw':row[4]})
                    elif i==626 and len(row)==9 and number(row[0]) and row[1] and row[2]:
                        c+=add('sea_industry_model_regions','project_listing','海業振興モデル地区',sk,l,row[2],row[1],meta={'listing_number':row[0],'activity_raw':row[4]})
                    elif i in {882,892}:
                        if i==882 and len(row)==8 and number(row[0]) and row[3]:
                            c+=add('park_designated_lakes','designated_natural_area','国立公園指定湖沼',sk,l,row[1],row[3],meta={'park_name':row[2],'designation_date_raw':row[4],'area_ha_raw':row[5],'regulation':row[6]})
                        if i==892 and len(row)==6 and placepref(row[2]):
                            c+=add('park_designated_lakes','designated_natural_area','国定公園指定湖沼',sk,l,row[0],row[2],meta={'park_name':row[1],'designation_date_raw':row[5],'area_ha_raw':row[3],'regulation':row[4]})
                    elif i in {883,893} and len(row)==5:
                        if row[0] and row[0] not in ('国立公園','国定公園名') and '規制' not in row[0]:lastpark=row[0]
                        if placepref(row[2]):lastpr=row[2]
                        if lastpark and lastpr and row[1] and re.fullmatch(r'[\d,.]+',h(row[4])) and '計' not in row[1]:
                            c+=add('park_vehicle_restriction_areas','regulatory_area','自然公園乗入れ規制地区',sk,l,row[1],lastpr,lastpr,{'park_name':lastpark,'zone_class':row[3],'area_ha_raw':row[4]})
                    elif i in {884,885,894,895} and len(row)==(6 if i in {884,894} else 5):
                        if row[0] and not re.search(r'公園名|合計|^計',row[0]):lastpark=row[0]
                        if not lastpark or not row[1]:continue
                        cols=[z.splitlines() for z in row0[1:] if z is not None]
                        # Merged multiline columns must align. Never zip unequal fields.
                        if len(cols)!=len(row)-1 or not len(set(map(len,cols)))==1:continue
                        for k,vals in enumerate(zip(*cols),1):
                            vals=list(map(tx,vals))
                            if i in {884,894}:
                                name,addr,date,num,area=vals
                                if not placepref(addr) or not re.fullmatch(r'[\d,.]+',h(area)):continue
                                c+=add('park_marine_designated_areas','designated_natural_area','海域公園地区',sk,l+f';subrow={k}',name,addr,meta={'park_name':lastpark,'designation_date_raw':date,'site_count_raw':num,'area_ha_raw':area})
                            else:
                                name,pr,city,area=vals
                                if placepref(pr):lastpr=pr
                                if city and city!='〃':lastcity=city
                                if lastpr and lastcity and nonblank(name) and re.fullmatch(r'[\d,.]+|[-－]',h(area)):
                                    c+=add('park_collective_facility_areas','designated_area','自然公園集団施設地区',sk,l+f';subrow={k}',name,lastpr+lastcity,lastpr,{'park_name':lastpark,'area_ha_raw':area})
                    elif i in {879,889} and len(row) in {5,6} and row0[0]:
                        vals=row0[0].splitlines()
                        dates=[k for k,z in enumerate(vals) if re.fullmatch(r'[SRH]\d+(?:年)?\.\d+\.\d+',h(z))]
                        if len(dates)!=1:continue
                        k=dates[0]
                        if k<1 or len(vals)<k+3:continue
                        name=h(''.join(vals[:k]));pr='・'.join(vals[k+2:]);cat='国立公園' if i==879 else '国定公園'
                        c+=add('national_park_designation_profiles' if i==879 else 'quasi_national_park_overviews','designated_natural_area',cat,sk,l,name+cat,pr,pr,{'designation_date_raw':vals[k],'area_raw':vals[k+1],'characteristics_columns_raw':row[1:]})
                    elif i==279 and len(row)==4 and number(row[0]) and placepref(row[1]):
                        for k in (2,3):
                            val=unicodedata.normalize('NFKC',row0[k] or '')
                            matches=list(re.finditer(r'(?m)^\s*(\(追\))?\s*(\d+)[.．]\s*',val))
                            for z,m in enumerate(matches,1):
                                name=tx(val[m.end():matches[z].start() if z<len(matches) else len(val)])
                                if name:c+=add('historic_road_designations','designated_historic_area','歴史の道百選',sk,l+f';col={k+1};item={z}',name,row[1],row[1],{'designation_number':m[2],'edition':'追加選定' if k==3 else '既選定','extension':bool(m[1])})
                    elif i==886 and len(row)==9 and number(row[0]) and row[1] and row[2]:
                        c+=add('park_vehicle_access_plans','regulatory_plan','国立公園マイカー規制実施計画',sk,l,row[2],meta={'park_name':row[1],'plan_number':row[0],'section_raw':row[5],'period_raw':row[6],'restriction_raw':row[7]})

                    elif i in {1170,1172,1173,1174,1175,1176,1177}:
                        # Only a named story with explicit change columns, not new POIs.
                        off=1 if i==1177 else 0
                        if len(row)>=6+off and number(row[0]) and placepref(row[1+off]) and nonblank(row[3+off]):
                            c+=add('japan_heritage_designation_changes','historical_change_listing','日本遺産認定内容変更',sk,l,row[3+off],row[1+off],meta={'story_number':row[0],'source_edition':x['title'],'change_type':row[4+off],'change_raw':row[5+off],'reason_raw':row[6+off] if len(row)>6+off else None})
                    elif i in {1171,1178,1180} and len(row)>=5 and number(row[1]) and placepref(row[2]) and row[4]:
                        c+=add('japan_heritage_review_listings','historical_listing','日本遺産認定・候補地域審査',sk,l,row[4],row[2],meta={'listing_number':row[1],'review_class':row[0],'source_edition':x['title']})
    return c

def spreadsheet(i,b,sk,r,x):
    c=0
    if i in {591,592,602,603,604}:
        w=xlrd.open_workbook(file_contents=b)
        for sh in w.sheets():
            for j in range(sh.nrows):
                row=sh.row_values(j);l=f'sheet={sh.name};row={j+1}'
                if i in {591,592} and len(row)==7 and number(row[1]) and row[2] and row[3]:
                    c+=add('nagasaki_farmshop_register','historical_listing','農水産物直売所',sk,l,row[2],row[3],'長崎県',{'edition':r.get('resource_name'),'fish_products_raw':row[5],'farm_products_raw':row[6]})
                elif i in {602,603} and number(row[0]) and row[1]:
                    c+=add('fukui_regional_products','regional_product','福井の地域産品',sk,l,row[1],row[2] if i==603 else '', '福井県',{'listing_number':str(row[0]),'price_raw':row[2] if i==602 else None,'description':row[-1]})
                elif i==604 and len(row)==9 and number(row[0]) and row[2] and row[4]:
                    c+=add('fukui_farmshop_register','business_listing','農産物直売所',sk,l,row[2],row[4],'福井県',{'shop_type':row[1],'hours_raw':row[5],'website':row[8]})
    elif i in {775,776,766,816}:
        for sheet,rows in p.sheets(b,r,'CSV'):
            for j,row in enumerate(rows,1):
                if i==775 and len(row)>=12 and row[0] and not row[0].startswith('#') and row[1] and row[3]:
                    c+=add('nagaokakyo_heritage','heritage_listing','指定・登録文化財',sk,f'csv;row={j}',row[0],row[9],'京都府',{'designation':row[4],'source_type':row[1],'subtype':row[2],'date_raw':row[8],'quantity_raw':row[5]})
                elif i==776 and len(row)>=3 and row[0] and not row[0].startswith('#') and row[1]:
                    c+=add('nagaokakyo_parks','park_listing','都市公園',sk,f'csv;row={j}',row[0],'京都府長岡京市'+row[1],'京都府',{'area_raw':row[2]})
                elif i==766 and len(row)==5 and number(row[0]) and row[1]=='史跡':
                    c+=add('manazuru_archaeology_features','archaeological_feature','埋蔵文化財・史跡',sk,f'csv;row={j}',pr='神奈川県',lat=row[3],lon=row[2],meta={'listing_id':row[0],'source_type':row[1]})
                elif i==816 and len(row)==3 and number(row[0]) and row[2]=='埋蔵文化財':
                    c+=add('manazuru_archaeology_index','archaeological_feature','埋蔵文化財索引',sk,f'csv;row={j}',pr='神奈川県',meta={'listing_id':row[0],'number_raw':row[1]})
    else:
        w=load_workbook(io.BytesIO(b),read_only=True,data_only=True)
        try:
            for sh in w:
                rows=list(sh.iter_rows(values_only=True,max_col=min(sh.max_column or 100,130)))
                if i==772:
                    if len(rows)>2 and rows[1][0] and tx(rows[1][0]).startswith('○') and tx(rows[1][0])[1:]==tx(sh.title):
                        c+=add('mie_prefectural_parks','park_listing','県営都市公園',sk,f'sheet={sh.title};row=2;col=1',sh.title,pr='三重県',meta={'ledger_edition':tx(rows[0][0])})
                elif 799<=i<=808:
                    for j,row in enumerate(rows[:8],1):
                        nh=next((k for k,z in enumerate(row) if h(z)=='名称'),None)
                        if nh is None:continue
                        name=next((tx(z) for z in row[nh+1:nh+14] if tx(z)), '')
                        if name and '公園' in name:
                            c+=add('miyazaki_park_ledger','historical_listing','県立都市公園台帳',sk,f'sheet={sh.title};row={j};col={nh+1}',name,pr='宮崎県',meta={'document_name':r.get('resource_name'),'as_of':'2011-04-01'})
                            break
                elif i==785 and rows:
                    hd=list(rows[0])
                    for j,row in enumerate(rows[1:],2):
                        d=dict(zip(hd,row));name=d.get('course_name');a=d.get('daily_route_start_spot_name');z=d.get('daily_route_end_spot_name')
                        if name and a and z and d.get('course_key') is not None:
                            c+=add('kumamoto_course_legs','route_segment','観光コース経路',sk,f'sheet={sh.title};row={j}',name,meta={k:str(d[k]) for k in ('course_key','day','route_no','daily_course_key','daily_route_start_spot_key','daily_route_start_spot_id','daily_route_start_spot_name','daily_route_end_spot_key','daily_route_end_spot_id','daily_route_end_spot_name','daily_route_start_time_serial','daily_route_end_time_serial') if d.get(k) is not None})
                elif i==826:
                    lastnum=lastname=''
                    for j,row in enumerate(rows[3:],4):
                        if len(row)<7:continue
                        if number(row[1]) and row[2]:lastnum=str(row[1]);lastname=tx(row[2])
                        if sh.title.startswith('①') and number(row[1]) and row[2] and row[3] and str(row[3]).endswith('.kml'):
                            c+=add('hokkaido_scenic_road_files','route_listing','秀逸な道区間',sk,f'sheet={sh.title};row={j}',row[2],pr='北海道',meta={'route_number':str(row[1]),'referenced_filename':row[3],'published_filename':row[4]})
                        elif sh.title.startswith('②') and lastnum and number(row[4]) and row[5]:
                            c+=add('hokkaido_scenic_road_files','route_listing','秀逸な道ドライブモデルコース',sk,f'sheet={sh.title};row={j}',lastname,pr='北海道',meta={'route_number':lastnum,'plan_number':str(row[4]),'plan_type':row[3],'referenced_filename':row[5],'published_filename':row[6]})
        finally:w.close()
    return c

def geo(i,b,sk,x):
    c=0
    if i in {869,870}:
        q=etree.fromstring(b)
        for j,e in enumerate(q.xpath('//*[local-name()="Placemark"]'),1):
            d={z.get('name'):tx(z.text) for z in e.xpath('.//*[local-name()="SimpleData"]')}
            cc=e.xpath('.//*[local-name()="LineString"]/*[local-name()="coordinates"]/text()')
            if len(cc)!=1:continue
            line=[]
            for pair in cc[0].split():
                a=pair.split(',')
                if len(a)<2:line=[];break
                z=v.coord(a[1],a[0],'source_line_vertex')
                if not z:line=[];break
                line.append(z['coordinates'])
            if len(line)>=2:
                c+=add('gifu_nature_trail_segments','route_segment','自然歩道区間',sk,f'placemark={j}',d.get('中部北陸自然歩道コースの名称'),pr='岐阜県',meta={'listing_id':d.get('区間番号'),'course_number':d.get('コース番号'),'distance_raw':d.get('区間距離')},geometry={'type':'LineString','coordinates':line,'crs':'EPSG:4326'})
    elif i==765:
        obj=json.loads(b);assert obj['type']=='FeatureCollection'
        for j,e in enumerate(obj['features'],1):
            g=e.get('geometry') or {};d=g.get('coordinates') or []
            if g.get('type')=='Point' and len(d)>=2:
                # Source already contains irreversible replacement characters; retain geometry only.
                c+=add('manazuru_tourism_features','geometry_feature','観光スポット地物',sk,f'feature={j}',pr='神奈川県',lat=d[1],lon=d[0],meta={'listing_id':str(j),'name_status':'original contains damaged text; no name inferred'})
    return c

def page_index(i,b,sk,x,known_urls):
    q=n.v3.parse_html(b)
    head=[tx(e.text_content()) for e in q.xpath('//h1|//h2|//h3|//h4') if tx(e.text_content()) and 'javascriptを有効' not in tx(e.text_content())]
    hrefs=[]
    for a in q.xpath('//a[@href]'):
        u=linksafe(a,x['url']);label=tx(a.text_content())
        if u and u.split('#')[0] in known_urls and label and len(label)<200:
            hrefs.append({'label':label,'url':u.split('#')[0]})
    return {'source_key':sk,'title':x['title'],'heading_labels':head[:120],'links_to_processed_originals':list({(r['label'],r['url']):r for r in hrefs}.values()),'scope':'source navigation/metadata; no inferred destinations'}

HTML={275,276,549,550,554,557,560,656,657,658,659,640,641,642,643,644,645,646,660,661,662,663,757,1153}|set(range(1018,1024))|set(range(1025,1031))|set(range(1032,1042))|{1043,1044,1045}
PDF={278,279,879,886,896,416,417,418,419,420,421,422,423,424,559,626,690,691,700,701,712,882,883,884,885,889,892,893,894,895,1090,1091,1170,1171,1172,1173,1174,1175,1176,1177,1178,1180}
SHEET={591,592,602,603,604,766,772,775,776,785,816,826}|set(range(799,809))
GEO={765,869,870}
STATS={1086,412,413,414,415,713,714,758,759,875,876,877,878,880,881,887,888,890,891,897,898,899,900,901,1085}
# These pages are official navigation, background, publication/selection notices or regulations,
# not independently named attraction tables. Preserve heading/processed-link metadata.
REFERENCE={27,29,32,46,47,48,49,50,51,522,525,526,527,528,529,530,531,532,552,553,555,558,576,579,654,910,0,1,2,19,20,28,33,36,37,40,41,42,43,45,264,265,266,267,268,269,270,271,277,447,448,449,450,509,510,511,512,513,514,515,516,517,518,519,520,521,546,547,561,562,563,564,565,566,567,568,569,570,571,572,573,574,578,580,606,607,608,610,611,612,613,614,615,616,617,618,621,627,628,638,647,649,650,655,664,665,666,756,1016,1017,1024,1031,1042,1093,1094,1095,1150,1151,1152,1154,1159,1161,1162,1163,1165,1166,1169,1183,1186,1187,1188,1189,1190,1191}
GI={457,459,461,462,466,468,472,474,476,478,479,481,483,486,488,492,494,496,498,500,502,504,505,507,508}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));args=ap.parse_args();root=args.root.resolve();out=root/'data/normalized/v6';out.mkdir(parents=True,exist_ok=True)
    v.ROOT=root;v.OUT=out;v.SOURCES={};v.ZIPS={};v.VERIFIED=set();v.ARTIFACTS=[];v.IDS=set();v.STATS=collections.defaultdict(collections.Counter);v.TYPES=collections.Counter();v.PREFS=set();v.PARTS=collections.Counter()
    path=root/'data/normalized/v5/residual-audit.zip';assert v.sha(path.read_bytes())==PIN
    with zipfile.ZipFile(path) as z:prior=[json.loads(l) for l in z.read('audit.jsonl').splitlines()]
    known_urls=set()
    # Source registers include audited unused materials; build proven URL set only from
    # normalization status in v3/v4/v5 inventory rather than register membership.
    for path in (root/'data/normalized/v3').glob('original-inventory-*.zip'):
        with zipfile.ZipFile(path) as z:
            for l in z.read('inventory.jsonl').splitlines():
                q=json.loads(l)
                if q['normalization_status'] in {'v3_normalized','previous_layer_or_exact_original'}:known_urls.add(q['url'])
    with zipfile.ZipFile(root/'data/normalized/v4/residual-audit.zip') as z:
        for l in z.read('audit.jsonl').splitlines():
            q=json.loads(l)
            if q['v4_status'] in {'v4_records_normalized','v4_relationships_normalized','exact_bytes_already_normalized'}:known_urls.add(q['url'])
    known_urls.update(x['url'] for x in prior if x['v5_status'] in {'v5_records_normalized','matching_parallel_listing'})
    cache={};audit=[];supplement=[];used=set()
    for x in prior:
        if x['v5_status'] not in PENDING:continue
        i=x['v4_audit_index'];f=x['manifest']
        if f not in cache:
            cache[f]={}
            for r in v.manifest(f):
                key=(r.get('resource_url') or r.get('url'),r.get('sha256'))
                if key not in cache[f] or r.get('archive_member') or r.get('path') or r.get('raw_path'):cache[f][key]=r
        r=cache[f][x['url'],x['sha256']];b,sk=n.source(r);assert sk==x['source_key']
        state=x['v5_status'];reason='semantic review pending';c=0
        if i in HTML|PDF|SHEET|GEO:
            try:
                if i in HTML:c=html(i,b,sk,x)
                elif i in PDF:c=pdf(i,b,sk,x)
                elif i in SHEET:c=spreadsheet(i,b,sk,r,x)
                else:c=geo(i,b,sk,x)
            except Exception as ex:
                # Do not silently accept partial output from a failing adapter.
                for ds in OUT:OUT[ds]=[z for z in OUT[ds] if z['source_refs'][0]['source_key']!=sk]
                c=0;reason=f'adapter review: {type(ex).__name__}: {str(ex)[:150]}'
            if c:
                state='v6_records_normalized';reason='field-specific source adapter; incomplete columns/pages remain possible';used.add(sk)
            elif reason=='semantic review pending':reason='adapter found no safe records; manual review retained'
            print(i,c,reason,flush=True)
        elif i in STATS:
            state='statistics_or_non_tourism';reason='observed aggregate counts, areas, visitor or implementation statistics rather than distinct destination records'
        elif i in GI:
            state='reference_document_review';reason='liquor GI appendix remarks; no independent establishment inferred'
        elif i==767:
            # Compare point projection with the converted CSV using a precision justified
            # by the original coordinates; damaged property names are not recovered.
            a=json.loads(b);key=next(y['source_key'] for y in prior if y['v4_audit_index']==766)
            before=[z for z in OUT['manazuru_archaeology_features'] if z['source_refs'][0]['source_key']==key]
            def pp(x):return tuple(round(float(n),9) for n in x)
            lookup={pp(z['coordinates'][0]['coordinates']):z for z in before}
            gg=[e['geometry']['coordinates'] for e in a['features'] if e.get('geometry',{}).get('type')=='Point']
            if len(lookup)==len(before)==len(gg)==len(a['features']) and set(lookup)=={pp(z) for z in gg}:
                for j,z in enumerate(gg,1):lookup[pp(z)]['source_refs'].append({'source_key':sk,'locator':f'feature={j}'})
                state='matching_parallel_listing';reason='one-to-one coordinate agreement with CSV at 9 decimals; original text damaged';used.add(sk)
        elif f=='national_park_tourism' and x['format']=='HTML' and ('でなにしよう' in x['title'] or x['title'].startswith('アクセス |')):
            m=page_index(i,b,sk,x,known_urls);supplement.append(m)
            state='source_navigation_indexed';reason='park-specific activity/access landing page; headings and links to processed originals stored separately; dynamic content not claimed'
        elif i in REFERENCE and x['format']=='HTML':
            m=page_index(i,b,sk,x,known_urls);supplement.append(m)
            state='source_navigation_indexed';reason='official index/background/notice heading and known-source link metadata; contents beyond this projection remain reviewable'
        elif i in REFERENCE:
            state='reference_document_review';reason='reference/legal or parallel-format document kept without independent destination conversion'
        audit.append(dict(x,v6_status=state,v6_records=c,v6_reason=reason))
    for ds,rr in sorted(OUT.items()):
        if rr:v.emit(ds,rr,5000)
    v.writezip('residual-audit.zip','audit.jsonl',audit);v.writezip('source-register.zip','sources.jsonl',[v.SOURCES[k] for k in sorted(v.SOURCES)])
    v.writezip('source-navigation.zip','navigation.jsonl',supplement)
    base=json.loads((root/'data/normalized/v5/summary.json').read_text())['combined_records']
    s={'schema_version':'6.0-incremental','base_layers':['v1','v2','v3','v4','v5'],'base_records':base,'new_records':len(v.IDS),'combined_records':base+len(v.IDS),'datasets':{k:dict(c) for k,c in v.STATS.items()},'type_counts':dict(v.TYPES),'source_register_records':len(v.SOURCES),'raw_members_sha256_verified':len(v.VERIFIED),'used_source_keys':len(used),'residual_audit_rows':len(audit),'residual_status':dict(collections.Counter(x['v6_status'] for x in audit)),'navigation_rows':len(supplement),'automatic_cross_source_merges':0,'artifacts':v.ARTIFACTS}
    (out/'summary.json').write_text(json.dumps(s,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print('TOTAL',s['new_records'],s['combined_records'],s['residual_status'],flush=True)
if __name__=='__main__':main()

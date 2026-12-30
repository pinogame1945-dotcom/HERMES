#!/usr/bin/env python3
"""HERMES v4: source-specific HTML/PDF/spreadsheet adapters and residual audit.
Only previously archived, verified originals; no downloads or cross-source POI merges.
"""
import argparse,collections,io,json,re,subprocess,unicodedata,zipfile
from pathlib import Path
from urllib.parse import urljoin,urlparse
import fitz
import normalize_v3 as v3
import normalize_v2 as v
from normalize_v1 import clean,pref,classify,norm
from openpyxl import load_workbook

def text(x):return clean(str(x or ''))
def compact(x):return re.sub(r'\s+','',text(x))
def pdf_label(x):return re.sub(r'\s*[（(]\s*(?:PDF\s*[:：]?\s*)?[\d,.]+\s*(?:KB|MB|バイト)\s*[）)]\s*$','',text(x),flags=re.I)
def localpref(x):
    from normalize_v1 import PC
    x=compact(x);z=pref(x)
    if z:return z
    # Exact abbreviated prefecture name only (not substring of city names).
    for name,k in PC.items():
        if x==name.rstrip('都府県') or x==name:return [k]
    return []
def pick(d,*keys):return next((d[x] for x in keys if x in d and d[x]),'')
def source(r):
    b,st=v.read(r);return b,v.addsrc(r,st)
def rows(fam,series=None,fmt=None):
    return [r for r in v.manifest(fam) if r.get('status') in ('downloaded','saved') and (series is None or r.get('series')==series) and (fmt is None or (r.get('format') or '').upper()==fmt)]
def add(ds,sk,loc,name,kind,cat,addr=None,codes=None,meta=None,key=None,en=None):
    name=text(name) or None;addr=text(addr) or None
    if not name and not en:return False
    if name and (len(name)>600 or name in ('名称','物件名','合計','計','-','―','－')):return False
    key=key or v.sha((sk+'\n'+loc).encode())[:24]
    o=v.rec(ds,key,name,kind,[{'source_key':sk,'locator':loc}],name_en=en,prefecture_codes=sorted(set(codes or pref(addr or ''))),address_raw=addr,address_role='source_listed_region_or_location' if addr else None,categories=[cat],category_codes=classify(ds,[cat]),metadata=meta or {})
    OUT[ds].append(o);USED.add(sk);return True
def parse(r):
    b,sk=source(r);return v3.parse_html(b),sk
def expanded(t):
    """Rowspan-aware cells; preserve the original physical table row number."""
    carry={}
    for i,tr in enumerate(t.xpath('.//tr'),1):
        cells={};new={}
        for col,(n,val) in carry.items():
            cells[col]=val
            if n>1:new[col]=(n-1,val)
        col=0
        for c in tr.xpath('./th|./td'):
            while col in cells:col+=1
            a=text(c.text_content());rs=int(c.get('rowspan','1') or 1);cs=int(c.get('colspan','1') or 1)
            for cj in range(col,col+cs):
                cells[cj]=a
                if rs>1:new[cj]=(rs-1,a)
            col+=cs
        carry=new
        yield i,[cells.get(j,'') for j in range(max(cells,default=-1)+1)]
def tables(p):
    for tnum,t in enumerate(p.xpath('//table'),1):yield tnum,t,list(expanded(t))
def loc(t,i):return f'table={t};row={i}'
def website(a,base):
    h=a.get('href','');return urljoin(base,h) if h and not h.startswith(('#','javascript:','mailto:','tel:')) else None

def roads_and_culture():
    for r in rows('national'):
        k=r.get('id')
        if k=='road_list':
            b,sk=source(r);w=load_workbook(io.BytesIO(b),read_only=True,data_only=True);before=len(OUT['roadside_stations'])
            for sh in w:
                for i,row in enumerate(sh.iter_rows(values_only=True,max_col=6),1):
                    if i==1:assert compact(row[1])=='駅名';continue
                    if not row[0] or not row[1] or not row[3]:continue
                    code=localpref(row[0])
                    if not code:continue
                    add('roadside_stations',sk,f'sheet={sh.title};row={i}',row[1],'place','道の駅',text(row[0])+text(row[4]),code,{'registration_round':text(row[2]),'registration_date_raw':text(row[3]),'website':text(row[5]) or None,'status_current':'unverified'})
            print('roadside',len(OUT['roadside_stations'])-before,flush=True)
        elif k=='districts':
            p,sk=parse(r)
            for ti,t,rr in tables(p):
                if not rr or rr[0][1][:3]!=['番号','都道府県','地区名称等']:continue
                for i,row in rr[1:]:
                    if len(row)<7 or not re.fullmatch(r'\d+',row[0]):continue
                    add('traditional_districts',sk,loc(ti,i),pdf_label(row[2]),'designated_historic_area','重要伝統的建造物群保存地区',row[1],localpref(row[1]),{'district_type':row[3],'designation_date_raw':row[4],'criterion':row[5],'area_ha_raw':row[6]})
        elif k=='landscape':
            p,sk=parse(r)
            # The official list is a three-column table of linked entries, not a conventional row table.
            for ti,t,rr in tables(p):
                if ti!=2:continue
                for j,a in enumerate(t.xpath('.//a'),1):
                    name=pdf_label(a.text_content())
                    if name:add('cultural_landscapes',sk,f'table={ti};link={j}',name,'designated_historic_area','重要文化的景観',meta={'linked_reference':website(a,r['url'])})
    for r in rows('national_park_tourism','scent_list','HTML'):
        p,sk=parse(r)
        for ti,t,rr in tables(p):
            if not rr or rr[0][1][:5]!=['','都道府県','市町村','名称','概要']:continue
            last=''
            for i,row in rr[1:]:
                if len(row)==5 and row[0].isdigit():
                    last=row[1] or last
                    add('scent_landscapes',sk,loc(ti,i),row[3],'place','かおり風景100選',last+row[2],localpref(last),{'designation_number':row[0],'overview_ja':row[4]})
    for r in rows('historic_places','history_city_index','HTML'):
        title=r.get('page_title','')
        which=next((s for s in ('歴史的風致検索','重点区域検索','建造物検索') if title.startswith(s)),None)
        if not which:continue
        p,sk=parse(r)
        for ti,t,rr in tables(p):
            for i,row in rr[2 if which=='歴史的風致検索' else 1:]:
                if which=='歴史的風致検索' and len(row)==5 and row[0] and row[1]:
                    add('historic_landscape_items',sk,loc(ti,i),row[1],'historical_listing','歴史的風致',row[0],meta={'main_activity':row[2],'secondary_activity':row[3],'other_activity':row[4]})
                elif which=='重点区域検索' and len(row)==6 and row[0] and row[1]:
                    add('historic_priority_areas',sk,loc(ti,i),row[1],'historical_region','歴史的風致重点区域',row[0],meta={'city_origin':row[2],'qualifying_property':row[3],'property_type':row[4],'historical_period':row[5]})
                elif which=='建造物検索' and len(row)==6 and row[0] and row[2] and row[1]:
                    add('historic_buildings',sk,loc(ti,i),row[2],'heritage_listing','歴史的風致形成建造物',row[0],meta={'property_id':row[1],'designation_status':row[3],'cultural_property_status':row[4],'building_type':row[5]})
    print('national and historic', {k:len(x) for k,x in OUT.items()},flush=True)

def regional_html():
    for r in rows('industry_round','farmstay_region_list','HTML'):
        p,sk=parse(r);title=r.get('page_title','')
        for ti,t,rr in tables(p):
            rr0=v3.table_rows(t);reg=next((x[0] for x in rr0[:2] if len(x)==1 and pref(x[0])),None)
            heads=t.xpath('preceding::h2[1]|preceding::h3[1]|preceding::h4[1]');region=reg or (text(heads[-1].text_content()) if heads else '')
            idx=None;before=len(OUT['farmstay_regions'])
            for i,row in rr:
                if any('協議会名' in x or x in ('事業実施主体名','事業実施主体','団体名') for x in row) and any(x in ('市町村','市町村名') for x in row):
                    idx={x:j for j,x in enumerate(row)};continue
                if not idx or len(row)!=len(idx):continue
                d=dict(zip(idx,row));number=pick(d,'番号','図中番号')
                if not re.fullmatch(r'[\d０-９]+(?:[-－][\d０-９]+)?',number):continue
                nm=next((x for k,x in d.items() if '協議会名' in k or k in ('事業実施主体名','事業実施主体','団体名')),None)
                city=pick(d,'市町村','市町村名');pr=pick(d,'県名','府県','都道府県名') or region
                codes=localpref(pr) or pref(pr) or pref(title)
                add('farmstay_regions',sk,loc(ti,i),pdf_label(nm),'regional_organization','農泊地域',city,codes,{'listing_number':number,'selection_year_raw':pick(d,'採択年度') or None,'prefecture_raw':pr or None,'status_current':'unverified'})
    for r in rows('industry_round','brewery_company_list','HTML'):
        p,sk=parse(r);title=r.get('page_title','')
        for ti,t,rr in tables(p):
            if not rr:continue
            h=rr[0][1]
            if not {'酒類製造者名','法人名等','蔵元','ブルワリー'}&set(h):continue
            for i,row in rr[1:]:
                if len(row)!=len(h):continue
                d=dict(zip(h,row));nm=pick(d,'酒類製造者名','法人名等','蔵元','ブルワリー');num=pick(d,'No','順号')
                if not re.fullmatch(r'\d+',num):continue
                codes=localpref(pick(d,'県名')) or pref(title)
                add('brewery_listings',sk,loc(ti,i),nm,'organization_listing','酒類製造者・酒蔵マップ',pick(d,'県名') or None,codes,{'brand_raw':pick(d,'代表銘柄') or None,'tour_raw':pick(d,'蔵見学') or None,'shop_raw':pick(d,'売店') or None,'restaurant_raw':pick(d,'レストラン') or None,'corporate_number':pick(d,'法人番号') or None,'status_current':'unverified'})
    for r in rows('local_experience','agri_food_experience','HTML'):
        p,sk=parse(r);title=r.get('page_title','')
        for ti,t,rr in tables(p):
            if not rr:continue
            h=rr[0][1]
            nn=next((a for a in ['団体・事業者名','事業者（団体）名','名称','団体名','体験施設名等'] if a in h),None)
            if not nn:continue
            if not set(h)&{'市町村','体験場所（市町村）','体験場所の所在地（市町村）','住所','所在地','所在地・連絡先','所在地電話番号'}:continue
            for i,row in rr[1:]:
                if len(row)!=len(h):continue
                d=dict(zip(h,row));name=d[nn];addr=pick(d,'市町村','体験場所（市町村）','体験場所の所在地（市町村）','住所','所在地')
                # Fields mixing addresses and phone numbers deliberately not copied.
                if not name or name.startswith('※') or '一覧'==name:continue
                codes=pref(addr) or pref(title)
                if not codes:
                    hh=t.xpath('preceding::h2[1]|preceding::h3[1]|preceding::h4[1]')
                    codes=pref(text(hh[-1].text_content())) if hh else []
                add('agri_food_experience_listings',sk,loc(ti,i),name,'experience_listing','農林漁業体験・工場見学',addr,codes,{'activity_raw':pick(d,'体験内容等','主な体験対象（物）','体験内容','種類','区分') or None,'status_current':'unverified'})
        # Kanto pages explicitly group linked facilities by category in list blocks.
        if '関東農政局' in title and '一覧（' in title:
            for h in p.xpath('//h2'):
                if text(h.text_content()) not in ('食・農林漁業体験','工場・市場見学'):continue
                j=0
                for block in h.itersiblings():
                    if block.tag in ('h1','h2'):break
                    if block.tag!='button' or 'accordion' not in (block.get('class') or '').split():continue
                    label=text(block.text_content());j+=1
                    m=re.fullmatch(r'(.+)[（(]([^（）()]+)[）)]',label)
                    name=m[1] if m else label
                    city=m[2] if m and re.search(r'[市町村区]$',m[2]) else None
                    panel=block.getnext();links=[]
                    if panel is not None and 'panel' in (panel.get('class') or '').split():
                        links=[website(a,r['resource_url']) for a in panel.xpath('.//a[@href]') if website(a,r['resource_url'])]
                    add('kanto_agri_experience',sk,f'h2={text(h.text_content())};accordion={j}',name,'experience_listing',text(h.text_content()),city,pref(title),{'source_label':label,'linked_references':links,'status_current':'unverified'})
    for r in rows('local_experience','forest_service','HTML'):
        p,sk=parse(r)
        for ti,t,rr in tables(p):
            if not rr or '地域名' not in rr[0][1]:continue
            for i,row in rr[1:]:
                if len(row)!=4 or not row[0]:continue
                add('forest_service_regions',sk,loc(ti,i),row[0],'region','森林サービス産業',codes=pref(row[0]),meta={'tagline':row[1],'overview':row[2]})
    print('regional HTML', {k:len(OUT[k]) for k in ('farmstay_regions','brewery_listings','agri_food_experience_listings','kanto_agri_experience','forest_service_regions')},flush=True)

def industrial_and_marine():
    for r in rows('industry_supplement','infra_tour_listing','HTML'):
        p,sk=parse(r)
        for i,x in enumerate(p.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," bl_searchResultBlock_item ")]'),1):
            h=x.xpath('.//h3');h4=x.xpath('.//h4');pl=x.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," s__place ")]')
            if not h or not h4:continue
            addr=text(' '.join(pl[0].xpath('./text()'))) if pl else ''
            cat=text(pl[0].xpath('./span')[0].text_content()) if pl and pl[0].xpath('./span') else None
            add('infrastructure_tours',sk,f'tour-card={i}',text(h4[0].text_content()),'experience_listing','インフラツーリズム',addr,meta={'facility_name':text(h[0].text_content()),'facility_category':cat,'status_current':'unverified'})
    for r in rows('industry_supplement','meiji_civil_works_index','HTML'):
        p,sk=parse(r)
        for i,a in enumerate(p.xpath('//a[contains(@href,"/pdf/meiji/")]'),1):
            name=text(a.text_content())
            if name:add('meiji_civil_works',sk,f'pdf-link={i}',name,'heritage_listing','明治期公共土木施設',meta={'linked_reference':website(a,r['resource_url'])})
    for r in rows('industry_supplement','irrigation_heritage','HTML'):
        if not (r.get('page_title') or '').startswith('登録施設の概要'):continue
        p,sk=parse(r)
        for i,a in enumerate(p.xpath('//a[contains(@href,"/attach/pdf/")]'),1):
            name=pdf_label(a.text_content());m=re.fullmatch(r'(.+?)[（(]([^（）()]+)[）)]',name)
            if not m or not pref(m[2]):continue
            add('irrigation_heritage',sk,f'pdf-link={i}',m[1],'heritage_listing','世界かんがい施設遺産',m[2],meta={'linked_reference':website(a,r['resource_url'])})
    for r in rows('marine_tourism','oasis','HTML'):
        p,sk=parse(r)
        for ti,t,rr in tables(p):
            if not rr or not {'名称','港湾名','所在地'}<=set(rr[0][1]):continue
            h=rr[0][1]
            for i,row in rr[1:]:
                if len(row)!=len(h):continue
                d=dict(zip(h,row));name=pick(d,'名称')
                if 'みなとオアシス' not in name or not d['港湾名'] or not d['所在地']:continue
                tr=t.xpath('.//tr')[i-1]
                named=[a for a in tr.xpath('.//a[@href]') if 'みなとオアシス' in text(a.text_content())]
                if len(named)>1:
                    cell=named[0].xpath('ancestor::td[1]')[0];pc=cell.getnext();ac=pc.getnext()
                    def lines(c):
                        h=v3.html.tostring(c,encoding='unicode');h=re.sub(r'<br\s*/?>','\n',h,flags=re.I)
                        return [text(x) for x in v3.html.fromstring(h).text_content().splitlines() if text(x)]
                    ports,addresses=lines(pc),lines(ac)
                    if len(ports)==len(addresses)==len(named):
                        for j,a in enumerate(named,1):add('port_oases',sk,loc(ti,i)+f';link={j}',text(a.text_content()),'place','みなとオアシス',addresses[j-1],meta={'port_name':ports[j-1]})
                    else:
                        for j,a in enumerate(named,1):add('port_oases',sk,loc(ti,i)+f';link={j}',text(a.text_content()),'place','みなとオアシス',meta={'port_names_in_row':d['港湾名'],'localities_in_row':d['所在地']})
                else:
                    add('port_oases',sk,loc(ti,i),name,'place','みなとオアシス',d['所在地'],meta={'port_name':d['港湾名']})
    for r in rows('marine_tourism','ferry_operator','HTML'):
        p,sk=parse(r)
        for i,a in enumerate(p.xpath('//*[@id="innerL"]//a[@href]'),1):
            h=a.get('href','');name=text(a.text_content())
            if not h.startswith(('https://','http://')) or not name:continue
            add('ferry_operator_links',sk,f'innerL-link={i}',name,'transport_operator','旅客船・フェリー事業者',meta={'linked_website':h,'status_current':'unverified'})
    print('industrial/marine HTML', {k:len(OUT[k]) for k in ('infrastructure_tours','meiji_civil_works','irrigation_heritage','port_oases','ferry_operator_links')},flush=True)

def pdf_text(b):
    p=subprocess.run(['pdftotext','-layout','-','-'],input=b,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    return p.stdout.decode('utf-8').split('\f')
def fishing():
    allids=set()
    for r in rows('marine_round','fishing_pref','PDF'):
        b,sk=source(r);found=set();code=localpref(r['prefecture'])
        for pg,t in enumerate(pdf_text(b),1):
            for li,line in enumerate(t.splitlines(),1):
                m=re.match(r'^\s*(\d{7})\s+(.+)$',line)
                if not m:continue
                pid=m[1];cols=re.split(r'\s{2,}',m[2].strip())
                if pid in allids or pid in found:raise ValueError('duplicate fishing port '+pid)
                found.add(pid);allids.add(pid)
                # Validate type field before assuming next column is municipality; retain row locator if layout unusual.
                name=cols[0];address=None;reading=None;typ=None
                if len(cols)>=4 and re.fullmatch(r'[1-4](?:種)?',cols[2]):
                    reading=cols[1];typ=cols[2];address=r['prefecture']+cols[3]
                elif len(cols)>=3 and (g:=re.fullmatch(r'(特3)\s+(.+)',cols[2])):
                    reading=cols[1];typ=g[1];address=r['prefecture']+g[2]
                elif (g:=re.match(r'^(.+?)\s+([ｦ-ﾟ][^ ]*)$',cols[0])):
                    name=g[1];reading=g[2]
                    if len(cols)>=3 and re.fullmatch(r'[1-4]',cols[1]):
                        typ=cols[1]
                        if re.search(r'[市町村]',cols[2]):address=r['prefecture']+cols[2]
                add('fishing_ports',sk,f'page={pg};text-line={li};port_id={pid}',name,'transport_port','漁港',address,code,{'port_id':pid,'reading_raw':reading,'port_type_raw':typ,'source_prefecture':r['prefecture'],'public_access':'unverified','registry_edition':r.get('survey_vintage')},key=pid)
        assert found==set(r['fishing_port_ids']),(r['prefecture'],len(found),len(r['fishing_port_ids']))
    assert len(allids)==2768
    print('fishing',len(allids),flush=True)

def pdf_tables(only=None):
    for fam,series,ds in [('local_experience','sixth_industry','sixth_industry_plans'),('tourism_organizations','registered_list','tourism_dmo'),('tourism_organizations','candidate_list','tourism_dmo_candidates'),('local_experience','sea_industry','sea_industry_regions')]:
        if only is not None and ds not in only:continue
        for r in rows(fam,series,'PDF'):
            b,sk=source(r);before=len(OUT[ds]);doc=fitz.open(stream=b,filetype='pdf')
            for pg,page in enumerate(doc,1):
                for ti,t in enumerate(page.find_tables().tables,1):
                    rr=t.extract()
                    if not rr:continue
                    head=list(map(compact,rr[0]))
                    if ds=='sixth_industry_plans' and head[:3]==['認定年月','事業名','事業の概要'] and len(head)==8:
                        for i,row in enumerate(rr[2:],3):
                            if len(row)!=8 or not re.fullmatch(r'\d{4}年\d{1,2}月',compact(row[0])) or not row[1]:continue
                            # Projects are administrative records, not necessarily tourist-facing facilities.
                            pr=compact(row[6]);city=compact(row[7])
                            add(ds,sk,f'page={pg};table={ti};row={i}',compact(row[1]),'industry_project','六次産業化認定計画',pr+city,localpref(pr),{'certification_month_raw':compact(row[0]),'public_visit':'unverified'})
                    elif ds.startswith('tourism_dmo') and len(head) in (3,4) and '法人名' in head and '区域' in head[2]:
                        prevarea=None
                        for i,row in enumerate(rr[1:],2):
                            if len(row)!=len(head) or not row[1]:continue
                            if row[2]:prevarea=text(row[2])
                            if not prevarea:continue
                            area=prevarea+' '+text(row[3]) if len(row)==4 else prevarea
                            add(ds,sk,f'page={pg};table={ti};row={i}',text(row[1]),'regional_organization','観光地域づくり法人',area,meta={'registration_category_raw':text(row[0]),'candidate_only':ds.endswith('candidates'),'source_reprint':('再掲' in text(row[1]))})
                    elif ds=='sea_industry_regions' and len(head)>=6 and {'都道府県','市町村','対象漁港等'}<=set(head):
                        for i,row in enumerate(rr[1:],2):
                            if len(row)!=len(head):continue
                            d=dict(zip(head,row));nm=compact(d['対象漁港等'])
                            if not nm or not re.fullmatch(r'\d+',compact(row[0])):continue
                            pr=compact(d['都道府県']);city=compact(d['市町村'])
                            add(ds,sk,f'page={pg};table={ti};row={i}',nm,'regional_plan','海業推進地区',pr+city,localpref(pr),{'listing_number':compact(row[0]),'public_visit':'unverified'})
            doc.close();print('PDF',ds,len(OUT[ds])-before,flush=True)


def additional_pdfs(only=None):
    selected=[]
    for r in rows('culture_supplement','food_culture','PDF'):
        if '100年フード' in (r.get('dataset_title') or ''):selected.append((r,'hundred_year_food'))
    for r in rows('culture_supplement','food_museum','PDF'):selected.append((r,'food_culture_museums'))
    for r in rows('local_experience','wholesale_market','PDF'):selected.append((r,'wholesale_markets'))
    for r,ds in selected:
        if only is not None and ds not in only:continue
        b,sk=source(r);before=len(OUT[ds])
        with fitz.open(stream=b,filetype='pdf') as doc:
            for pg,page in enumerate(doc,1):
                for ti,t in enumerate(page.find_tables().tables,1):
                    rr=t.extract()
                    if not rr:continue
                    h=list(map(compact,rr[0]))
                    if ds in ('hundred_year_food','food_culture_museums') and len(h)==5 and h[0]=='都道府県名' and h[1]=='件数':
                        for i,row in enumerate(rr[1:],2):
                            if len(row)!=5 or not localpref(unicodedata.normalize('NFKC',str(row[0] or '')).translate(str.maketrans({'⻘':'青','⻑':'長'}))):continue
                            pr=unicodedata.normalize('NFKC',str(row[0])).translate(str.maketrans({'⻘':'青','⻑':'長'}))
                            for col,x in enumerate(row[2:],2):
                                items=re.findall(r'(?:^|\n)\s*[・･]\s*(.*?)(?=\n\s*[・･]|$)',str(x or ''),re.S)
                                for j,m in enumerate(items,1):
                                    name=unicodedata.normalize('NFKC',compact(m))
                                    add(ds,sk,f'page={pg};table={ti};row={i};col={col+1};bullet={j}',name,'food_culture' if ds=='hundred_year_food' else 'museum_listing','100年フード' if ds=='hundred_year_food' else '食文化ミュージアム',compact(pr),localpref(pr),{'source_classification':h[col]})
                    elif ds=='wholesale_markets':
                        if '地方卸売市場の名称' in h and '位置' in h:
                            for i,row in enumerate(rr[1:],2):
                                if len(row)!=len(h):continue
                                d=dict(zip(h,row));name=compact(d['地方卸売市場の名称']);addr=compact(d['位置']);pr=compact(d.get('都道府県名'))
                                if not name or not addr:continue
                                add(ds,sk,f'page={pg};table={ti};row={i}',name,'market_listing','地方卸売市場',addr,localpref(pr) or pref(addr),{'market_access':'unverified'})
                        elif len(h)==4 and '市場の名称' in h[1] and h[2]=='位置':
                            for i,row in enumerate(rr[1:],2):
                                if len(row)!=4 or not row[1] or not row[2]:continue
                                parts=str(row[1]).splitlines()
                                if len(parts)<2:continue
                                name=compact(parts[-1]);addr=compact(row[2])
                                if not name or not addr or '市場' not in name:continue
                                add(ds,sk,f'page={pg};table={ti};row={i}',name,'market_listing','中央卸売市場',addr,meta={'market_access':'unverified'})
        print('additional PDF',ds,r.get('dataset_title',''),len(OUT[ds])-before,flush=True)

def supplemental():
    for r in rows('heritage_stories','culturalproperties','HTML'):
        p,sk=parse(r);seen=set()
        for a in p.xpath('//main//a[@href]'):
            m=re.search(r'/ja/culturalproperties/result/(\d+)/?',a.get('href',''))
            if not m or m[1] in seen:continue
            seen.add(m[1])
            REL.append({'relationship_type':'japan_heritage_story_component','story_id':r['story_id'],'component_id':m[1],'source_refs':[{'source_key':sk,'locator':'component_id='+m[1]}]})
        if seen:
            assert seen==set(r['component_ids']);REL_USED.add(sk)
    for r in rows('heritage_stories','info','HTML'):
        p,sk=parse(r);container=p.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," con_location ")]//p[contains(@class,"txt")]')
        region=text(container[0].text_content()) if container else ''
        name=re.split(r'\s*基本情報[｜|]',r.get('page_title',''))[0]
        access=[]
        for x in p.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," wrp_access ")]'):
            h=x.xpath('./p[@class="st"]');city=text(h[0].text_content()) if h else None
            for t in x.xpath('.//table'):
                for row in v3.table_rows(t):
                    if len(row)==2 and row[0] and row[1]:access.append({'area':city,'mode':row[0],'source_route_text':row[1]})
        add('heritage_story_access',sk,'location/access sections',name,'interpretive_information','日本遺産基本情報',region,meta={'story_id':r['story_id'],'access_listings':access,'status_current':'unverified'})
    for r in rows('national_park_tourism','english_park','HTML'):
        p,sk=parse(r);h=p.xpath('//h1[@class="ttl"]')
        if h:add('national_park_english_names',sk,'h1.ttl',None,'interpretive_information','国立公園英語名称',meta={'source_park_key':r['park']},en=text(h[0].text_content()))
    for r in rows('industry_round','liquor_gi_standard','HTML'):
        p,sk=parse(r);h=p.xpath('//h1')
        m=re.search(r'地理的表示[「『](.+?)[」』]',text(h[0].text_content())) if h else None
        if m:add('liquor_gi_documents',sk,'h1',m[1],'regional_product_standard','酒類地理的表示',meta={'source_document_title':text(h[0].text_content()),'designation_version':'source document version; not distinct GI'})
    print('supplemental',len(REL),{k:len(OUT[k]) for k in ('heritage_story_access','national_park_english_names','liquor_gi_documents')},flush=True)

def inventory_audit(root):
    inv=[]
    for p in sorted((root/'data/normalized/v3').glob('original-inventory-*.zip')):
        with zipfile.ZipFile(p) as z:inv.extend(json.loads(x) for x in z.read('inventory.jsonl').splitlines())
    prior={'manual_adapter_pending','other_format_review','v3_review_or_alias'}
    q=[x for x in inv if x['normalization_status'] in prior]
    # Only IDs represented in emitted records (or verified relationship rows) count as converted.
    assert len(q)==1192
    manifest_cache={}
    known={}
    for layer in ('v1','v2','v3'):
        p=root/'data/normalized'/layer
        for x in p.glob('sources-*.zip') if layer=='v1' else [p/'source-register.zip']:
            with zipfile.ZipFile(x) as z:
                for l in z.read('sources.jsonl').splitlines():
                    d=json.loads(l);known[d['source_key']]=d
    # v3 register includes audited-but-unused sources; avoid mistakenly calling them converted.
    proven={x['sha256'] for x in inv if x['normalization_status'] in ('previous_layer_or_exact_original','v3_normalized')}
    proven.update(v.SOURCES[k]['sha256'] for k in USED|REL_USED)
    audit=[]
    for x in q:
        y=dict(x);f=x['manifest']
        if f not in manifest_cache:
            manifest_cache[f]={}
            for mr in v.manifest(f):
                mk=(mr.get('resource_url') or mr.get('url'),mr.get('sha256'))
                if mk not in manifest_cache[f] or mr.get('archive_member') or mr.get('path') or mr.get('raw_path'):manifest_cache[f][mk]=mr
        r=manifest_cache[f].get((x['url'],x['sha256']))
        key=x['source_key'];state='manual_semantic_adapter_pending';details={}
        if key in USED:state='v4_records_normalized'
        elif key in REL_USED:state='v4_relationships_normalized'
        elif x['sha256'] in proven:state='exact_bytes_already_normalized'
        if r is None:
            y.update(v4_status='manifest_mapping_review',review_detail={});audit.append(y);continue
        try:
            b,sk=source(r);assert sk==key
            fmt=(x['format'] or '').upper()
            title=r.get('dataset_title') or r.get('title') or r.get('page_title') or ''
            if fmt=='HTML':
                p=v3.parse_html(b);links={urljoin(x['url'],a.get('href')) for a in p.xpath('//a[@href]') if a.get('href')};detail=[u for u in links if u.split('#')[0] in urls_proven]
                details={'html_tables':len(p.xpath('//table')),'links_to_converted_originals':len(detail),'heading_count':len(p.xpath('//h1|//h2|//h3|//h4'))}
                # Explicitly documented index/policy pages only; source is still preserved.
                if state=='manual_semantic_adapter_pending' and (r.get('series') in ('multilingual_index','prefecture_index','region_index','national_index','scenic_index','scenic_template','trail_index','hokkaido_index','waterfowl_index','ecotourism_index','important_wetland_index','agriculture_gi_index','farmstay_index','forest_index','park_index','english_index','water_history_index','infra_facility_listing','data_terms','download_index','data_policy') or r.get('id','').endswith(('_terms','_evidence'))):
                    # Reference/index is not a distinct POI. Some indexes have substantive fields; retain as reference for review.
                    state='reference_index_or_policy_review'
            elif fmt=='PDF':
                with fitz.open(stream=b,filetype='pdf') as doc:
                    details={'pdf_pages':len(doc),'text_chars_first_page':len(doc[0].get_text()) if len(doc) else 0}
            elif fmt=='XLSX':
                w=load_workbook(io.BytesIO(b),read_only=True,data_only=True)
                details={'worksheets':len(w.sheetnames),'sheet_names':w.sheetnames};w.close()
            elif fmt=='CSV' or f=='bodik':
                parsed=v.decode_csv(b) if hasattr(v,'decode_csv') else None
                details={'bytes':len(b),'format_detected':'CSV' if fmt=='CSV' else 'catalog format unspecified'}
            else:details={'bytes':len(b)}
            if state=='manual_semantic_adapter_pending' and v3.EXCLUDE.search(title):state='statistics_or_non_tourism_review'
        except Exception as e:
            state='raw_or_format_review';details={'error_type':type(e).__name__,'error':str(e)[:160]}
        y.update(v4_status=state,review_detail=details);audit.append(y)
    return audit

def main():
    global OUT,USED,REL,REL_USED,urls_proven
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--out',type=Path,default=Path('data/normalized/v4'));p.add_argument('--skip-heavy-pdf',action='store_true');a=p.parse_args()
    root=a.root.resolve();out=(root/a.out).resolve()
    if any(out.is_relative_to(root/'data'/x) for x in ('raw','archives','manifests','normalized/v1','normalized/v2','normalized/v3')):raise ValueError('output overlaps source or previous output')
    out.mkdir(parents=True,exist_ok=True)
    v.ROOT=root;v.OUT=out;v.SOURCES={};v.ZIPS={};v.VERIFIED=set();v.ARTIFACTS=[];v.IDS=set();v.STATS=collections.defaultdict(collections.Counter);v.TYPES=collections.Counter();v.PREFS=set();v.PARTS=collections.Counter()
    OUT=collections.defaultdict(list);USED=set();REL=[];REL_USED=set();urls_proven=set()
    for pth in (root/'data/normalized/v3').glob('original-inventory-*.zip'):
        with zipfile.ZipFile(pth) as z:
            for l in z.read('inventory.jsonl').splitlines():
                x=json.loads(l)
                if x['normalization_status'] in ('previous_layer_or_exact_original','v3_normalized'):urls_proven.add(x['url'])
    roads_and_culture();regional_html();industrial_and_marine();fishing();supplemental()
    if not a.skip_heavy_pdf:pdf_tables();additional_pdfs()
    finalize(root,out,a.skip_heavy_pdf)

def finalize(root,out,skip_heavy_pdf=False):
    urls_proven.update(v.SOURCES[k]['resource_url'] for k in USED|REL_USED)
    audit=inventory_audit(root)
    for ds,rr in sorted(OUT.items()):
        if rr:v.emit(ds,rr,5000)
    v.writezip('heritage-relationships.zip','relationships.jsonl',REL)
    v.writezip('residual-audit.zip','audit.jsonl',audit)
    v.writezip('source-register.zip','sources.jsonl',list(v.SOURCES[k] for k in sorted(v.SOURCES)))
    base=json.loads((root/'data/normalized/v3/summary.json').read_text())['combined_records']
    s={'schema_version':'4.0-incremental','base_layers':['v1','v2','v3'],'base_records':base,'new_records':len(v.IDS),'combined_records':base+len(v.IDS),'datasets':{k:dict(c) for k,c in v.STATS.items()},'type_counts':dict(v.TYPES),'relationship_rows':len(REL),'source_register_records':len(v.SOURCES),'raw_members_sha256_verified':len(v.VERIFIED),'used_source_keys':len(USED|REL_USED),'residual_audit_rows':len(audit),'residual_status':dict(collections.Counter(x['v4_status'] for x in audit)),'automatic_cross_source_merges':0,'artifacts':v.ARTIFACTS,'heavy_pdf_skipped':skip_heavy_pdf}
    (out/'summary.json').write_text(json.dumps(s,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print('TOTAL',s['new_records'],s['combined_records'],s['residual_status'],flush=True)
if __name__=='__main__':main()

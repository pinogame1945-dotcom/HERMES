#!/usr/bin/env python3
"""Finish the fourteen specifically pending v6 originals, keeping parallel lists and editions separate."""
import argparse,collections,io,json,re,unicodedata,zipfile
from pathlib import Path
from urllib.parse import urlparse,parse_qs
import fitz
from openpyxl import load_workbook
import normalize_v2 as v
import normalize_v6 as v6
from normalize_v1 import PC,norm

PIN='684dbcd4a804fc19897d6784ac65475c001d34324a3fecb7d009129cdcc09667'
SOURCE_PIN='5ea0dff50977d0aaa1a8b0dd0c915e96eb635633de8048a05f1e5b7e61331906'
# Transcribed from the rendered original PDF pages (text mapping is corrupt).
# Only market name and market location, not operator address or private details.
MARKETS={
685:[[
('敦賀市公設地方卸売市場','敦賀市古田刈66号1303番1'),
('小浜市地方卸売市場','小浜市川崎二丁目5番地3'),
('三国港市場','坂井市三国町宿1丁目17－33'),
('福井県漁業協同組合連合会 越前支所 越廼出張所','福井市茱崎町38－64'),
('福井県漁業協同組合連合会 敦賀支所','敦賀市蓬莱町17－13'),
('福井県漁業協同組合連合会 小浜支所','小浜市川崎3丁目16'),
('越前市地方卸売市場 武生青果株式会社','越前市矢船町17号15番地'),
]],
708:[[
('別府市公設地方卸売市場','大分県別府市古市町881番地の81'),
('地方卸売市場杵築中央青果市場','大分県杵築市大字杵築111番地'),
('大分市公設地方卸売市場','大分県大分市豊海3丁目2番1号'),
('地方卸売市場臼杵青果市場株式会社','大分県臼杵市大字福良字塩入1851番地の1'),
('地方卸売市場株式会社臼杵田口青果市場','大分県臼杵市福良稗尻1850の1'),
('地方卸売市場株式会社大分園芸花市場','大分県大分市大字金谷迫1114番地の1'),
('地方卸売市場佐伯青果卸売市場協同組合','大分県佐伯市大字長谷499番地'),
('地方卸売市場株式会社竹田青果市場','大分県竹田市飛田川瀬口2384'),
('地方卸売市場日田中央青果水産株式会社','大分県日田市大字友田1910番地1'),
('地方卸売市場中津中央青果株式会社','大分県中津市古金谷2591－1'),
('地方卸売市場有限会社高田中央青果市場','大分県豊後高田市高田749－6'),
('地方卸売市場株式会社中津花市場','大分県中津市大字永添字坂本620ノ1'),
('地方卸売市場長洲中央青果市場協同組合','大分県宇佐市貴船町2丁目2番地'),
('地方卸売市場中津魚市場','大分県中津市外馬場2618番地'),
],[
('地方卸売市場株式会社高田魚市場','大分県豊後高田市高田2247番地1'),
('佐伯市公設水産地方卸売市場葛港市場','大分県佐伯市葛港2番4号'),
('佐伯市公設水産地方卸売市場鶴見市場','大分県佐伯市鶴見大字地松浦206番地16'),
('地方卸売市場大分県漁協宇佐支店魚市場','大分県宇佐市長洲4263番地の39'),
('大分県漁協くにさき支店魚市場','大分県国東市大字鶴川27の1'),
('大分県漁協武蔵支店魚市場','大分県国東市武蔵町大字古市400番地'),
('大分県漁協安岐支店魚市場','大分県国東市安岐町大字下原安岐漁港埋立地'),
('大分県漁協日出支店大神魚市場','大分県速見郡日出町大字大神5418番地'),
('地方卸売市場大分県漁協佐賀関支店魚市場','大分県大分市白木小島埋立地'),
('地方卸売市場大分県漁協臼杵支店魚市場','大分県臼杵市大字板知屋1257番地'),
('地方卸売市場大分県漁協津久見支店魚市場','大分県津久見市高洲町3824番地71号'),
('地方卸売市場大分県漁協米水津支店魚市場','大分県佐伯市米水津大字色利浦1808番地2地先'),
('地方卸売市場大分県漁協下入津支店魚市場','大分県佐伯市蒲江大字西浦'),
('地方卸売市場大分県漁協蒲江支店魚市場','大分県佐伯市蒲江大字蒲江浦3381番地の123'),
('大分県漁協下入津支店元猿魚市場','大分県佐伯市蒲江大字竹野浦河内元猿'),
]]}
def txt(x):return unicodedata.normalize('NFKC',str(x or '')).strip()
def compact(x):return re.sub(r'\s+','',txt(x))
def matchkey(x):return compact(x).casefold()
def rows(path,member):
    with zipfile.ZipFile(path) as z:return [json.loads(l) for l in z.read(member).splitlines()]
def prior_records(root,ds):
    for p in sorted((root/'data/normalized').glob(f'v[1-6]/{ds}-records-*.zip')):
        yield from rows(p,'records.jsonl')
def candidates(root,ds):
    index=collections.defaultdict(list)
    for r in prior_records(root,ds):
        for p in r['prefecture_codes']:
            if r['name_ja']:index[p,matchkey(r['name_ja'])].append(r['id'])
    return index
def evidence(sk,loc,kind,pr,name,idx,**kw):
    return {'source_key':sk,'locator':loc,'kind':kind,'prefecture_code':PC[pr],'name_ja':txt(name),'same_name_same_prefecture_candidate_ids':idx.get((PC[pr],matchkey(name)),[]),**kw}

def cuisine(b,sk,i,idx):
    out=[]
    for page,p in enumerate(fitz.open(stream=b,filetype='pdf'),1):
        tables=p.find_tables().tables;assert len(tables)==1
        pr=['']*5
        for j,r in enumerate(tables[0].extract(),1):
            if not compact(r[0]).isdigit():continue
            assert len(r)==16
            for k in range(5):
                pref,star,name=r[k*3+1:k*3+4]
                if compact(pref):pr[k]=compact(pref)
                if not compact(name):continue
                assert pr[k] in PC and compact(star) in ('','★')
                out.append(evidence(sk,f'page={page};table=1;row={j};col={4+3*k}','cuisine_edition',pr[k],name,idx,edition_index=i,video_mark=compact(star)=='★'))
    assert len(out)=={21:294,22:492,23:579}[i]
    return out

def museums(b,sk,idx):
    out=[]
    for page,p in enumerate(fitz.open(stream=b,filetype='pdf'),1):
        tables=p.find_tables().tables;assert len(tables)==1
        for j,r in enumerate(tables[0].extract()[1:],2):
            pr=compact(r[0]).translate(str.maketrans({'⻘':'青','⻑':'長'}));assert pr in PC
            count=int(compact(r[1]) or '0');before=len(out)
            for k,cell in enumerate(r[2:],3):
                for m,name in enumerate(re.split(r'(?m)^・',cell or '')[1:],1):
                    out.append(evidence(sk,f'page={page};table=1;row={j};col={k};bullet={m}','museum_edition',pr,txt(name.replace('\n','')),idx,source_classification={3:'博物館・美術館',4:'道の駅',5:'食関連施設'}[k]))
            assert len(out)-before==count
    return out

def island(b,sk):
    count=0
    for page,p in enumerate(fitz.open(stream=b,filetype='pdf'),1):
        tables=p.find_tables().tables;assert len(tables)==1
        pr=None;declared=0
        for j,r in enumerate(tables[0].extract()[1:],2):
            if r[0]:
                pr=compact(r[0])
                if pr=='合計':assert compact(r[2])=='255島';continue
                assert pr in PC
                declared=int(compact(r[2]).removesuffix('島'));continue
            assert pr in PC
            names=[compact(x) for x in r[2].splitlines() if compact(x)]
            cities=[compact(x) for x in r[3].splitlines() if compact(x)]
            assert len(names)==declared
            # Do not associate a municipality by row position in multi-city blocks
            # unless the number of entries matches and each is a city/town/village or ditto.
            aligned=len(cities)==len(names) and all(x=='〃' or re.search('[市町村]$',x) for x in cities)
            prev=None
            for k,name in enumerate(names,1):
                addr=pr
                if aligned:
                    city=cities[k-1]
                    if city!='〃':prev=city
                    if prev:addr+=prev
                count+=v6.add('island_designation_2026','designated_region_listing','離島振興対策実施地域',sk,f'page={page};table=1;row={j};island={k}',name,addr,pr,{'edition':'2026-04-01','municipality_alignment':aligned,'location_not_visitor_address':True})
    assert count==255

def landforms(b,sk):
    q=v6.n.v3.parse_html(b)
    d=q.xpath('//div[@class="base_txt"][.//strong[text()="具体的箇所"]]')
    assert len(d)==1
    headings=d[0].xpath('.//a[@name]/@name');uls=d[0].xpath('./ul');assert len(headings)==len(uls)==11
    for j,(cat,ul) in enumerate(zip(headings,uls),1):
        for k,li in enumerate(ul.xpath('./li'),1):
            a=li.xpath('./a[@href]');assert len(a)==1
            name=txt(a[0].text_content())
            ll=parse_qs(urlparse(a[0].get('href')).query)['ll'][0].split(',')
            assert len(ll)==2
            c=v6.add('gsi_broad_landform_examples','natural_feature_listing',cat,sk,f'category={j};example={k}',name,meta={'scope':'wide-area landform','map_link':a[0].get('href')})
            assert c==1
            v6.OUT['gsi_broad_landform_examples'][-1]['coordinates']=[v.coord(ll[0],ll[1],'source_map_view_center')]
    assert len(v6.OUT['gsi_broad_landform_examples'])==33

def award(b,sk,i):
    q=v6.n.v3.parse_html(b);count=0
    for j,t in enumerate(q.xpath('//table'),1):
        trs=t.xpath('./tr|./tbody/tr')
        for k,tr in enumerate(trs,1):
            cells=tr.xpath('./td|./th')
            if len(cells) not in (4,5):continue
            no=compact(cells[0].text_content())
            if not no.isdigit():continue
            pr=compact(cells[1].text_content());city=txt(cells[2].text_content());assert pr in PC and city
            # Region selection listing, not the person or organization named in mixed applicant column.
            count+=v6.add('rural_award_region_selections_2026','award_region_listing','ディスカバー農山漁村の宝',sk,f'table={j};row={k}',city,pr+city,pr,{'edition':'第13回' if i==551 else '令和8年度九州農政局','selection_number':no,'division':txt(cells[4].text_content()) if len(cells)==5 else None,'applicant_column_omitted':True})
    assert count=={551:30,556:2}[i]

def historical(b,sk,i):
    w=load_workbook(io.BytesIO(b),read_only=True,data_only=True);assert w.sheetnames==['87']
    rr=list(w.active.values);w.close()
    edition=txt(rr[2][4]);assert '現在' in edition
    oldcat=oldaddr=olddate=None;out=[]
    for j,r in enumerate(rr[4:],5):
        cat,name,addr,_,date=r[:5]
        if not name:continue
        if cat!='〃':oldcat=txt(cat)
        if addr!='〃':oldaddr=txt(addr) or None
        if date!='〃':olddate=txt(date) or None
        assert oldcat and re.match('^[国県市]',oldcat)
        out.append({'source_key':sk,'locator':f'sheet=87;row={j}','kind':'historical_heritage_edition','edition':edition,'name_ja':txt(name),'prefecture_code':'44','municipality':'大分市','source_category':oldcat,'source_location':oldaddr,'designation_date_cell_raw':olddate,'date_number_format_not_interpreted':True})
    assert len(out)=={788:216,789:217,790:224,791:226}[i]
    return out

def markets(b,sk,i):
    d=fitz.open(stream=b,filetype='pdf')
    assert len(d)==len(MARKETS[i])
    pr='福井県' if i==685 else '大分県'
    for j,(p,rr) in enumerate(zip(d,MARKETS[i]),1):
        tables=p.find_tables().tables
        assert len(tables)==1 and tables[0].row_count==len(rr)+1, (i,j,[(t.row_count,t.col_count) for t in tables])
        for k,(name,addr) in enumerate(rr,2):
            assert v6.add('wholesale_market_visual_transcriptions','market_listing','地方卸売市場',sk,f'page={j};table=1;row={k};cols=4-5',name,addr if addr.startswith(pr) else pr+addr,pr,{'extraction_method':'manual_visual_transcription_of_original_pdf','public_access_not_established':True})==1

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path('.'));a=ap.parse_args();root=a.root.resolve();out=root/'data/normalized/v7';out.mkdir(parents=True,exist_ok=True)
    v.ROOT=root;v.OUT=out;v.SOURCES={};v.ZIPS={};v.VERIFIED=set();v.ARTIFACTS=[];v.IDS=set();v.STATS=collections.defaultdict(collections.Counter);v.TYPES=collections.Counter();v.PREFS=set();v.PARTS=collections.Counter();v6.OUT.clear()
    bp=root/'data/normalized/v6';assert v.sha((bp/'residual-audit.zip').read_bytes())==PIN and v.sha((bp/'source-register.zip').read_bytes())==SOURCE_PIN
    src={r['source_key']:r for r in rows(bp/'source-register.zip','sources.jsonl')}
    audit=[];ev=[];hist=[];ci=candidates(root,'regional_cuisine');mi=candidates(root,'food_culture_museums')
    for r in rows(bp/'residual-audit.zip','audit.jsonl'):
        if r['v6_status'] not in ('manual_semantic_adapter_pending','historical_edition_review'):continue
        i=r['v4_audit_index'];sk=r['source_key'];s=src[sk]
        b,_=v.read(dict(s,**s['storage']));v.SOURCES[sk]=s
        before=sum(map(len,v6.OUT.values()));eb=len(ev);hb=len(hist)
        if i in (21,22,23):ev+=cuisine(b,sk,i,ci);status='parallel_edition_indexed'
        elif i==25:ev+=museums(b,sk,mi);status='parallel_edition_indexed'
        elif i==44:landforms(b,sk);status='v7_records_normalized'
        elif i in (551,556):award(b,sk,i);status='v7_records_normalized'
        elif i in (685,708):markets(b,sk,i);status='v7_records_normalized'
        elif i==755:island(b,sk);status='v7_records_normalized'
        elif i in range(788,792):hist+=historical(b,sk,i);status='historical_edition_indexed'
        else:raise AssertionError(i)
        added=sum(map(len,v6.OUT.values()))-before
        audit.append(dict(r,v7_status=status,v7_records=added,v7_parallel_rows=len(ev)-eb,v7_historical_rows=len(hist)-hb))
        print(i,status,added,len(ev)-eb,len(hist)-hb,flush=True)
    for ds,rr in sorted(v6.OUT.items()):v.emit(ds,rr,5000)
    v.writezip('parallel-editions.zip','listings.jsonl',ev)
    v.writezip('historical-editions.zip','historical.jsonl',hist)
    v.writezip('residual-audit.zip','audit.jsonl',audit)
    v.writezip('source-register.zip','sources.jsonl',[v.SOURCES[k] for k in sorted(v.SOURCES)])
    base=json.loads((bp/'summary.json').read_text())['combined_records']
    matches=collections.Counter((r['kind'],len(r['same_name_same_prefecture_candidate_ids']) and ('unique_candidate' if len(r['same_name_same_prefecture_candidate_ids'])==1 else 'multiple_candidates') or 'no_exact_candidate') for r in ev)
    s={'schema_version':'7.0-incremental','base_layers':[f'v{i}' for i in range(1,7)],'base_records':base,'new_records':len(v.IDS),'combined_records':base+len(v.IDS),'datasets':{k:dict(c) for k,c in v.STATS.items()},'type_counts':dict(v.TYPES),'source_register_records':len(v.SOURCES),'raw_members_sha256_verified':len(v.VERIFIED),'residual_audit_rows':len(audit),'residual_status':dict(collections.Counter(r['v7_status'] for r in audit)),'parallel_rows':len(ev),'parallel_candidates':{k:{s:n for (kind,s),n in matches.items() if kind==k} for k in sorted({k for k,s in matches})},'historical_rows':len(hist),'automatic_cross_source_merges':0,'artifacts':v.ARTIFACTS}
    (out/'summary.json').write_text(json.dumps(s,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:s[k] for k in ('new_records','combined_records','parallel_rows','parallel_candidates','historical_rows','residual_status')},ensure_ascii=False))
if __name__=='__main__':main()

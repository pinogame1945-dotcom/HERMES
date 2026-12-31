#!/usr/bin/env python3
"""Check generated preview markup, source credit and filter behavior without a browser."""
import argparse
import hashlib
import json
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class PreviewParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.robots = None
        self.description = []
        self.credit = []
        self.links = []
        self.in_description = False
        self.in_source = False
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name") == "robots":
            self.robots = attrs["content"]
        if tag == "div" and attrs.get("class") == "description":
            self.in_description = True
        if tag == "section" and attrs.get("class") == "source":
            self.in_source = True
        if tag == "a" and self.in_source:
            self.links.append(attrs["href"])
    def handle_endtag(self, tag):
        if tag == "div" and self.in_description:
            self.in_description = False
        if tag == "section":
            self.in_source = False
    def handle_data(self, data):
        if self.in_description:
            self.description.append(data)
        if self.in_source:
            self.credit.append(data)

def rows(p):
    with zipfile.ZipFile(ROOT/p) as z:
        return [json.loads(s) for s in z.read(z.namelist()[0]).splitlines()]

def slug(rid):
    return hashlib.sha256(rid.encode()).hexdigest()[:24]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview",type=Path)
    p=parser.parse_args().preview.resolve()
    summary=json.loads((p/"summary.json").read_text())
    index=json.loads((p/"guides.js").read_text().split("=",1)[1].rstrip(";\n"))
    assert len(index)==len({x["slug"] for x in index})==summary["guide_candidates"]
    assert len(list((p/"guides").glob("*.html")))==len(index)
    assert not summary["publication_allowed"]
    parsed={}
    for r, expected in summary["html_sha256"].items():
        h=(p/r).read_bytes()
        assert hashlib.sha256(h).hexdigest()==expected,r
        page=PreviewParser();page.feed(h.decode())
        assert page.robots=="noindex,nofollow,noarchive",r
        parsed[r]=page
    cache={}
    tagengo=rows("data/normalized/tourism-tagengo-final-review-v5/conditional-guide-integration-001.zip")
    for r in tagengo:
        f=r["source_text_archive"]
        if f not in cache:
            cache[f]={x["id"]:x["texts"]["en"] for x in rows(f)}
        en=cache[f][r["source_record_id"]]
        t=en[r["excerpt_start_character"]:r["excerpt_end_character_exclusive"]]
        page=parsed["guides/"+slug(r["resource_id"])+".html"]
        assert "".join(page.description)==t
        assert r["program_notice_english"] in "".join(page.credit)
        assert r["source_url"] in page.links
    drafts=rows("data/normalized/tourism-guide-v3/english-guide-drafts-001.zip")
    for r in drafts:
        page=parsed["guides/"+slug(r["resource_id"])+".html"]
        assert "".join(page.description)==r["description_en_draft"]
        assert r["editing_notice_en"] in "".join(page.credit)
        assert all(s["source_url"] in page.links for s in r["evidence"]["sources"])
    # A minimal DOM stub executes the actual shipped JS. This checks behavior, not browser rendering.
    js=r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert/strict');
function node(){
 return {children:[],value:'',textContent:'',disabled:false,handlers:{},
 append(...x){this.children.push(...x)},replaceChildren(){this.children=[]},
 addEventListener(event,fn){this.handlers[event]=fn}};
}
const els=new Map();
const context={window:{scrollTo(){}},document:{getElementById(id){if(!els.has(id))els.set(id,node());return els.get(id)},createElement(){return node()}}};
vm.createContext(context);
for(const f of ['guides.js','index.js'])vm.runInContext(fs.readFileSync(f,'utf8'),context);
const el=id=>els.get(id); const change=(id,value,event)=>{el(id).value=value;el(id).handlers[event]()};
const all=context.window.HERMES_GUIDES;
assert.equal(el('results').textContent,all.length.toLocaleString()+' guides');
assert.equal(el('guide-grid').children.length,24);
el('next').handlers.click();assert.equal(el('page-number').textContent,'2 / '+Math.ceil(all.length/24));
el('prev').handlers.click();assert.equal(el('page-number').textContent,'1 / '+Math.ceil(all.length/24));
change('prefecture','Kyoto','change');
const kyoto=all.filter(x=>x.prefecture==='Kyoto');
assert.equal(el('results').textContent,kyoto.length+' guides');
change('type','commentary','change');
assert.equal(el('results').textContent,kyoto.filter(x=>x.kind==='commentary').length+' guides');
change('search','Gioji','input');assert.equal(el('results').textContent,'1 guide');
assert.equal(el('guide-grid').children[0].children[1].children[0].textContent,'Gioji Temple');
change('search','never match xyz xyz','input');assert.equal(el('results').textContent,'0 guides');
assert.equal(el('guide-grid').children.length,0);assert.equal(el('next').disabled,true);
change('prefecture','','change');change('type','','change');change('search','阿寒湖','input');
assert.equal(el('results').textContent,'3 guides');
const lake=el('guide-grid').children.map(a=>a.children[1].children[0]).find(a=>a.textContent==='Lake Akan');
assert.ok(lake);
assert.match(lake.href,/^guides\/[0-9a-f]{24}\.html$/);
console.log('Search, Japanese search, filters, empty state, pagination, detail links passed (DOM stub).');
"""
    subprocess.run(["node","-e",js],cwd=p,check=True)
    print(f"HTML parser: {len(parsed)} pages, {len(drafts)} drafts, {len(tagengo)} exact excerpts and credits verified.")

if __name__=="__main__":
    main()

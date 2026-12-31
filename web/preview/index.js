"use strict";
const guides = window.HERMES_GUIDES;
const pageSize = 24;
const byId = id => document.getElementById(id);
const search = byId("search"), pref = byId("prefecture"), type = byId("type");
let page = 1;
const normalize = value => value.normalize("NFKC").toLocaleLowerCase();
function render() {
  const terms = normalize(search.value).trim().split(/\s+/).filter(Boolean);
  const rows = guides.filter(g =>
    (!pref.value || g.prefecture === pref.value) &&
    (!type.value || g.kind === type.value) &&
    terms.every(t => normalize([g.title,g.name_ja,g.prefecture,g.park || ""].join(" ")).includes(t))
  );
  const pages = Math.max(1, Math.ceil(rows.length / pageSize));
  page = Math.max(1, Math.min(page, pages));
  const grid = byId("guide-grid");
  grid.replaceChildren();
  for (const g of rows.slice((page-1)*pageSize,page*pageSize)) {
    const article=document.createElement("article"); article.className="guide";
    const p=document.createElement("p"); p.textContent=g.prefecture;
    const h=document.createElement("h2"), a=document.createElement("a");
    a.href="guides/"+g.slug+".html"; a.textContent=g.title; h.append(a);
    const ja=document.createElement("p"); ja.textContent=g.name_ja; ja.lang="ja";
    const kind=document.createElement("p"); kind.className="type";
    kind.textContent=g.kind==="draft"?"HERMES guide draft":"Japan Tourism Agency commentary";
    article.append(p,h,ja,kind); grid.append(article);
  }
  byId("results").textContent=rows.length.toLocaleString()+(rows.length===1?" guide":" guides");
  byId("page-number").textContent=page+" / "+pages;
  byId("prev").disabled=page<=1;
  byId("next").disabled=page>=pages;
}
for (const el of [search,pref,type]) el.addEventListener(el===search?"input":"change",()=>{page=1;render();});
byId("prev").addEventListener("click",()=>{page--;render();window.scrollTo(0,0);});
byId("next").addEventListener("click",()=>{page++;render();window.scrollTo(0,0);});
render();

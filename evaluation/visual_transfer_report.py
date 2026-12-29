"""Build an offline Framepick comparison viewer.

Usage: .venv/bin/python evaluation/visual_transfer_report.py cases.json index.html

Paths in the manifest are relative to its directory. Only the selected crops
and the fields used by the viewer are copied to the output. No live app, remote
assets, server routes or model are required when reopening a report.
"""

import argparse
import base64
import io
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

SPLITS = {"development", "holdout", "real", "blind"}
VOTES = {"design", "data", "render", "uncertain"}


def window(box, viewport):
    """Same context around the target in all three captures, in CSS pixels."""
    x, y, w, h = (float(box[k]) for k in ("x", "y", "w", "h"))
    vw, vh = (float(viewport[k]) for k in ("width", "height"))
    if not all(map(math.isfinite, (x, y, w, h, vw, vh))) or min(w, h, vw, vh) <= 0:
        raise ValueError("Invalid comparison geometry")
    if x + w <= 0 or x >= vw or y + h <= 0 or y >= vh:
        raise ValueError("Comparison area is outside the viewport")
    cw, ch = max(138, w + 52), max(65, h + 32)
    cw = min(vw, max(cw, ch * 1.5))
    ch = min(vh, max(ch, cw * 0.36))
    left = max(0, min(vw - cw, x + w / 2 - cw / 2))
    top = max(0, min(vh - ch, y + h / 2 - ch / 2))
    return (left / vw, top / vh, (left + cw) / vw, (top + ch) / vh)


def screenshot(path, bounds):
    with Image.open(path, formats=["PNG"]) as image:
        left, top, right, bottom = bounds
        crop = image.crop(
            (
                math.floor(left * image.width),
                math.floor(top * image.height),
                math.ceil(right * image.width),
                math.ceil(bottom * image.height),
            )
        )
        crop.thumbnail((940, 700), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        crop.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def prepare(row, folder):
    if row["split"] not in SPLITS or row["truth"] not in {"data", "design"}:
        raise ValueError("Unknown split or ground truth")
    out = {
        k: row[k]
        for k in (
            "project",
            "split",
            "truth",
            "description",
            "action",
            "pixels",
            "remaining",
        )
    }
    out["id"] = str(row["id"])
    for key in ("before", "after"):
        entry = row[key]
        if entry["category"] not in VOTES:
            raise ValueError(f"Unknown category for {row['id']}")
        out[key] = {
            k: entry.get(k)
            for k in (
                "category",
                "elapsedMs",
                "reason",
                "suggestion",
                "css",
                "regions",
                "other",
            )
        }
    source = row.get("source", "")
    if source and urlsplit(source).scheme in ("https", "http"):
        out["source"] = source
    bounds = window(row["box"], row["viewport"])
    for key in ("reference", "changed", "fixed"):
        if key == "fixed" and not row.get(key):
            continue
        out[key] = screenshot(folder / row[key], bounds)
    if row.get("previous"):
        out["previous"] = screenshot(folder / row["previous"], bounds)
        out["oldRemaining"] = row["oldRemaining"]
    out["position"] = " · ".join(
        (
            f"{round(row['box']['w'])} × {round(row['box']['h'])} px",
            f"({round(row['box']['x'])}, {round(row['box']['y'])})",
        )
    )
    return out


def generate(manifest, output):
    manifest, output = Path(manifest), Path(output)
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    cases = [prepare(row, manifest.parent) for row in obj["cases"]]
    if not cases or len({row["id"] for row in cases}) != len(cases):
        raise ValueError("Expected at least one case and distinct case IDs")
    payload = json.dumps(
        {"cases": cases, "notes": obj.get("notes", []), "mode": obj.get("mode", "")},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    # Never interpolate titles, notes, OCR or CSS directly as markup.
    html = PAGE.replace("__REPORT__", payload.replace("<", "\\u003c"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


PAGE = r"""<!doctype html>
<html lang="ko">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>디자인 차이 검증 · Framepick</title>
<style>
*{box-sizing:border-box}
:root{--ink:#222433;--sub:#63677b;--line:#e3e5ee;--panel:#f6f7fb;--purple:#5645c9;--tint:#f2f0ff;--good:#007361;--bad:#b94225}
body{margin:0;color:var(--ink);font:500 14px/1.54 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;letter-spacing:-.02em;font-variant-numeric:tabular-nums;word-break:keep-all;overflow-wrap:anywhere}
h1,h2,h3,p,figure{margin:0} h1{font-size:26px;letter-spacing:-.045em} h2{font-size:18px;letter-spacing:-.035em} h3{font-size:14px}
main,header{width:min(1430px,94%);margin:auto}
header,.row,.brand,.controls,.title,.tags,summary{display:flex;align-items:center;gap:10px}
header{height:65px;border-bottom:1px solid var(--line)}
.brand{font-size:21px;font-weight:760;letter-spacing:-.04em}.brand svg{width:30px}
small,.muted,figcaption{font-size:12px;color:var(--sub)}
p{color:var(--sub);line-height:1.65}
.push{margin-left:auto}.spread{justify-content:space-between}
button,select{background:white;font:inherit;color:inherit;min-width:0;border:1px solid var(--line);border-radius:8px;cursor:pointer;letter-spacing:inherit;padding:7px 11px}
button:hover,select:hover{background:var(--panel)}button:focus-visible,select:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #9488f3;outline-offset:2px}
button:disabled{color:#999db0;cursor:default;background:white}
a{color:var(--purple);text-decoration:none}a:hover{text-decoration:underline}
main{padding:21px 0 44px}
.title{justify-content:space-between;flex-wrap:wrap;gap:5px}
.title p{font-size:13px}
#splits,.stats,.grid,.photos,.analysis,.matrices{display:grid;gap:13px;grid-template-columns:repeat(3,minmax(0,1fr))}
#splits{margin-block:14px 13px}
#method{margin-top:10px;font-size:13px;gap:10px;flex-wrap:wrap}#method[hidden]{display:none}#method a{font-weight:650}
.photos.four{grid-template-columns:repeat(4,minmax(0,1fr))}
@media(max-width:1040px){.photos.four,#splits{grid-template-columns:repeat(2,minmax(0,1fr))!important}.split .bottom small+small{display:none}}
@media(max-width:720px){#splits{grid-template-columns:1fr!important}#method{font-size:12px}}
.split{text-align:left;padding:13px 17px;border-radius:12px}
.split[aria-pressed=true]{box-shadow:inset 0 0 0 1px var(--purple);border-color:var(--purple);background:#f9f8ff}
.split[aria-pressed=true] b{color:var(--purple)}
.split .metric{font-size:23px;font-weight:700;line-height:1.36;letter-spacing:-.04em;margin:6px 0 3px}
.arrow{color:var(--sub);font-weight:400;margin:0 7px;font-size:16px}
.split .old{color:var(--sub);font-weight:500}
.pos{color:var(--good)}.neg{color:var(--bad)}
.pill{display:inline-block;padding:3px 8px;border-radius:6px;font-size:12px;font-weight:650;background:#eef0f5;color:#5d6277}
.pill.pos{background:#e6f6f2;color:var(--good)}.pill.neg{background:#fff0e9;color:var(--bad)}
details{border:1px solid var(--line);border-radius:10px;margin-bottom:20px}
summary{cursor:pointer;padding:11px 15px;font-size:13px;flex-wrap:wrap;gap:4px 16px}
summary::-webkit-details-marker{display:none}
summary::after{content:"＋";font-size:15px;color:var(--purple)}details[open] summary::after{content:"−"}
.matrices,.analysis{grid-template-columns:repeat(2,minmax(0,1fr))}
.inside{padding:4px 16px 16px}
#project-table{margin-top:15px;border-top:1px solid var(--line)}table{border-collapse:collapse;width:100%;font-size:12px;text-align:right}
th,td{border-bottom:1px solid var(--line);padding:7px 6px}thead{color:var(--sub)}
td:first-child,th:first-child{text-align:left}
td.pos{background:#f0fbf7;font-weight:700}
ul{margin:10px 0 0;padding-left:17px;font-size:13px;color:var(--sub)}
li+li{margin-top:4px}
.grid{grid-template-columns:minmax(255px,26%) minmax(0,1fr);gap:18px;align-items:start}
aside,article{border:1px solid var(--line);border-radius:13px;overflow:hidden}
aside .top{padding:15px;display:grid;gap:9px}
select{width:100%;font-size:13px}.controls{gap:6px}
#list{max-height:570px;overflow:auto;border-top:1px solid var(--line)}
#list button{display:block;width:100%;text-align:left;padding:11px 15px;border:0;border-radius:0;border-bottom:1px solid var(--line)}
#list button[aria-pressed=true]{background:var(--tint);box-shadow:inset 3px 0 var(--purple)}
#list button:last-child{border:0}
#list .row{margin-bottom:4px}#list b{font-size:13px;font-weight:620}
#list small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
article{padding:19px 21px}
.tags{font-size:13px;flex-wrap:wrap}
#nav button{font-size:17px;width:33px;height:33px;line-height:1;padding:0}
#nav{gap:6px}
#case-title{margin:8px 0 5px;font-size:20px}
#photos{margin:17px 0;gap:10px}
figure{min-width:0;display:grid;grid-template-rows:auto 1fr}
figcaption{margin-bottom:6px;font-weight:600}
.shot,.empty{background:var(--panel);border:1px solid var(--line);border-radius:8px;display:flex;align-items:center;justify-content:center;width:100%;padding:8px;min-height:120px;overflow:hidden}
.shot{cursor:zoom-in}.shot:hover{border-color:var(--purple)}
.shot img{max-height:190px;max-width:100%;object-fit:contain}.empty{font-size:13px;color:var(--sub)}
.action{padding:13px 15px;border-radius:9px;background:#f5f4fd;margin:15px 0}
.action p{color:#454069;margin-top:4px;font-size:13px}
.action .row{flex-wrap:wrap;gap:3px 14px}.action .strong{font-size:15px;font-weight:700}
.analysis{gap:0;padding-top:4px}
.analysis>div{min-width:0;padding-right:19px}
.analysis>div+div{border-left:1px solid var(--line);padding:0 0 0 19px}
.analysis h3{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px}
.analysis p{font-size:13px}.analysis p+p,.analysis code+p{margin-top:8px}.analysis b{color:var(--ink)}
code{display:block;white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.6 ui-monospace,monospace;background:var(--panel);padding:8px;border-radius:7px;margin-top:8px;color:#434766}
dialog{border:0;box-shadow:0 10px 50px #11132c30;border-radius:12px;width:min(950px,93vw);padding:18px}dialog::backdrop{background:#1011268c}
dialog img{display:block;margin:14px auto;width:100%;max-height:62vh;object-fit:contain;background:var(--panel)}
#zoom-controls{display:flex;flex-wrap:wrap;gap:6px}#zoom-controls [aria-pressed=true]{background:var(--purple);color:#fff}
@media(max-width:920px){.grid{grid-template-columns:minmax(210px,28%) minmax(0,1fr)}.split .metric{font-size:20px}.analysis{grid-template-columns:1fr;gap:12px}.analysis>div{padding:0}.analysis>div+div{padding:12px 0 0;border-top:1px solid var(--line);border-left:0}.split{padding:11px}.matrices{grid-template-columns:1fr}.controls{flex-wrap:wrap}article{padding:15px}#list{max-height:620px}}
@media(max-width:720px){header{height:54px}main{padding-top:14px}.grid{display:flex;flex-direction:column;gap:12px}.grid>*{width:100%}h1{font-size:22px}header small{display:none}#splits{grid-template-columns:1fr;gap:6px}.split{display:grid;grid-template-columns:auto 1fr;align-items:center;gap:0 6px;padding:8px 12px}.split .metric{font-size:17px;text-align:right;margin:0}.split small{font-size:11px}.split .bottom{grid-column:1/-1}.split .row:first-child small{display:none}#list{max-height:145px}.controls{flex-wrap:nowrap}aside .top{padding:11px;gap:5px}summary{gap:4px 10px}summary b{margin:0}#case-title{font-size:17px}#photos{margin:12px 0;gap:5px}.shot{padding:2px;min-height:68px}figcaption{font-size:11px}.tags{gap:5px}.tags .pill{font-size:11px}#nav small{font-size:11px}#nav button{width:29px;height:29px}.shot img{max-height:98px}header .brand{font-size:18px}.brand svg{width:25px}.title p{font-size:12px}article{padding:12px}.empty{min-height:68px;padding:3px;font-size:11px}}
</style>
<header>
<div class="brand"><svg viewBox="0 0 40 40" fill="none" aria-hidden="true"><path d="M4 9Q4 3 10 3H36L29 11H13V26L4 35Z" fill="#5043ca"/><path d="M36 5V31Q36 37 30 37H4L12 29H27V14Z" fill="#8b7bf3"/><path d="M16 15H25L16 24Z" fill="#5043ca"/></svg>Framepick</div>
<span class="muted">/</span> <span>구현 비교</span><small class="push" id="total"></small>
</header>
<main>
<div class="title"><h1>디자인과 데이터 차이 검증</h1><p>검증 범위별 정확도와 수정 후 남은 차이를 확인하세요.</p></div>
<div class="row spread" id="method" hidden><p id="phase"></p><a id="toggle"></a></div>
<nav id="splits" aria-label="검증 범위"></nav>
<details id="metrics"><summary id="summary"></summary><div class="inside"><div id="tables" class="matrices"></div><div id="project-table"></div><ul id="notes"></ul></div></details>
<div class="grid">
<aside>
<div class="top"><div class="row spread"><h2>사례</h2><small id="count"></small></div>
<div class="controls"><select id="project" aria-label="프로젝트"></select><select id="filter" aria-label="결과 선택">
<option value="all">전체 결과</option><option value="design">디자인 변경</option><option value="data">데이터 변경</option>
<option value="corrected">판정 개선</option><option value="wrong">오분류·미판정</option><option value="fixed">수정 적용</option><option value="partial">차이 남음</option></select></div>
<small id="project-score"></small></div>
<div id="list"></div></aside>
<article id="case" aria-live="polite"></article>
</div>
</main>
<dialog id="zoom" aria-label="이미지 확대"><div class="row spread"><h2>영역 확대</h2><button id="close">닫기</button></div><img id="zoom-shot" alt=""><div id="zoom-controls"></div></dialog>
<script type="application/json" id="dataset">__REPORT__</script>
<script>
'use strict';
const $=id=>document.getElementById(id);
const {cases,notes,mode}=JSON.parse($('dataset').textContent);
const labels={development:'개발용 변형',holdout:'별도 프로젝트',blind:'추가 실제 변경',real:'개발용 실제 변경',design:'디자인',data:'단순 데이터',render:'렌더링',uncertain:'확인 필요'};
const shots={reference:'레퍼런스',changed:'변경 화면',previous:'이전 제안 적용',fixed:'개선안 적용'};
if(mode){
 $('method').hidden=false;
 const replay=mode==='retest';
 $('phase').textContent=replay?'같은 사례 재검사 · 오류를 본 뒤 수정한 버전입니다. 새 프로젝트의 정확도로 볼 수 없습니다.':'첫 검증 · 화면 쌍마다 픽셀 차이가 가장 큰 영역을 채점했습니다. 앞의 두 묶음은 버전을 고정한 뒤 평가했습니다.';
 $('toggle').textContent=replay?'첫 검증 보기 ↗':'수정 후 같은 사례 재검사 보기 ↗';
}
const correct=(rows,phase)=>rows.filter(r=>r[phase].category===r.truth).length;
const groups=rows=>[...new Set(rows.map(r=>r.project))];
const num=n=>n.toLocaleString('ko-KR');
const pct=(n,total)=>total?(100*n/total).toFixed(1).replace(/\.0$/,'')+'%':'—';
const matched=(row,t)=>row[t].category===row.truth;
const tested=r=>Number.isFinite(r.remaining);
const countLabel=rows=>rows.length+'건 중 정답 '+correct(rows,'before')+' → '+correct(rows,'after')+'건';
function el(tag,txt,cls){
 const node=document.createElement(tag);
 if(txt!==undefined)node.textContent=txt;
 if(cls)node.className=cls;
 return node;
}
const rowNode=(...items)=>{const node=el('div',undefined,'row spread');node.append(...items);return node};
const pill=(label,style='')=>el('span',label,'pill '+style);
const splits=['holdout','blind','development','real'].filter(s=>cases.some(c=>c.split===s));
const getCase=()=>cases.find(c=>c.id===new URLSearchParams(location.hash.slice(1)).get('case'));
let split=getCase()?.split||(splits.includes('holdout')?'holdout':splits[0]);
let scope=[],visible=[],current=null;
$('total').textContent=groups(cases).length+'개 프로젝트 · '+cases.length+'개 사례 · 로컬 보고서';
function stats(){
 $('splits').replaceChildren();
 for (const id of splits){
   const rows=cases.filter(c=>c.split===id);
   const btn=el('button',undefined,'split');
   btn.setAttribute('aria-pressed',id===split);
   const before=correct(rows,'before'), after=correct(rows,'after'), n=rows.length;
   const metric=el('div',undefined,'metric');
   metric.append(el('span',pct(before,n),'old'),el('span','→','arrow'),pct(after,n));
   btn.append(rowNode(el('b',labels[id]),el('small',groups(rows).length+'개 프로젝트')),metric,
      rowNode(el('small',countLabel(rows)),el('small','개선 전 → 후')));
   btn.lastChild.classList.add('bottom');
   btn.onclick=()=>pickScope(id);
   $('splits').append(btn);
 }
 $('splits').style.setProperty('grid-template-columns',innerWidth>720?'repeat('+splits.length+', minmax(0,1fr))':'');
 const applied=scope.filter(tested), restored=applied.filter(c=>c.remaining===0);
 const prior=scope.filter(r=>Number.isFinite(r.oldRemaining)),better=prior.filter(r=>r.oldRemaining===0);
 const designs=scope.filter(r=>r.truth==='design').length;
 const misses=scope.filter(c=>!matched(c,'after')).length;
 $('summary').replaceChildren(el('span',labels[split]+' · 개선 후'),el('span','오분류·미판정 '+misses+'건',misses?'neg':'pos'),
    el('span','디자인 '+designs+'건 중 CSS 적용 '+prior.length+' → '+applied.length+'건'),el('span','차이 해소 '+better.length+' → '+restored.length+'건'),el('b','분류표와 측정 조건','push'));
 $('tables').replaceChildren();
 for(const key of ['before','after']){
   const table=el('table');
   const head=table.createTHead().insertRow();
   for(const item of [key==='before'?'개선 전':'개선 후',labels.design,labels.data,labels.render,labels.uncertain])head.append(el('th',item));
   const body=table.createTBody();
   for(const truth of ['design','data']){
     const tr=body.insertRow();tr.append(el('th','실제 '+labels[truth]));
     for(const vote of ['design','data','render','uncertain']){
       const v=scope.filter(c=>c.truth===truth&&c[key].category===vote).length;
       tr.append(el('td',v,vote===truth?'pos':v?'neg':''));
     }
   }
   $('tables').append(table);
 }
 const byProject=el('table'),heading=byProject.createTHead().insertRow(),body=byProject.createTBody();
 for(const h of ['프로젝트','개선 전 정답','개선 후 정답','수정 적용','차이 해소'])heading.append(el('th',h));
 for(const project of groups(scope)){
   const rows=scope.filter(c=>c.project===project),tr=body.insertRow();
   tr.append(el('th',project));
   for(const key of ['before','after'])tr.append(el('td',correct(rows,key)+'/'+rows.length));
   tr.append(el('td',rows.filter(tested).length),el('td',rows.filter(c=>c.remaining===0).length));
 }
 $('project-table').replaceChildren(byProject);
 const strict=key=>scope.filter(r=>matched(r,key)&&r[key].other===0).length;
 const full=scope.every(r=>r.after.regions)?['모든 영역이 대표 원인과 일치한 화면은 '+scope.length+'쌍 중 '+strict('before')+'쌍 → '+strict('after')+'쌍입니다.']:[];
 $('notes').replaceChildren(...[...full,'행은 정답, 열은 판정입니다. 렌더링과 확인 필요도 정확도 분모에 포함합니다.',
 '이전 제안은 속성과 목표값이 문장에 명시된 경우만 적용했습니다. 개선안은 같은 조건으로 구조화된 CSS 하나를 적용했습니다.',
 '수정 후 픽셀 수가 없으면 수정 효과를 집계하지 않습니다. 차이 해소는 남은 픽셀이 0개인 경우입니다.',...notes].map(t=>el('li',t)));
}
function pickScope(next,want){
 split=next;scope=cases.filter(c=>c.split===next);stats();
 $('project').replaceChildren(new Option('모든 프로젝트',''),...groups(scope).map(s=>new Option(s,s)));
 $('filter').value='all';
 filter(want);
}
function filter(want){
 const project=$('project').value,f=$('filter').value;
 const pool=scope.filter(c=>!project||c.project===project);
 visible=pool.filter(r=>f==='all'||r.truth===f||f==='corrected'&&matched(r,'after')&&!matched(r,'before')||
     f==='wrong'&&!matched(r,'after')||f==='fixed'&&tested(r)||f==='partial'&&tested(r)&&r.remaining>0);
 $('project-score').textContent=countLabel(visible);
 $('count').textContent=visible.length+'건';
 $('list').replaceChildren(...visible.map((r,i)=>{
    const b=el('button');
    const verdict=matched(r,'after')?matched(r,'before')?'정답':'개선':matched(r,'before')?'악화':'불일치';
    b.append(rowNode(el('small',r.project),pill(verdict,matched(r,'after')?'pos':'neg')),el('b',r.description));
    b.onclick=()=>{choose(r);if(innerWidth<=720)$('case').scrollIntoView({block:'start'})};
    return b;
 }));
 choose(visible.find(r=>r.id===want?.id)||visible.find(r=>r.fixed)||visible[0]);
}
function choose(r){
 current=r;
 const panel=$('case');panel.replaceChildren();
 if(!r){panel.append(el('p','이 조건에 해당하는 사례가 없습니다.'));history.replaceState(null,'','#');return}
 const i=visible.indexOf(r);
 [...$('list').children].forEach((b,j)=>b.setAttribute('aria-pressed',j===i));
 const list=$('list'),target=list.children[i];
 const top=target.getBoundingClientRect().top-list.getBoundingClientRect().top;
 if(top<0||top+target.offsetHeight>list.clientHeight)list.scrollTop+=top;
 const hash=new URLSearchParams({case:r.id});
 history.replaceState(null,'','#'+hash.toString());
 if(mode)$('toggle').href=(mode==='retest'?'./index.html':'./retest.html')+'#'+hash.toString();
 const tags=el('div',undefined,'tags');
 tags.append(el('b',r.project),pill('정답 · '+labels[r.truth]));
 const nav=el('div',undefined,'row');nav.id='nav';
 nav.append(el('small',(i+1)+' / '+visible.length));
 for(const [d,name] of [[-1,'이전'],[1,'다음']]){
    const b=el('button',d<0?'‹':'›');b.setAttribute('aria-label',name+' 사례');b.disabled=!visible[i+d];b.onclick=()=>choose(visible[i+d]);nav.append(b);
 }
 panel.append(rowNode(tags,nav));
 const title=el('h2',r.description);title.id='case-title';panel.append(title);
 const source=el('div',undefined,'row spread');
 source.append(el('small',r.position+' · 이미지를 누르면 확대됩니다.'));
 if(r.source){const link=el('a','출처 ↗');link.href=r.source;link.target='_blank';link.rel='noopener noreferrer';source.append(link)}
 panel.append(source);
 const photos=el('div');photos.id='photos';photos.className=r.previous?'photos four':'photos';
 for(const [key,label] of Object.entries(shots)){
    if(key==='previous'&&!r.previous)continue;
    const pixels=key==='previous'?r.oldRemaining:key==='fixed'?r.remaining:key==='changed'?r.pixels:null;
    const fig=el('figure');fig.append(el('figcaption',label+(Number.isFinite(pixels)?' · '+num(pixels)+' px':'')));
    if(r[key]){
      const button=el('button',undefined,'shot');button.setAttribute('aria-label',label+' 확대');
      const img=el('img');img.src=r[key];img.alt=label;button.append(img);
      button.onclick=()=>openShot(key);
      fig.append(button);
    }else fig.append(el('span',tested(r)?'이미지 없음':'미적용','empty'));
    photos.append(fig);
 }
 panel.append(photos);
 const change=el('div',undefined,'action');
 const delta=rowNode(el('b','수정 효과'),el('span',num(r.pixels)+' px → '+(tested(r)?num(r.remaining)+' px':'미측정'),'strong'));
 if(tested(r)&&r.pixels>0){
   const diff=r.pixels-r.remaining;
   delta.append(pill(diff===0?'변화 없음':pct(Math.abs(diff),r.pixels)+(diff>0?' 감소':' 증가'),diff>0?'pos':'neg'));
 }
 change.append(delta,el('p',r.action));panel.append(change);
 const analysis=el('div',undefined,'analysis');
 for(const [key,label] of [['before','개선 전'],['after','개선 후']]){
   const a=r[key],block=el('div'),title=el('h3',label);
   title.append(pill(labels[a.category],matched(r,key)?'pos':'neg'));
   if(Number.isFinite(a.elapsedMs))title.append(el('small',num(a.elapsedMs)+' ms','push'));
   block.append(title,el('p',a.reason||'제공된 판정 근거가 없습니다.'));
   if(a.regions>1)block.append(el('p','총 '+a.regions+'곳 중 대표 원인과 다르게 판정된 나머지 영역 '+a.other+'곳','muted'));
   if(a.css)block.append(el('code','현재 CSS  '+a.css));
   if(a.suggestion){const p=el('p');p.append(el('b','제안 '),a.suggestion);block.append(p)}
   if(key==='before' && r.previous){
     const n=r.oldRemaining;
     block.append(el('p','이전 제안 적용 후 '+num(n)+' px 남음'+(n>r.pixels?' · 차이 증가':''),n>r.pixels?'neg':'pos'));
   }
   analysis.append(block);
 }
 panel.append(analysis);
}
function openShot(key){
 $('zoom-shot').src=current[key];$('zoom-shot').alt=shots[key];
 $('zoom-controls').replaceChildren();
 for(const [id,name] of Object.entries(shots)){
   if(!current[id])continue;
   const btn=el('button',name);btn.setAttribute('aria-pressed',key===id);btn.onclick=()=>openShot(id);$('zoom-controls').append(btn);
 }
 if(!$('zoom').open)$('zoom').showModal();
}
$('close').onclick=()=>$('zoom').close();
$('project').onchange=$('filter').onchange=()=>filter();
window.addEventListener('hashchange',()=>{const r=getCase();if(r)pickScope(r.split,r)});
const narrow=matchMedia('(max-width: 720px)');
narrow.addEventListener('change',stats);
pickScope(split,getCase());
</script>
</html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    generate(args.manifest, args.output)

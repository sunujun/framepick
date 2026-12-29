"""Local HTML view of a verified keyboard benchmark. All links are explicit."""
from collections import Counter
from html import escape
from math import ceil
import re

from evaluation.split_report import MEASURES, metric, status
from evaluation.verify_split import KEYBOARD_WORK as WORK, ROOT, read, verify

GROUPS = {"ae":"키보드와 포커스","af":"모바일 메뉴","ag":"대화상자와 패널"}
METHODS = ("previous","agent")


def pct(n,d):
    return f"{100*n/d:.1f}%" if d else "—"


def make(report, reference, *, comparison=''):
    key=report["id"]
    rows=report["cases"]
    summary=report["summary"]
    memory=report.get("memory",False)
    group_names=dict(zip(("ah","ai","aj"),GROUPS.values())) if memory else GROUPS
    report_title="첫 탐색 이력을 활용한 자동 복구" if memory else "키보드 탐색과 미판정 복구"
    body=("두 방식 모두 첫 시도에서 판정이 불확실할 때 최대 한 번 다시 검사합니다. "
          "개선본은 첫 화면과 조작 이력에서 실패한 지점을 찾아 다음 경로를 선택합니다."
          if memory else "기존 방식에서도 Playwright가 동작을 확인하고 AI가 의미를 판단합니다. 이번에 키보드 탐색, 미판정 복구, 회귀 테스트의 요소 식별 방법을 바꿨습니다.")
    if report.get("scoped"):
        group_names={"ak":"키보드와 포커스","al":"모바일 메뉴","am":"대화상자와 탐색 패널"}
        report_title="소속 영역으로 목적지 찾기"
        body=("첫 탐색 이력을 활용하는 기존 방식과 소속 영역·상위 요소까지 확인하는 방식을 비교했습니다. "
              "각 사례에서 두 방식의 조작 화면과 테스트 파일을 전환할 수 있습니다.")
    if report.get("compiled"):
        group_names={"an":"키보드와 포커스","ao":"모바일 메뉴","ap":"대화상자와 탐색 패널"}
        report_title="검사 목적을 검증 조건으로 바꾸기"
        body=("두 방식 모두 같은 화면에서 조작할 요소를 찾습니다. 개선 방식은 조작 순서와 기대 상태를 "
              "먼저 구분하고 실행한 조작이 맞을 때만 결과를 판정합니다. 조건을 추출할 수 없는 문장은 기존 탐색으로 확인합니다.")
    groups={r["id"]:ref["group"] for r,ref in zip(rows,reference,strict=True)}
    url=f"http://127.0.0.1:4699/journeys.html?run={key}&amp;case="
    def link(row,text):
        return f'<a href="{url}{row["id"]}">{escape(text)} ↗</a>'
    def changed(row):
        return row["previous"]["defect"] is None and row["agent"]["defect"] is not None
    gains=sum(changed(row) for row in rows)
    losses=sum(row["previous"]["defect"] is not None and row["agent"]["defect"] is None for row in rows)
    unresolved=[r for r in rows if r["agent"]["defect"] is None]
    missed=sum(r["truth"] for r in unresolved)
    retried=[r for r in rows if r["agent"].get("retries")]
    recovered=sum(r["agent"]["defect"] is not None for r in retried)
    first_pass=sum(changed(r) and not r["agent"].get("retries") for r in rows)
    n=len(rows)//2
    measures=list(MEASURES)
    if memory:
        measures[4:4]=[
            ("자동 복구 성공률","recovery_rate",("recovery_successes","retry_count")),
            ("첫 미판정 중 복구","recovery_yield",("recovery_successes","first_unresolved")),
        ]
    summary_rows="".join(metric(*m,summary) for m in measures)
    dev=bool(report.get("recheck"))
    caption="개발용 재검사" if dev else "독립 평가"
    intro=("첫 평가 결과를 검토한 뒤 수정한 버전입니다. 첫 평가에서 측정한 기존 방식의 결과는 그대로 사용하고, "
           "수정한 방식만 같은 사례에서 새로 실행했습니다. 새 프로젝트에 대한 독립 평가와 구분해 읽어 주세요."
           if dev else "처음 검사한 공개 프로젝트의 수정 직전과 직후를 비교했습니다. 각 버전에 같은 목표를 입력하고, "
           "자동으로 생성된 테스트를 두 버전에서 실행했습니다.")
    other=('<a href="report.html">독립 평가 보기 ↗</a>' if dev else
           '<a href="development.html">개발용 재검사 보기 ↗</a>' if (WORK/"development.html").is_file() else "")
    if memory:
        other='<a href="#recoveries">복구 경로별 결과 ↓</a>'
        if dev:
            other+=' <a href="report.html">독립 평가 보기 ↗</a>'
    heading=f"{caption} · {n}개 프로젝트"
    best=next((r for r in rows if r.get("regression",{}).get("verified") and changed(r)),
              next((r for r in rows if r.get("regression",{}).get("verified")),rows[0]))
    breakdown=""
    if memory:
        def recovered_ok(r):
            return bool(r["agent"].get("retries")) and r["agent"]["reached"] and r["agent"]["defect"] is r["truth"]
        best=next((r for r in retried if recovered_ok(r) and r.get("regression",{}).get("verified")),
                  next((r for r in retried if recovered_ok(r)),next(iter(retried),best)))
        recovered=sum(recovered_ok(r) for r in retried)
        labels={"settle":"관측 시간 연장","loading":"로딩 후 재확인","focus":"포커스 대상 재확인",
                "transition":"전환 후 재관찰","dismiss":"닫기 버튼 재탐색","keep":"열린 영역 유지",
                "rebind":"열기 버튼 재선택","branch":"실패한 경로 제외","overlay":"겹친 창 확인","notice":"첫 방문 안내 확인","literal":"이름과 포커스 대조","reveal":"열기 전후 대조"}
        detail=[]
        for mode,name in labels.items():
            subset=[r for r in retried if r["agent"]["retries"][0]["mode"]==mode]
            if not subset:continue
            demo=next((r for r in subset if recovered_ok(r)),subset[0])
            count=sum(recovered_ok(r) for r in subset)
            detail.append(f'<tr><th>{name}</th><td>{count} / {len(subset)}</td><td>{link(demo,"첫 시도 비교")}</td></tr>')
        breakdown=('<section id="recoveries"><h2>복구 경로별 결과</h2>'
                   '<p>기준 경로와 최종 판정이 모두 맞을 때만 복구에 성공한 것으로 계산했습니다. 자동 복구 성공률은 재시도한 건을, 첫 미판정 중 복구 비율은 재시도하지 않은 미판정까지 분모에 넣었습니다. 기준 경로에서 벗어난 첫 판정도 미판정에 포함했습니다.</p>'
                   '<table><thead><tr><th>복구 방법</th><th>성공 / 시도</th><th>사례</th></tr></thead><tbody>'
                   +''.join(detail)+'</tbody></table><p>각 사례의 연속 탐색 경로에서 첫 시도와 재시도를 전환할 수 있습니다.</p></section>')
    if report.get("scoped"):
        def success(row,key):
            return row.get(key,{}).get("verified") is True
        best=next((r for r in rows if success(r,"regression") and not success(r,"previous_regression")),
                  next((r for r in rows if success(r,"regression")),best))
        other+='<a href="#paired">회귀 테스트 대조 ↓</a>'
    categories=[]
    for code,name in group_names.items():
        subset=[r for r in rows if groups[r["id"]]==code]
        total=len(subset)//2
        def ratio(fn,d):
            return " → ".join(f"{sum(bool(fn(r,m)) for r in subset)}/{d}" for m in METHODS)
        detected=ratio(lambda r,m:r["truth"] and r[m]["defect"] is True,total)
        false=ratio(lambda r,m:not r["truth"] and r[m]["raw"] is True,total)
        unknown=ratio(lambda r,m:r[m]["defect"] is None,len(subset))
        categories.append(f"<tr><th>{name}</th><td>{detected}</td><td>{false}</td><td>{unknown}</td></tr>")
    slow=[]
    for m,title in zip(METHODS,("기존","개선")):
        ordered=sorted(rows,key=lambda r:r[m]["ms"])
        longest=ordered[-1]
        p95=ordered[ceil(.95*len(rows))-1][m]["ms"]
        slow.append(f'<div class="slow"><b>{title} · 재시도 {summary[m]["retry_count"]}회</b>'
                    f'<p>95백분위 {p95/1000:.2f}초 · 최장 {longest[m]["ms"]/1000:.2f}초</p>'
                    +link(longest,longest["project"])+'</div>')
    links=[]
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        if not re.fullmatch(r"https://github.com/[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+/commit/[a-f0-9]{40}",a["source"]):
            raise ValueError("Invalid source")
        checks=[]
        flags={groups[a["id"]]}
        for r in (a,b):
            if changed(r):flags.add("resolved")
            if r["agent"].get("retries"):flags.add("retry")
            if memory and recovered_ok(r):flags.add("recovered")
            if r["agent"]["defect"] is None:flags.add("unknown")
            if not r["truth"] and r["agent"].get("raw") is True:flags.add("fp")
            if r["truth"] and r["agent"]["defect"] is not True:flags.add("miss")
            test=r.get("regression")
            replay=""
            if test:
                replay="재현 성공" if test["verified"] else "재현 실패"
                flags.add("ok" if test["verified"] else "failed")
            if report.get("scoped") and (test or r.get("previous_regression")):
                def marker(meta):
                    if not meta:return "미생성"
                    return "성공" if meta["verified"] else "실패"
                replay="재현 "+marker(r.get("previous_regression"))+" → "+marker(test)
            build="수정 전" if r["truth"] else "수정 후"
            label=f'{status(r,"previous")} → {status(r,"agent")}'
            duration=" → ".join(f'{r[m]["ms"]/1000:.2f}초' for m in METHODS)
            checks.append(f'<div class="check"><b>{build}</b>{link(r,label)}<span>{duration}</span><small>{replay}</small></div>')
        links.append(f'''<article data-flags="{' '.join(sorted(flags))}"><div class="bar">
        <h3>{escape(a["project"])}</h3><a href="{escape(a["source"])}" rel="noreferrer">수정 커밋 ↗</a></div>
        <p>{group_names[groups[a["id"]]]} · {escape(a["title"])}</p>{''.join(checks)}</article>''')
    buttons="".join(f'<button data-select="{k}" aria-pressed="{str(k=="all").lower()}">{name}</button>'
                    for k,name in {"all":"전체",**group_names,**({"recovered":"복구 성공"} if memory else {}),"resolved":"미판정 해소","retry":"자동 재시도","unknown":"미판정 남음",
                                    "miss":"놓친 결함","fp":"오탐","ok":"재현 성공","failed":"재현 실패"}.items())
    reasons=Counter("경로 불일치" if r["agent"]["finished"] and not r["agent"]["reached"] else
                    "근거 부족" if r["agent"]["reached"] else
                    {"incomplete":"경로 미완료","uncertain":"목적 불확실","target":"대상 불일치",
                     "operation":"조작 불일치","unavailable":"검증 불가"}.get(r["agent"]["review"]["status"],"기타")
                    for r in unresolved)
    reason_text=" · ".join(f"{k} {n}건" for k,n in reasons.most_common())
    return f'''<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">
<title>Framepick · 실제 결함 {n}건 비교</title><style>{STYLE}</style><main>
<header><b>FRAMEPICK　/　{heading}</b>
<h1>{report_title}</h1>
<p>{intro}</p>
<nav>{link(best,"검사 화면 보기")} <a href="{escape(report["mlflow"])}">MLflow ↗</a><a href="#cases">프로젝트별 결과 ↓</a>{other}</nav></header>
<section><h2>전체 {len(rows)}건</h2>
<p>{body}</p>
<table><thead><tr><th>항목</th><th>기존</th><th>개선</th><th>변화</th></tr></thead><tbody>{summary_rows}</tbody></table>
<p>기존 미판정 중 {gains}건을 판정했고, 새로 미판정이 된 사례는 {losses}건입니다. 남은 미판정 중 실제 결함은 {missed}건, 정상은 {len(unresolved)-missed}건입니다.</p>
<p>기존 미판정 중 {first_pass}건은 첫 시도에 판정했습니다. 개선 방식에서 자동 재시도한 {len(retried)}건 중 {"기준 경로와 정답이 일치한" if memory else "최종 판정까지 이어진"} 사례는 {recovered}건입니다.</p>
<div class="reasons">{reason_text}</div></section>
{comparison}
{breakdown}
<section><h2>유형별 진단</h2><p>수정 전후를 한 쌍으로 묶었습니다. 각 칸은 기존 방식에서 개선 방식으로 바뀐 건수입니다.</p>
<table><thead><tr><th>유형</th><th>탐지</th><th>오탐</th><th>미판정</th></tr></thead><tbody>{''.join(categories)}</tbody></table>
<div class="timings">{''.join(slow)}</div>
<details><summary>측정 기준과 한계</summary>
<p>모든 결함을 분모로 탐지율을, 모든 수정본을 분모로 오탐률을 계산했습니다. 기준 조작 경로와 다르면 미판정으로 처리하며 이때 정상 사례에 나온 경고는 오탐에도 포함합니다.</p>
<p>회귀 테스트는 실제 결함의 기준 경로에서 수정 전 실패하고 수정 후 통과한 경우만 성공입니다. 실행 오류도 분모에 포함했습니다.</p>
<p>평균 검증 시간에는 방식별 로컬 Qwen3-VL 4B 최초 로드 한 번과 탐색·판정이 포함됩니다. 개별 사례 시간과 95백분위는 모델 로드를 제외합니다. 재실행 포함 시간에는 생성과 두 버전 재생도 더했습니다. 기준 검사와 MLflow 기록 시간은 제외했습니다.</p>
<p>로컬 Chromium에서 기존 방식부터 각 1회 실행했습니다. 외부 연결을 차단하고 정적 화면의 동작을 확인했습니다. 로그인·결제·서버 연동 문제는 평가에 포함하지 않았습니다.</p></details></section>
<section id="cases"><h2>프로젝트별 결과</h2><p>판정과 시간은 기존 → 개선 순입니다. 판정 링크를 누르면 해당 화면이 열립니다.</p>
<label>프로젝트 검색<input type="search" placeholder="프로젝트 이름이나 검사 내용"></label>
<div class="filters">{buttons}</div><div id="count" aria-live="polite">전체 {n}개 프로젝트</div>
{''.join(links)}</section><footer>실험 {escape(key)} · 모델과 코드, 입력 파일의 해시는 MLflow에 기록했습니다.</footer>
</main><script>{SCRIPT}</script></html>'''


STYLE="""
*{box-sizing:border-box}body{margin:0;background:#f5f6fa;color:#202332;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;word-break:keep-all;overflow-wrap:anywhere}
main{max-width:940px;margin:auto;padding:42px 24px}header{margin-bottom:30px}h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,4vw,37px);letter-spacing:-.055em}h2{font-size:22px;letter-spacing:-.04em}h3{font-size:17px}
header b,a,summary{color:#5340b0}a{font-weight:600;text-decoration:none}a:hover,summary:hover{text-decoration:underline}summary,button{cursor:pointer}
p,footer,span,small,#count{color:#5d6376}p{margin:5px 0 16px}header p{max-width:740px}
nav,.bar,.filters{display:flex;gap:8px 20px;align-items:center;flex-wrap:wrap}.bar{justify-content:space-between}.bar a,footer,#count{font-size:13px}
section{background:white;border:1px solid #dfe1ec;border-radius:14px;padding:26px;margin:18px 0}
table{width:100%;border-collapse:collapse;table-layout:fixed;margin:16px 0}
th,td{font-size:14px;text-align:right;font-weight:500;padding:10px 6px;border-bottom:1px solid #e6e7ee}
th:first-child{text-align:left;width:33%}thead th{color:#666b7b}tbody td:nth-child(3){background:#f6f5ff;color:#473497;font-weight:650}
td,span{font-variant-numeric:tabular-nums}small{display:block;font-size:12px;font-weight:400}
.better{color:#007455}.worse{color:#ab3931}.reasons{font-size:13px;color:#625776}
.timings{display:flex;gap:14px;margin:16px 0}.slow{flex:1;background:#f6f7fa;padding:14px;border-radius:9px;font-size:14px}.slow p{margin-bottom:4px}
article{padding:18px 0;border-top:1px solid #e4e6ef}article p{font-size:14px;margin:2px 0 10px}
.check{display:grid;gap:8px;grid-template-columns:65px 1.35fr 1fr .55fr;align-items:center;font-size:14px;padding:5px 0}
#cases label{font-size:13px;color:#575c70}input{width:100%;display:block;font:inherit;font-size:16px;border-radius:7px;padding:8px 11px;border:1px solid #d8dbe6;margin:5px 0 12px}
.filters{gap:6px}button{font:inherit;font-size:13px;background:#f3f4f7;border:1px solid transparent;color:#525766;border-radius:7px;padding:5px 10px}
button[aria-pressed=true]{color:white;background:#483992}button:disabled{opacity:.45;cursor:default}#count{margin:15px 0 5px}
@media(max-width:640px){main{padding:20px 9px}section{padding:14px}h2{font-size:19px}body{font-size:14px}
th,td{font-size:12px;padding:7px 2px}small{font-size:11px}th:first-child{width:29%}.timings{display:block}.slow{margin:6px 0}
.check{grid-template-columns:48px 1fr auto;font-size:12px;gap:2px 7px}.check small{grid-column:2/4}nav{gap:6px 13px}}
"""

SCRIPT="""
const search=document.querySelector('input'), buttons=[...document.querySelectorAll('button')], projects=[...document.querySelectorAll('article')];
let key='all';
const matches=(article,filter)=>filter==='all'||article.dataset.flags.split(' ').includes(filter);
function update(){
 const query=search.value.toLowerCase().trim();
 let count=0;
 for(const article of projects){
   article.hidden=!(matches(article,key)&&article.textContent.toLowerCase().includes(query));
   if(!article.hidden)count++;
 }
 for(const b of buttons)b.setAttribute('aria-pressed',b.dataset.select===key);
 document.querySelector('#count').textContent=count+' / '+projects.length+'개 프로젝트';
}
for(const b of buttons){
 b.disabled=!projects.some(a=>matches(a,b.dataset.select));
 b.onclick=()=>{key=b.dataset.select;update()};
}
search.oninput=update;
update();
"""


def main():
    original=(WORK/"id").read_text().strip()
    for index,name in (("id-dev","development.html"),("id","report.html")):
        if not (WORK/index).is_file():continue
        key=(WORK/index).read_text().strip()
        report=read(ROOT/".local/journeys"/key/"report.json")
        if index=="id-dev" and report.get("recheck")!=[original]:continue
        verify(key)
        (WORK/name).write_text(make(report,read(WORK/"reference.json")),encoding="utf-8")


if __name__=="__main__":
    main()

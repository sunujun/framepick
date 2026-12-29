"""Generate an offline comparison from audited, local runs, with links back to the frames."""
from html import escape
from evaluation.verify_split import WORK, ROOT, read, verify

MEASURES = (
    ("미판정률", "unresolved_rate", ("unresolved", "count")),
    ("결함 탐지율", "recall", ("tp", "positives")),
    ("오탐률", "fpr", ("fp", "negatives")),
    ("회귀 테스트 재현 성공률", "reproduction_rate", ("verified", "generated")),
    ("평균 검증 시간", "mean_ms", None),
    ("검증 시간 합계", "total_ms", None),
    ("테스트 생성·재실행 포함", "end_to_end_ms", None),
    ("모델 호출", "model_calls", None),
    ("모델을 호출하지 않은 검사", "browser_only", None),
)


def metric(label, field, fraction, stats):
    def number(value):
        if value is None:
            return "산출 불가"
        if fraction:
            return f"{value:g}%"
        if field.endswith("_ms"):
            return f"{value/1000:.2f}초"
        return f"{value}회" if field == "model_calls" else f"{value}건"

    def cell(data):
        counts = f'<small>{data[fraction[0]]} / {data[fraction[1]]}</small>' if fraction else ""
        return f"<td>{number(data[field])}{counts}</td>"

    a, b = stats["previous"], stats["agent"]
    left, right = a[field], b[field]
    delta, color = "—", ""
    if left is not None and right is not None:
        if fraction and a.get(fraction[1]) and b.get(fraction[1]):
            # Compare the ratios before rounding either displayed percentage.
            diff=round(100*(b[fraction[0]]/b[fraction[1]]-a[fraction[0]]/a[fraction[1]]),2)
        else:
            diff = round(right-left, 2)
        if diff:
            good = diff > 0 if field in ("recall", "reproduction_rate", "browser_only", "recovery_rate", "recovery_yield") else diff < 0
            color = "better" if good else "worse"
            if fraction:
                delta = f"{diff:+g}%p"
            elif field.endswith("_ms"):
                delta = f"{100*diff/left:+.1f}%" if left else "—"
            else:
                delta = f"{diff:+g}"
        else:
            delta = "동일"
    return f'<tr><th scope="row">{label}</th>{cell(a)}{cell(b)}<td class="{color}">{delta}</td></tr>'


def status(row, method):
    data = row[method]
    if data["defect"] is None:
        return "미판정·경고" if data["raw"] else "미판정"
    if data["defect"]:
        return "탐지" if row["truth"] else "오탐"
    return "놓침" if row["truth"] else "정상"


def section(source, title, note, expanded=False):
    key = (WORK/source).read_text().strip()
    audit = verify(key)
    report = read(ROOT/".local/journeys"/key/"report.json")
    href = "http://127.0.0.1:4699/journeys.html?run="+key+"&amp;case="
    rows = report["cases"]
    names = list(dict.fromkeys(r["project"] for r in rows))
    table = "".join(metric(*m, audit["summary"]) for m in MEASURES)
    unresolved = [row for row in rows if row["agent"]["defect"] is None]
    skipped_good = sum(not row["truth"] for row in unresolved)
    skipped_bad = len(unresolved) - skipped_good
    direct = sum(r["agent"]["model_calls"] == 0 and r["agent"]["defect"] is not None for r in rows)
    scenarios = []
    for name in names:
        cases = [r for r in rows if r["project"] == name]
        links = []
        for r in cases:
            truth = "결함" if r["truth"] else "정상"
            version = "수정 전" if r["build"] == "before" else "수정 후"
            badge = " · 재현 확인" if (r.get("regression") or {}).get("verified") else ""
            links.append(f'''<a class="case" href="{href}{r["id"]}">
            <span>{version} · {truth}</span><span>{escape(r["title"])}</span>
            <span>{status(r,"previous")} → {status(r,"agent")}{badge} ↗</span></a>''')
        scenarios.append(f'<h3>{escape(name)}</h3>'+''.join(links))
    chosen = next((r["id"] for r in rows if (r.get("regression") or {}).get("verified")),"001")
    return f'''<section><div class="bar"><h2>{escape(title)}</h2><b>{len(names)}개 프로젝트 · {len(rows)}건</b></div>
      <p>{escape(note)}</p><table><thead><tr><th>측정 항목</th><th>기존 재탐색</th><th>동작·의미 분리</th><th>변화</th></tr></thead>
      <tbody>{table}</tbody></table>
      <p class="detail">분리 방식의 미판정 {len(unresolved)}건 중 실제 결함은 {skipped_bad}건, 정상은 {skipped_good}건입니다.
      모델 호출 없이 판정한 검사는 {direct}건입니다.</p>
      <div class="bar links"><a href="{href}{chosen}">Framepick에서 단계별 화면 보기 ↗</a>
      <a href="{escape(report["mlflow"])}">MLflow 기록 ↗</a></div>
      <details {"open" if expanded else ""}><summary>프로젝트별 판정 비교</summary>{''.join(scenarios)}</details></section>'''


def main():
    final = section("id-final", "최종 버전 · 신규 프로젝트",
                    "개선 작업에 사용한 프로젝트와 겹치지 않는 별도 묶음입니다. 실제 수정 전후 버전에서 결함과 정상 동작을 각각 검사했습니다.", True)
    first = section("id", "첫 비교 · 신규 프로젝트",
                    "브라우저와 AI의 역할을 처음 분리한 결과입니다. 두 방식 모두 메뉴를 열어 놓고 실제 항목을 선택하지 않은 경우가 있었습니다.")
    second = section("id-fresh", "두 번째 비교 · 신규 프로젝트",
                     "키보드 이동에서 빠진 요소, 다른 문서의 목적지, 게스트 진입 후 설정 열기에서 문제가 드러났습니다.")
    repeat = section("id-recheck", "최종 버전 · 두 번째 묶음 재검사",
                     "문제를 분석한 뒤 같은 과제에서 기존 방식과 개선 방식을 다시 실행했습니다. 최종 신규 평가와 구분해서 보세요.")
    html = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>Framepick · 브라우저와 AI의 역할 분리</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f9;color:#20212c;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo",sans-serif;word-break:keep-all}
main{max-width:960px;margin:auto;padding:40px 20px}h1,h2,h3,p{margin:0}h1{font-size:clamp(25px,4vw,36px);letter-spacing:-.055em}
h2{font-size:21px;letter-spacing:-.035em}h3{margin:14px 0 4px;font-size:14px}p,b,small{color:#5c6174}p{margin:5px 0 18px}
section{background:white;border:1px solid #dfe1ea;border-radius:14px;padding:25px;margin:18px 0}a,summary,.title{color:#523db2;font-weight:600;text-decoration:none;cursor:pointer}
a:hover,summary:hover{text-decoration:underline}.title{font-size:14px;margin-bottom:7px}b{font-size:13px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;table-layout:fixed}
th,td{padding:8px;text-align:right;border-bottom:1px solid #ececf1}th{font-size:14px;font-weight:500}th:first-child{text-align:left;width:34%}
thead{color:#555b70}tbody td:nth-child(3){background:#f6f5ff;font-weight:650;color:#473497}small{display:inline-block;margin-left:8px;font-size:12px;font-weight:400}
td:last-child{color:#656a7a}.better:last-child{color:#007455}.worse:last-child{color:#ac3f24}.bar,.case{display:flex;align-items:center;justify-content:space-between;gap:6px 15px;flex-wrap:wrap}
.detail{font-size:14px;margin:14px 0 0;color:#343743}.links{margin:14px 0}details{border-top:1px solid #e3e4ea;padding-top:12px}summary,.links{font-size:14px}.case{padding:6px 0;font-size:13px;border-bottom:1px solid #f0f1f5}
.case span:first-child{color:#626678}.case span:nth-child(2){flex:1;color:#262836;font-weight:500}
@media(max-width:680px){main{padding:20px 10px}section{padding:14px}small{display:block;margin:0;font-size:11px}th,td{font-size:12px;padding:7px 3px;overflow-wrap:anywhere}h2{font-size:18px}.case span:nth-child(2){min-width:58%}.case span:last-child{width:100%;text-align:right}.case{gap:3px 6px}p{font-size:13px}}
</style><main><div class="title">FRAMEPICK　/　로컬 검증 기록</div>
<h1>Playwright 동작 검증과 AI 의미 판단</h1>
<p>수정 전후의 실제 프로젝트를 같은 조건에서 열었습니다. 개발에 사용한 사례와 처음 보는 사례의 결과는 따로 표시했습니다.</p>'''
    html += final+first+second+repeat+'''<p>미판정에는 경로 불일치와 근거 부족이 포함됩니다. 경로가 달라도 정상 사례에 경고가 발생하면 오탐에 포함합니다.
회귀 테스트는 정해진 경로에서 알려진 결함을 재현하고 수정본에서 통과해야 성공입니다. 시간은 각 방식을 한 번씩 실행한 값으로, 평균에 모델 준비 시간을 포함합니다.</p></main></html>'''
    (WORK/"report.html").write_text(html,encoding="utf-8")


if __name__ == "__main__":
    main()

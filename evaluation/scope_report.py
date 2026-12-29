"""Generate a local report from verified primary data, including a matched-test view."""
import hashlib
import re
from html import escape
from evaluation.keyboard_report import make, pct
from evaluation.verify_split import ROOT, SCOPE_WORK, read, verify


def paired(report):
    rows=report['cases']
    both=[r for r in rows if r["truth"] and r.get("regression") and r.get("previous_regression")]
    a,b="previous_regression","regression"
    names={"red":"결함 확인","green":"통과","error":"실행 보류·오류"}
    def label(t):
        if not t:
            return "미생성"
        return ' → '.join(names[t[x]['status']] for x in ('before','after'))
    def count(key):
        return sum(r[key]["verified"] for r in both)
    def ratio(k):
        v=count(k)
        return f"{v}/{len(both)}건 ({pct(v,len(both))})" if both else "산출 불가"
    diffs=[]
    for r in rows:
        left,right=r.get(a),r.get(b)
        if label(left)==label(right) and (not left or left["verified"]==right["verified"]):
            continue
        url=f'http://127.0.0.1:4699/journeys.html?run={report["id"]}&amp;case={r["id"]}'
        version="결함 버전" if r["truth"] else "수정본"
        diffs.append(f'<tr><th><a href="{url}">{escape(r["project"])} ↗</a><small>{version}</small></th>'
                     f'<td>{label(left)}</td><td>{label(right)}</td></tr>')
    total=sum(row["truth"] for row in rows)
    table=('<table><thead><tr><th>생성한 화면</th><th>기존</th><th>개선</th></tr></thead><tbody>'+
           ''.join(diffs)+'</tbody></table>' if diffs else '<p>재생 결과가 달라진 사례가 없습니다.</p>')
    before,after=[report["summary"][k]["verified"] for k in ("previous","agent")]
    return f"""<section id="paired"><h2>같은 결함에서 생성한 테스트 비교</h2>
    <p>두 방식이 모두 테스트를 만든 실제 결함 {len(both)}건에서 재현 성공은 기존 {ratio(a)}, 개선 {ratio(b)}이었습니다.
    전체 결함 {total}건 중 테스트로 재현까지 확인한 결함은 {before}건에서 {after}건으로 바뀌었습니다.</p>
    <h3>생성 여부 또는 실행 결과가 달라진 사례</h3>
    <p>각 칸은 결함 버전과 수정본에서의 실행 결과입니다. 두 버전에서 모두 결함이 확인되면 재현 성공에서 제외합니다.</p>
    {table}<p>미생성은 해당 방식에서 테스트를 만들지 않은 경우입니다. 실행 보류·오류에는 대상을 하나로 특정할 수 없는 경우도 포함됩니다.</p>
    </section>"""


def followup(report):
    directory=SCOPE_WORK/"tab-replay"/report["id"]
    if not (directory/"mlflow").is_file():
        return ""
    url=(directory/"mlflow").read_text().strip()
    if not re.fullmatch("http://127[.]0[.]0[.]1:4807/#/experiments/[0-9]+/runs/[a-f0-9]{32}",url):
        raise ValueError("Invalid local run")
    results=read(directory/"results.json")
    items=[]
    for result in results:
        case,=[r for r in report["cases"] if r["id"]==result["id"]]
        if result["old_test"]!=case["regression"]["sha256"]:
            raise ValueError("Unexpected prior test")
        test=case["regression"]["file"]
        if hashlib.sha256((directory/test).read_bytes()).hexdigest()!=result["new_test"]:
            raise ValueError("Unexpected updated test")
        link="tab-replay/"+report["id"]+"/"+test
        passed=result["before"]["status"]=="red" and result["after"]["status"]=="green"
        status="수정 전 실패 · 수정 후 통과" if passed else "재현 보류"
        items.append(f'<p>{escape(case["project"])} · {status} · <a href="{link}" download>보완한 테스트 다운로드 ↓</a></p>')
    return (f'<section><h2>후속 확인 · 탭 목록</h2><p>독립 평가 이후에 비활성 탭도 방향키 이동 대상으로 확인하도록 수정했습니다. '
            f'적용 대상 {len(items)}건의 재실행은 위 결과에 합산하지 않았습니다. '
            f'<a href="{url}">별도 MLflow 기록 ↗</a></p>'+''.join(items)+'</section>')


def main():
    key=(SCOPE_WORK/"id").read_text().strip()
    if verify(key)["status"]!="complete":
        raise ValueError("Incomplete measurement")
    report=read(ROOT/".local/journeys"/key/"report.json")
    if not report.get("scoped") or report.get("recheck"):
        raise ValueError("Not the independent comparison")
    doc=make(report,read(SCOPE_WORK/"reference.json"),comparison=paired(report)+followup(report))
    (SCOPE_WORK/"report.html").write_text(doc,encoding="utf-8")


if __name__=="__main__":
    main()

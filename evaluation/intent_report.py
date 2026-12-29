"""Local paired report. Derive every count from the independently audited records."""
from html import escape
from evaluation.keyboard_report import make
from evaluation.scope_report import paired
from evaluation.verify_split import ROOT, INTENT_WORK as WORK, read, verify


def transitions(report):
    rows=report["cases"]
    def mark(row,key):
        d=row[key]
        if d["defect"] is None:
            return "미판정 · 경고" if d["raw"] else "미판정"
        if row["truth"]:
            return "탐지" if d["defect"] else "놓침"
        return "오탐" if d["defect"] else "정상"
    fp=[r for r in rows if not r["truth"] and r["previous"]["raw"] is True]
    corrected=sum(r["agent"]["defect"] is False for r in fp)
    held=sum(r["agent"]["defect"] is None and r["agent"]["raw"] is not True for r in fp)
    new=sum(not r["truth"] and r["previous"]["raw"] is not True and r["agent"]["raw"] is True for r in rows)
    applied=sum(bool(r["agent"].get("assertion")) for r in rows)
    table=[]
    for row in rows:
        a,b=mark(row,"previous"),mark(row,"agent")
        if a==b:continue
        url=f'http://127.0.0.1:4699/journeys.html?run={report["id"]}&amp;case={row["id"]}'
        title=escape(row["project"])
        condition=escape(row["agent"].get("assertion","기존 영역 탐색"))
        version="결함" if row["truth"] else "수정본"
        table.append(f'<tr><th><a href="{url}">{title} ↗</a><small>{version} · {condition}</small></th>'
                     f'<td>{a}</td><td>{b}</td></tr>')
    diff=('<table><thead><tr><th>프로젝트와 조건</th><th>기존</th><th>개선</th></tr></thead><tbody>'+
          ''.join(table)+'</tbody></table>') if table else "<p>판정이 바뀐 화면은 없습니다.</p>"
    return f"""<section><h2>판정이 바뀐 화면</h2>
    <p>전체 {len(rows)}건 중 {applied}건은 문장에서 추출한 조건으로 최종 검사를 진행했습니다.
    기존 오탐 {len(fp)}건 중 {corrected}건을 정상으로 확인했고 {held}건은 경고 없이 보류했습니다.
    기존 방식에서 없었던 오탐은 {new}건입니다.</p>{diff}</section>"""


def main():
    for name,out in (("id","report.html"),("id-dev","development.html")):
        if not (WORK/name).is_file():continue
        key=(WORK/name).read_text().strip()
        if verify(key)["status"]!="complete":
            raise ValueError("Incomplete measurement")
        report=read(ROOT/".local/journeys"/key/"report.json")
        if not report.get("compiled") or bool(report.get("recheck"))!=(name=="id-dev"):
            raise ValueError("Unexpected protocol")
        doc=make(report,read(WORK/"reference.json"),comparison=transitions(report)+paired(report))
        if name=="id" and (WORK/"id-dev").is_file():
            doc=doc.replace("</nav></header>",'<a href="development.html">개발용 재검사 ↗</a></nav></header>',1)
        (WORK/out).write_text(doc,encoding="utf-8")


if __name__=="__main__":
    main()

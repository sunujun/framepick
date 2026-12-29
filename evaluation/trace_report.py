"""Build local reports after independently auditing both arms against MLflow."""
from evaluation.keyboard_report import make
from evaluation.verify_split import TRACE_WORK, ROOT, read, verify


def main():
    original=(TRACE_WORK/"id").read_text().strip()
    reference=read(TRACE_WORK/"reference.json")
    reports={}
    for name,filename in (("id","report.html"),("id-dev","development.html")):
        if not (TRACE_WORK/name).exists():
            continue
        key=(TRACE_WORK/name).read_text().strip()
        report=read(ROOT/".local/journeys"/key/"report.json")
        if name=="id-dev" and report.get("recheck")!=[original]:
            continue
        if verify(key)["status"]!="complete" or not report.get("memory"):
            raise ValueError("Missing verified memory evaluation")
        reports[filename]=make(report,reference)
    if len(reports)>1:
        reports["report.html"]=reports["report.html"].replace(
            "</nav></header>",'<a href="development.html">개발용 재검사 보기 ↗</a></nav></header>',1)
    for name,html in reports.items():
        (TRACE_WORK/name).write_text(html,encoding="utf-8")


if __name__=="__main__":
    main()

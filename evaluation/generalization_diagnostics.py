"""Post-run analysis. Does not run inference or pass any data to the testing agents."""
from pathlib import Path
import json
from evaluation.generalization_benchmark import WORK, pin, inputs, base, assertion_intent
from path_memory import normalize_counts


def analyze(report):
    if pin()!=report["protocol"]:
        raise ValueError("The inputs, models or runners changed")
    rows=report["cases"]
    agents=("previous","agent")
    counts={}
    samples=list(inputs())
    if len(samples)!=len(rows):
        raise ValueError("Different sample count")
    for (r,spec,_,_), row in zip(samples,rows,strict=True):
        if r["version"]!=row["version"] or spec["goal"]!=row["goal"]:
            raise ValueError("Different goal or version")
        policy=assertion_intent.Policy.first(normalize_counts(spec["goal"]),set())
        counts[r["scenario"]]=bool(policy.assertion)
    pairs=list(zip(rows[::2],rows[1::2],strict=True))
    fields=("route","defect","raw","kind","target","reached")
    return dict(
        goals=len(counts), custom_assertions=sum(counts.values()),fallback=len(counts)-sum(counts.values()),
        builds=len(rows),
        identical={k:sum(t["agent"].get(k)==t["previous"].get(k) for t in rows) for k in fields},
        identical_all=sum(all(t["agent"].get(k)==t["previous"].get(k) for k in fields) for t in rows),
        **{m:dict(
            flagged_both=sum(a[m]["defect"] is True and b[m]["defect"] is True for a,b in pairs),
            detected_and_cleared=sum(a[m]["defect"] is True and b[m]["defect"] is False for a,b in pairs),
            off_route_normal_alarms=sum(not x["truth"] and not x[m]["reached"] and x[m]["raw"] is True for x in rows),
            interrupted=sum(bool(x[m].get("error")) for x in rows),
            retried_without_recovery=sum(bool(x[m].get("retries")) and x[m]["defect"] is not x["truth"] for x in rows),
            rerun_cases_ms=round(sum(x[m]["ms"] for x in rows if x[m].get("retries")),2),
            total_model_requests=sum(x[m]["model_calls"] for x in rows)) for m in agents})


if __name__=="__main__":
    key=(WORK/"id").read_text().strip()
    report=json.loads((base.DATA/"journeys"/key/"report.json").read_bytes())
    if report["status"]!="complete":
        raise ValueError("Incomplete")
    result=analyze(report)
    (WORK/"diagnostics.json").write_text(json.dumps(result,indent=2))
    print(result)

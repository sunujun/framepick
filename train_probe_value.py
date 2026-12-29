"""Estimate question utility from complete historical review batches.

All previously reviewed images in the chosen batches receive the same question,
including those for which the old policy never requested it. Fit to paired net
outcomes, without feeding labels, retry responses or site identifiers to inference.
"""
import csv
import hashlib
import json
from pathlib import Path
import statistics

import error_predictor
import focus_cost
import probe_value
import review_focus
import utility_policy

ARCHIVE = Path(__file__).with_name("evaluation") / "training" / "probe_outcomes.csv"
GROUPS = ("active", "panel", "page")


def extract(raw, root=Path(".local/comparisons")):
    records = []
    seen = set()
    reports = {}
    for line in raw.read_text().splitlines():
        item = json.loads(line)
        key = item["batch"]
        if key not in reports:
            report = json.loads((root / key / "report.json").read_text())
            assert report["status"] == "complete"
            reports[key] = report
        report = reports[key]
        row = next(r for r in report["models"][-1]["rows"] if r["id"] == item["id"])
        digest = next(s for s in report["samples"] if s["id"] == row["id"])["sha256"]
        assert digest == item["sha"] and digest not in seen
        seen.add(digest)
        # Reconstruct the same pre-question vote. Reapply v2 when only the old guard differs.
        x = {**row, **row.get("pre_guard_layer", {}), "focus_revision": 2,
             "predicted": row.get("pre_guard",row["pre_retry"]), "interior_box":row.get("interior_box")}
        x.pop("pre_retry")
        group = focus_cost.group(x)
        review_focus.guard(x)
        bucket = probe_value.kind(x)
        cue = item["cue"]
        after = review_focus.final_vote(x, "observed", cue)[0]
        reason = utility_policy.reason(x)
        records.append(dict(batch=list(reports).index(key)+1, sample=row["id"], group=group, bucket=bucket,
                            eligible=int(reason!="none" or bucket in ("missing_results","ambiguous_results","risky_page")),
                            skipped=int(item["skipped"]), before=int(x["predicted"]==row["label"]),
                            after=int(after==row["label"]), seconds=item["seconds"]))
    assert len(seen)==sum(bool(x["reviewer"] and x["first"]) for r in reports.values() for x in r["models"][-1]["rows"])
    ARCHIVE.parent.mkdir(exist_ok=True)
    with ARCHIVE.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def fit(rows):
    if len({(r['batch'], r['sample']) for r in rows}) != len(rows):
        raise ValueError("중복 관측")
    for r in rows:
        if (r["group"] not in GROUPS or not 0 < float(r["seconds"]) < 90
                or any(r[k] not in ('0','1') for k in ('eligible','before','after','skipped'))):
            raise ValueError("질문 결과 형식 오류")
    seconds = round(statistics.mean(float(r["seconds"]) for r in rows),6)
    threshold = seconds * error_predictor.load()[0]["min_gain_per_second"]
    gain, counts, forecast = {}, {}, {}
    for name in sorted({r["bucket"] for r in rows}):
        group = [r for r in rows if r["bucket"]==name]
        pos = sum(r["before"] < r["after"] for r in group)
        neg = sum(r["before"] > r["after"] for r in group)
        counts[name] = [len(group),pos,neg]
        # Ten neutral observations damp sparse cells. No second crop in production.
        gain[name] = 0. if name=="isolated" else round((pos-neg)/(len(group)+10),6)
    for name in GROUPS:
        group = [r for r in rows if r["group"]==name and r["bucket"]!="isolated"]
        ask = [gain[r["bucket"]] for r in group if int(r["eligible"]) and gain[r["bucket"]]>=threshold]
        forecast[name] = [round(x / max(1,len(group)),6) for x in (len(ask),sum(ask))]
    return dict(version=1, n=len(rows), skipped=sum(int(r["skipped"]) for r in rows),
                seconds=seconds, gain=gain, counts=counts, forecast=forecast)


def train():
    with ARCHIVE.open() as f:
        rows = list(csv.DictReader(f))
    out = fit(rows)
    out["source_sha256"] = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    return out


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract",type=Path)
    args=parser.parse_args()
    if args.extract:
        extract(args.extract)
    model = train()
    probe_value.WEIGHTS.write_text(json.dumps(model,indent=2,sort_keys=True)+"\n")
    print(model)

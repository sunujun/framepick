"""Read-only audit of the frozen local journey benchmark. No inference or MLflow SDK."""
import argparse
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "artifacts/journeys"
METHODS = ("agent", "single", "guided")
RUNNER = ("journeys.py", "journey_browser.py", "audit/journey.mjs", "qa_review.py",
          "qa_explore.py", "qa_jobs.py", "audit/qa.mjs", "audit/qa-probes.mjs",
          "audit/qa-discover.mjs", "evaluation/compare_journeys.py")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(paths):
    state = sha256()
    for path in paths:
        state.update(path.read_bytes())
    return state.hexdigest()


def references(report):
    protocol = report["protocol"]
    preflight = INPUT / ("independent.json" if report.get("independent") else "preflight.json")
    legacy = "independent" not in report
    frozen = INPUT/("v1" if legacy else "v2")
    root = frozen if "recheck" not in report and frozen.is_dir() else ROOT
    runner = RUNNER if legacy else (*RUNNER, "journey_intent.py")
    snapshot = INPUT/"snapshots"/protocol["runner_sha256"]
    if re.fullmatch("[a-f0-9]{64}",protocol["runner_sha256"]) and snapshot.is_dir():
        root = snapshot
    inputs = ([INPUT/"preflight.json", INPUT/"independent.json"] if report.get("recheck") else [preflight])
    refs = [row for path in inputs for row in json.loads(path.read_bytes())]
    tasks, manifests = {}, []
    for group in sorted({ref["group"] for ref in refs}):
        folder = (INPUT / group).resolve()
        check(INPUT in folder.parents, "Invalid group path")
        manifests.extend([folder / "cases.json", folder / "oracle.mjs"])
        for task in json.loads((folder / "cases.json").read_bytes()):
            check(len(task["versions"]) == 2 and len(task["steps"]) >= 2, task["id"])
            for build, version in zip(("before", "after"), task["versions"]):
                k = group, task["id"], version["version"]
                check(k not in tasks, f"Duplicate version: {k}")
                tasks[k] = task, build
    # Compare the configured model pin, without reading a multi-GB weights file during a run.
    pin = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"',
                    (ROOT / "model_config.py").read_text(), re.S)
    expected = dict(model="qwen4", seed=42, temperature=0, max_steps=6,
                    runner_sha256=digest(root / name for name in runner),
                    manifest_sha256=digest(sorted(manifests)), preflight_sha256=digest(inputs),
                    weights_sha256=pin[1] if pin else "")
    for name, value in expected.items():
        check(value != "" and protocol[name] == value, f"Protocol mismatch: {name}")
    result = []
    for i, ref in enumerate(refs, 1):
        task, build = tasks.pop((ref["group"], ref["id"], ref["version"]))
        check(type(ref["defect"]) is bool and ref["evidence"], f"Missing oracle for {i}")
        for step, sig in zip(task["steps"], ref["trace"], strict=True):
            if step["action"] == "press":
                check(sig == "key:" + step["value"], f"Reference key mismatch: {i}")
            else:
                check(step["action"] == "click" and len(json.loads(sig)) == 3, f"Bad click: {i}")
        row = {k: task[k] for k in ("title", "project", "goal", "source")}
        row.update(id=f"{i:03}", scenario=task["id"], version=ref["version"], build=build,
                   truth=ref["defect"], evidence=ref["evidence"])
        result.append((row, ref["trace"]))
    check(result and not tasks, "Incomplete preflight")
    return result


def audit_result(folder, sid, method, data, trace):
    label = f"{sid}/{method}"
    frames = data.get("steps", [])
    if method == "agent":
        exact = data["route"] == trace
        check(len(frames) == 1 + len(data["route"]), f"{label} missing frames")
        for i, frame in enumerate(frames):
            filename = f"{sid}-{i}.jpg"
            path = folder / filename
            check(frame["image"] == f"/api/journeys/{folder.name}/images/{filename}"
                  and not path.is_symlink() and digest([path]) == frame["sha256"], str(path))
    else:
        exact = method == "guided"  # Scripted by design. Single-click cannot finish a multi-step trace.
        if exact:
            check(data["raw"] is data["defect"], f"{label} guided verdict mismatch")
    check(data["reached"] is exact, f"{label} route mismatch")
    check(data["defect"] is None or (exact and type(data["defect"]) is bool), f"{label} verdict")
    return len(frames)


def percent(a, b):
    return round(100 * a / b, 2) if b else None


def metrics(rows, method, load):
    counts = Counter((r["truth"], r[method]["defect"]) for r in rows)
    pos = sum(r["truth"] for r in rows)
    n = len(rows)
    tp, fp = counts[True, True], counts[False, True]
    tn, missed = counts[False, False], counts[True, False]
    times = [r[method]["ms"] for r in rows]
    check(all(type(t) in (float, int) and math.isfinite(t) and t >= 0 for t in [load, *times]),
          f"{method} invalid time")
    total = round(load + sum(times), 2)
    return dict(count=n, reached=sum(r[method]["reached"] for r in rows),
                unresolved=n-tp-fp-tn-missed, positives=pos, negatives=n-pos,
                tp=tp, fp=fp, tn=tn, fn=pos-tp, recall=percent(tp, pos),
                fpr=percent(fp, n-pos) if fp+tn else None, evaluated_fpr=percent(fp, fp+tn),
                evaluated_recall=percent(tp, tp+missed), load_ms=load, total_ms=total,
                mean_ms=round(total/n, 2))


def mlflow(report, summary):
    track = report["tracking"]
    parent, children = track["parent_id"], track["children"]
    check(set(children) == set(METHODS) and len({parent, *children.values()}) == 4, "Run tree")
    combined = {}
    for method, run_id in [*children.items(), ("parent", parent)]:
        check(re.fullmatch("[0-9a-f]{32}", run_id), "Invalid run ID")
        conn = HTTPConnection("127.0.0.1", 4807, timeout=5)
        try:
            conn.request("GET", "/api/2.0/mlflow/runs/get?run_id=" + run_id)
            response = conn.getresponse()
            check(response.status == 200, f"MLflow {method} HTTP {response.status}")
            run = json.load(response)["run"]
        finally:
            conn.close()
        info = run["info"]
        check(info["run_id"] == run_id and info["experiment_id"] == str(track["experiment_id"])
              and info["status"] == "FINISHED" and info["lifecycle_stage"] == "active", method)
        fields = {k: {p["key"]: p["value"] for p in run["data"].get(k, [])}
                  for k in ("tags", "params", "metrics")}
        params = dict(report["protocol"], cases=len(report["cases"]),
                      time_unit="milliseconds", score_unit="percent")
        if method == "parent":
            tags = {"journey_child_" + k: v for k, v in children.items()}
            tags["journey_report_id"] = report["id"]
            expected = combined
        else:
            params["method"] = method
            tags = {"mlflow.parentRunId": parent}
            expected = {k: v for k, v in summary[method].items() if v is not None}
            combined.update({f"{method}.{k}": v for k, v in expected.items()})
        check(fields["metrics"] == expected, f"MLflow {method} metrics")
        check(all(fields["tags"].get(k) == v for k, v in tags.items()), f"MLflow {method} tags")
        check(fields["params"] == {k: str(v) for k, v in params.items()}, f"MLflow {method} params")
    return parent


def verify(key, partial=False):
    check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", key), "Invalid benchmark ID")
    folder = ROOT / ".local/journeys" / key
    report = json.loads((folder / "report.json").read_bytes())
    check(report["id"] == key and report["mode"] == "benchmark", "Report identity")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), f'Status: {report["status"]}')
    refs = references(report)
    baseline_ids = report.get("recheck") or ([report["reuse"]] if report.get("reuse") else [])
    if baseline_ids:
        paths = []
        for key_id in baseline_ids:
            check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}",key_id), "Baseline ID")
            paths.append(folder.parent/key_id/"report.json")
        check(digest(paths)==report["protocol"]["baseline_sha256"],"Baseline SHA")
        originals = [json.loads(path.read_bytes()) for path in paths]
        previous = [r for run in originals for r in run["cases"]]
        for new, old in zip(report["cases"],previous,strict=True):
            check((old["version"],old["scenario"])==(new["version"],new["scenario"]),"Baseline order")
            for method in ("guided","single"):
                if method in new:
                    check(new[method]==old[method],f"Baseline changed: {method}")
                    check(report["loads"][method]==round(sum(r["loads"][method] for r in originals),2),
                          "Baseline load time")
    rows, frames, summary, coverage = report["cases"], 0, {}, {}
    for row, (expected, trace) in zip(rows, refs, strict=True):
        check(type(row["truth"]) is bool and all(row[k] == v for k, v in expected.items()),
              f'Reference mismatch: {expected["id"]}')
    total = len(rows) * len(METHODS)
    check(report["total"] == total and 0 <= report["done"] <= total, "Invalid progress")
    if complete:
        check(report["done"] == total and set(report["summary"]) == set(METHODS), "Incomplete")
    for index, method in enumerate(METHODS):
        for i, (row, (_, trace)) in enumerate(zip(rows, refs)):
            check((method in row) == (index*len(rows)+i < report["done"]), "Missing result")
            if method in row:
                frames += audit_result(folder, row["id"], method, row[method], trace)
        if method in report["summary"]:
            values = metrics(rows, method, report["loads"][method])
            check(report["summary"][method] == values, f"Summary mismatch: {method}")
            summary[method] = values
            coverage[method] = percent(values["reached"], len(rows))
    parent = mlflow(report, summary) if complete else None
    return dict(id=key, status=report["status"], done=report["done"], total=total,
                references=len(refs), frames=frames, coverage_pct=coverage, summary=summary,
                verified_mlflow_parent=parent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true", help="Audit progress while running")
    parser.add_argument("--id", help="Defaults to artifacts/journeys/id")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.id or (INPUT / "id").read_text().strip(), args.partial), indent=2))
    except (OSError, ValueError, KeyError, TypeError, HTTPException) as exc:
        sys.exit(f"Journey audit failed: {exc}")

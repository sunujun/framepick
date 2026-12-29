"""Read-only discovery audit. Checks saved evidence, never executes generated tests.

python3 evaluation/verify_discovery.py [--partial] [RUN_ID]
"""
import argparse
import ast
import base64
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/discovery"
CASES = ROOT / "evaluation/discovery_cases"
METHODS = ("previous", "agent")
BUILDS = ("before", "after")
FILES = ("discovery.py", "audit/discovery.mjs", "journey_browser.py", "journeys.py",
         "journey_intent.py", "audit/journey.mjs", "audit/qa.mjs", "audit/guard.mjs",
         "qa_explore.py", "qa_review.py", "evaluation/discovery_reference.mjs",
         "evaluation/discovery_benchmark.py")
KEYS = ("Escape", "ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft", "Tab", "Shift+Tab", "Home", "End")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(paths):
    h = sha256()
    for p in paths:
        check(not p.is_symlink() and p.is_file(), f"Missing or linked file {p.name}")
        h.update(p.read_bytes())
    return h.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def references(protocol):
    pin = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"',
                    (ROOT / "model_config.py").read_text(), re.S)
    reference=WORK / "reference.json"
    groups="abc"
    if (WORK/"holdout.json").is_file() and digest([WORK/"holdout.json"])==protocol["reference_sha256"]:
        reference,groups=WORK/"holdout.json","de"
    manifest = [CASES / group / filename for group in groups for filename in ("cases.json", "oracle.mjs")]
    frozen=WORK/"frozen"/protocol["runner_sha256"]
    check(re.fullmatch("[a-f0-9]{64}",protocol["runner_sha256"]), "Runner pin")
    source=frozen if frozen.is_dir() else ROOT
    names=FILES if not (source / "audit/discovery-menu.mjs").is_file() else (*FILES,"audit/discovery-menu.mjs")
    expected = dict(model="qwen4", temperature=0, seed=42, max_steps=6,
                    weights_sha256=pin[1] if pin else "", runner_sha256=digest(source / f for f in names),
                    manifest_sha256=digest(manifest), reference_sha256=digest([reference]))
    for k, v in expected.items():
        check(v != "" and protocol.get(k) == v, f"Frozen protocol mismatch: {k}")
    check(protocol == expected, "Unexpected protocol parameters")
    refs = read(reference)
    tasks = {}
    for group in groups:
        for task in read(CASES / group / "cases.json"):
            check(len(task["versions"]) == 2 and len(task["steps"]) >= 2, task["id"])
            for build, version in zip(BUILDS, task["versions"]):
                identifier = group, task["id"], version["version"]
                check(identifier not in tasks, "Duplicate case version")
                tasks[identifier] = task, build
    result = []
    for index, ref in enumerate(refs, 1):
        task, build = tasks.pop((ref["group"], ref["id"], ref["version"]))
        check(build == ref["build"] and type(ref["defect"]) is bool and ref["evidence"],
              f"Oracle mismatch at {index}")
        for step, sig in zip(task["steps"], ref["trace"], strict=True):
            signature(sig)
            if step["action"] == "press":
                check(sig == "key:" + step["value"], f"Key mismatch at {index}")
            else:
                check(step["action"] == "click" and not sig.startswith("key:"), f"Click mismatch at {index}")
        fields = {name: task[name] for name in ("project", "title", "goal", "source")}
        fields.update(id=f"{index:03}", scenario=task["id"], build=build, version=ref["version"],
                      truth=ref["defect"], evidence=ref["evidence"])
        result.append((fields, ref["trace"], task))
    check(result and not tasks, "Incomplete reference coverage")
    return result


def signature(sig):
    if sig.startswith("key:"):
        check(sig[4:] in KEYS, "Unknown key")
    else:
        c = json.loads(sig)
        check(isinstance(c, list) and len(c) == 3 and type(c[2]) is int and 1 <= c[2] <= 650
              and all(isinstance(s, str) and 0 < len(s) <= 72 for s in c[:2]), "Invalid control")


def timing(value):
    check(type(value) in (int, float) and math.isfinite(value) and value >= 0, "Invalid duration")
    return value


def observation(row, method, trace, folder):
    d = row[method]
    label = f'{method} {row["id"]}'
    route = d["route"]
    check(isinstance(route, list) and len(route) <= 6, label + " route length")
    for sig in route:
        signature(sig)
    check(type(d["finished"]) is bool and type(d["raw"]) in (bool, type(None)), label + " raw")
    reached = d["finished"] and route == trace
    check(d["reached"] is reached and d["defect"] is (d["raw"] if reached else None),
          label + " route scoring")
    check(timing(d["ms"]) > 0, label + " duration")
    if d.get("error"):
        check(not route and not d["finished"] and d["raw"] is None and not d["steps"], label + " error")
        return 0
    check(len(d["steps"]) == len(route) + 1, label + " frame count")
    if method == "agent":
        check(len(d["stable"]) == len(route) and all(
            v is None or re.fullmatch("[a-f0-9]{64}", v) for v in d["stable"]), label + " stable IDs")
    for i, frame in enumerate(d["steps"]):
        filename = f'{row["id"]}-{i}.jpg'
        previous = method == "previous"
        path = (folder / "previous" if previous else folder) / filename
        url = filename if previous else f"/api/journeys/{folder.name}/images/{filename}"
        check(frame["image"] == url and path.stat().st_size and digest([path]) == frame["sha256"],
              label + " frame " + filename)
    return len(d["steps"])


def template(protocol):
    # Read the pinned generator's literal template without importing the app or executing JS.
    frozen=WORK/"frozen"/protocol["runner_sha256"]
    tree = ast.parse(((frozen if frozen.is_dir() else ROOT) / "discovery.py").read_text())
    node, = [s for s in tree.body if isinstance(s, ast.Assign)
             and any(getattr(t, "id", "") == "_TEMPLATE" for t in s.targets)]
    return ast.literal_eval(node.value)


def regression(row, task, paired, folder, js, complete):
    d = row.get("agent", {})
    test = row.get("regression")
    check((test is not None) == (d.get("raw") is True) == ("generation_ms" in row),
          f'Generation trigger {row["id"]}')
    if test is None:
        return []
    timing(row["generation_ms"])
    name = row["id"] + "-regression.mjs"
    path = folder / name
    check(test["file"] == name and test["sha256"] == digest([path]), f"Test checksum {name}")
    payload = dict(stable=d["stable"], width=task["width"], height=task["height"], route=d["route"],
                   rule=dict(kind=d["kind"], target=d["target"]))
    if d.get("resilient") and d.get("patience") is True:
        payload["patience"]=True
    b64 = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode()
    if d.get("scoped") and d.get("roving"):
        js=js.replace("audit/scoped.mjs","audit/roving.mjs")
    if d.get("memory") and d.get("retries"):
        js=js.replace("audit/resilient.mjs","audit/memory.mjs")
    check(d["finished"] and d["route"] and path.read_bytes() == js.replace("PAYLOAD", b64).encode(),
          f"Test payload or template {name}")
    for build in BUILDS:
        if build in test:
            replay = test[build]
            check(replay["status"] in ("red", "green", "error") and timing(replay["ms"]) > 0,
                  f"Replay {name} {build}")
    # Source and verified are saved only on the next checkpoint after the pair finishes.
    if complete or "source" in test or "verified" in test:
        verified = (row["build"] == "before" and d["reached"] and row["truth"] and not paired["truth"]
                    and test["before"]["status"] == "red" and test["after"]["status"] == "green")
        check(test["source"] == test[row["build"]] and test["verified"] is verified, f"Pair {name}")
    return [b in test for b in BUILDS]


def pct(a, b):
    return round(100 * a / b, 2) if b else None


def metrics(rows, method, load):
    n = len(rows)
    pos = sum(r["truth"] for r in rows)
    neg = n - pos
    counts = Counter((r["truth"], r[method]["defect"]) for r in rows)
    tp, fp, tn, missed = (
        counts[True, True], counts[False, True], counts[False, False], counts[True, False])
    alerts = [r for r in rows if r[method]["raw"] is True]
    off = [r for r in alerts if not r[method]["reached"]]
    bad = sum(not r["truth"] for r in off)
    reached = sum(r[method]["reached"] for r in rows)
    total = round(load + sum(r[method]["ms"] for r in rows), 2)
    tests = [r["regression"] for r in rows if method == "agent" and r.get("regression")]
    generation = round(sum(r.get("generation_ms", 0) for r in rows), 2) if method == "agent" else 0
    replay = round(sum(t["before"]["ms"] + t["after"]["ms"] for t in tests), 2)
    return dict(count=n, positives=pos, negatives=neg, reached=reached, coverage=pct(reached, n),
                unresolved=n-tp-fp-tn-missed, tp=tp, fp=fp+bad, tn=tn, fn=pos-tp,
                recall=pct(tp, pos), fpr=pct(fp+bad, neg), precision=pct(tp, len(alerts)),
                evaluated_fpr=pct(fp, fp+tn), evaluated_recall=pct(tp, tp+missed),
                alerts=len(alerts), off_route_alerts=len(off), off_route_fp=bad,
                load_ms=load, total_ms=total, mean_ms=round(total/n, 2),
                generated=len(tests), verified=sum(t["verified"] for t in tests),
                reproduced=sum(t["source"]["status"] == "red" for t in tests),
                generation_ms=generation, replay_ms=replay, end_to_end_ms=round(total+generation+replay, 2))


def tracking_digest(report, summary):
    """Reconstruct the redacted MLflow artifact digest, including all selected frame hashes."""
    cases = []
    for row in report["cases"]:
        item = {k: row[k] for k in ("id", "scenario", "version", "build", "truth", "project")}
        for m in METHODS:
            d = row[m]
            item[m] = dict(reached=d["reached"], defect=d["defect"], ms=d["ms"],
                           frame_count=len(d["steps"]), step_sha256=[s["sha256"] for s in d["steps"]])
        t = row.get("regression")
        item["regression"] = {k: t[k] for k in ("sha256", "verified", "source", *BUILDS)} if t else None
        cases.append(item)
    payload = dict(id=report["id"], cases=cases, protocol=report["protocol"], summary=summary)
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def mlflow(report, summary):
    tracking = report["tracking"]
    parent, children = tracking["parent_id"], tracking["children"]
    experiment = str(tracking["experiment_id"])
    check(experiment.isdecimal() and set(children) == set(METHODS)
          and len({parent, *children.values()}) == 3, "MLflow run tree")
    check(report["mlflow"] == f"http://127.0.0.1:4807/#/experiments/{experiment}/runs/{parent}",
          "MLflow link")
    combined = {}
    for method, run_id in [*children.items(), ("parent", parent)]:
        check(re.fullmatch("[a-f0-9]{32}", run_id), "Run ID")
        connection = HTTPConnection("127.0.0.1", 4807, timeout=5)
        try:
            connection.request("GET", "/api/2.0/mlflow/runs/get?run_id=" + run_id)
            response = connection.getresponse()
            check(response.status == 200, f"MLflow {method} HTTP {response.status}")
            run = json.load(response)["run"]
        finally:
            connection.close()
        info = run["info"]
        check(info["run_id"] == run_id and info["experiment_id"] == experiment and
              info["status"] == "FINISHED" and info["lifecycle_stage"] == "active",
              f"MLflow {method} status or experiment")
        data = {k: {p["key"]: p["value"] for p in run["data"].get(k, [])}
                for k in ("metrics", "params", "tags")}
        params = dict(report["protocol"], cases=len(report["cases"]), score_unit="percent",
                      time_unit="milliseconds")
        if method == "parent":
            expected = combined
            tags = {"discovery_child_" + k: v for k, v in children.items()}
            tags.update(discovery_report_id=report["id"], discovery_digest=tracking_digest(report, summary))
        else:
            params.update(method=method)
            tags = {"mlflow.parentRunId": parent}
            expected = {k: v for k, v in summary[method].items() if v is not None}
            combined.update({method + "." + k: v for k, v in expected.items()})
        check(data["params"] == {k: str(v) for k, v in params.items()}, f"MLflow {method} parameters")
        check(data["metrics"] == expected, f"MLflow {method} metrics")
        for k, v in tags.items():
            check(data["tags"].get(k) == v, f"MLflow {method} tag {k}")
    return parent


def verify(key, partial=False):
    check(re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{8}", key), "Invalid report ID")
    folder = ROOT / ".local/journeys" / key
    report = read(folder / "report.json")
    check(report["id"] == key and report["mode"] == "benchmark" and report["discovery"] is True,
          "Wrong report")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    refs = references(report["protocol"])
    rows = report["cases"]
    n = len(rows)
    frames = 0
    stages = []
    js = template(report["protocol"])
    if report.get("reuse"):
        check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}",report["reuse"]), "Invalid baseline ID")
        original = folder.parent/report["reuse"]/"report.json"
        check(digest([original])==report["baseline_sha256"],"Baseline hash")
        previous=read(original)
        for new,old in zip(rows,previous["cases"],strict=True):
            if "previous" in new:check(new["previous"]==old["previous"],"Baseline record changed")
        if "previous" in report["loads"]:
            check(report["loads"]["previous"]==previous["loads"]["previous"],"Baseline time changed")
    pairs = {(r["project"], r["scenario"], r["build"]): r for r in rows}
    check(len(pairs) == n, "Duplicate paired row")
    for row, (expected, trace, task) in zip(rows, refs, strict=True):
        check(type(row["truth"]) is bool and all(row[k] == v for k, v in expected.items()),
              f'Reference mismatch {expected["id"]}')
        for method in METHODS:
            if method in row:
                frames += observation(row, method, trace, folder)
        opposite = "before" if row["build"] == "after" else "after"
        peer = pairs[row["project"], row["scenario"], opposite]
        stages.extend(regression(row, task, peer, folder, js, complete))
    progress = [m in r for m in METHODS for r in rows]
    for method, load in report["loads"].items():
        check(method in METHODS and timing(load) > 0, "Invalid load")
    check(all(m in report["loads"] for m in METHODS if any(m in row for row in rows)), "Missing load")
    # A running snapshot may have just finished the methods but not added the replay phase yet.
    total = report["total"]
    check(total == 2*n + len(stages) or
          (not complete and total == 2*n and not any(stages)), "Invalid total")
    progress.extend(stages)
    done = report["done"]
    check(0 <= done <= total and progress == [i < done for i in range(len(progress))], "Invalid progress")
    if complete:
        check(done == len(progress), "Missing final observations")
        expected_files = {row["regression"]["file"] for row in rows if row.get("regression")}
        check({p.name for p in folder.glob("*-regression.mjs")} == expected_files,
              "Unexpected or missing regression file")
    summary = {}
    for method in METHODS:
        if all(method in row for row in rows) and (method == "previous" or complete):
            summary[method] = metrics(rows, method, report["loads"][method])
    if complete:
        check(set(report["summary"]) == set(METHODS), "Missing summary")
        for method in METHODS:
            actual, expected = report["summary"][method], summary[method]
            check(set(actual) == set(expected), f"Unexpected summary keys {method}")
            for field, value in expected.items():
                check(actual[field] == value, f"Metric mismatch: {method}.{field}")
    else:
        check(not report["summary"] and not report.get("tracking"), "Unexpected early summary")
    parent = mlflow(report, summary) if report.get("tracking") else None
    check(partial or parent, "MLflow not recorded")
    outcomes = Counter(row["regression"][build]["status"] for row in rows
                       for build in BUILDS if build in row.get("regression", {}))
    return dict(id=key, status=report["status"], done=done, total=total, frames=frames,
                generated=len(stages)//2, replays=sum(stages), cases=n, mlflow_parent=parent,
                replay_outcomes=dict(outcomes), summary=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?")
    parser.add_argument("--partial", action="store_true", help="Allow missing steps or pending MLflow")
    args = parser.parse_args()
    try:
        result = verify(args.id or (WORK / "id").read_text().strip(), args.partial)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, HTTPException, IndexError, TypeError, KeyError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

"""Read-only audit of two independent discovery runs with goal review and recovery.

python3 evaluation/verify_recovery.py [--partial] [RUN_ID]
"""
import argparse
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import re

if __package__:
    from . import verify_route_review as previous
else:
    import verify_route_review as previous

# Reuse the read-only audit primitives, never the benchmark runner, model or browser.
audit = previous.audit
ROOT, CASES = previous.ROOT, previous.CASES
WORK = ROOT / "artifacts/recovery"
METHODS, BUILDS = previous.METHODS, previous.BUILDS
FILES = (*previous.FILES, "recovery.py", "audit/recovery.mjs",
         "evaluation/recovery_benchmark.py", "package-lock.json")
GROUPS = "nop"
check, digest, read = audit.check, audit.digest, audit.read


def references(protocol):
    reference = WORK / "reference.json"
    groups=GROUPS
    for suffix in ("q","r","s","qr","qs","rs","qrs","t","u","tu"):
        path=WORK/("reference-"+suffix+".json")
        if path.exists() and digest([path])==protocol["reference_sha256"]:
            groups,reference=suffix,path
            break
    pin = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"',
                    (ROOT / "model_config.py").read_text(), re.S)
    check(re.fullmatch("[a-f0-9]{64}", protocol["runner_sha256"]), "Runner pin")
    frozen = WORK / "frozen" / protocol["runner_sha256"]
    source = frozen if frozen.is_dir() else ROOT
    manifest = [CASES / g / name for g in groups for name in ("cases.json", "oracle.mjs")]
    expected = dict(model="qwen4", temperature=0, seed=42, max_steps=6,
                    weights_sha256=pin[1] if pin else "", runner_sha256=digest(source / f for f in FILES),
                    manifest_sha256=digest(manifest), reference_sha256=digest([reference]))
    for k, v in expected.items():
        check(v != "" and protocol.get(k) == v, f"Frozen protocol mismatch: {k}")
    check(protocol == expected, "Unexpected protocol parameters")
    refs = read(reference)
    tasks = {}
    for group in groups:
        for task in read(CASES / group / "cases.json"):
            check(len(task["versions"]) == 2 and 1 <= len(task["steps"]) <= protocol["max_steps"], task["id"])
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
            audit.signature(sig)
            if step["action"] == "press":
                check(sig == "key:" + step["value"], f"Key mismatch at {index}")
            else:
                check(step["action"] == "click" and not sig.startswith("key:"), f"Click mismatch at {index}")
        fields = {name: task[name] for name in ("project", "title", "goal", "source")}
        fields.update(id=f"{index:03}", scenario=task["id"], build=build, version=ref["version"],
                      truth=ref["defect"], evidence=ref["evidence"])
        result.append((fields, ref["trace"], task))
    check(result and not tasks, "Incomplete reference coverage")
    return result, source


def observation(row, method, trace, folder):
    count = audit.observation(row, method, trace, folder)
    label = f"{method} {row['id']}"
    data = row[method]
    if not data.get("error"):
        check(len(data["stable"]) == len(data["route"]) and all(
            v is None or re.fullmatch("[a-f0-9]{64}", v) for v in data["stable"]), label + " stable IDs")
    if not data["finished"]:
        check(data["raw"] is None, label + " unfinished verdict")
    vote = data["review"]
    status = vote["status"]
    check(status in previous.REVIEWED and type(vote["original_alert"]) is bool, label + " review")
    check(isinstance(vote["reason"], str) and vote["reason"], label + " missing review reason")
    check(audit.timing(vote["ms"]) <= data["ms"], label + " review time")
    check(data["finished"] is (status == "aligned"), label + " review gate")
    if status == "aligned":
        check(vote["original_alert"] is (data["raw"] is True), label + " alert changed")
    if status == "incomplete":
        check(not vote["original_alert"], label + " incomplete alert")
    retries = data.get("retries", [])
    visual = data.get("visual", {})
    check(type(data.get("keyboard", False)) is bool, label + " keyboard flag")
    check(isinstance(retries, list) and len(retries) <= 1, label + " retry list")
    for attempt in retries:
        check(attempt["status"] in {"target", "operation", "uncertain", "incomplete"}
              and isinstance(attempt["labels"], list), label + " invalid retry")
    check(isinstance(visual, dict), label + " visual evidence")
    if method == "previous":
        check(not retries and not data.get("keyboard") and not visual,
              label + " recovery-only fields in baseline")
    elif not data.get("error"):
        check(data.get("recovery") is True, label + " recovery flag")
        if data["keyboard"]:
            check(all(sig in {"key:Tab","key:Shift+Tab"} for sig in data["route"]),
                  label + " unexpected keyboard action")
            for attempt in retries:
                check(attempt["status"] in {"target","uncertain"} and
                      all(k in {"Tab","Shift+Tab"} for k in attempt["labels"]),
                      label + " invalid keyboard-only retry")
    return count


def metrics(rows, method, load):
    # Each run has its own review votes, screenshot captures and independently generated tests.
    views = [previous.regression_view(r, method) for r in rows]
    stats = previous.metrics(views, "agent", load)
    observations = [v["agent"] for v in views]
    stats.update(
        unresolved_rate=audit.pct(stats["unresolved"], stats["count"]),
        retry_count=sum(len(d.get("retries", [])) for d in observations),
        keyboard_count=sum(bool(d.get("keyboard")) for d in observations),
        cross_checked=sum(d.get("visual", {}).get("status") == "confirmed" for d in observations),
    )
    return stats


def sanitized(report, summary):
    payload = previous.sanitized(report, summary)
    for item, row in zip(payload["cases"], report["cases"], strict=True):
        vote = row["previous"]["review"]
        item["previous_review"] = {k: vote[k] for k in ("status", "ms", "original_alert")}
        if "memory_sha256" in report["protocol"]:
            item.pop("project")
            for method in METHODS:
                retry=row[method].get("retries",[])
                item[method]["retried"]=bool(retry)
                if (method=="agent" or "scope_sha256" in report["protocol"]) and retry:
                    item[method]["strategy"]=retry[0]["mode"]
                    item[method]["initial_sha256"]=[s["sha256"] for s in retry[0]["steps"]]
    return payload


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
            payload = sanitized(report, summary)
            previous.check_export(info, payload)
            expected_digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            tags.update(discovery_report_id=report["id"], discovery_digest=expected_digest)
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
    check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", key), "Invalid report ID")
    folder = ROOT / ".local/journeys" / key
    check(not folder.is_symlink() and not (folder / "previous").is_symlink(), "Linked evidence folder")
    report = read(folder / "report.json")
    check(report["id"] == key and report["mode"] == "benchmark" and report["discovery"] is True
          and report["purpose"] is True and report["recovery"] is True and "reuse" not in report, "Wrong report or reused baseline")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    refs, source = references(report["protocol"])
    template = previous.template(source)
    check("audit/discovery.mjs" in template, "Unexpected regression template")
    scripts = dict(previous=template, agent=template.replace("audit/discovery.mjs", "audit/recovery.mjs"))
    rows = report["cases"]
    n = len(rows)
    pairs = {(r["project"], r["scenario"], r["build"]): r for r in rows}
    check(len(pairs) == n, "Duplicate paired row")
    for row, (expected, _, _) in zip(rows, refs, strict=True):
        check(type(row["truth"]) is bool and all(row[k] == v for k, v in expected.items()),
              f'Reference mismatch {expected["id"]}')
    for method, load in report["loads"].items():
        check(method in METHODS and audit.timing(load) > 0, "Invalid load")
    progress, stages = [], []
    frames, replays = {}, {}
    for method in METHODS:
        directory = folder / "previous" if method == "previous" else folder
        frames[method] = 0
        outcomes = Counter()
        generated = set()
        for row, (_, trace, task) in zip(rows, refs, strict=True):
            progress.append(method in row)
            if method in row:
                check(method in report["loads"], f"Missing load: {method}")
                frames[method] += observation(row, method, trace, folder)
            view = previous.regression_view(row, method)
            opposite = "before" if row["build"] == "after" else "after"
            peer = pairs[row["project"], row["scenario"], opposite]
            stages.extend(audit.regression(view, task, peer, directory, scripts[method], complete))
            test = view["regression"]
            if test:
                generated.add(test["file"])
                outcomes.update(test[k]["status"] for k in BUILDS if k in test)
        replays[method] = dict(outcomes)
        if complete:
            check({p.name for p in directory.glob("*-regression.mjs")} == generated,
                  f"Unexpected or missing tests: {method}")

    # While capture is running, the pending replay count is not in report.total yet.
    total, done = report["total"], report["done"]
    check(type(total) is int and type(done) is int and 0 <= done <= total, "Invalid progress")
    check(total == 2*n + len(stages) or (not complete and total == 2*n and not any(stages)),
          "Invalid total")
    progress.extend(stages)
    check(progress == [i < done for i in range(len(progress))], "Progress out of order")
    summary = {}
    if complete:
        check(done == len(progress) and set(report["summary"]) == set(METHODS),
              "Missing final observations or summary")
        for method in METHODS:
            expected = metrics(rows, method, report["loads"][method])
            actual = report["summary"][method]
            check(set(actual) == set(expected), f"Unexpected summary keys {method}")
            for name, value in expected.items():
                if actual[name] is not None:
                    audit.timing(actual[name])
                check(actual[name] == value, f"Metric mismatch: {method}.{name}")
            summary[method] = expected
    else:
        check(not report["summary"] and not report.get("tracking"), "Unexpected early summary")
    parent = mlflow(report, summary) if report.get("tracking") else None
    check(partial or parent, "MLflow not recorded")
    votes = {m: dict(Counter(r[m]["review"]["status"] for r in rows if m in r)) for m in METHODS}
    return dict(id=key, status=report["status"], done=done, total=total, cases=n, frames=frames,
                generated=len(stages)//2, replays=sum(stages), replay_outcomes=replays,
                reviews=votes, mlflow_parent=parent, summary=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?")
    parser.add_argument("--partial", action="store_true", help="Allow missing steps or pending MLflow")
    args = parser.parse_args()
    try:
        result = verify(args.id or (WORK / "id").read_text().strip(), args.partial)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, HTTPException, IndexError, TypeError, KeyError,
            AttributeError, SyntaxError, OverflowError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

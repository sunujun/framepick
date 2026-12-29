"""Audit saved intent-review comparisons without loading a model or running a generated test.

python3 evaluation/verify_route_review.py [--partial] [RUN_ID]
"""
import argparse
import ast
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

if __package__:
    from . import verify_discovery as audit
else:
    import verify_discovery as audit

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/purpose"
CASES = ROOT / "evaluation/discovery_cases"
METHODS = ("previous", "agent")
BUILDS = ("before", "after")
FILES = (*audit.FILES, "audit/discovery-menu.mjs", "route_review.py",
         "evaluation/route_benchmark.py", "discovery_tracking.py")
GROUPS = "fgh"
REJECTED = {"operation", "target"}
HELD = {"uncertain", "unavailable"}
REVIEWED = REJECTED | HELD | {"aligned", "incomplete"}
check, digest, read = audit.check, audit.digest, audit.read


def references(protocol):
    reference = WORK / "reference.json"
    groups = GROUPS
    if (WORK/"holdout.json").exists() and digest([WORK/"holdout.json"]) == protocol["reference_sha256"]:
        reference,groups=WORK/"holdout.json","ij"
    if (WORK/"additional.json").exists() and digest([WORK/"additional.json"]) == protocol["reference_sha256"]:
        reference,groups=WORK/"additional.json","klm"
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


def template(source):
    # Rebuild the test bytes using a string literal from the pinned source only.
    tree = ast.parse((source / "discovery.py").read_text())
    node, = [s for s in tree.body if isinstance(s, ast.Assign)
             and any(getattr(t, "id", "") == "_TEMPLATE" for t in s.targets)]
    return ast.literal_eval(node.value)


def regression_view(row, method):
    # Present either independent run to the shared evidence/metrics checker.
    prefix = "previous_" if method == "previous" else ""
    result = dict(id=row["id"], build=row["build"], truth=row["truth"],
                  agent=row.get(method, {}), regression=row.get(prefix + "regression"))
    if prefix + "generation_ms" in row:
        result["generation_ms"] = row[prefix + "generation_ms"]
    return result


def observation(row, method, trace, folder):
    count = audit.observation(row, method, trace, folder)
    label = f"{method} {row['id']}"
    data = row[method]
    if not data.get("error"):
        check(len(data["stable"]) == len(data["route"]) and all(
            v is None or re.fullmatch("[a-f0-9]{64}", v) for v in data["stable"]), label + " stable IDs")
    if not data["finished"]:
        check(data["raw"] is None, label + " unfinished verdict")
    if method == "previous":
        check("review" not in data, label + " unexpected review")
        return count
    vote = data["review"]
    status = vote["status"]
    check(status in REVIEWED and type(vote["original_alert"]) is bool, label + " review")
    check(isinstance(vote["reason"], str) and vote["reason"], label + " missing review reason")
    check(audit.timing(vote["ms"]) <= data["ms"], label + " review time")
    check(data["finished"] is (status == "aligned"), label + " review gate")
    if status == "aligned":
        check(vote["original_alert"] is (data["raw"] is True), label + " alert changed")
    if status == "incomplete":
        check(not vote["original_alert"], label + " incomplete alert")
    return count


def metrics(rows, method, load):
    observations = [regression_view(row, method) for row in rows]
    summary = audit.metrics(observations, "agent", load)
    votes = [r[method]["review"] for r in rows] if method == "agent" else []
    summary.update(
        reproduction_rate=audit.pct(summary["verified"], summary["generated"]),
        review_ms=round(sum(v["ms"] for v in votes), 2),
        rejected=sum(v["status"] in REJECTED for v in votes),
        held=sum(v["status"] in HELD for v in votes),
        suppressed=sum(v["status"] in REJECTED | HELD and v["original_alert"] for v in votes))
    return summary


def sanitized(report, summary):
    """Reconstruct the exact export from allowed fields without importing the writer."""
    cases = []
    for row in report["cases"]:
        item = {k: row[k] for k in ("id", "scenario", "version", "build", "truth", "project")}
        for method in METHODS:
            d = row[method]
            item[method] = dict(reached=d["reached"], defect=d["defect"], ms=d["ms"],
                                frame_count=len(d["steps"]), step_sha256=[s["sha256"] for s in d["steps"]])
            key = "previous_regression" if method == "previous" else "regression"
            test = row.get(key)
            item[key] = None
            if test:
                item[key] = dict(sha256=test["sha256"], verified=test["verified"])
                for build in ("source", *BUILDS):
                    item[key][build] = {k: test[build][k] for k in ("status", "ms")}
        item["review"] = {k: row["agent"]["review"][k] for k in ("status", "ms", "original_alert")}
        cases.append(item)
    return dict(id=report["id"], cases=cases, protocol=report["protocol"], summary=summary)


def check_export(info, payload):
    uri = urlsplit(info["artifact_uri"])
    check(uri.scheme == "file" and not uri.netloc, "MLflow artifact location")
    root = Path(unquote(uri.path)).resolve()
    library = (ROOT / ".local/mlflow/artifacts/ui-discovery").resolve()
    check(library in root.parents and info["run_id"] in root.parts, "MLflow artifact directory")
    files = {root / (name + ".json"): payload[name] for name in ("protocol", "summary", "cases")}
    check(set(root.iterdir()) == set(files), "Unexpected artifact files")
    for path, expected in files.items():
        check(not path.is_symlink() and path.is_file() and read(path) == expected,
              "MLflow redacted artifact mismatch: " + path.name)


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
            check_export(info, payload)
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
          and report["purpose"] is True and "reuse" not in report, "Wrong report or reused baseline")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    refs, source = references(report["protocol"])
    js = template(source)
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
            view = regression_view(row, method)
            opposite = "before" if row["build"] == "after" else "after"
            peer = pairs[row["project"], row["scenario"], opposite]
            stages.extend(audit.regression(view, task, peer, directory, js, complete))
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
    votes = Counter(r["agent"]["review"]["status"] for r in rows if "agent" in r)
    return dict(id=key, status=report["status"], done=done, total=total, cases=n, frames=frames,
                generated=len(stages)//2, replays=sum(stages), replay_outcomes=replays,
                reviews=dict(votes), mlflow_parent=parent, summary=summary)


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

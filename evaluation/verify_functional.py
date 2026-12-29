"""Audit saved functional QA evidence without running the product or any generated JS.

python3 -BS evaluation/verify_functional.py [--dev] [--partial]
The only network access is the read-only loopback MLflow check on a recorded holdout.
"""
import argparse
import base64
from collections import Counter
from hashlib import sha256
from http.client import HTTPException
import json
import re
from urllib.parse import urlsplit

if __package__:
    from . import verify_split as split
else:
    import verify_split as split

audit, previous, recovery = split.audit, split.previous, split.recovery
ROOT, CASES, BUILDS = split.ROOT, split.CASES, split.BUILDS
check, digest, read, timing = audit.check, audit.digest, audit.read, audit.timing
WORK = ROOT / "artifacts/functional"
GROUPS = ("av", "aw", "ax")
ASSETS = ("cases.json", "snapshots.json", "oracle.mjs", "preflight.json")
FILES = ("functional.py", "audit/functional.mjs", "audit/functional-checks.mjs",
         "evaluation/functional_benchmark.py", "evaluation/functional_reference.mjs")
OPS = {"wait", "press", "click", "fill", "select"}
KEYS = set(audit.KEYS) | {"Enter", "Space", "Backspace"}
CHECKS = {"text", "absent", "count", "valid", "invalid", "focus", "value", "checked", "unchecked",
          "error", "badge", "option", "ready", "path", "selected", "unselected"}


def pin(protocol, groups, work):
    key = (WORK / "frozen-id").read_text().strip()
    check(re.fullmatch(r"[a-f0-9]{64}", key), "Invalid runner ID")
    source = WORK / "frozen" / key
    check(not source.is_symlink() and source.is_dir(), "Missing or linked frozen runner")
    check(digest(source / f for f in (*split.INTENT_FILES, *FILES)) == key, "Frozen runner changed")
    baseline = digest(source / f for f in split.INTENT_FILES)
    check(baseline == (split.GENERALIZATION_WORK / "frozen-id").read_text().strip(),
          "Compiled baseline changed")
    weights = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"', (ROOT / "model_config.py").read_text(), re.S)
    expected = dict(model="qwen4", temperature=0, seed=42, max_steps=6, weights_sha256=weights[1],
                    runner_sha256=key, previous_sha256=baseline,
                    functional_sha256=digest(source / f for f in FILES),
                    memory_sha256=digest(source / f for f in split.TRACE_FILES[-3:]),
                    scope_sha256=digest(source / f for f in split.SCOPE_FILES[-3:]),
                    manifest_sha256=digest(CASES / g / f for g in groups for f in ASSETS),
                    reference_sha256=digest([work / "reference.json"]))
    check(protocol == expected, "Functional protocol or pinned artifacts changed")
    return previous.template(source)


def snapshot(group, manifest, index, version, repo, port):
    """Check the complete served file tree, not just its manifest."""
    root = (WORK if group in GROUPS else split.GENERALIZATION_WORK) / group
    if isinstance(manifest, dict):
        folder, expected = root / "pinned" / version, manifest[version]
    else:
        build = manifest[index]
        check((build["repo"], build["port"], build["commit"]) == (repo, port, version),
              f"Snapshot identity {group}:{port}")
        folder = root / build.get("root", "sites/" + str(port))
        expected = build["sha256"]
    check(folder.is_dir() and folder.resolve() == folder and root in folder.parents, f"Unsafe snapshot {port}")
    h = sha256()
    for path in sorted(folder.rglob("*"), key=lambda p: p.relative_to(folder).as_posix()):
        check(not path.is_symlink(), f"Linked snapshot file {port}")
        if path.is_file():
            h.update(path.relative_to(folder).as_posix().encode() + b"\0")
            h.update(sha256(path.read_bytes()).digest())
    check(h.hexdigest() == expected, f"Snapshot contents {group}:{port}")


def event(item, label):
    op = item["op"]
    check(op in OPS, label + " operation")
    fields = {"op"}
    if op not in ("press", "wait"):
        fields.add("path")
        check(re.fullmatch(r"-1(?:\.(?:0|[1-9][0-9]*))+", item["path"]), label + " element path")
    if op != "click":
        fields.add("value")
        value = item["value"]
        if op == "wait":
            check(type(value) is int and 0 < value <= 8000, label + " wait")
        else:
            check(isinstance(value, str) and (op != "press" or value in KEYS), label + " value")
    check(set(item) == fields, label + " event fields")


def reference_action(step, sig, action, label):
    event(action, label)
    op = step["action"]
    check(action["op"] == op, label + " oracle operation")
    if op != "click":
        check(action["value"] == (int(step["value"]) if op == "wait" else step["value"]), label + " oracle value")
    if sig.startswith('["ref-'):
        check(json.loads(sig) == ["ref-" + op, step.get("selector") or step.get("value", ""),
                                  1 + step.get("nth", 0)], label + " reference-only signature")
    else:
        audit.signature(sig)
        check((op == "click" and not sig.startswith("key:")) or
              (op == "press" and sig == "key:" + step["value"]), label + " oracle signature")


def references(work, groups, dev):
    refs = read(work / "reference.json")
    legacy = [{k: v for k, v in row.items() if k != "events"} for row in refs]
    check(legacy == read(work / "legacy.json"), "Independent reference mismatch")
    if dev:
        check(legacy == read(split.GENERALIZATION_WORK / "reference.json"), "Development labels changed")
    prior = [t for p in CASES.glob("*/cases.json") if p.parent.name not in groups for t in read(p)]
    repos = {t["source"].split("/commit/")[0].casefold() for t in prior}
    versions = {v["version"] for t in prior for v in t["versions"]}
    seen, ports, projects = set(), set(), set()
    entries = []
    offset = 0
    lo, hi = (5500, 5619) if dev else (5700, 5789)
    for group in groups:
        bundle = CASES / group
        tasks, manifest = read(bundle / "cases.json"), read(bundle / "snapshots.json")
        preflight = read(bundle / "preflight.json")
        check(len(manifest) == len(preflight) == len(tasks) * 2, group + " manifest length")
        check(legacy[offset:offset + len(preflight)] == preflight, group + " independent preflight")
        for i, task in enumerate(tasks):
            name = task["id"]
            paths = set()
            source, fix = task["source"].split("/commit/")
            check(re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", source)
                  and source.casefold() not in repos and name not in seen and task["project"] not in projects,
                  name + " duplicate or invalid project")
            repos.add(source.casefold())
            seen.add(name)
            projects.add(task["project"])
            check(1 <= len(task["steps"]) <= 6 and task["versions"][1]["version"] == fix, name + " pair")
            for j, (build, version) in enumerate(zip(BUILDS, task["versions"], strict=True)):
                ref = refs[offset]
                offset += 1
                sha, url = version["version"], urlsplit(version["url"])
                check(re.fullmatch("[a-f0-9]{40}", sha) and sha not in versions and url.scheme == "http"
                      and url.netloc == f"127.0.0.1:{url.port}" and lo <= url.port <= hi and url.port not in ports,
                      name + " duplicate or non-local version")
                ports.add(url.port)
                paths.add(url._replace(netloc=""))
                versions.add(sha)
                snapshot(group, manifest, 2*i+j, sha, source.removeprefix("https://github.com/"), url.port)
                check((ref["group"], ref["id"], ref["version"], ref["build"]) == (group, name, sha, build)
                      and ref["defect"] is (j == 0) and ref["evidence"], name + " reference order or label")
                for step, sig, action in zip(task["steps"], ref["trace"], ref["events"], strict=True):
                    reference_action(step, sig, action, name)
                if dev and group == "as" and name != "cart-count":
                    continue
                row = {key: task[key] for key in ("project", "title", "goal", "category", "source")}
                row.update(id=f"{len(entries)+1:03}", scenario=name, version=sha, build=build,
                           truth=ref["defect"], evidence=ref["evidence"])
                entries.append((row, task, ref))
            check(len(paths) == 1, name + " different entry points")
    check(offset == len(refs) and len(entries) >= 60 and
          {e[0]["category"] for e in entries} == {"form", "filter", "data", "async"}, "Incomplete cohort")
    return entries


def frames(steps, directory, sid, first=False):
    check(1 <= len(steps) <= 7 and steps[0]["label"] == "시작 화면", sid + " initial capture")
    for i, frame in enumerate(steps):
        name = f"{sid}-{'first-' if first else ''}{i}.jpg"
        url = name if first else f"/api/journeys/{directory.name}/images/{name}"
        check(frame["image"] == url and frame["sha256"] == digest([directory / name]), sid + " capture " + name)


def functional_observation(row, ref, folder):
    data, sid = row["agent"], row["id"]
    route, steps, raw = data["route"], data["steps"], data["raw"]
    check(type(data["model_calls"]) is int and data["model_calls"] >= 0 and timing(data["ms"]) > 0,
          sid + " model calls or elapsed time")
    check(type(raw) in (bool, type(None)) and data["finished"] is (raw is not None), sid + " verdict")
    reached = data["finished"] and route == ref["events"]
    check(data["reached"] is reached and data["defect"] is (raw if reached else None), sid + " agent scoring")
    vote = data["review"]
    check(vote["status"] == ("aligned" if data["finished"] else "incomplete")
          and vote["original_alert"] is (raw is True) and timing(vote["ms"]) == 0 and vote["reason"]
          and data["reason"] == ("" if reached else "기준 경로 미도달 · ") + vote["reason"], sid + " review")
    if data.get("error"):
        check(data["error"] is True and raw is None and not steps and not route and not data.get("retries"),
              sid + " interrupted")
        return 0
    retries = data["retries"]
    check(data["functional"] is True and data["kind"] == "functional" and data["proof"]["mode"] == "hybrid"
          and len(retries) <= 1 and data["model_calls"] == 1 + len(retries)
          and 0 < timing(data["planning_ms"]) <= data["ms"], sid + " plan cost")
    for retry in retries:
        check(retry["mode"] == "rebind" and retry["status"] == "incomplete" and retry["reason"]
              and retry["transitions"] == [] and retry["labels"] == [s["label"] for s in retry["steps"][1:]]
              and 0 < timing(retry["initial_ms"]) <= data["ms"], sid + " retry history")
        frames(retry["steps"], folder, sid, first=True)
    frames(steps, folder, sid)
    check(len(steps) == len(route) + 1 and data["keyboard"] is any(e["op"] == "press" for e in route),
          sid + " action count")
    plan, observed = data["plan"], data["observations"]
    if plan is None:
        check(not route and not observed and raw is None, sid + " result without plan")
        return len(steps)
    actions, checks = plan["actions"], plan["checks"]
    check(set(plan) == {"actions", "checks"} and 1 <= len(actions) <= 6 and len(route) <= len(actions)
          and all(a["op"] in OPS for a in actions) and 1 <= len(checks) <= 4
          and all(c["kind"] in CHECKS for c in checks), sid + " plan")
    for i, ev in enumerate(route):
        event(ev, sid)
        op, action = ev["op"], actions[i]
        check(op == action["op"], sid + " action differs from plan")
        # Select events contain the actual option value, while the plan may name its label.
        if op in ("wait", "press", "fill"):
            check(action["value"] == ev["value"], sid + " changed value")
        if op == "wait":
            label = f"대기 {ev['value']}ms"
        elif op == "press":
            label = ev["value"]
        else:
            label = {"click": "클릭", "fill": "입력", "select": "선택"}[op] + " · " + action["ref"]["name"]
        check(steps[i+1]["label"] == label, sid + " action frame mismatch")
    if observed:
        check(len(route) == len(actions) and len(observed) == len(checks), sid + " observations")
        results = [o["pass"] for o in observed]
        check(all(type(v) in (bool, type(None)) for v in results), sid + " malformed browser assertion")
        verdict = True if False in results else None if None in results else False
        names = {True: "통과", False: "실패", None: "보류"}
        reason = " / ".join(names[o["pass"]] + " · " + o["why"] for o in observed)
        check(reason == vote["reason"] and raw is verdict, sid + " browser verdict")
    else:
        check(raw is None, sid + " verdict without observations")
    return len(steps)


def functional_test(row, task, folder, template, complete):
    """Reconstruct generated bytes from the sealed plan. Never import or execute a test."""
    d, test = row.get("agent", {}), row.get("regression")
    sid = row["id"]
    check((test is not None) == ("generation_ms" in row) == (d.get("raw") is True), sid + " generation trigger")
    if test is None:
        return []
    timing(row["generation_ms"])
    name = sid + "-regression.mjs"
    path = folder / name
    check(test["file"] == name and test["sha256"] == digest([path]), name + " checksum")
    payload = dict(version=1, goal=task["goal"], width=task["width"], height=task["height"],
                   rule={"kind": "functional"}, **d["plan"])
    encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode()
    js = template.replace("audit/discovery.mjs", "audit/functional.mjs").replace(
        "Uses the recorded role/name/ordinal and key events.", "Uses a typed plan and local browser assertions.")
    check(path.read_bytes() == js.replace("PAYLOAD", encoded).encode(), name + " template or payload")
    for build in BUILDS:
        if build in test:
            replay = test[build]
            check(replay["status"] in {"red", "green", "error"} and timing(replay["ms"]) > 0, name + " replay")
    if complete or "source" in test or "verified" in test:
        verified = (row["build"] == "before" and row["truth"] and d["reached"]
                    and test["before"]["status"] == "red" and test["after"]["status"] == "green")
        check(test["source"] == test[row["build"]] and test["verified"] is verified, name + " replay scoring")
    return [build in test for build in BUILDS]


def metrics(rows, method, load):
    stats = split.metrics(rows, method, load)
    attempts = [r for r in rows if r[method].get("retries")]
    total = len(attempts)
    eligible = total + sum(not r[method].get("retries") and r[method]["defect"] is None for r in rows)
    correct = sum(r[method]["reached"] and r[method]["defect"] is r["truth"] for r in attempts)
    wrong = sum(r[method]["defect"] is not None and r[method]["defect"] is not r["truth"] for r in attempts)
    stats.update(first_unresolved=eligible, recovery_successes=correct, recovery_wrong=wrong,
                 recovery_rate=audit.pct(correct, total), recovery_yield=audit.pct(correct, eligible),
                 retry_coverage=audit.pct(total, eligible))
    return stats


def verify(dev=False, partial=False):
    work = WORK / ("dev" if dev else "holdout")
    key = (work / "id").read_text().strip()
    check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", key), "Invalid report ID")
    folder = ROOT / ".local/journeys" / key
    check(all(not path.is_symlink() for path in (work, work / "id", folder, folder / "previous", folder / "report.json")),
          "Linked evidence")
    report = read(folder / "report.json")
    flags = ("discovery", "purpose", "recovery", "separate", "resilient", "scoped", "compiled", "memory", "functional")
    check(report["id"] == key and report["mode"] == "benchmark" and report["development"] is dev
          and all(report[k] is True for k in flags) and "reuse" not in report and "recheck" not in report,
          "Wrong report or reused baseline")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    groups = split.GENERALIZATION_GROUPS if dev else GROUPS
    methods = ("agent",) if dev else split.METHODS
    template = pin(report["protocol"], groups, work)
    refs = references(work, groups, dev)
    rows = report["cases"]
    for r, (expected, _, _) in zip(rows, refs, strict=True):
        check(type(r["truth"]) is bool and all(r[k] == v for k, v in expected.items()),
              "Reference mismatch " + expected["id"])
        check(not dev or not any(k == "previous" or k.startswith("previous_") for k in r), "Unexpected baseline")
    for m, value in report["loads"].items():
        check(m in methods and timing(value) > 0, "Invalid model loading time")
    progress, stages, counts, outcomes = [], [], {}, {}
    for method in methods:
        baseline = method == "previous"
        directory = folder / "previous" if baseline else folder
        generated, replays = set(), Counter()
        counts[method] = 0
        for i, (row, (_, task, ref)) in enumerate(zip(rows, refs, strict=True)):
            progress.append(method in row)
            if method in row:
                check(method in report["loads"], method + " missing model load")
                if baseline:
                    counts[method] += split.observation(row, method, ref["trace"], folder, keyboard=True, memory=True)
                    d = row[method]
                    if not d.get("error"):
                        check(d["scoped"] is True and d["compiled"] is True, "Previous agent is not compiled")
                        split.check_assertion(d, method + " " + row["id"])
                        split.check_history(directory, row, method)
                else:
                    counts[method] += functional_observation(row, ref, folder)
            view = previous.regression_view(row, method)
            if baseline:
                js = template.replace("audit/discovery.mjs", "audit/assertions.mjs")
                stages.extend(audit.regression(view, task, rows[i ^ 1], directory, js, complete))
            else:
                stages.extend(functional_test(row, task, directory, template, complete))
            test = view["regression"]
            if test:
                generated.add(test["file"])
                replays.update(test[b]["status"] for b in BUILDS if b in test)
        outcomes[method] = dict(replays)
        if complete:
            check(generated == {p.name for p in directory.glob("*-regression.mjs")}, method + " extra or missing test")

    total, done = report["total"], report["done"]
    check(type(total) is int and type(done) is int and 0 <= done <= total, "Invalid progress")
    check(total == len(progress) + len(stages) or (not complete and total == len(progress) and not any(stages)),
          "Incorrect total")
    progress.extend(stages)
    check(progress == [i < done for i in range(len(progress))], "Out-of-order actions or replays")
    summary = {}
    if complete:
        check(done == len(progress) and set(report["summary"]) == set(methods), "Missing final results")
        for method in methods:
            expected = metrics(rows, method, report["loads"][method])
            actual = report["summary"][method]
            check(set(actual) == set(expected), "Summary fields " + method)
            for k, v in expected.items():
                if actual[k] is not None:
                    timing(actual[k])
                check(actual[k] == v, f"Metric mismatch: {method}.{k}")
            summary[method] = expected
    else:
        check(not report["summary"] and not report.get("tracking"), "Premature summary")
    check(not dev or "tracking" not in report and "mlflow" not in report, "Development run uploaded")
    parent = recovery.mlflow(report, summary) if report.get("tracking") else None
    check(dev or partial or parent, "Holdout MLflow record missing")
    if not partial or (work / "done").exists():
        check(complete and (work / "done").read_text().strip() == key, "Completion marker")
    return dict(id=key, status=report["status"], development=dev, done=done, total=total, cases=len(rows),
                frames=counts, generated=len(stages)//2, replays=sum(stages), replay_outcomes=outcomes,
                mlflow_parent=parent, summary=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Audit the development run with agent only")
    parser.add_argument("--partial", action="store_true", help="Allow unfinished work and pending tracking")
    try:
        print(json.dumps(verify(**vars(parser.parse_args())), indent=2, allow_nan=False))
    except (ValueError, OSError, HTTPException, IndexError, TypeError, KeyError,
            AttributeError, SyntaxError, OverflowError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

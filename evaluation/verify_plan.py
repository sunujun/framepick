"""Audit local plan-review evidence without importing an engine or running saved JS.

python3 -BS evaluation/verify_plan.py [--dev] [--partial]

Only the saved observations are checked. We can cross-check recorded obligations
against plans, not infer unlogged DOM candidates from an image. The sole external
read is loopback MLflow when a finished holdout has been recorded.
"""
import argparse
import base64
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import re
import unicodedata
from urllib.parse import urlsplit

if __package__:
    from . import verify_functional as old
else:
    import verify_functional as old

split, previous, recovery = old.split, old.previous, old.recovery
ROOT, CASES, BUILDS = old.ROOT, old.CASES, old.BUILDS
check, digest, read, timing = old.check, old.digest, old.read, old.timing
WORK = ROOT / "artifacts/plancheck"
GROUPS = ("ay", "az", "ba")
FILES = ("plan_review.py", "verified.py", "audit/checked.mjs", "audit/review-observations.mjs",
         "evaluation/plan_benchmark.py", "evaluation/plan_reference.mjs")
BASE = (*split.INTENT_FILES, *old.FILES)
BASE_HASH = "7f4648a27ebdde6b09218c0e60071a0302b97f8ad6defa10f428d338d14247db"
ISSUES = ("unsafe", "sequence", "input", "target", "polarity", "expectation", "timing", "state", "replan")
REPAIRS = {"loading": ("settle", "settle"), "binding": ("rebind", "rebind"),
           "observation": ("keep", "observe")}
STATES = {"enabled", "disabled"}


def pin(protocol, groups, work, followup=False):
    archive = WORK/'post' if followup else WORK
    files = (*FILES, "evaluation/plan_recheck.py") if followup else FILES
    key = (archive / "frozen-id").read_text().strip()
    check(re.fullmatch(r"[a-f0-9]{64}", key), "Invalid runner ID")
    source = archive / "frozen" / key
    check(not source.is_symlink() and source.is_dir(), "Missing or linked frozen runner")
    check(digest(source / f for f in (*BASE, *files)) == key, "Frozen runner changed")
    baseline = digest(source / f for f in BASE)
    check(baseline == BASE_HASH == (old.WORK / "frozen-id").read_text().strip(),
          "Previous functional baseline changed")
    weights = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"', (ROOT / "model_config.py").read_text(), re.S)
    expected = dict(model="qwen4", temperature=0, seed=42, max_steps=6, weights_sha256=weights[1],
                    runner_sha256=key, previous_sha256=baseline,
                    plancheck_sha256=digest(source / f for f in files),
                    memory_sha256=digest(source / f for f in split.TRACE_FILES[-3:]),
                    scope_sha256=digest(source / f for f in split.SCOPE_FILES[-3:]),
                    manifest_sha256=digest(CASES / g / f for g in groups for f in old.ASSETS),
                    reference_sha256=digest([work / "reference.json"]))
    check(protocol == expected, "Plan protocol or pinned artifacts changed")
    return previous.template(source)


def snapshot(group, manifest, index, version, repo, port):
    """Check the complete served file tree, not just its manifest."""
    root = (WORK if group in GROUPS else old.WORK) / group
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
    return expected


def references(work, groups, dev):
    refs = read(work / "reference.json")
    legacy = [{k: v for k, v in row.items() if k != "events"} for row in refs]
    check(legacy == read(work / "legacy.json"), "Independent reference mismatch")
    if dev:
        check(refs == read(old.WORK / "holdout/reference.json"), "Development labels changed")
    prior = [t for p in CASES.glob("*/cases.json") if p.parent.name not in groups for t in read(p)]
    repos = {t["source"].split("/commit/")[0].casefold() for t in prior}
    versions = {v["version"] for t in prior for v in t["versions"]}
    seen, ports, projects = set(), set(), set()
    entries, paired = [], []
    offset = 0
    lo, hi = (5700, 5789) if dev else (5800, 5881)
    for group in groups:
        bundle = CASES / group
        tasks, manifest = read(bundle / "cases.json"), read(bundle / "snapshots.json")
        preflight = read(bundle / "preflight.json")
        check(len(manifest) == len(preflight) == len(tasks) * 2, group + " manifest length")
        check(legacy[offset:offset + len(preflight)] == preflight, group + " independent preflight")
        for i, task in enumerate(tasks):
            name = task["id"]
            paths, hashes = set(), []
            source, fix = task["source"].split("/commit/")
            check(re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", source)
                  and source.casefold() not in repos and name not in seen and task["project"] not in projects,
                  name + " duplicate or invalid project")
            repos.add(source.casefold())
            seen.add(name)
            projects.add(task["project"])
            check(1 <= len(task["steps"]) <= 6 and task["versions"][1]["version"] == fix
                  and 1 <= len(task["goal"]) <= 400, name + " pair")
            repo = source.removeprefix("https://github.com/")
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
                hashes.append(snapshot(group, manifest, 2*i+j, sha, repo, url.port))
                check((ref["group"], ref["id"], ref["version"], ref["build"]) == (group, name, sha, build)
                      and ref["defect"] is (j == 0) and ref["evidence"], name + " reference order or label")
                for step, sig, action in zip(task["steps"], ref["trace"], ref["events"], strict=True):
                    old.reference_action(step, sig, action, name)
                row = {key: task[key] for key in ("project", "title", "goal", "category", "source")}
                row.update(id=f"{len(entries)+1:03}", scenario=name, version=sha, build=build,
                           truth=ref["defect"], evidence=ref["evidence"])
                entries.append((row, task, ref))
            check(len(paths) == 1 and len(set(hashes)) == 2, name + " mismatched page or identical builds")
            paired.append(dict(group=group, id=name, category=task["category"], slug=repo.casefold(),
                               parent=task["versions"][0]["version"], fix=fix, snapshot_sha256=hashes))
    check(offset == len(refs) and len(entries) >= 60 and
          {e[0]["category"] for e in entries} == {"form", "filter", "data", "async"}, "Incomplete cohort")
    if not dev:
        ids, hashes = set(), set()
        for spec, source in zip(paired, read(WORK / "sources.json")["eligible"], strict=True):
            check(all(source[k] == v for k, v in spec.items()), spec["id"] + " provenance")
            number = source["github_id"]
            check(type(number) is int and number > 0 and number not in ids
                  and not hashes.intersection(spec["snapshot_sha256"]), spec["id"] + " repeated project")
            ids.add(number)
            hashes.update(spec["snapshot_sha256"])
    return entries


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[^\w]+", " ", text).strip()


def accepted_plan(plan, evidence, goal, sid):
    """Check only obligations that survive serialization. Runtime rebinding can
    change the control's index and ref but preserves the original action name.
    """
    actions, checks = plan["actions"], plan["checks"]
    check(1 <= len(actions) <= 6 and all(a["op"] in old.OPS for a in actions)
          and 1 <= len(checks) <= 4 and all(c["kind"] in old.CHECKS | STATES for c in checks),
          sid + " accepted plan shape")
    commands = sorted((r for r in evidence if "offset" in r), key=lambda r: r["offset"])
    sequence = ["fill" if r["kind"] == "clear" else r["kind"]
                for r in commands for _ in range(r.get("repeat", 1))]
    if len(sequence) == len(actions):
        check(sequence == [a["op"] for a in actions], sid + " accepted sequence mismatch")
    clicks = [a for a in actions if a["op"] == "click"]
    targets = [normalize(r["name"]) for r in commands if r["kind"] == "click" for _ in range(r["repeat"])]
    check(len(targets) <= len(clicks), sid + " missing accepted click")
    if len(clicks) == len(targets):
        for a, target in zip(clicks, targets):
            name = normalize(a["name"])
            check(name == target or (name and name in target), sid + " wrong accepted target")
    for op in ("wait", "press", "fill"):
        needed = [r["value"] for r in commands if r["kind"] == op]
        values = [a["value"] for a in actions if a["op"] == op and a["value"] != ""]
        check((needed == values if len(needed) == len(values) else all(v in values for v in needed)),
              sid + " lost " + op + " requirement")
    for r in commands:
        if r["kind"] == "clear":
            check(any(a["op"] == "fill" and not a["value"] and
                      (a["i"] == r["index"] or a.get("ref", {}).get("name") == r["name"])
                      for a in actions), sid + " clear omitted")
    literal = {"text": set(), "absent": set()}
    for c in checks:
        if c["kind"] in literal:
            text = normalize(c["target"])
            check(text and text in normalize(goal), sid + " ungrounded text")
            literal[c["kind"]].add(text)
    check(not literal["text"] & literal["absent"], sid + " contradictory text")
    for r in evidence:
        if "offset" in r:
            continue
        k = r["kind"]
        matches = [c for c in checks if c["kind"] == k and
                   (k in {"count", "ready"} or normalize(c["target"]) == normalize(r["target"]))]
        if k == "count" and len(matches)>1:
            noun = normalize(r["target"])
            scoped = [c for c in matches if normalize(c["target"]) == noun or normalize(c["target"]).endswith(" " + noun)]
            if scoped:
                matches = scoped
        check(matches and (k != "count" or matches[0]["value"] == r["value"]), sid + " missing " + k)


def review_history(data, goal, sid):
    retries, history, final = data["retries"], data["validation"], data["plan"]
    check(data["checked"] is True and type(history) is list and len(history) == len(retries) + 1,
          sid + " review count")
    for decision in history:
        issues = decision["issues"]
        check(set(decision) == {"accepted", "issues", "evidence"} and type(issues) is list
              and issues == [x for x in ISSUES if x in issues]
              and decision["accepted"] is (not issues), sid + " review decision")
        for item in decision["evidence"]:
            kind = item["kind"]
            if kind in ("fill", "clear", "press", "click", "wait"):
                check(0 <= item["offset"] < len(goal), sid + " invalid instruction position")
                if kind in ("click", "clear"):
                    check(item["name"] and item["index"] > 0 and item.get("repeat", 1) in (1, 2),
                          sid + " target evidence")
                if kind == "fill":
                    check(item["value"] in goal, sid + " ungrounded input")
            else:
                check(kind in {"text", "absent", "ready", "count", *STATES}
                      and isinstance(item["target"], str) and "offset" not in item, sid + " assertion evidence")
    check(history[-1]["accepted"] is (final is not None), sid + " unaccepted plan reached browser")
    if final is None:
        check(data["review"]["reason"].startswith("계획 검증 보류") and len(data["steps"]) == 1,
              sid + " missing rejection")
    else:
        accepted_plan(final, history[-1]["evidence"], goal, sid)
    repair = None
    if retries:
        retry, first = retries[0], history[0]
        mode, cause, initial = retry["mode"], retry["cause"], retry["plan"]
        check(retry["strategy"] and cause != "unsafe", sid + " unsafe or undescribed retry")
        if retry["stage"] == "plan":
            check(not first["accepted"] and cause == first["issues"][0] and mode in ("literal", "branch")
                  and not retry["labels"] and len(retry["steps"]) == 1
                  and retry["reason"].startswith("계획 검증 보류"), sid + " pre-execution retry")
            check((initial is None) == (cause == "replan") and (mode != "literal" or initial is not None),
                  sid + " first proposal")
        else:
            check(retry["stage"] == "browser" and first["accepted"] and initial and cause in REPAIRS
                  and mode == REPAIRS[cause][0], sid + " browser retry")
            repair = REPAIRS[cause][1]
            accepted_plan(initial, first["evidence"], goal, sid)
            actions = initial["actions"]
            count = len(retry["labels"])
            check(count <= len(actions) and (cause != "observation" or count == len(actions))
                  and (cause != "binding" or count < len(actions)), sid + " browser retry position")
            if final:
                # Browser repair can rebind a control but must not replace the requested operation.
                def intent(p):
                    return [(a["op"], a.get("name"), a.get("value")) for a in p["actions"]]
                check(intent(initial) == intent(final) and initial["checks"] == final["checks"],
                      sid + " browser retry rewrote the contract")
    elif not history[0]["accepted"]:
        check(history[0]["issues"][0] == "unsafe", sid + " first rejection not retried")
    if final:
        check(final.get("repair") == repair, sid + " unexpected repair")
    check(data["model_calls"] == 1 + int(bool(retries) and retries[0]["mode"] == "branch"),
          sid + " planning calls")


def frames(steps, directory, sid, first=False, baseline=False):
    check(1 <= len(steps) <= 7 and steps[0]["label"] == "시작 화면", sid + " initial capture")
    for i, frame in enumerate(steps):
        name = f"{sid}-{'first-' if first else ''}{i}.jpg"
        url = name if first or baseline else f"/api/journeys/{directory.name}/images/{name}"
        check(frame["image"] == url and frame["sha256"] == digest([directory / name]), sid + " capture " + name)


def observation(row, ref, folder, method):
    data, sid = row[method], row["id"]
    baseline = method == "previous"
    route, steps, raw = data["route"], data["steps"], data["raw"]
    check(type(data["model_calls"]) is int and 0 <= data["model_calls"] <= 2 and timing(data["ms"]) > 0,
          sid + " model calls or elapsed time")
    check(type(raw) in (bool, type(None)) and data["finished"] is (raw is not None), sid + " verdict")
    reached = data["finished"] and route == ref["events"]
    check(data["reached"] is reached and data["defect"] is (raw if reached else None), sid + " agent scoring")
    vote = data["review"]
    check(vote["status"] == ("aligned" if data["finished"] else "incomplete")
          and vote["original_alert"] is (raw is True) and timing(vote["ms"]) <= data["ms"] and vote["reason"]
          and data["reason"] == ("" if reached else "기준 경로 미도달 · ") + vote["reason"], sid + " review")
    if data.get("error"):
        check(data["error"] is True and raw is None and not steps and not route and not data.get("retries"),
              sid + " interrupted")
        return 0
    retries = data["retries"]
    check(data["functional"] is True and data["kind"] == "functional" and data["proof"]["mode"] == "hybrid"
          and type(retries) is list and len(retries) <= 1 and timing(data["planning_ms"]) > 0
          and data["planning_ms"] + vote["ms"] <= data["ms"], sid + " plan cost")
    if baseline:
        check(data["model_calls"] == 1 + len(retries) and vote["ms"] == 0
              and "validation" not in data and "checked" not in data, sid + " baseline planner")
    else:
        review_history(data, row["goal"], sid)
    for retry in retries:
        if baseline:
            check(retry["mode"] == "rebind" and "stage" not in retry, sid + " baseline retry")
        check(retry["status"] == "incomplete" and retry["reason"]
              and retry["transitions"] == [] and retry["labels"] == [s["label"] for s in retry["steps"][1:]]
              and 0 < timing(retry["initial_ms"]) <= data["ms"], sid + " retry history")
        frames(retry["steps"], folder, sid, first=True)
    frames(steps, folder, sid, baseline=baseline)
    check(len(steps) == len(route) + 1 and data["keyboard"] is any(e["op"] == "press" for e in route),
          sid + " action count")
    plan, observed = data["plan"], data["observations"]
    if plan is None:
        check(not route and not observed and raw is None, sid + " result without plan")
        return len(steps)
    actions, checks = plan["actions"], plan["checks"]
    allowed = old.CHECKS if baseline else old.CHECKS | STATES
    fields = {"actions", "checks"}
    if not baseline and plan.get("repair"):
        fields.add("repair")
    check(set(plan) == fields and 1 <= len(actions) <= 6 and len(route) <= len(actions)
          and all(a["op"] in old.OPS for a in actions) and 1 <= len(checks) <= 4
          and all(c["kind"] in allowed for c in checks), sid + " plan")
    for i, ev in enumerate(route):
        old.event(ev, sid)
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


def regression(row, task, folder, template, complete, method):
    """Reconstruct generated bytes from the sealed plan. Never import or execute a test."""
    if method == "previous":
        return old.functional_test(row, task, folder, template, complete)
    d, test = row.get("agent", {}), row.get("regression")
    sid = row["id"]
    check((test is not None) == ("generation_ms" in row) == (d.get("raw") is True), sid + " generation trigger")
    if test is None:
        return []
    timing(row["generation_ms"])
    name = sid + "-regression.mjs"
    path = folder / name
    check(test["file"] == name and test["sha256"] == digest([path]), name + " checksum")
    payload = dict(version=2, goal=task["goal"], width=task["width"], height=task["height"],
                   rule={"kind": "functional"}, **d["plan"])
    encoded = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode()
    js = template.replace("audit/discovery.mjs", "audit/checked.mjs").replace(
        "Uses the recorded role/name/ordinal and key events.", "Uses a verified plan and local browser assertions.")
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


def verify_followup_run(work, report, summary, review):
    """The development recheck is a separate run, never a child of the blind test."""
    info = read(work / "tracking.json")
    key = info["parent_id"]
    experiment = str(info["experiment_id"])
    check(re.fullmatch("[a-f0-9]{32}", key) and experiment.isdecimal(), "Invalid tracking ID")
    check(info["url"] == f"http://127.0.0.1:4807/#/experiments/{experiment}/runs/{key}", "Recheck URL")
    connection = HTTPConnection("127.0.0.1", 4807, timeout=5)
    try:
        connection.request("GET", "/api/2.0/mlflow/runs/get?run_id=" + key)
        response = connection.getresponse()
        check(response.status == 200, "Recheck MLflow not available")
        run = json.load(response)["run"]
    finally:
        connection.close()
    meta = run["info"]
    check(meta["run_id"] == key and meta["experiment_id"] == experiment
          and meta["status"] == "FINISHED" and meta["lifecycle_stage"] == "active", "Invalid recheck run")
    data = {group: {v["key"]: v["value"] for v in run["data"][group]} for group in ("params", "metrics", "tags")}
    check(data["tags"]["observed_set"] == "true" and data["tags"]["followup_report_id"] == report["id"],
          "Missing development label")
    source = read(ROOT / ".local/journeys" / report["observed_cohort"] / "report.json")
    check(data["params"]["source_run"] == source["tracking"]["parent_id"]
          and all(data["params"].get(k)==str(v) for k,v in report["protocol"].items()), "Source or protocol mismatch")
    metrics = {k:v for k,v in summary.items() if v is not None}
    for stage in ("plan","browser"):
        for item in ("stages", "recovered"):
            metrics[stage+"."+item] = review[item].get(stage,0)
    check(data["metrics"] == metrics, "Recheck MLflow metrics mismatch")
    return key


def verify(dev=False, partial=False, followup=False):
    check(not (dev and followup), "Choose exactly one development set")
    work = WORK / ("post" if followup else "dev" if dev else "holdout")
    references_dir = WORK / "holdout" if followup else work
    single = dev or followup
    key = (work / "id").read_text().strip()
    check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", key), "Invalid report ID")
    folder = ROOT / ".local/journeys" / key
    check(all(not path.is_symlink() for path in (work, work / "id", folder, folder / "previous", folder / "report.json")),
          "Linked evidence")
    report = read(folder / "report.json")
    flags = ("discovery", "purpose", "recovery", "separate", "resilient", "scoped", "compiled", "memory", "functional", "checked")
    check(report["id"] == key and report["mode"] == "benchmark" and report["development"] is single
          and all(report[k] is True for k in flags) and "reuse" not in report and "recheck" not in report,
          "Wrong report or reused baseline")
    if followup:
        check(report["observed_cohort"] == (references_dir / "done").read_text().strip(),
              "Original cohort not finished or mismatched")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    groups = old.GROUPS if dev else GROUPS
    methods = ("agent",) if single else split.METHODS
    template = pin(report["protocol"], groups, references_dir, followup)
    refs = references(references_dir, groups, dev)
    rows = report["cases"]
    for r, (expected, _, _) in zip(rows, refs, strict=True):
        check(type(r["truth"]) is bool and all(r[k] == v for k, v in expected.items()),
              "Reference mismatch " + expected["id"])
        check(not single or not any(k == "previous" or k.startswith("previous_") for k in r), "Unexpected baseline")
    for m, value in report["loads"].items():
        check(m in methods and timing(value) > 0, "Invalid model loading time")
    progress, stages, counts, outcomes, reviews = [], [], {}, {}, {}
    for method in methods:
        baseline = method == "previous"
        directory = folder / "previous" if baseline else folder
        generated, replays = set(), Counter()
        retries, modes, successes = Counter(), Counter(), Counter()
        review_ms, initial_frames = 0, 0
        counts[method] = 0
        for row, (_, task, ref) in zip(rows, refs, strict=True):
            progress.append(method in row)
            if method in row:
                check(method in report["loads"], method + " missing model load")
                counts[method] += observation(row, ref, directory, method)
                data = row[method]
                review_ms += data["review"]["ms"]
                for retry in data.get("retries", []):
                    stage = retry.get("stage", "unstaged")
                    retries[stage] += 1
                    successes[stage] += int(data["reached"] and data["defect"] is row["truth"])
                    initial_frames += len(retry["steps"])
                    modes[retry["mode"]] += 1
            view = previous.regression_view(row, method)
            stages.extend(regression(view, task, directory, template, complete, method))
            test = view["regression"]
            if test:
                generated.add(test["file"])
                replays.update(test[b]["status"] for b in BUILDS if b in test)
        outcomes[method] = dict(replays)
        reviews[method] = dict(review_ms=round(review_ms, 2), stages=dict(retries), modes=dict(modes),
                               recovered=dict(successes), initial_frames=initial_frames)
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
            expected = old.metrics(rows, method, report["loads"][method])
            breakdown = reviews[method]
            check(expected["review_ms"] == breakdown["review_ms"]
                  and expected["retry_count"] == sum(breakdown["stages"].values())
                  and expected["recovery_successes"] == sum(breakdown["recovered"].values()),
                  method + " review accounting")
            actual = report["summary"][method]
            check(set(actual) == set(expected), "Summary fields " + method)
            for k, v in expected.items():
                if actual[k] is not None:
                    timing(actual[k])
                check(actual[k] == v, f"Metric mismatch: {method}.{k}")
            summary[method] = expected
    else:
        check(not report["summary"] and not report.get("tracking"), "Premature summary")
    check(not single or "tracking" not in report and "mlflow" not in report, "Development run uploaded")
    parent = recovery.mlflow(report, summary) if report.get("tracking") else None
    if followup and complete and (work / "tracking.json").exists():
        parent = verify_followup_run(work, report, summary["agent"], reviews["agent"])
    check(single or partial or parent, "Holdout MLflow record missing")
    if not partial or (work / "done").exists():
        check(complete and (work / "done").read_text().strip() == key, "Completion marker")
    return dict(id=key, status=report["status"], development=single, done=done, total=total, cases=len(rows),
                frames=counts, reviews=reviews, generated=len(stages)//2, replays=sum(stages), replay_outcomes=outcomes,
                mlflow_parent=parent, summary=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Audit the development run with agent only")
    parser.add_argument("--followup", action="store_true", help="Audit the separate observed-cohort recheck")
    parser.add_argument("--partial", action="store_true", help="Allow unfinished work and pending tracking")
    try:
        print(json.dumps(verify(**vars(parser.parse_args())), indent=2, allow_nan=False))
    except (ValueError, OSError, HTTPException, IndexError, TypeError, KeyError,
            AttributeError, SyntaxError, OverflowError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

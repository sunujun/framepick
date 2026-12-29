"""Read-only audit of two independent recovery runs with separated evidence checks.

python3 evaluation/verify_split.py [--partial] [--fresh | --final | --intent] [RUN_ID]

Only the saved local files and the loopback MLflow read API are accessed. No model,
benchmark runner, browser, or generated test is imported or executed.
"""
import argparse
from collections import Counter
from http.client import HTTPException
import json
import re
import unicodedata

if __package__:
    from . import verify_recovery as recovery
else:
    import verify_recovery as recovery

audit, previous = recovery.audit, recovery.previous
ROOT, CASES = recovery.ROOT, recovery.CASES
WORK = ROOT / "artifacts/split"
METHODS, BUILDS = recovery.METHODS, recovery.BUILDS
LEGACY_FILES = (*recovery.FILES, "vl_engine.py", "evidence.py", "evaluation/split_benchmark.py")
FILES = (*LEGACY_FILES, "audit/evidence.mjs")
KEYBOARD_FILES = (*FILES, "resilient.py", "audit/resilient.mjs", "evaluation/keyboard_benchmark.py")
KEYBOARD_WORK = ROOT / "artifacts/keyboard"
TRACE_WORK = ROOT / "artifacts/trace"
TRACE_FILES = (*KEYBOARD_FILES,"audit/memory.mjs","path_memory.py","evaluation/trace_benchmark.py")
SCOPE_WORK = ROOT / "artifacts/scope"
ORIGINAL_SCOPE_FILES = (*TRACE_FILES,"scoped.py","audit/scoped.mjs","evaluation/scope_benchmark.py")
SCOPE_FILES = (*TRACE_FILES,"audit/roving.mjs",*ORIGINAL_SCOPE_FILES[-3:])
INTENT_WORK = ROOT / "artifacts/conditions"
INTENT_FILES = (*SCOPE_FILES, "assertion_intent.py", "audit/assertions.mjs", "evaluation/intent_benchmark.py")
INTENT_GROUPS = ("an", "ao", "ap")
GENERALIZATION_GROUPS = ("aq", "ar", "as", "at", "au")
GENERALIZATION_WORK = ROOT / "artifacts/generalization"
GROUPS = "vwx"
FRESH_GROUPS = ("y", "z", "aa")
FINAL_GROUPS = ("ab", "ac", "ad")
check, digest, read = audit.check, audit.digest, audit.read


def cohort(protocol, fresh=False):
    if "holdout_sha256" in protocol:
        return GENERALIZATION_GROUPS, GENERALIZATION_WORK / "reference.json"
    if "intent_sha256" in protocol:
        return INTENT_GROUPS, INTENT_WORK / "reference.json"
    if "scope_sha256" in protocol:
        return ("ak","al","am"),SCOPE_WORK/"reference.json"
    if "memory_sha256" in protocol:
        return ("ah","ai","aj"),TRACE_WORK/"reference.json"
    if "resilient_sha256" in protocol:
        return ("ae","af","ag"), KEYBOARD_WORK/"reference.json"
    # Pin by the reference, independently of the runner version. New code may
    # repeat the first cohort, while the first report predates the fresh flag.
    original, additional = WORK / "reference.json", WORK / "fresh.json"
    if not fresh and original.is_file() and digest([original]) == protocol["reference_sha256"]:
        return GROUPS, original
    if not fresh and (WORK/"final.json").is_file() and digest([WORK/"final.json"]) == protocol["reference_sha256"]:
        return FINAL_GROUPS, WORK/"final.json"
    check(digest([additional]) == protocol["reference_sha256"], "Frozen protocol mismatch: reference_sha256")
    return FRESH_GROUPS, additional


def runner_files(source):
    # Look inside the pinned snapshot, never the current checkout for older runs.
    evidence = source / "audit/evidence.mjs"
    check(not evidence.is_symlink(), "Linked evidence runner")
    if source.parent.parent in (INTENT_WORK, GENERALIZATION_WORK):
        check(all((source / name).is_file() and not (source / name).is_symlink()
                  for name in INTENT_FILES), "Incomplete intent snapshot")
        return INTENT_FILES
    if source.parent.parent == SCOPE_WORK:
        files = SCOPE_FILES if (source/"audit/roving.mjs").exists() else ORIGINAL_SCOPE_FILES
        check(all((source / name).is_file() and not (source/name).is_symlink()
                  for name in files), "Incomplete scope snapshot")
        return files
    if source.parent.parent == TRACE_WORK:
        check(all((source / name).is_file() and not (source / name).is_symlink()
                  for name in TRACE_FILES),"Incomplete recovery runner snapshot")
        return TRACE_FILES
    if (source / "audit/resilient.mjs").is_file() and source.parent.parent == KEYBOARD_WORK:
        return KEYBOARD_FILES
    return FILES if evidence.is_file() else LEGACY_FILES


def regression_scripts(source):
    template = previous.template(source)
    check("audit/discovery.mjs" in template, "Unexpected regression template")
    if runner_files(source) == INTENT_FILES:
        # The shared regression audit swaps scoped for roving on eligible tab runs.
        return dict(previous=template.replace("audit/discovery.mjs", "audit/scoped.mjs"),
                    agent=template.replace("audit/discovery.mjs", "audit/assertions.mjs"))
    if runner_files(source) in (ORIGINAL_SCOPE_FILES,SCOPE_FILES):
        return dict(previous=template.replace("audit/discovery.mjs","audit/resilient.mjs"),
                    agent=template.replace("audit/discovery.mjs","audit/scoped.mjs"))
    if runner_files(source)==TRACE_FILES:
        return dict.fromkeys(METHODS,template.replace("audit/discovery.mjs","audit/resilient.mjs"))
    if runner_files(source)==KEYBOARD_FILES:
        return dict(previous=template.replace("audit/discovery.mjs","audit/evidence.mjs"),
                    agent=template.replace("audit/discovery.mjs","audit/resilient.mjs"))
    baseline = template.replace("audit/discovery.mjs", "audit/recovery.mjs")
    agent = (template.replace("audit/discovery.mjs", "audit/evidence.mjs")
             if runner_files(source) == FILES else baseline)
    return dict(previous=baseline, agent=agent)


def references(protocol, fresh=False, baseline=None):
    groups, reference = cohort(protocol, fresh)
    pin = re.search(r'Qwen3VL-4B-.*?weight_sha256="([0-9a-f]{64})"',
                    (ROOT / "model_config.py").read_text(), re.S)
    check(re.fullmatch("[a-f0-9]{64}", protocol["runner_sha256"]), "Runner pin")
    keyboard="resilient_sha256" in protocol
    memory="memory_sha256" in protocol
    check(not memory or keyboard,"Invalid recovery protocol")
    scoped="scope_sha256" in protocol
    check(not scoped or memory and (not baseline or "intent_sha256" in protocol),"Invalid scoped protocol")
    compiled = "intent_sha256" in protocol
    check(not compiled or scoped and not fresh, "Invalid intent protocol")
    work = INTENT_WORK if compiled else SCOPE_WORK if scoped else TRACE_WORK if memory else KEYBOARD_WORK if keyboard else WORK
    holdout = "holdout_sha256" in protocol
    if holdout:
        check(compiled and not baseline and not fresh, "Invalid held-out comparison")
        work = GENERALIZATION_WORK
        check((work / "frozen-id").read_text().strip() == protocol["runner_sha256"],
              "Snapshot changed after sampling")
    frozen = work / "frozen" / protocol["runner_sha256"]
    check(not frozen.is_symlink(), "Linked runner folder")
    source = frozen if frozen.is_dir() else ROOT
    manifest = [CASES / g / name for g in groups for name in ("cases.json", "oracle.mjs")]
    if keyboard:
        expected_files = ((INTENT_FILES,) if compiled else (ORIGINAL_SCOPE_FILES, SCOPE_FILES)
                          if scoped else (TRACE_FILES,) if memory else (KEYBOARD_FILES,))
        check(runner_files(source) in expected_files,"No keyboard runner snapshot")
        manifest=[CASES/g/name for g in groups for name in ("cases.json","oracle.mjs","preflight.json")]
    expected = dict(model="qwen4", temperature=0, seed=42, max_steps=6,
                    weights_sha256=pin[1] if pin else "", runner_sha256=digest(source / f for f in runner_files(source)),
                    manifest_sha256=digest(manifest), reference_sha256=digest([reference]))
    if keyboard:
        expected["resilient_sha256"]=digest(source/f for f in KEYBOARD_FILES[-3:])
        if memory:
            expected["memory_sha256"]=digest(source/f for f in TRACE_FILES[-3:])
        if scoped:
            expected["scope_sha256"]=digest(source/f for f in SCOPE_FILES[-3:])
        if compiled:
            expected["intent_sha256"] = digest(source / f for f in INTENT_FILES[-3:])
        if baseline:
            check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}",baseline),"Invalid baseline ID")
            expected["baseline_sha256"]=digest([ROOT/".local/journeys"/baseline/"report.json"])
    if holdout:
        expected["holdout_sha256"] = digest([ROOT / "evaluation/generalization_benchmark.py",
            ROOT / "evaluation/generalization_reference.mjs", *(CASES / g / "snapshots.json" for g in groups)])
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
            if holdout and sig.startswith('["ref-'):
                # Unavailable actions are observable by the private reference only.
                check(step["action"] in {"fill", "click", "select", "wait", "press"} and
                      json.loads(sig) == ["ref-" + step["action"], step.get("selector") or
                                          step.get("value", ""), 1 + step.get("nth", 0)],
                      f"Invalid reference-only step at {index}")
                continue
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
    if keyboard:
        prior_groups = set("abcdefghijklmnopqrstuvwxyz") | {"aa", "ab", "ac", "ad"}
        if memory:
            prior_groups.update(("ae", "af", "ag"))
        if scoped:
            prior_groups.update(("ah", "ai", "aj"))
        if compiled:
            prior_groups.update(("ak", "al", "am"))
        if holdout:
            prior_groups.update(INTENT_GROUPS)
            check(len({row["version"] for row, _, _ in result}) == len(result), "Repeated version")
            previous_versions = {v["version"] for g in prior_groups if (CASES/g/"cases.json").is_file()
                                 for c in read(CASES/g/"cases.json") for v in c["versions"]}
            check(all(row["version"] not in previous_versions for row, _, _ in result), "Reused version")
        prior = {r["source"].split("/commit/")[0].casefold() for p in CASES.glob("*/cases.json")
                 if p.parent.name in prior_groups for r in read(p)}
        fixes={r["source"].split("/commit/")[0].casefold() for r,_,_ in result}
        check(len(fixes)>=30 and not prior.intersection(fixes) and 2*len(fixes)==len(result),"Holdout overlap")
        for g in groups:
            independent=read(CASES/g/"preflight.json")
            same=[{k:v for k,v in r.items() if k!="build" or "build" in independent[0]}
                  for r in refs if r["group"]==g]
            check(independent==same,"Independent preflight mismatch "+g)
        if compiled:
            check(len({row["project"] for row, _, _ in result}) == len(fixes), "Duplicate project")
        for (before,_,first),(after,_,second) in zip(result[::2],result[1::2],strict=True):
            check(before["truth"] and not after["truth"] and before["source"]==after["source"] and
                  before["goal"]==after["goal"] and before["version"]!=after["version"] and
                  after["source"].endswith("/commit/"+after["version"]), "Non-matched pair")
            if compiled:
                check(first is second and (before["build"], after["build"]) == BUILDS
                      and re.fullmatch(r"https://github.com/[^/]+/[^/]+/commit/[a-f0-9]{40}", after["source"])
                      and re.fullmatch(r"[a-f0-9]{40}", before["version"]), "Invalid intent pair")

    if holdout:
        result = [record for record, ref in zip(result, refs, strict=True)
                  if ref["group"] != "as" or ref["id"] == "cart-count"]
        check(len(result)>=60 and {t["category"] for _,_,t in result}=={"form","data","async","filter"},
              "Missing independent functional cases")
        for i,(row,_,_) in enumerate(result,1):
            row["id"]=f"{i:03}"
    return result, source


def check_history(folder, row, method="agent"):
    data=row[method]
    if data.get("error"):return
    check(data.get("memory") is True,"Missing history strategy")
    for attempt in data.get("retries",[]):
        check(attempt["mode"] in ("settle","loading","focus","transition","dismiss","keep","rebind","branch","overlay","notice","literal","reveal"),
              "Unexpected recovery strategy")
        check(0 < audit.timing(attempt["initial_ms"]) <= data["ms"],"First attempt timing")
        check(len(attempt["steps"])==len(attempt["labels"])+1<=7,"First observation count")
        check(attempt["labels"]==[s["label"] for s in attempt["steps"][1:]],"First actions changed")
        for i,frame in enumerate(attempt["steps"]):
            name=f'{row["id"]}-first-{i}.jpg'
            path=folder/name
            check(frame["image"]==name and not path.is_symlink() and path.is_file()
                  and digest([path])==frame["sha256"],"First attempt capture mismatch")
        for event in attempt["transitions"]:
            audit.signature(event["action"])
            check(0<=audit.timing(event["delta"])<=100,"Invalid image delta")
            check(type(event["appeared"]) is int and event["appeared"]>=0 and
                  all(type(event[k]) is bool for k in ("busy","moved","opened")),"Transition evidence")
        check(len(attempt["transitions"])>=len(attempt["labels"]),"Lost action history")


def observation(row, method, trace, folder, keyboard=False, memory=False):
    item=row[method]
    split_fields(item,"agent" if keyboard else method)
    if keyboard and not item.get("error"):
        check(bool(item.get("resilient"))==(memory or method=="agent"),"Wrong method")
        check(not item.get("patience") or item.get("retries"),"Undocumented retry")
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
        check((attempt["status"] in {"target", "operation", "uncertain", "incomplete"}
               or keyboard and data.get("patience") and attempt["status"]=="aligned")
              and isinstance(attempt["labels"], list), label + " invalid retry")
    check(isinstance(visual, dict), label + " visual evidence")
    if not data.get("error"):
        check(data.get("recovery") is True, label + " recovery flag")
        if data["keyboard"]:
            allowed=({"key:"+k for k in audit.KEYS if k!="Escape"} if keyboard else {"key:Tab","key:Shift+Tab"})
            check(all(sig in allowed for sig in data["route"]),
                  label + " unexpected keyboard action")
            for attempt in retries:
                check((keyboard or attempt["status"] in {"target", "uncertain"}) and
                      all("key:"+k in allowed for k in attempt["labels"]),
                      label + " invalid keyboard-only retry")
    return count


def split_fields(data, method):
    """Count failed requests too, but don't classify a failed run as browser-only."""
    calls = data.get("model_calls")
    check(type(calls) is int and calls >= 0, f"{method} invalid model_calls")
    check(type(data.get("error", False)) is bool, f"{method} invalid error flag")
    if method == "previous" or data.get("error"):
        check("proof" not in data, f"{method} unexpected proof")
        return
    proof = data.get("proof")
    check(isinstance(proof, dict) and set(proof) == {"mode", "reason"},
          "Missing or malformed agent proof")
    check(proof["mode"] == ("hybrid" if calls else "browser"), "Inconsistent proof mode")
    check(isinstance(proof["reason"], str) and proof["reason"].strip(), "Missing proof reason")
    check(proof["reason"] == data["review"]["reason"], "Inconsistent proof reason")


def opener_matches(opener, role, name, frame):
    def normalize(text):
        text = unicodedata.normalize("NFKC", text).casefold()
        return " ".join(re.findall(r"[^\W_]+", text))

    regions = frame["regions"]
    zone = opener["region"]
    if zone and zone not in regions and not (zone == "header" and "nav" in regions and "footer" not in regions):
        return False
    if role not in ("link", "button", "menuitem", "tab", "radio", "option") or opener["role"] and opener["role"] != role:
        return False
    requested, found = normalize(opener["name"]), normalize(name)
    if opener.get("field") and normalize(frame["heading"])!=normalize(opener["field"]):
        return False
    if requested and requested == found:
        return True
    if opener["menu"]:
        return role == "button" and bool(re.fullmatch(
            r"(?:(?:open|show|toggle|expand|main|mobile|site|primary|the) )*"
            r"(?:nav(?:igation)?|menu)(?: (?:menu|toggle|button))?|메뉴(?: 열기| 토글)?", found))
    if len(requested.split())>=2 and role=="button" and re.sub(
            r"^(?:open|show|expand|abrir|ouvrir|öffnen|apri|열기) ", "", found)==requested:
        return True
    if not opener["role"] and re.sub(r" (?:dialog|modal|popup|대화상자|모달)$", "", requested) == found:
        return True
    return len(requested.split()) > 1 and requested == normalize(frame["heading"])


def check_assertion(data, label):
    """Check saved versioned contracts without running the compiler or a generated test.

    An unsupported goal can take the scoped fallback. An incomplete attempt can
    stop before the requested action, so enforce the full route only on a verdict.
    """
    target = data["target"]
    check(isinstance(target, str), label + " assertion encoding")
    contract = json.loads(target) if target.startswith("{") else None
    if "assertion" not in data:
        check(not isinstance(contract, dict) or "version" not in contract, label + " unmarked assertion")
        return None
    check(isinstance(contract, dict) and set(contract) == {"version", "opener", "keys", "expect"}
          and type(contract["version"]) is int and contract["version"] in (1,2)
          and target == json.dumps(contract, ensure_ascii=False, separators=(",", ":")),
          label + " malformed assertion")
    op, keys, expect = contract["opener"], contract["keys"], contract["expect"]
    check(isinstance(keys, list) and all(key in audit.KEYS for key in keys)
          and 1 <= len(keys) + int(op is not None) <= 6, label + " invalid requested actions")
    check(data["keyboard"] is (op is None), label + " assertion input mode")
    regions = {"", "header", "footer", "main", "nav", "menu", "submenu", "dialog", "toolbar", "aside"}
    if contract["version"]==2:
        regions.update(("group","panel"))
    if op is not None:
        expected_op={"name", "role", "region", "menu"}
        if contract["version"]==2 and isinstance(op,dict) and "field" in op:
            expected_op.update(("field","first"))
            check(isinstance(op["field"],str) and 1<=len(op["field"])<=56 and type(op["first"]) is bool,
                  label+" field binding")
        check(isinstance(op, dict) and set(op) == expected_op
              and isinstance(op["name"], str) and 1 <= len(op["name"]) <= 72
              and op["role"] in ("", "button", "link") and op["region"] in ("", "header", "footer", "main", "aside")
              and type(op["menu"]) is bool, label + " invalid opener")
    tests = {"focus": ("focus-bound", "포커스"), "reveal": ("expanded", "새로 표시"),
             "close": ("collapsed", "닫힘"), "return": ("focus-return", "닫힘과 포커스 복귀")}
    check(isinstance(expect, dict) and expect["test"] in tests and expect["region"] in regions
          and isinstance(expect["name"], str) and isinstance(expect["role"], str), label + " expectation")
    test = expect["test"]
    kind, verb = tests[test]
    description = " · ".join(filter(None, (verb, expect["region"], expect["name"], expect["role"])))
    check(data["kind"] == kind and data["assertion"] == description, label + " assertion mismatch")
    fields = {"test", "name", "role", "region"}
    roles = {"button", "link", "input", "textbox", "field", "tab", "option", "menu item",
             "control", "card", "checkbox", "radio button"}
    if contract["version"]==2:roles.add("output")
    if test == "focus":
        fields.add("visible")
        check(expect["name"] and expect["role"] in roles and type(expect["visible"]) is bool
              and "Escape" not in keys and (op is not None or set(keys) <= {"Tab", "Shift+Tab"}),
              label + " focus expectation")
        if "edge" in expect:
            fields.add("edge")
            check(op is not None and expect["edge"] in ("first", "last"), label + " focus edge")
    elif test == "reveal":
        check(op is not None and not keys and expect["role"] in roles | {"", "choices"}
              and bool(expect["name"]) == bool(expect["role"]), label + " reveal action")
    else:
        check(op is not None and keys[-1:] == ["Escape"] and keys.count("Escape") == 1
              and expect["region"] in ("menu", "dialog") and not expect["name"] and not expect["role"],
              label + " dismissal action")
    if contract["version"]==2:
        if "title" in expect:
            fields.add("title")
            check(test=="reveal" and expect["region"]=="dialog" and isinstance(expect["title"],str) and
                  1<=len(expect["title"])<=40,label+" invalid dialog title")
        if "checkpoint" in expect:
            fields.add("checkpoint")
            check(test in ("close","return","focus") and len(keys)+int(op is not None)>=2 and
                  isinstance(expect["checkpoint"],str) and 1<=len(expect["checkpoint"])<=72,label+" invalid precondition")
    check(set(expect) == fields, label + " unexpected expectation fields")
    if data["finished"]:
        route = data["route"]
        check(data["review"]["reason"] == "요청한 조작 확인 · " + description, label + " assertion review")
        offset = int(op is not None)
        check(len(route) == len(keys) + offset and route[offset:] == ["key:" + k for k in keys]
              and all(anchor is None for anchor in data["stable"][offset:]), label + " assertion key sequence")
        if op is not None:
            check(not route[0].startswith("key:") and data["stable"][0], label + " missing bound opener")
            role, name, order = json.loads(route[0])
            check(not op.get("first") or order==1, label+" wrong field order")
            frame = data["steps"][0]
            check(isinstance(frame["heading"], str) and isinstance(frame["regions"], list)
                  and all(isinstance(zone, str) for zone in frame["regions"])
                  and opener_matches(op, role, name, frame), label + " wrong opener")
        labels = [s[4:] if s.startswith("key:") else json.loads(s)[1] for s in route]
        check([step["label"] for step in data["steps"][1:]] == labels, label + " action labels")
    return target


def metrics(rows, method, load):
    stats = recovery.metrics(rows, method, load)
    observations = [row[method] for row in rows]
    stats.update(
        model_calls=sum(d["model_calls"] for d in observations),
        browser_only=sum(d["model_calls"] == 0 and not d.get("error") for d in observations),
    )
    return stats


def verify(key, partial=False, fresh=False):
    check(re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", key), "Invalid report ID")
    folder = ROOT / ".local/journeys" / key
    check(not folder.is_symlink() and not (folder / "previous").is_symlink(), "Linked evidence folder")
    report = read(folder / "report.json")
    check(report["id"] == key and report["mode"] == "benchmark" and report["discovery"] is True
          and report["purpose"] is True and report["recovery"] is True and report["separate"] is True
          and "reuse" not in report, "Wrong report or reused baseline")
    complete = report["status"] == "complete"
    check(complete or (partial and report["status"] == "running"), "Run status " + report["status"])
    check(type(report.get("fresh", False)) is bool, "Invalid fresh flag")
    prior=report.get("recheck",[])
    check(isinstance(prior,list) and len(prior)<=1,"Invalid baseline references")
    refs, source = references(report["protocol"], fresh or report.get("fresh", False),prior[0] if prior else None)
    if prior and complete:
        old=read(ROOT/".local/journeys"/prior[0]/"report.json")
        if "intent_sha256" in report["protocol"]:
            check(old.get("compiled") and all(old["protocol"].get(k)==v for k,v in report["protocol"].items()
                if k not in ("runner_sha256","intent_sha256","baseline_sha256")), "Development inputs changed")
            initial=INTENT_WORK/"frozen"/old["protocol"]["runner_sha256"]
            check(digest(initial/f for f in SCOPE_FILES)==digest(source/f for f in SCOPE_FILES),
                  "Development baseline code changed")
        check(not old.get("recheck") and old["status"]=="complete" and old["id"]==prior[0],"Invalid original run")
        check(old["summary"]["previous"]==report["summary"]["previous"] and
              old["loads"]["previous"]==report["loads"]["previous"],"Changed baseline statistics")
        for a,b in zip(old["cases"],report["cases"],strict=True):
            check(all(a.get(k)==b.get(k) for k in ("id","previous","previous_regression","previous_generation_ms")),
                  "Changed original baseline")
    keyboard="resilient_sha256" in report["protocol"]
    check(keyboard==bool(report.get("resilient")),"Invalid strategy")
    memory="memory_sha256" in report["protocol"]
    check(memory==bool(report.get("memory")),"Invalid history flag")
    scoped="scope_sha256" in report["protocol"]
    check(scoped==bool(report.get("scoped")),"Wrong scope flag")
    compiled = "intent_sha256" in report["protocol"]
    check(report.get("compiled", False) is compiled, "Wrong intent flag")
    has_roving = runner_files(source) in (SCOPE_FILES, INTENT_FILES)
    scripts = regression_scripts(source)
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
        contracts = {}
        for row, (_, trace, task) in zip(rows, refs, strict=True):
            progress.append(method in row)
            if method in row:
                check(method in report["loads"], f"Missing load: {method}")
                frames[method] += observation(row, method, trace, folder, keyboard, memory)
                if scoped and not row[method].get("error"):
                    step_data=row[method]
                    scoped_method = compiled or method == "agent"
                    compiled_method = compiled and method == "agent"
                    check(step_data.get("scoped", False) is scoped_method, "Wrong scope method")
                    check(step_data.get("compiled", False) is compiled_method, "Wrong intent method")
                    if compiled_method:
                        target = check_assertion(step_data, f'{method} {row["id"]}')
                        # A translated opener may require a scoped retry with no final
                        # contract. Otherwise both versions must compile identically.
                        if not any(r["mode"] == "rebind" for r in step_data.get("retries", [])):
                            pair = (row["project"], row["scenario"])
                            check(contracts.setdefault(pair, target) == target, "Assertion changed across versions")
                    elif compiled:
                        check("assertion" not in step_data, "Assertion leaked into baseline")
                    tab=False
                    if (scoped_method and not compiled_method and has_roving and
                            step_data.get("kind")=="focus-bound" and step_data.get("target")):
                        target=json.loads(step_data["target"])
                        tab=bool(target.get("role")=="tab" and target.get("path") and target.get("sequence")
                                 and target["sequence"][-1].startswith("Arrow"))
                    check(step_data.get("roving", False) is tab, "Wrong tab replay method")
                if memory and (method=="agent" or scoped):
                    check_history(directory,row,method)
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
            if memory:
                success=wrong=eligible=0
                for row in rows:
                    data=row[method]
                    if data.get("retries"):
                        eligible+=1
                        if data["defect"] is not None:
                            if data["defect"] is row["truth"] and data["reached"]:
                                success+=1
                            else:
                                wrong+=1
                    elif data["defect"] is None:
                        eligible+=1
                attempts=expected["retry_count"]
                expected.update(recovery_successes=success, recovery_wrong=wrong,
                                first_unresolved=eligible, recovery_rate=audit.pct(success,attempts),
                                recovery_yield=audit.pct(success,eligible), retry_coverage=audit.pct(attempts,eligible))
            actual = report["summary"][method]
            check(set(actual) == set(expected), f"Unexpected summary keys {method}")
            for key_name in ("model_calls", "browser_only"):
                check(type(actual[key_name]) is int, f"Invalid counter: {method}.{key_name}")
            for name, value in expected.items():
                if actual[name] is not None:
                    audit.timing(actual[name])
                check(actual[name] == value, f"Metric mismatch: {method}.{name}")
            summary[method] = expected
    else:
        check(not report["summary"] and not report.get("tracking"), "Unexpected early summary")
    parent = recovery.mlflow(report, summary) if report.get("tracking") else None
    check(partial or parent, "MLflow not recorded")
    votes = {m: dict(Counter(r[m]["review"]["status"] for r in rows if m in r)) for m in METHODS}
    return dict(id=key, status=report["status"], done=done, total=total, cases=n, frames=frames,
                generated=len(stages)//2, replays=sum(stages), replay_outcomes=replays,
                reviews=votes, mlflow_parent=parent, summary=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", nargs="?")
    parser.add_argument("--partial", action="store_true", help="Allow missing steps or pending MLflow")
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--fresh", action="store_true", help="Use id-fresh and require the second cohort")
    suite.add_argument("--final", action="store_true", help="Use id-final and require the last cohort")
    suite.add_argument("--intent", action="store_true", help="Verify the goal-to-assertion comparison")
    args = parser.parse_args()
    try:
        index = INTENT_WORK / "id" if args.intent else WORK / ("id-final" if args.final else "id-fresh" if args.fresh else "id")
        result = verify(args.id or index.read_text().strip(), args.partial, args.fresh)
        if args.final:
            proto = read(ROOT/".local/journeys"/result["id"]/"report.json")["protocol"]
            check(cohort(proto)[0] == FINAL_GROUPS, "Unexpected final cohort")
        if args.intent:
            proto = read(ROOT/".local/journeys"/result["id"]/"report.json")["protocol"]
            check(cohort(proto)[0] == INTENT_GROUPS, "Unexpected intent cohort")
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError, HTTPException, IndexError, TypeError, KeyError,
            AttributeError, SyntaxError, OverflowError) as error:
        raise SystemExit(f"Verification failed: {error}") from error

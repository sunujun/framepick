"""Prospective, unchanged scoped vs compiled engines on four non-navigation tasks."""
import json
from pathlib import Path
from urllib.parse import urlsplit
from evaluation import intent_benchmark as intent
from evaluation.intent_benchmark import base, kb, trace, route_benchmark, scoped, assertion_intent

WORK = base.ROOT / "artifacts/generalization"
GROUPS = ("aq", "ar", "as", "at", "au")
CATEGORIES = ("form", "filter", "data", "async", "data")
REFERENCE = WORK / "reference.json"
CONTRACT = ("evaluation/generalization_benchmark.py", "evaluation/generalization_reference.mjs")
FROZEN = "a5766f57e453d97c12c8c0e96bb4ed5ffa7ba12d36e0e61a6789f5e38dc6199e"


def pin():
    saved = WORK / "frozen" / FROZEN
    for root in (saved, base.ROOT):
        if base.digest(root / f for f in intent.FILES) != FROZEN:
            raise ValueError("The discovery engine is no longer frozen")
    if (WORK/"frozen-id").read_text().strip()!=FROZEN:
        raise ValueError("Unexpected snapshot")
    return dict(model="qwen4", temperature=0, seed=42, max_steps=route_benchmark.discovery.MAX_STEPS,
        weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
        runner_sha256=FROZEN,
        resilient_sha256=base.digest(saved/f for f in kb.FILES[-3:]),
        memory_sha256=base.digest(saved/f for f in trace.FILES[-3:]),
        scope_sha256=base.digest(saved/f for f in intent.scope.FILES[-3:]),
        intent_sha256=base.digest(saved/f for f in intent.FILES[-3:]),
        holdout_sha256=base.digest([*(base.ROOT/f for f in CONTRACT),
                                    *(base.CASES/g/"snapshots.json" for g in GROUPS)]),
        manifest_sha256=base.digest(base.CASES/g/n for g in GROUPS for n in
                                   ("cases.json","oracle.mjs","preflight.json")),
        reference_sha256=base.digest([REFERENCE]))


def inputs():
    versions = {v["version"] for f in base.CASES.glob("*/cases.json") if f.parent.name not in GROUPS
                for t in json.loads(f.read_bytes()) for v in t["versions"]}
    ids, ports = set(), set()
    for group,category in zip(GROUPS,CATEGORIES,strict=True):
        tasks = json.loads((base.CASES/group/"cases.json").read_bytes())
        for t in tasks:
            if t["id"] in ids or t["category"] != category or not 1<=len(t["steps"])<=6:
                raise ValueError("Invalid task " + t["id"])
            ids.add(t["id"])
            location = set()
            for version in t["versions"]:
                u=urlsplit(version["url"])
                if u.hostname!="127.0.0.1" or u.port in ports or version["version"] in versions:
                    raise ValueError("Duplicate or non-local build " + t["id"])
                location.add(u._replace(netloc=""))
                ports.add(u.port)
                versions.add(version["version"])
            if len(location)!=1:
                raise ValueError("Different start pages " + t["id"])
    # Check every screened pair, but exclude calculators and computed quotes.
    # Only the shopping cart in "as" changes an application record.
    eligible={t["id"] for g in GROUPS for t in json.loads((base.CASES/g/"cases.json").read_bytes())
              if g!="as" or t["id"]=="cart-count"}
    entries = [entry for entry in kb.paired_entries(GROUPS,REFERENCE) if entry[0]["scenario"] in eligible]
    if len(entries)!=2*len(eligible) or len(eligible)<30:
        raise ValueError("Not enough distinct application defects")
    for i,entry in enumerate(entries,1):
        entry[0]["id"]=f"{i:03}"
    return entries


def run():
    run_id=WORK/"id"
    if run_id.exists():
        raise ValueError("Existing independent results preserved")
    start = pin()
    entries = inputs()
    print(len(entries)//2, "paired fixes", start, flush=True)
    route_benchmark.compare(entries, run_id, pin, trace.summarize,
        "폼 입력·필터·데이터 변경·비동기 로딩", True, baseline=scoped.run_agent,
        enhanced=assertion_intent.run_agent, resilient=True)


if __name__=="__main__":
    run()

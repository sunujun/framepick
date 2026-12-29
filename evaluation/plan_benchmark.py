"""Independent plan checking and targeted recovery. The fitted agents never see reference paths or labels."""

import argparse
import json
import secrets
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import compare_store
import discovery
import discovery_tracking
import functional
import verified
import qa_jobs
import qa_review
import vl_engine
from evaluation import functional_benchmark as old
from evaluation import intent_benchmark as intent
from evaluation.intent_benchmark import base, kb, trace
from qa_explore import ms

WORK = base.ROOT / "artifacts/plancheck"
GROUPS = ("ay", "az", "ba")
FROZEN = "7f4648a27ebdde6b09218c0e60071a0302b97f8ad6defa10f428d338d14247db"
FILES = (
    *old.FILES,
    "plan_review.py",
    "verified.py",
    "audit/checked.mjs",
    "audit/review-observations.mjs",
    "evaluation/plan_benchmark.py",
    "evaluation/plan_reference.mjs",
)


def freeze():
    if base.digest(base.ROOT / f for f in old.FILES) != FROZEN:
        raise ValueError("Previous agent changed")
    key = kb.freeze_files(WORK, FILES)
    marker = WORK / "frozen-id"
    if not marker.exists():
        marker.write_text(key)
    if marker.read_text().strip() != key:
        raise ValueError("Runner changed since freeze")
    return key


def pin(dev):
    groups = old.GROUPS if dev else GROUPS
    work = WORK / ("dev" if dev else "holdout")
    return dict(
        model="qwen4",
        temperature=0,
        seed=42,
        max_steps=6,
        weights_sha256=qa_review.MODEL.weight_sha256,
        runner_sha256=freeze(),
        previous_sha256=FROZEN,
        plancheck_sha256=base.digest(base.ROOT / f for f in FILES[-6:]),
        memory_sha256=base.digest(base.ROOT / f for f in trace.FILES[-3:]),
        scope_sha256=base.digest(base.ROOT / f for f in intent.scope.FILES[-3:]),
        manifest_sha256=base.digest(
            base.CASES / g / f
            for g in groups
            for f in ("cases.json", "snapshots.json", "oracle.mjs", "preflight.json")
        ),
        reference_sha256=base.digest([work / "reference.json"]),
    )


def inputs(dev):
    folder = WORK / ("dev" if dev else "holdout")
    refs = json.loads((folder / "reference.json").read_bytes())
    legacy = folder / "legacy.json"
    stripped = [{k: v for k, v in r.items() if k != "events"} for r in refs]
    if not legacy.exists():
        legacy.write_text(json.dumps(stripped, ensure_ascii=False, indent=2))
    if json.loads(legacy.read_bytes()) != stripped:
        raise ValueError("Inconsistent events")
    if dev:
        if refs != json.loads((old.WORK / "holdout/reference.json").read_bytes()):
            raise ValueError("Former benchmark changed")
        rows = kb.paired_entries(old.GROUPS, legacy)
    else:
        rows = kb.paired_entries(GROUPS, legacy)
    identity = {r["version"]: r["events"] for r in refs}
    if len(identity) != len(refs):
        raise ValueError("Repeated source SHA")
    tasks = {
        c["id"]: c
        for g in (old.GROUPS if dev else GROUPS)
        for c in json.loads((base.CASES / g / "cases.json").read_bytes())
    }
    result = []
    for row, spec, route, urls in rows:
        task = tasks[row["scenario"]]
        events = identity[row["version"]]
        if (
            not 1 <= len(events) <= 6
            or len(route) != len(events)
            or [a["op"] for a in events] != [x["action"] for x in task["steps"]]
        ):
            raise ValueError("Invalid trajectory")
        if set(spec) != {"goal", "width", "height", "url"}:
            raise ValueError("Unexpected hints")
        if len({urlsplit(v)._replace(netloc="") for v in urls.values()}) != 1:
            raise ValueError("Different pages")
        row["category"] = task["category"]
        result.append((row, spec, dict(agent=events, previous=events), urls))
    if not dev:
        known = {
            v["version"]
            for p in base.CASES.glob("*/cases.json")
            if p.parent.name not in GROUPS
            for c in json.loads(p.read_bytes())
            for v in c["versions"]
        }
        if known.intersection(identity):
            raise ValueError("Reuse of previous source")
    return result


def measure(method, addr, folder, row, spec, routes, stop):
    runner = functional.run_agent if method == "previous" else verified.run_agent
    start = time.perf_counter()
    with vl_engine.count_requests() as calls:
        try:
            raw = runner(addr, folder, row["id"], spec.copy(), stop, lambda *_: None)
        except (ValueError, RuntimeError) as exc:
            if isinstance(exc, RuntimeError) and "브라우저" not in str(exc):
                raise
            print("Interrupted", row["id"], method, str(exc)[:100], flush=True)
            raw = dict(
                reached=False,
                defect=None,
                ms=ms(start),
                steps=[],
                route=[],
                error=True,
                reason="브라우저 검사 중단",
                review=dict(
                    status="incomplete",
                    ms=0,
                    original_alert=False,
                    reason="브라우저 검사 중단",
                ),
            )
    raw["model_calls"] = calls["calls"]
    prefix = "previous_" if method == "previous" else ""
    # Decision, test and browser actions must be sealed before scoring.
    if raw["reached"] and raw["defect"] is True:
        t = time.perf_counter()
        module = functional if method == "previous" else verified
        row[prefix + "regression"] = module.generate(folder, row["id"], spec, raw)
        row[prefix + "generation_ms"] = ms(t)
    return base.scored(raw, routes[method])


def run(dev=False):
    work = WORK / ("dev" if dev else "holdout")
    marker = work / "id"
    if marker.exists():
        raise RuntimeError("Run already preserved")
    protocol = pin(dev)
    entries = inputs(dev)
    if not dev:
        ids = [
            r["id"]
            for r in json.loads((WORK / "sources.json").read_bytes())["eligible"]
        ]
        if ids != [t[0]["scenario"] for t in entries[::2]]:
            raise ValueError("Cohort differs from provenance")
    rows = [i[0] for i in entries]
    now = datetime.now(timezone.utc)
    key = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    root = base.DATA / "journeys" / key
    root.mkdir(parents=True, mode=0o700)
    (root / "previous").mkdir(mode=0o700)
    methods = ["agent"] if dev else ["previous", "agent"]
    report = dict(
        id=key,
        title=(
            "계획 검증 · 기존 33건 회귀 검사"
            if dev
            else f"독립 계획 검증과 원인별 복구 · 독립 평가 {len(rows) // 2}개 프로젝트"
        ),
        created=now.isoformat(),
        mode="benchmark",
        discovery=True,
        purpose=True,
        recovery=True,
        separate=True,
        resilient=True,
        scoped=True,
        compiled=True,
        memory=True,
        functional=True,
        checked=True,
        development=dev,
        phase="검사 준비",
        status="running",
        total=len(rows) * len(methods),
        done=0,
        protocol=protocol,
        loads={},
        summary={},
        cases=rows,
    )

    def save():
        qa_jobs.save(root, report)

    save()
    marker.write_text(key)
    print("Run", key, len(rows), methods, protocol["runner_sha256"], flush=True)
    try:
        tests = []
        for m in methods:
            folder = root / ("previous" if m == "previous" else "")
            report["phase"] = (
                "기존 AI 계획과 Playwright 검증"
                if m == "previous"
                else "독립 계획 검증과 원인별 복구"
            )
            save()
            with qa_review.session(root, threading.Event()) as (addr, load, stop):
                report["loads"][m] = load
                for row, spec, routes, urls in entries:
                    stop()
                    out = measure(m, addr, folder, row, spec, routes, stop)
                    if m == "agent":
                        for step in out["steps"]:
                            step["image"] = (
                                f"/api/journeys/{key}/images/" + step["image"]
                            )
                    row[m] = out
                    meta = row.get(
                        "previous_regression" if m == "previous" else "regression"
                    )
                    if meta:
                        tests.append((m, folder, row, urls, meta))
                    report["done"] += 1
                    save()
                    print(
                        m,
                        row["id"],
                        round(out["ms"]),
                        out["defect"],
                        out["reached"],
                        flush=True,
                    )
        report["phase"] = "생성한 테스트를 수정 전후 버전에서 재생"
        report["total"] += 2 * len(tests)
        save()
        for m, folder, row, urls, meta in tests:
            for build in ("before", "after"):
                meta[build] = discovery.replay(folder, meta, urls[build])
                report["done"] += 1
                save()
                print("replay", m, row["id"], build, meta[build]["status"], flush=True)
            meta["source"] = meta[row["build"]]
            meta["verified"] = bool(
                row[m]["reached"]
                and row["truth"]
                and row["build"] == "before"
                and meta["before"]["status"] == "red"
                and meta["after"]["status"] == "green"
            )
        if pin(dev) != protocol:
            raise RuntimeError("Inputs changed during measurement")
        report["summary"] = {
            m: trace.summarize(rows, m, report["loads"][m]) for m in methods
        }
        report.update(status="complete", phase="검증 완료")
        save()
    except BaseException:
        report.update(status="failed", phase="중단", error="측정 중단")
        save()
        raise
    if not dev:
        report["tracking"] = discovery_tracking.record(base.DATA, report)
        report["mlflow"] = compare_store.mlflow_url(report)
        save()
        print(report["mlflow"], flush=True)
    (work / "done").write_text(key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    if args.freeze:
        print(freeze())
    else:
        run(args.dev)

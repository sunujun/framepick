"""Single, explicitly non-blind follow-up on the completed observed project set."""

import json
import secrets
import threading
from datetime import datetime, timezone

import compare_store
import discovery
import qa_jobs
import qa_review
import site_experiments
from evaluation import plan_benchmark as benchmark
from evaluation.plan_benchmark import base, kb, trace
from evaluation.verify_plan import verify

WORK = benchmark.WORK / "post"
FILES = (*benchmark.FILES, "evaluation/plan_recheck.py")


def pin(first):
    if base.digest(base.ROOT / f for f in benchmark.old.FILES) != benchmark.FROZEN:
        raise ValueError("The original baseline must stay fixed")
    digest = kb.freeze_files(WORK, FILES)
    marker = WORK / "frozen-id"
    if not marker.exists():
        marker.write_text(digest)
    if marker.read_text().strip() != digest:
        raise ValueError("Follow-up implementation changed")
    return dict(
        first["protocol"],
        runner_sha256=digest,
        plancheck_sha256=base.digest(base.ROOT / f for f in FILES[-7:]),
    )


def run():
    first_audit = verify()
    first = json.loads(
        (base.DATA / "journeys" / first_audit["id"] / "report.json").read_bytes()
    )
    marker = WORK / "id"
    if marker.exists():
        raise RuntimeError("Preserve existing recheck")
    protocol = pin(first)
    entries = benchmark.inputs(False)
    rows = [e[0] for e in entries]
    assert all(
        new["version"] == old["version"] and new["goal"] == old["goal"]
        for new, old in zip(rows, first["cases"], strict=True)
    )
    now = datetime.now(timezone.utc)
    key = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    folder = base.DATA / "journeys" / key
    folder.mkdir(parents=True, mode=0o700)
    report = dict(
        id=key,
        created=now.isoformat(),
        title="계획 검증 보완 · 이미 확인한 33건 재검사",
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
        development=True,
        observed_cohort=first["id"],
        status="running",
        done=0,
        total=len(rows),
        phase="보완 후 동일 표본 재검사",
        protocol=protocol,
        loads={},
        summary={},
        cases=rows,
    )

    def save():
        qa_jobs.save(folder, report)

    save()
    marker.write_text(key)
    print("Run", key, protocol["runner_sha256"], flush=True)
    try:
        tests = []
        with qa_review.session(folder, threading.Event()) as (addr, load, stop):
            report["loads"]["agent"] = load
            for row, spec, routes, urls in entries:
                stop()
                result = benchmark.measure(
                    "agent", addr, folder, row, spec, routes, stop
                )
                for step in result["steps"]:
                    step["image"] = f"/api/journeys/{key}/images/" + step["image"]
                row["agent"] = result
                if row.get("regression"):
                    tests.append((row, urls))
                report["done"] += 1
                save()
                print(
                    "agent",
                    row["id"],
                    round(result["ms"]),
                    result["defect"],
                    result["reached"],
                    flush=True,
                )
        report["phase"] = "회귀 테스트 재실행"
        report["total"] += len(tests) * 2
        save()
        for row, urls in tests:
            meta = row["regression"]
            for build in ("before", "after"):
                meta[build] = discovery.replay(folder, meta, urls[build])
                report["done"] += 1
                save()
                print("replay", row["id"], build, meta[build]["status"], flush=True)
            meta["source"] = meta[row["build"]]
            meta["verified"] = bool(
                row["agent"]["reached"]
                and row["truth"]
                and row["build"] == "before"
                and meta["before"]["status"] == "red"
                and meta["after"]["status"] == "green"
            )
        assert protocol == pin(first)
        report["summary"] = {"agent": trace.summarize(rows, "agent", load)}
        report.update(status="complete", phase="동일 표본 재검사 완료")
        save()
    except BaseException:
        report.update(status="failed", phase="중단", error="재검사 중단")
        save()
        raise
    (WORK / "done").write_text(key)
    track()


def track():
    # Keep the non-blind evaluation out of the original experiment's comparison.
    checked = verify(followup=True)
    original = verify()
    first = json.loads(
        (base.DATA / "journeys" / original["id"] / "report.json").read_bytes()
    )
    source = first["tracking"]
    report = json.loads(
        (base.DATA / "journeys" / checked["id"] / "report.json").read_bytes()
    )
    assert report["observed_cohort"] == original["id"]
    client = site_experiments.client_for(base.DATA)
    params = dict(
        **report["protocol"],
        cohort="seen",
        source_run=source["parent_id"],
        method="followup",
        score_unit="percent",
        time_unit="milliseconds",
    )
    metrics = {k: v for k, v in checked["summary"]["agent"].items() if v is not None}
    for stage in ("plan", "browser"):
        for key in ("stages", "recovered"):
            metrics[stage + "." + key] = checked["reviews"]["agent"][key].get(stage, 0)
    marker = WORK / "tracking.json"
    if marker.exists():
        info = json.loads(marker.read_bytes())
    else:
        run = client.create_run(
            source["experiment_id"],
            run_name="Development recheck · 33 already inspected projects",
            tags={
                "mlflow.user": "framepick-local",
                "mlflow.source.name": "Framepick",
                "observed_set": "true",
                "followup_report_id": checked["id"],
            },
        )
        info = dict(experiment_id=source["experiment_id"], parent_id=run.info.run_id)
        try:
            site_experiments.log(client, run.info.run_id, params, metrics, {})
            client.set_terminated(run.info.run_id)
        except BaseException:
            client.set_terminated(run.info.run_id, status="FAILED")
            raise
        info["url"] = compare_store.mlflow_url({"tracking": info})
        marker.write_text(json.dumps(info, indent=2))
    saved = client.get_run(info["parent_id"])
    assert saved.info.status == "FINISHED" and saved.data.metrics == metrics
    assert saved.data.tags["followup_report_id"] == checked["id"]
    assert all(saved.data.params[k] == str(v) for k, v in params.items())
    print(info["url"])


if __name__ == "__main__":
    run()

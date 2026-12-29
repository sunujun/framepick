"""Independent end-to-end timing for a locally recorded Fold comparison.

Run from the project root with .venv/bin/python -m evaluation.time_fold_qa RUN_ID
Each arm opens a fresh model session and browser set. No reuse of classifications,
images or replay results. The reference is read only to validate comparability.
"""
import argparse
import json
import os
import tempfile
import threading
import time
from pathlib import Path

import qa_explore
import qa_jobs
import qa_review
import site_experiments


def needs_review(rows, method):
    if method == "assisted":
        return rows
    return [r for r in rows if r["probe"]["defect"] is None]


def alert(row, method):
    dom = row["probe"]["defect"] if method == "explored" else None
    return row["generic"]["defect"] or (row["ai"]["defect"] is True if dom is None else dom)


def counts(rows, method):
    stats = dict(tp=0, fp=0, tn=0, fn=0)
    for row in rows:
        flag = alert(row, method)
        stats[("t" if flag == row["truth"] else "f") + ("p" if flag else "n")] += 1
    stats.update(recall=round(100 * stats["tp"] / (stats["tp"] + stats["fn"]), 2),
                 fpr=round(100 * stats["fp"] / (stats["fp"] + stats["tn"]), 2))
    return stats


def run_arm(data, method, reference):
    fixtures = qa_jobs.fixtures(verify=True)
    if not fixtures or fixtures["boardSha256"] != reference["protocol"]["board_sha256"]:
        raise RuntimeError("Fold 실험 서버 또는 보드가 다릅니다.")
    config = dict(mode="fold", fixtures=fixtures)
    def progress(i, n):
        if i == n or i % 5 == 0:
            print(method, i, "/", n, flush=True)

    with tempfile.TemporaryDirectory(dir=data / "qa") as temp:
        folder = Path(temp)
        start = time.perf_counter()
        with qa_review.session(folder, threading.Event()) as (address, load, check):
            if method == "explored":
                config["plans"] = qa_explore.plan(config, address, check, progress)
            rows, meta = qa_jobs.capture(config, folder, progress)
            visual = needs_review(rows, method)
            qa_review.judge(folder, visual, lambda i: progress(i,len(visual)), address, check)
            for row in rows:
                if "generic" not in row:
                    row["generic"] = dict(defect=any(not c["passed"] for c in row["checks"]
                                                     if c["source"] == "common"))
        metrics = counts(rows, method)
        metrics.update(wall_ms=qa_explore.ms(start), load_ms=load, visual_calls=len(visual))
        if method == "explored":
            replay = qa_explore.generate(folder, config, rows)
            metrics.update(with_replay_ms=qa_explore.ms(start), replay_ms=replay["ms"],
                           generated=replay["generated"],
                           confirmed=sum(r["before"] == "fail" and r["after"] == "pass"
                                         for r in replay["results"]))
        # Oracle and reference are never passed to the planner.
        def signature(sample):
            return [(r["scenario"], r["version"], r["truth"]) for r in sample]
        if (signature(rows) != signature(reference["cases"]) or not qa_jobs.fixtures(verify=True)
                or meta["engines"] != reference["protocol"]["engines"]):
            raise RuntimeError("재현 상태가 변경되어 별도 측정에 포함하지 않습니다.")
        metrics["decision_changes"] = sum(alert(row, method) != old[method]["defect"]
                                          for row, old in zip(rows, reference["cases"], strict=True))
        return metrics


def main():
    parser = argparse.ArgumentParser(description="Fold 독립 실행 시간 측정")
    parser.add_argument("run_id")
    parser.add_argument("--mode", choices=("both", "explored", "assisted"), default="both")
    args = parser.parse_args()
    data = Path(os.getenv("FRAMEPICK_DATA", ".local")).resolve()
    ref = qa_jobs.load(data, args.run_id)
    if ref["status"] != "complete" or ref["mode"] != "fold" or "explored" not in ref["summary"]:
        parser.error("완료된 Fold AI 탐색 보고서를 지정하세요.")
    paths = dict(scenario=qa_jobs.SCENARIOS, runner=qa_jobs.RUNNER, planner=Path(qa_explore.__file__),
                 judge=Path(qa_review.__file__), probe=qa_jobs.ROOT / "audit/qa-probes.mjs",
                 generator=qa_jobs.ROOT / "audit/qa-regression.mjs")
    for name, path in paths.items():
        if qa_jobs.digest(path.read_bytes()) != ref["protocol"][name+"_sha256"]:
            parser.error("측정 코드가 달라졌습니다. 먼저 Fold 재검사를 실행하세요.")
    modes = ["assisted", "explored"] if args.mode == "both" else [args.mode]
    metrics = {}
    for method in modes:
        result = run_arm(data, method, ref)
        print(method, result, flush=True)
        metrics.update({method+"."+k: v for k, v in result.items()})
    client = site_experiments.client_for(data)
    parent = client.get_run(ref["tracking"]["parent_id"])
    if parent.data.tags.get("qa_report_id") != ref["id"] or parent.info.status != "FINISHED":
        raise ValueError("기존 MLflow 비교 실험을 확인하세요.")
    rid = client.create_run(parent.info.experiment_id, run_name="Fold · independent wall clock",
                            tags={"mlflow.parentRunId": parent.info.run_id, "mlflow.user":"framepick-local",
                                  "mlflow.source.name":"Framepick"}).info.run_id
    try:
        site_experiments.log(client, rid, dict(order=",".join(modes),scope="common",
            cases=len(ref["cases"]), includes="load-browser-checks-oracle-cleanup",
            script_sha256=qa_jobs.digest(Path(__file__).read_bytes())), metrics, {})
        if client.get_run(rid).data.metrics != metrics:
            raise ValueError("독립 실행 메트릭이 다릅니다.")
        client.set_terminated(rid)
    except BaseException:
        client.set_terminated(rid, "FAILED")
        raise
    result=dict(run_id=rid, parent_id=parent.info.run_id, metrics=metrics)
    if args.mode=="both":
        target=qa_jobs.directory(data,args.run_id) / "wall.json"
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False, mode="w") as f:
            json.dump(result, f)
        os.replace(f.name,target)
    print(json.dumps(result))


if __name__ == "__main__":
    main()

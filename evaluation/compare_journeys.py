"""Run the frozen local holdout across three real browser pipelines."""
from datetime import datetime, timezone
import argparse
import hashlib
import re
import json
from pathlib import Path
import secrets
import tempfile
import threading
import time

import compare_store
import journeys
import qa_explore
import qa_jobs
import qa_review

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "artifacts/journeys"
METHODS = ("agent", "single", "guided")


def cases(preflight):
    for ref in json.loads(preflight.read_bytes()):
        tasks = json.loads((INPUT / ref["group"] / "cases.json").read_bytes())
        task, = [t for t in tasks if t["id"] == ref["id"]]
        (index, version), = [(i,v) for i,v in enumerate(task["versions"]) if v["version"] == ref["version"]]
        if (not isinstance(ref["defect"], bool) or len(ref["trace"]) != len(task["steps"])
                or len(ref["trace"]) < 2 or index > 1):
            raise ValueError("기준 경로와 정답을 확인하세요.")
        spec = {k: task[k] for k in ("goal", "width", "height")}
        spec["url"] = version["url"]
        yield task, ref, spec, index


def prior(spec, steps, address, folder, check):
    start = time.perf_counter()
    config = dict(mode="custom", auto=not steps, url=spec["url"], goal=spec["goal"],
                  viewport="mobile" if spec["width"] == 390 else "desktop", checks=[],
                  steps=[{"value":"", **s} for s in steps])
    try:
        config["plans"] = qa_explore.plan(config, address, check, lambda *_:None)
    except RuntimeError as exc:
        if steps or "직접 조작 순서를 지정하세요" not in str(exc):
            raise
        return dict(defect=None, reached=False, reason=str(exc), ms=qa_explore.ms(start))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        rows, _ = qa_jobs.capture(config, Path(tmp), lambda *_:None)
        row, = rows
        probe = row["probe"]
        if probe["defect"] is None:
            qa_review.judge(Path(tmp), rows, lambda *_:None, address, check)
            decision, reason = row["explored"]["defect"], row["ai"]["reason"]
        else:
            decision = probe["defect"] or any(not c["passed"] for c in row["checks"])
            reason = probe["reason"]
    # All frozen holdout paths require >=2 events. One click cannot complete them.
    return dict(defect=decision if steps else None, raw=decision, reached=bool(steps),
                reason=reason if steps else "한 번의 클릭 후 종료", ms=qa_explore.ms(start),
                kind=probe["kind"])


def run(*, independent=False, reuse=None, recheck=None):
    preflight = INPUT / ("independent.json" if independent else "preflight.json")
    if reuse and (independent or not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}",reuse)):
        raise ValueError("새 검증 세트는 세 방식 모두 직접 실행해야 합니다.")
    data = ROOT / ".local"
    created = datetime.now(timezone.utc)
    key = created.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    folder = data / "journeys" / key
    folder.mkdir(mode=0o700, parents=True)
    (INPUT / "id").write_text(key)
    inputs = [INPUT/"preflight.json",INPUT/"independent.json"] if recheck else [preflight]
    chunks = [list(cases(path)) for path in inputs]
    items = [entry for chunk in chunks for entry in chunk]
    paths = [ROOT/x for x in ("journeys.py", "journey_browser.py", "audit/journey.mjs",
             "qa_review.py", "qa_explore.py", "qa_jobs.py", "audit/qa.mjs",
             "audit/qa-probes.mjs","audit/qa-discover.mjs")] + [Path(__file__), ROOT/"journey_intent.py"]
    manifests = sorted({INPUT / ref["group"] / name for _,ref,_,_ in items
                        for name in ("cases.json","oracle.mjs")})
    def digest(files):
        return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
    protocol = dict(model="qwen4", seed=42, temperature=0, max_steps=journeys.MAX_STEPS,
                    runner_sha256=digest(paths), manifest_sha256=digest(manifests),
                    preflight_sha256=digest(inputs),
                    weights_sha256=qa_review.MODEL.weight_sha256)
    rows = [dict(id=f"{n:03}", title=t["title"], project=t["project"], scenario=t["id"],
                 source=t["source"], goal=t["goal"], version=ref["version"],
                 build=("before","after")[i], truth=ref["defect"], evidence=ref["evidence"])
            for n,(t,ref,_,i) in enumerate(items,1)]
    title = "추가 검증" if independent else "계획 분리 후 재측정" if reuse else "표준 비교"
    baseline_ids = recheck or ([reuse] if reuse else [])
    previous = []
    if recheck:
        if independent or reuse:
            raise ValueError("전체 재검사는 다른 모드와 함께 사용할 수 없습니다.")
        title = "전체 재검사"
    if baseline_ids:
        originals = []
        for old_id, chunk, reference in zip(baseline_ids, chunks, inputs, strict=True):
            if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}",old_id):
                raise ValueError("잘못된 실행 번호입니다.")
            original = data/"journeys"/old_id/"report.json"
            prior_run = json.loads(original.read_bytes())
            files = sorted({INPUT/r["group"]/n for _,r,_,_ in chunk for n in ("cases.json","oracle.mjs")})
            old_protocol = prior_run["protocol"]
            if (prior_run["status"]!="complete" or prior_run["id"]!=old_id or
                old_protocol["weights_sha256"]!=protocol["weights_sha256"] or
                old_protocol["manifest_sha256"]!=digest(files) or
                old_protocol["preflight_sha256"]!=digest([reference]) or
                len(chunk)!=len(prior_run["cases"])):
                raise ValueError("비교하려는 실험의 입력이나 모델 버전이 다릅니다.")
            previous.append(prior_run)
            originals.append(original)
        protocol["baseline_sha256"]=digest(originals)
    report = dict(id=key, title=f"{title} · {len({t['project'] for t in rows})}개 프로젝트",
                  mode="benchmark", independent=independent, reuse=reuse, recheck=recheck,
                  created=created.isoformat(), status="running", done=0, total=len(items)*len(METHODS),
                  phase="모델 준비", protocol=protocol, cases=rows, summary={}, loads={})
    qa_jobs.save(folder,report)
    try:
        for mode in METHODS:
            if previous and mode != "agent":
                old_rows = [r for run in previous for r in run["cases"]]
                for row, old in zip(rows,old_rows,strict=True):
                    if any(row[k]!=old[k] for k in ("project","scenario","version","goal","truth")):
                        raise ValueError("기존 기록의 경로가 다릅니다.")
                    row[mode] = old[mode]
                load = round(sum(run["loads"][mode] for run in previous),2)
                report["summary"][mode]=journeys.summarize(rows,mode,load)
                report["loads"][mode]=load
                report["done"]+=len(rows)
                continue
            report["loads"][mode] = 0
            offset = 0
            for chunk in chunks:
                with qa_review.session(folder, threading.Event()) as (addr, load, check):
                    print(mode, "start", load, flush=True)
                    report["loads"][mode] = round(report["loads"][mode]+load,2)
                    for row,(task,ref,spec,_) in zip(rows[offset:offset+len(chunk)],chunk,strict=True):
                        check()
                        if mode == "agent":
                            res = journeys.run_agent(addr, folder, row["id"], spec, check, lambda *_:None)
                            for s in res["steps"]:
                                s["image"] = f"/api/journeys/{key}/images/{s['image']}"
                            if not journeys.match(res["route"], ref["trace"]):
                                res.update(raw=res["defect"], defect=None, reached=False,
                                           reason="기준 동작과 다름 · "+res["reason"])
                        else:
                            res = prior(spec, task["steps"] if mode == "guided" else [], addr, folder, check)
                        row[mode] = res
                        print(mode,row["id"],res["ms"],res["reached"],res["defect"],res["reason"][:70],flush=True)
                        report.update(done=report["done"]+1, phase=mode)
                        qa_jobs.save(folder,report)
                offset += len(chunk)
            report["summary"][mode] = journeys.summarize(rows,mode,report["loads"][mode])
        if digest(paths) != protocol["runner_sha256"] or digest(manifests) != protocol["manifest_sha256"]:
            raise RuntimeError("측정 도중 실험 코드가 변경됐습니다.")
        report.update(status="complete",phase="비교 완료")
        qa_jobs.save(folder,report)
    except Exception:
        report.update(status="failed",error="비교 실행이 중단되었습니다.")
        qa_jobs.save(folder,report)
        raise
    import journey_tracking
    report["tracking"] = journey_tracking.record(data,report)
    report["mlflow"] = compare_store.mlflow_url(report)
    qa_jobs.save(folder,report)
    print(report["summary"],report["mlflow"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--independent",action="store_true")
    parser.add_argument("--reuse",help="Use old single/guided measurements for the identical primary set")
    parser.add_argument("--recheck", nargs=2, metavar=("PRIMARY_ID","SECONDARY_ID"),
                        help="Re-measure agent on both cohorts with both original baselines")
    run(**vars(parser.parse_args()))

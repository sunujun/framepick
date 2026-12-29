"""Measure actual discovery with and without blind goal validation. Two fresh runs."""
from datetime import datetime, timezone
import argparse
from pathlib import Path
from contextlib import nullcontext

import vl_engine
import secrets
from shutil import copyfile
import threading
import time

import compare_store
import discovery
import discovery_tracking
import qa_jobs
import qa_review
import route_review
from qa_explore import ms
from evaluation import discovery_benchmark as base

WORK = base.ROOT / "artifacts/purpose"


def corpus(holdout, additional=False):
    if holdout and additional:
        raise ValueError("Choose one cohort")
    if additional:
        return ("klm", WORK/"additional.json")
    return ("ij", WORK/"holdout.json") if holdout else ("fgh", WORK/"reference.json")


FILES = (*base.FILES, "route_review.py", "evaluation/route_benchmark.py", "discovery_tracking.py")
METHODS = ("previous","agent")


def protocol(holdout=False,additional=False):
    groups,reference=corpus(holdout,additional)
    return dict(model="qwen4",temperature=0,seed=42,max_steps=discovery.MAX_STEPS,
                weights_sha256=qa_review.MODEL.weight_sha256,
                runner_sha256=base.digest(base.ROOT/n for n in FILES),
                manifest_sha256=base.digest(base.CASES/g/n for g in groups
                                            for n in ("cases.json","oracle.mjs")),
                reference_sha256=base.digest([reference]))


def summarize(rows, method, load):
    prefix = "previous_" if method == "previous" else ""
    views = [dict(row,agent=row[method],regression=row.get(prefix+"regression"),
                  generation_ms=row.get(prefix+"generation_ms",0)) for row in rows]
    stats = base.summarize(views,"agent",load)
    reviews = [r[method]["review"] for r in rows if "review" in r[method]]
    stats.update(reproduction_rate=round(100*stats["verified"]/stats["generated"],2)
                 if stats["generated"] else None,
                 review_ms=round(sum(r["ms"] for r in reviews),2),
                 rejected=sum(r["status"] in ("target","operation") for r in reviews),
                 held=sum(r["status"] in ("uncertain","unavailable") for r in reviews),
                 suppressed=sum(r["original_alert"] and r["status"]!="aligned" for r in reviews))
    return stats


def run(holdout=False,additional=False):
    entries=list(base.load_cases(*corpus(holdout,additional)))
    path=WORK/("id-additional" if additional else "id-holdout" if holdout else "id")
    return compare(entries,path,lambda:protocol(holdout,additional),summarize,
                   "검사 목적 검증",holdout or additional)


def compare(entries,path,pin,summary,title,independent,*,enhanced=None,baseline=None,resilient=False,previous_snapshot=None):
    now=datetime.now(timezone.utc)
    key=now.strftime("%Y%m%d-%H%M%S-")+secrets.token_hex(4)
    root=base.DATA/"journeys"/key
    root.mkdir(parents=True,mode=0o700)
    (root/"previous").mkdir(mode=0o700)
    rows=[item[0] for item in entries]
    label=f"{title} · {len(set(r['project'] for r in rows))}개 프로젝트"
    if independent:
        label+=" · 독립 검증"
    report=dict(id=key,created=now.isoformat(),title=label,mode="benchmark",discovery=True,
                purpose=True,status="running",phase="모델 준비",done=0,total=2*len(entries),
                protocol=pin(),loads={},summary={},cases=rows)
    if enhanced:
        report["recovery"]=True
    if baseline:
        report["separate"]=True
    if resilient:
        report["resilient"]=True
    if "memory_sha256" in report["protocol"]:
        report["memory"]=True
    if "scope_sha256" in report["protocol"]:
        report["scoped"]=True
    if "intent_sha256" in report["protocol"]:
        report["compiled"]=True
    if previous_snapshot:
        if independent or not resilient or previous_snapshot.get("recheck"):
            raise ValueError("Only development comparisons may reference the original run")
        report["recheck"]=[previous_snapshot["id"]]
    def save():
        qa_jobs.save(root,report)
    save()
    path.write_text(key)
    try:
        tests=[]
        for method in METHODS:
            prev=method=="previous"
            runner=discovery.run_agent if prev else route_review.run_agent
            if enhanced:
                runner=(baseline or route_review.run_agent) if prev else enhanced
            prefix="previous_" if prev else ""
            folder=root/"previous" if prev else root
            report["phase"]="기존 경로 자동 발견" if prev else "경로 발견 및 목적 검증"
            if enhanced:
                report["phase"]="기존 목적 검증" if prev else "재탐색과 화면 교차 검증"
            if baseline:
                report["phase"]="기존 재탐색" if prev else "동작 검증과 의미 판단 분리"
            if resilient:
                report["phase"]="동작·의미 분리" if prev else "키보드 탐색과 미판정 복구"
            if report.get("memory"):
                report["phase"]="기존 자동 복구" if prev else "첫 화면과 조작 이력 기반 복구"
            if report.get("scoped"):
                report["phase"]="이력 기반 복구" if prev else "소속 영역과 목적지 확인"
            if report.get("compiled"):
                report["phase"]="영역 기반 검사" if prev else "목적별 검증 조건 대조"
            save()
            if prev and previous_snapshot:
                source=base.DATA/"journeys"/previous_snapshot["id"]/"previous"
                report["loads"][method]=previous_snapshot["loads"][method]
                for row,stored in zip(rows,previous_snapshot["cases"],strict=True):
                    if any(stored[k]!=row[k] for k in row):
                        raise ValueError("Baseline and reference differ")
                    row["previous"]=stored["previous"]
                    # Preserve first-attempt screenshots as well as the final
                    # route. The independent verifier checks both sets of hashes.
                    frames=list(row["previous"]["steps"])
                    for retry in row["previous"].get("retries",[]):
                        frames.extend(retry.get("steps",[]))
                    for frame in frames:
                        name=frame["image"]
                        if Path(name).name!=name or (source/name).is_symlink():
                            raise ValueError("Invalid baseline capture")
                        copyfile(source/name,folder/name)
                    if "previous_regression" in stored:
                        meta=stored["previous_regression"]
                        name=meta["file"]
                        copyfile(source/name,folder/name)
                        row["previous_generation_ms"]=stored["previous_generation_ms"]
                        row["previous_regression"]={k:meta[k] for k in ("file","sha256")}
                        tests.append((method,folder,row,meta,row["previous_regression"]))
                    report["done"]+=1
                save()
                continue
            with qa_review.session(root,threading.Event()) as (addr,load,check):
                report["loads"][method]=load
                print(method,load,flush=True)
                for row,spec,trace,pair in entries:
                    check()
                    t=time.perf_counter()
                    attempt={}
                    run_spec=spec.copy()
                    if report.get("memory"):
                        run_spec["_record_retry"]=lambda retry, delayed: attempt.update(retries=[retry],patience=delayed)
                    try:
                        with vl_engine.count_requests() if baseline else nullcontext() as calls:
                            result=runner(addr,folder,row["id"],run_spec,check,lambda *_:None)
                    except (RuntimeError,ValueError) as exc:
                        if isinstance(exc,RuntimeError) and '브라우저' not in str(exc):
                            raise
                        print("inconclusive",method,row["id"],str(exc)[:120],flush=True)
                        result=dict(reached=False,defect=None,ms=ms(t),steps=[],route=[],
                                    error=True,reason="탐색 실행 중단",**attempt)
                        if enhanced or not prev:
                            result=route_review.review(addr,spec["goal"],result)
                    if baseline:
                        result["model_calls"]=calls["calls"]
                    if not prev:
                        for step in result["steps"]:
                            step["image"]=f'/api/journeys/{key}/images/{step["image"]}'
                    # Generate before looking at the human reference trace or the label.
                    if result["defect"] is True and result["reached"]:
                        started=time.perf_counter()
                        test=discovery.generate(folder,row["id"],spec,result)
                        row[prefix+"generation_ms"]=ms(started)
                        row[prefix+"regression"]=test
                        tests.append((method,folder,row,pair,test))
                    row[method]=base.scored(result,trace)
                    report["done"]+=1
                    save()
                    print(method,row["id"],result["ms"],result.get("review",{}).get("status","-"),flush=True)
        report.update(phase="양쪽 테스트를 수정 전후 버전에서 재생",total=report["total"]+2*len(tests))
        save()
        for method,folder,row,pair,test in tests:
            for build in ("before","after"):
                if previous_snapshot and method=="previous":
                    test[build]=pair[build]  # Copy both historical replay outcomes and their original timings.
                else:
                    test[build]=discovery.replay(folder,test,pair[build])
                report["done"]+=1
                print(method,row["id"],build,test[build]["status"],flush=True)
                save()
            test["source"]=test[row["build"]]
            peer,=[r for r in rows if r["project"]==row["project"] and
                   r["scenario"]==row["scenario"] and r["build"]!=row["build"]]
            test["verified"]=bool(row[method]["reached"] and row["truth"] and not peer["truth"]
                                  and row["build"]=="before" and test["before"]["status"]=="red"
                                  and test["after"]["status"]=="green")
        if pin()!=report["protocol"]:
            raise RuntimeError("평가 중 입력 변경")
        report["summary"]={m:summary(rows,m,report["loads"][m]) for m in METHODS}
        report.update(status="complete",phase="검증 완료")
        save()
    except BaseException:
        report.update(status="failed",error="실험이 중단되었습니다.")
        save()
        raise
    report["tracking"]=discovery_tracking.record(base.DATA,report)
    report["mlflow"]=compare_store.mlflow_url(report)
    save()
    print(report["mlflow"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    split=parser.add_mutually_exclusive_group()
    split.add_argument("--holdout",action="store_true")
    split.add_argument("--additional",action="store_true")
    run(**vars(parser.parse_args()))

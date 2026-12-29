"""Local serialized browser QA jobs. No commands or JS are accepted from the client."""
import hashlib
import http.client
import json
import logging
import os
import re
import secrets
import signal
import socket
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import compare_store
import qa_review as review
import qa_explore as explore

ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "audit/qa.mjs"
SCENARIOS = ROOT / "evaluation/fold_qa_scenarios.mjs"
_logger = logging.getLogger(__name__)
_lock = threading.RLock()
_active = None
_thread = None
_stop = threading.Event()
REVISIONS = ["c9a4620a9f2df4f749ad37f90294af8ffd056871","4142daab5284e5fb196cbae9deb04e1bc11ba9a8"]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fixtures(*, verify=False):
    for p in sorted((ROOT/"artifacts/foldqa/fixtures").glob("run-*/manifest.json"),
                    key=lambda f:f.stat().st_mtime, reverse=True):
        try:
            f=json.loads(p.read_bytes())
            if [b["revision"] for b in f["versions"]]!=REVISIONS:
                continue
            for b,port in zip(f["versions"],(4731,4732),strict=True):
                if b["port"]!=port or b["url"]!=f"http://127.0.0.1:{port}/?p=orbit":
                    raise ValueError
                os.kill(b["pid"],0)
                if not verify:
                    # A PID can have been reused since the fixture was built.
                    with socket.create_connection(("127.0.0.1",port),timeout=.4):
                        pass
                if verify:
                    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                    try:
                        conn.request("GET","/api/board")
                        response=conn.getresponse()
                        if response.status!=200 or digest(response.read(1_000_000))!=f["boardSha256"]:
                            raise ValueError
                    finally:
                        conn.close()
            return f
        except (ValueError,KeyError,OSError,TypeError,http.client.HTTPException):
            continue
    return None


def directory(data,key):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}",key):
        raise FileNotFoundError
    folder=data/"qa"/key
    if folder.is_symlink():
        raise FileNotFoundError
    return folder


def save(folder,report):
    tmp=folder/"report.tmp"
    tmp.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))
    tmp.replace(folder/"report.json")


def load(data,key):
    report=json.loads((directory(data,key)/"report.json").read_bytes())
    with _lock:
        if report["status"]=="running" and _active!=(data,key):
            report.update(status="failed",error="앱이 종료돼 이전 검사가 중단됐습니다.")
    return report


def traces(events):
    rows=[e["row"] for e in events if e["event"]=="case"]
    if (not events or events[0]["event"]!="planned" or events[-1]["event"]!="done"
        or not rows or events[0]["total"]!=len(rows) or len(events)!=len(rows)+2
        or [r["id"] for r in rows]!=[f"{i+1:03}" for i in range(len(rows))]):
        raise RuntimeError("브라우저 검사 기록이 완전하지 않습니다.")
    return rows,events[-1]


def capture(config,folder,progress):
    # A short-lived process group bounds stuck browsers. The config (which can
    # include local form inputs) is only passed on stdin, never via argv/logs.
    env={k:v for k,v in os.environ.items() if k in (
        "PATH","HOME","TMPDIR","USER","LANG","PLAYWRIGHT_BROWSERS_PATH",
        "FRAMEPICK_PORT","FRAMEPICK_TRACKING_PORT")}
    with tempfile.TemporaryFile(dir=folder) as output:
        proc=subprocess.Popen(["node",str(RUNNER),str(folder)],cwd=ROOT,env=env,
            stdin=subprocess.PIPE,stdout=output,stderr=subprocess.DEVNULL,start_new_session=True)
        events=[]
        start=time.monotonic()
        offset=0
        pending=b""
        try:
            proc.stdin.write(json.dumps(config,ensure_ascii=False).encode())
            proc.stdin.close()
            while True:
                done=proc.poll() is not None
                chunk=os.pread(output.fileno(),1024*1024,offset)
                offset+=len(chunk)
                lines=(pending+chunk).split(b"\n")
                pending=lines.pop()
                for line in lines:
                    event=json.loads(line)
                    events.append(event)
                    if event["event"]=="planned":
                        progress(0,event["total"])
                    elif event["event"]=="case":
                        progress(len(events)-1,events[0]["total"])
                if done and not chunk:
                    break
                if _stop.is_set() or time.monotonic()-start>180:
                    raise RuntimeError("브라우저 검사가 중단되거나 제한 시간을 넘겼습니다.")
                if not done:
                    time.sleep(.12)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
        if proc.returncode:
            msg=events[-1].get("message") if events else None
            raise RuntimeError(msg or "브라우저를 시작하지 못했습니다. Playwright 설치를 확인하세요.")
    return traces(events)


def track(data,report):
    if report["mode"]!="fold" or report["status"]!="complete":
        raise ValueError("완료된 Fold 비교만 기록할 수 있습니다.")
    try:
        from qa_tracking import record
        tracking=record(data,report)
        report.update(tracking=tracking,mlflow=compare_store.mlflow_url({"tracking":tracking}),
                      tracking_error=None)
    except Exception:
        _logger.exception("Local UI QA tracking failed")
        report["tracking_error"]="MLflow 기록 실패 · 결과는 이 Mac에 저장했습니다."
    save(directory(data,report["id"]),report)


def _run(data,config,report):
    global _active
    key=report["id"]
    folder=directory(data,key)
    fold=config["mode"]=="fold"

    def update(phase,done,total):
        report.update(phase=phase,done=done,total=total)
        save(folder,report)

    try:
        if fold:
            f=fixtures(verify=True)
            if not f:
                raise RuntimeError("Fold 버전이나 시드가 다릅니다. 실험 서버를 다시 시작하세요.")
            config={"mode":"fold","fixtures":f}
        protocol=dict(weights_sha256=review.MODEL.weight_sha256,
                      prompt_sha256=digest(review.PROMPT.encode()),
                      judge_sha256=digest(Path(review.__file__).read_bytes()),
                      runner_sha256=digest(RUNNER.read_bytes()),
                      planner_sha256=digest(Path(explore.__file__).read_bytes()),
                      probe_sha256=digest((ROOT/"audit/qa-probes.mjs").read_bytes()),
                      generator_sha256=digest((ROOT/"audit/qa-regression.mjs").read_bytes()),
                      discover_sha256=digest((ROOT/"audit/qa-discover.mjs").read_bytes()),
                      plan_prompt_sha256=digest((explore.PROMPT+explore.ACTION).encode()),
                      temperature=0,seed=42,fusion="explore-dom-v2")
        if fold:
            protocol.update(scenario_sha256=digest(SCENARIOS.read_bytes()),board_sha256=f["boardSha256"],
                            node=f["node"],revisions=REVISIONS)
        report["protocol"]=protocol
        start=time.perf_counter()
        report["auto"]=config.get("auto",False)
        update("로컬 Qwen 준비",0,0)
        with review.session(folder,_stop) as (address,load_ms,check):
            update("AI 탐색 · 동작과 검사 조건 선택",0,0)
            config["plans"]=explore.plan(config,address,check,
                lambda i,n:update("AI 탐색 · 검사 조건 선택",i,n))
            check()
            rows,meta=capture(config,folder,lambda i,n:update("브라우저 조작·DOM 재검증",i,n))
            protocol.update(engines=meta["engines"])
            n=len(rows)
            if n!=len(config["plans"])*(2 if fold else 1) or any("probe" not in r for r in rows):
                raise RuntimeError("탐색 계획과 측정 건수가 다릅니다.")
            update("기존 AI 방식 비교·판단 보류 재검토",0,n)
            review.judge(folder,rows,lambda i:update("기존 AI 방식 비교·판단 보류 재검토",i,n),address,check)
        check()
        update("회귀 테스트 생성 및 확인",0,1)
        report["regression"]=explore.generate(folder,config,rows)
        report.update(done=1,total=1)
        elapsed=review.elapsed(start)
        if fold and (not fixtures(verify=True) or protocol["scenario_sha256"]!=digest(SCENARIOS.read_bytes())):
            raise RuntimeError("실험 중 Fold 데이터나 시나리오가 바뀌었습니다.")
        for row in rows:
            for stage in ("before","after"):
                row[stage]=f"/api/qa/{key}/images/{row['id']}-{stage}.jpg"
        report["cases"]=rows
        report["summary"]=review.summarize(rows,load_ms=load_ms,browser_ms=meta["browser_ms"],elapsed_ms=elapsed)
        report.update(status="complete",phase="검사 완료")
        if fold:
            track(data,report)
        else:
            save(folder,report)
    except Exception as exc:
        _logger.exception("UI QA run interrupted")
        # Never count transport failures, missing cases or parse errors as clean screens.
        report.update(status="failed",error=str(exc)[:240] if isinstance(exc,RuntimeError)
                      else "검사를 완료하지 못했습니다. 브라우저와 모델 상태를 확인하세요.",phase="중단")
        save(folder,report)
    finally:
        with _lock:
            _active=None


def begin(data,config):
    global _active,_thread
    with _lock:
        if _active:
            raise RuntimeError("이미 UI 검사가 진행 중입니다.")
        if not review.ready():
            raise RuntimeError("로컬 Qwen 4B를 설치하고 AI를 활성화하세요.")
        if config["mode"]=="fold" and not fixtures():
            raise RuntimeError("Fold 비교 서버를 먼저 실행하세요.")
        now=datetime.now(timezone.utc)
        key=now.strftime("%Y%m%d-%H%M%S-")+secrets.token_hex(4)
        folder=directory(data,key)
        folder.mkdir(parents=True,mode=0o700)
        report=dict(id=key,created=now.isoformat(),mode=config["mode"],status="running",done=0,total=0,
                    title="Fold 수정 전후 비교" if config["mode"]=="fold" else config["goal"][:75],
                    model=review.MODEL.model,phase="준비 중",summary=None,cases=[],error=None,
                    mlflow=None,tracking_error=None)
        save(folder,report)
        _stop.clear()
        _active=(data,key)
        _thread=threading.Thread(target=_run,args=(data,config,report),daemon=True)
        _thread.start()
        return key


def shutdown():
    _stop.set()
    if _thread and _thread.is_alive():
        _thread.join(timeout=9)

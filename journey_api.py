"""API for local multi-step exploration and saved benchmark evidence."""
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import re
import secrets
import shutil
import threading
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, StrictBool

import discovery
import functional
import verified
import evidence
import resilient
import path_memory
import scoped
import assertion_intent
import vl_engine
import route_review
import recovery
import journeys
import qa_api
import qa_jobs
import qa_review


class GoalPreview(qa_api.Strict):
    goal: str = Field(min_length=1, max_length=400)


class Target(qa_api.Strict):
    url: str = Field(max_length=1024)
    goal: str = Field(default="", max_length=400)
    discover: StrictBool = False
    functional: StrictBool = False
    checked: StrictBool | None = None
    verify_goal: StrictBool = True
    recovery: StrictBool = True
    separate: StrictBool = True
    resilient: StrictBool = True
    memory: StrictBool = True
    scoped: StrictBool = True
    compiled: StrictBool = True
    viewport: Literal["mobile", "desktop"] = "mobile"


_lock = threading.RLock()
_stop = threading.Event()
_active = _worker = None


def directory(data, key):
    root = data / "journeys"
    if not re.fullmatch("[0-9]{8}-[0-9]{6}-[0-9a-f]{8}", key) or root.is_symlink() or (root/key).is_symlink():
        raise HTTPException(404)
    return root / key


def read(data, key):
    path = directory(data, key) / "report.json"
    try:
        if path.is_symlink():
            raise FileNotFoundError
        # Finish writes the final snapshot and clears the active key under this same lock.
        # Never interpret a pre-finish snapshot using the post-finish worker state.
        with _lock:
            record = json.loads(path.read_bytes())
            active = _active
        if record["id"] != key:
            raise ValueError
        if record["status"] == "running":
            # The separately launched benchmark updates its heartbeat after each case.
            live = ((data, key) == active if record["mode"] == "custom"
                    else time.time() - path.stat().st_mtime < 300)
            if not live:
                record.update(status="failed", error="이전 탐색이 중단됐습니다.")
        if record["status"] != "complete":
            record.update(cases=[], summary=None)
        return record
    except (OSError, ValueError, TypeError, KeyError):
        raise HTTPException(404, "탐색 기록을 찾을 수 없습니다.") from None


def _run(data, spec, report):
    global _active
    key = report["id"]
    folder = directory(data, key)

    def progress(done, total):
        report.update(phase=f"{done}단계 · 현재 화면에서 동작 확인", done=done-1, total=total)
        qa_jobs.save(folder, report)

    try:
        with ExitStack() as stack:
            load = 0
            def check():
                if _stop.is_set():
                    raise RuntimeError("검사를 중단했습니다.")

            def load_model():
                nonlocal load
                check()
                report.update(phase="대상 의미 확인 · 로컬 모델 준비")
                qa_jobs.save(folder, report)
                endpoint, load, _ = stack.enter_context(qa_review.session(folder, _stop))
                return endpoint

            if report.get("separate"):
                addr = vl_engine.DeferredAddress(load_model)
            else:
                addr, load, check = stack.enter_context(qa_review.session(folder, _stop))
            runner = journeys.run_agent
            if report["discovery"]:
                runner = route_review.run_agent if report.get("verify_goal", True) else discovery.run_agent
                if report.get("recovery") and report.get("verify_goal"):
                    runner = evidence.run_agent if report.get("separate") else recovery.run_agent
                    if report.get("resilient"):
                        runner = path_memory.run_agent if report.get("memory") else resilient.run_agent
                        if report.get("scoped"):
                            runner = assertion_intent.run_agent if report.get("compiled") else scoped.run_agent
            if report.get("functional"):
                runner = verified.run_agent if report.get("checked") else functional.run_agent
            result = runner(addr, folder, "001", spec, check, progress)
        test = None
        if report["discovery"] and result["defect"] is True and result["reached"]:
            report.update(phase="회귀 테스트 생성 및 재현 확인", done=len(result["route"]))
            qa_jobs.save(folder, report)
            generator = verified if report.get("checked") else functional if report.get("functional") else discovery
            test = generator.generate(folder, "001", spec, result)
            if test:
                test["source"] = discovery.replay(folder, test, spec["url"])
                test["verified"] = None
        for frame in result["steps"]:
            frame["image"] = f"/api/journeys/{key}/images/{frame['image']}"
        report.update(status="complete", phase="탐색 완료", load_ms=load, done=report["total"],
                      cases=[dict(id="001", title=report["title"], project="로컬 앱",
                                  goal=spec["goal"] or "열 수 있는 대화상자를 찾아 Escape로 닫히는지 확인합니다.",
                                  truth=None, agent=result, regression=test)])
    except Exception as exc:
        message = str(exc)[:180] if isinstance(exc, RuntimeError) else "모델과 로컬 서버 상태를 확인하세요."
        report.update(status="failed", phase="중단", error=message)
    finally:
        with _lock:
            try:
                qa_jobs.save(folder, report)
            finally:
                _active = None


def shutdown():
    _stop.set()
    if _worker and _worker.is_alive():
        _worker.join(timeout=9)


def routes(library):
    router = APIRouter(prefix="/api/journeys")

    @router.get("")
    def index():
        runs, active = [], None
        data = library()
        for path in sorted((data/"journeys").glob("*/report.json"), reverse=True):
            try:
                r = read(data, path.parent.name)
            except HTTPException:
                continue
            runs.append({k:r.get(k) for k in ("id", "mode", "status", "created", "title")})
            if r["status"] == "running":
                active = r["id"]
        return dict(runs=runs, active=active, ready=qa_review.ready())

    @router.post("/preview")
    def preview(request: GoalPreview):
        # No page, action, screenshot, model call, or new saved run.
        return {"condition": assertion_intent.compile_goal(request.goal)}

    @router.post("", status_code=202)
    async def start(req: Request):
        global _active, _worker
        if int(req.headers.get("content-length", "0")) > 8192:
            raise HTTPException(413, "주소와 목표가 너무 깁니다.")
        try:
            target = Target.model_validate_json(await req.body())
            if target.checked is not None and not target.functional:
                raise ValueError("계획 검증은 기능 검사에서만 사용할 수 있습니다.")
            if target.functional and (not target.goal.strip() or not all((target.discover, target.verify_goal,
                    target.recovery, target.separate, target.memory, target.resilient, target.scoped, target.compiled))):
                raise ValueError("기능 검사에는 검사 목적과 자동 탐색이 필요합니다.")
            qa_api.Custom(mode="custom", auto=True, url=target.url, viewport=target.viewport,
                          goal=target.goal.strip() or (discovery.DEFAULT_GOAL if target.discover else ""))
        except ValueError:
            raise HTTPException(422, "로컬 주소와 포트, 화면 크기, 목표를 확인하세요.") from None
        width, height = (390,844) if target.viewport == "mobile" else (1280,800)
        spec = dict(width=width, height=height, url=target.url, goal=target.goal.strip())
        data = library()
        with _lock:
            if _active or index()["active"]:
                raise HTTPException(409, "다른 탐색이 진행 중입니다.")
            if not qa_review.ready():
                raise HTTPException(409, "로컬 Qwen 4B를 활성화하세요.")
            now = datetime.now(timezone.utc)
            key = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
            folder = directory(data, key)
            folder.mkdir(mode=0o700, parents=True)
            separate = target.discover and target.verify_goal and target.recovery and target.separate
            report = dict(id=key, functional=target.functional, checked=target.functional and target.checked is not False, separate=separate, resilient=separate and target.resilient,
                          scoped=separate and target.resilient and target.memory and target.scoped,
                          compiled=separate and target.resilient and target.memory and target.scoped and target.compiled,
                          memory=separate and target.resilient and target.memory, title=spec["goal"][:75] or "대화상자 자동 탐색", mode="custom",
                          discovery=target.discover, verify_goal=target.discover and target.verify_goal,
                          recovery=target.discover and target.verify_goal and target.recovery,
                          created=now.isoformat(),
                          status="running", phase="브라우저 준비" if separate else "로컬 모델 준비", done=0, total=0, cases=[],
                          mlflow=None, summary=None, error=None, viewport=target.viewport)
            qa_jobs.save(folder, report)
            _stop.clear()
            _active = (data, key)
            _worker = threading.Thread(target=_run, args=(data, spec, report), daemon=True)
            _worker.start()
        return dict(id=key)

    @router.get("/{key}")
    def detail(key:str):
        return read(library(), key)

    def evidence_root(data,key,previous):
        report=read(data,key)
        base=directory(data,key)
        if previous:
            base=base/"previous"
            if (not report.get("scoped") or report["mode"]!="benchmark"
                    or report["status"]!="complete" or base.is_symlink()):
                raise HTTPException(404)
        return report,base

    @router.get("/{key}/previous/images/{name}")
    def prior_image(key:str,name:str):
        return saved_image(key,name,True)

    @router.get("/{key}/images/{name}")
    def image(key:str,name:str):
        return saved_image(key,name,False)

    def saved_image(key,name,previous):
        if not re.fullmatch("[0-9]{3}-(?:first-)?[0-6][.]jpg", name):
            raise HTTPException(404)
        data = library()
        report,base = evidence_root(data,key,previous)
        path = base/name
        agent = next((r.get("previous" if previous else "agent",{}) for r in report["cases"] if r["id"] == name[:3]),{})
        if "-first-" in name:
            digest = next((s["sha256"] for retry in agent.get("retries",[])
                           for s in retry.get("steps",[]) if s["image"] == name), None)
        else:
            digest = next((s["sha256"] for s in agent.get("steps",[])
                           if s["image"] == (name if previous else f"/api/journeys/{key}/images/{name}")), None)
        if not digest or path.is_symlink() or not path.is_file():
            raise HTTPException(404)
        raw = path.read_bytes()
        if qa_jobs.digest(raw) != digest:
            raise HTTPException(409, "저장된 화면이 변경되었습니다.")
        return Response(raw, media_type="image/jpeg")

    @router.get("/{key}/previous/tests/{name}")
    def prior_download(key:str,name:str):
        return saved_test(key,name,True)

    @router.get("/{key}/tests/{name}")
    def download(key:str,name:str):
        return saved_test(key,name,False)

    def saved_test(key,name,previous):
        if not re.fullmatch(r"[0-9]{3}-regression[.]mjs", name):
            raise HTTPException(404)
        data = library()
        report,base = evidence_root(data,key,previous)
        field="previous_regression" if previous else "regression"
        meta = next((r.get(field) for r in report["cases"] if r["id"]==name[:3]), None)
        path = base/name
        if (not report.get("discovery") or not meta or meta.get("file")!=name
                or path.is_symlink() or not path.is_file()):
            raise HTTPException(404)
        raw = path.read_bytes()
        if qa_jobs.digest(raw)!=meta["sha256"]:
            raise HTTPException(409, "회귀 테스트가 변경되었습니다. 다시 탐색하세요.")
        if previous:
            name="previous-"+name
        return Response(raw,media_type="application/octet-stream",headers={
            "Content-Disposition":f'attachment; filename="{name}"',
            "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})

    @router.delete("/{key}")
    def remove(key:str):
        data = library()
        with _lock:
            if read(data,key)["status"] == "running" or _active == (data, key):
                raise HTTPException(409, "진행 중인 탐색은 삭제할 수 없습니다.")
            shutil.rmtree(directory(data, key))
        return {"ok": True}

    return router

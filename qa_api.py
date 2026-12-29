"""HTTP boundary for Framepick's local-only interaction audit."""
import json
import os
import re
import shutil
from typing import Literal
from urllib.parse import urlsplit, parse_qsl

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

import qa_jobs as jobs
import qa_review
from compare_store import mlflow_url


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Step(Strict):
    action: Literal["click","fill","scroll","press"]
    selector: str=Field(default="",max_length=200)
    value: str=Field(default="",max_length=400)

    @model_validator(mode="after")
    def validate_step(self):
        if self.action!="scroll" and not self.selector.strip():
            raise ValueError("CSS 선택자를 입력하세요.")
        if self.action=="press" and self.value not in {
            "Enter","Tab","Escape","Space","Backspace","ArrowDown","ArrowUp",
            "ArrowLeft","ArrowRight","End","Home","Shift+Tab","Control+k"}:
            raise ValueError("허용된 키를 선택하세요.")
        if self.action=="scroll" and (not re.fullmatch(r"-?[0-9]{1,4}",self.value)
                                      or abs(int(self.value))>5000):
            raise ValueError("스크롤 거리를 확인하세요.")
        return self


class Check(Strict):
    kind: Literal["visible","hidden","inViewport","stable","focused","atTop","countMax","value"]
    selector: str=Field(min_length=1,max_length=200)
    value: str=Field(default="",max_length=400)

    @model_validator(mode="after")
    def validate_check(self):
        if not self.selector.strip():
            raise ValueError("CSS 선택자를 입력하세요.")
        if self.kind=="countMax" and not re.fullmatch(r"[0-9]{1,7}",self.value):
            raise ValueError("요소 개수를 확인하세요.")
        if self.kind not in ("countMax","value") and self.value:
            raise ValueError("이 검사에는 값을 지정할 수 없습니다.")
        return self


class Custom(Strict):
    mode: Literal["custom"]
    auto: bool=False
    url: str=Field(max_length=1024)
    goal: str=Field(min_length=1,max_length=400)
    viewport: Literal["mobile","desktop"]="mobile"
    steps: list[Step]=Field(default_factory=list,max_length=8)
    checks: list[Check]=Field(default_factory=list,max_length=8)

    @model_validator(mode="after")
    def validate_target(self):
        if self.auto and self.steps:
            raise ValueError("AI 탐색과 수동 동작을 동시에 지정할 수 없습니다.")
        if not self.goal.strip() or not re.fullmatch(
                r"http://(?:127\.0\.0\.1|localhost):[1-9][0-9]{3,4}(?:[/?#][^\s\\]*)?",self.url):
            raise ValueError("로컬 검사 주소나 목표가 올바르지 않습니다.")
        url=urlsplit(self.url)
        if url.port<1024 or url.port in {4699,4806,4807,9222,9229,9230,9515,
              int(os.getenv("FRAMEPICK_PORT") or 4699),int(os.getenv("FRAMEPICK_TRACKING_PORT") or 4807)}:
            raise ValueError("보호된 포트입니다.")
        if any(re.search("token|secret|password|authorization|passwd|api.?key",k,re.I)
               for k,_ in parse_qsl(url.query,keep_blank_values=True)):
            raise ValueError("인증 정보가 포함된 주소는 사용할 수 없습니다.")
        return self


class Fold(Strict):
    mode: Literal["fold"]


def routes(library):
    router=APIRouter(prefix="/api/qa")

    def read(key):
        try:
            return jobs.load(library(),key)
        except (FileNotFoundError,ValueError,KeyError):
            raise HTTPException(404,"검사 기록을 찾을 수 없습니다.") from None

    @router.get("")
    def index():
        items=[]
        active=None
        for file in sorted((library()/"qa").glob("*/report.json"),reverse=True):
            try:
                r=read(file.parent.name)
            except HTTPException:
                continue
            items.append({k:r.get(k) for k in ("id","title","created","mode","status","error")})
            if r["status"]=="running":
                active={k:r[k] for k in ("id","status","phase","done","total")}
        return dict(ready=qa_review.ready(),fold_ready=bool(jobs.fixtures()),
                    model=qa_review.MODEL.model,active=active,runs=items)

    @router.post("",status_code=202)
    async def start(req:Request):
        if int(req.headers.get("content-length","0"))>65536:
            raise HTTPException(413,"검사 설정이 너무 큽니다.")
        try:
            config=TypeAdapter(Fold|Custom).validate_json(await req.body())
        except (ValueError,ValidationError):
            raise HTTPException(422,"로컬 주소, 목표, 허용된 동작과 CSS 선택자를 확인하세요.") from None
        try:
            return {"id":jobs.begin(library(),config.model_dump())}
        except RuntimeError as exc:
            raise HTTPException(409,str(exc)) from None

    @router.get("/{key}")
    def detail(key:str):
        report=read(key)
        wall=jobs.directory(library(),key)/"wall.json"
        tracking=report.get("tracking")
        if tracking and wall.is_file() and not wall.is_symlink():
            try:
                sample=json.loads(wall.read_bytes())
                if sample["parent_id"]==tracking["parent_id"]:
                    link=mlflow_url({"tracking":dict(parent_id=sample["run_id"],
                                                       experiment_id=tracking["experiment_id"])})
                    if link and isinstance(sample["metrics"],dict):
                        report["wall"]=dict(url=link,metrics=sample["metrics"])
            except (OSError,ValueError,KeyError,TypeError):
                pass  # Extra timing data must never hide a completed report.
        return report

    @router.get("/{key}/images/{name}")
    def image(key:str,name:str):
        if not re.fullmatch("[0-9]{3}-(before|after)[.]jpg",name):
            raise HTTPException(404)
        report=read(key)
        if report["status"]!="complete" or not any(r["id"]==name[:3] for r in report["cases"]):
            raise HTTPException(404)
        file=jobs.directory(library(),key)/name
        if not file.is_file() or file.is_symlink():
            raise HTTPException(404)
        return Response(file.read_bytes(),media_type="image/jpeg")

    @router.get("/{key}/regression.mjs")
    def regression(key:str):
        report=read(key)
        info=report.get("regression") or {}
        path=jobs.directory(library(),key)/"regression.mjs"
        if (report["status"]!="complete" or not info.get("generated")
                or not path.is_file() or path.is_symlink()):
            raise HTTPException(404,"생성된 테스트가 없습니다.")
        raw=path.read_bytes()
        if jobs.digest(raw)!=info.get("sha256"):
            raise HTTPException(409,"저장된 테스트가 변경됐습니다. 다시 검사하세요.")
        return Response(raw,media_type="application/octet-stream",headers={
            "Content-Disposition":'attachment; filename="regression.mjs"',
            "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})

    @router.post("/{key}/track")
    def retry(key:str):
        with jobs._lock:
            r=read(key)
            if r["mode"]!="fold" or r["status"]!="complete":
                raise HTTPException(409,"완료된 Fold 비교만 기록할 수 있습니다.")
            if not r["mlflow"]:
                jobs.track(library(),r)
            return r

    @router.delete("/{key}")
    def remove(key:str):
        with jobs._lock:
            if read(key)["status"]=="running":
                raise HTTPException(409,"진행 중인 검사는 삭제할 수 없습니다.")
            shutil.rmtree(jobs.directory(library(),key))
        return {"ok":True}

    return router

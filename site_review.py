"""Single-worker queue for isolated website checks. No application cookies or browser profile."""

import ipaddress
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import threading
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

import screen_search
import site_acquisition as acquisition
import site_classifier as viewport_classifier
import site_feedback
import site_focus as focused
import site_intent as intentional
import site_interactions as interaction_model
import site_multilabel as multi
import site_objects as detection
import site_original as default_classifier
import site_regions as regional
import site_semantic as semantics
import site_sigweb as webmodel
import site_training

ROOT = Path(__file__).resolve().parent
router = APIRouter(prefix="/api/sites")
router.include_router(site_feedback.router)
COLUMNS = "id,url,device,full,useAI,verifyAI,learnedOnly,multiLabel,siglip,semantic,focus,regions,intent,objects,interactions,hasParams,expectText,created,status,stage,error,elapsed_ms,title"
_lock = threading.Lock()
_pending: dict[int, threading.Event] = {}
_pool: ThreadPoolExecutor | None = None


def db():
    from server import db as connect

    return connect()


def init():
    global _pool
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS web_runs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, device TEXT NOT NULL,
            full INTEGER NOT NULL, hasParams INTEGER NOT NULL, expectText TEXT NOT NULL,
            created TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, error TEXT,
            elapsed_ms INTEGER, title TEXT, result TEXT, image BLOB)""")
        site_feedback.init(c)
        columns = {r[1] for r in c.execute("PRAGMA table_info(web_runs)")}
        if "confirmed" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0"
            )
        if "interactions" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN interactions INTEGER NOT NULL DEFAULT 0"
            )
        if "objects" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN objects INTEGER NOT NULL DEFAULT 0"
            )
        if "intent" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN intent INTEGER NOT NULL DEFAULT 0"
            )
        if "regions" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN regions INTEGER NOT NULL DEFAULT 0"
            )
        if "focus" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN focus INTEGER NOT NULL DEFAULT 0"
            )
        if "semantic" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN semantic INTEGER NOT NULL DEFAULT 0"
            )
        if "siglip" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN siglip INTEGER NOT NULL DEFAULT 0"
            )
        if "multiLabel" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN multiLabel INTEGER NOT NULL DEFAULT 0"
            )
        if "learnedOnly" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN learnedOnly INTEGER NOT NULL DEFAULT 0"
            )
        if "verifyAI" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN verifyAI INTEGER NOT NULL DEFAULT 0"
            )
        if "useAI" not in columns:
            c.execute(
                "ALTER TABLE web_runs ADD COLUMN useAI INTEGER NOT NULL DEFAULT 1"
            )
        c.execute("""UPDATE web_runs SET status='canceled', stage='서버가 재시작되어 중단됐습니다.'
                     WHERE status IN ('running','queued')""")
    with _lock:
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="site-check")


def shutdown():
    global _pool
    with _lock:
        pool, _pool = _pool, None
        for stop in _pending.values():
            stop.set()
    if pool:
        pool.shutdown(wait=True)


def env():
    keys = (
        "PATH",
        "HOME",
        "TMPDIR",
        "LANG",
        "USER",
        "PLAYWRIGHT_BROWSERS_PATH",
        "FRAMEPICK_PORT",
        "FRAMEPICK_TRACKING_PORT",
    )
    clean = {key: os.environ[key] for key in keys if key in os.environ}
    if os.environ.get("FRAMEPICK_INTERACTIONS_MODEL") in ("v7", "v7.1", "v8", "v8.1"):
        clean["FRAMEPICK_FRAME_FIELDS"] = "1"
    return clean


@lru_cache(maxsize=1)
def runtime():
    paths = os.pathsep.join(
        [
            os.getenv("PATH", ""),
            "/opt/homebrew/opt/node@22/bin",
            "/opt/homebrew/bin",
            "/usr/local/bin",
        ]
    )
    node = shutil.which("node", path=paths)
    if not node:
        return None
    try:
        subprocess.run(
            [
                node,
                "-e",
                """
          const [major,minor]=process.versions.node.split('.').map(Number)
          if(major<22 || major===22 && minor<13) process.exit(1)
          for(const pkg of ['lighthouse','puppeteer-core','ipaddr.js'])require.resolve(pkg)
          require('fs').accessSync(require('playwright').chromium.executablePath(),1)
        """,
            ],
            cwd=ROOT,
            env=env(),
            capture_output=True,
            timeout=6,
            check=True,
        )
        return node
    except (OSError, subprocess.SubprocessError):
        return None


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=1, max_length=2048)
    device: Literal["desktop", "mobile"] = "desktop"
    allowLocal: bool = False
    full: bool = True
    useAI: bool = True
    verifyAI: bool = False
    learnedOnly: bool = False
    multiLabel: bool = False
    siglip: bool = False
    semantic: bool = False
    focus: bool = False
    regions: bool = False
    intent: bool = False
    objects: bool = False
    interactions: bool = False
    expectText: str = Field(default="", max_length=120)


def history_url(data):
    """Store only origin/path. The worker independently checks all resolved destinations."""
    try:
        u = urlsplit(data.url)
        host, port = u.hostname, u.port
        if (
            u.scheme not in ("http", "https")
            or not host
            or "@" in u.netloc
            or re.search(r"[\x00-\x20\x7f\\]", data.url)
            or "%" in u.netloc
        ):
            raise ValueError
        secret = {
            "access_token",
            "id_token",
            "refresh_token",
            "token",
            "apikey",
            "api_key",
            "authorization",
            "auth",
            "password",
            "passwd",
            "secret",
            "client_secret",
            "x_amz_signature",
        }
        for part in (u.query, u.fragment.split("?")[-1]):
            if any(
                k.lower().replace("-", "_") in secret
                for k, _ in parse_qsl(part, keep_blank_values=True)
            ):
                raise HTTPException(400, "비밀번호나 토큰이 없는 주소를 입력하세요.")
        if host in {"localhost", "127.0.0.1", "::1"}:
            blocked = {
                4699,
                4806,
                4807,
                4809,
                4811,
                4813,
                4815,
                4817,
                4819,
                4821,
                4823,
                4825,
                4829,
                4831,
                4833,
                4835,
                4837,
                4838,
                4839,
                4840,
                4841,
                4842,
                int(os.environ.get("FRAMEPICK_TRACKING_PORT", "4807")),
                int(os.environ.get("FRAMEPICK_PORT", "4699")),
                9222,
                9229,
                9230,
                9515,
            }
            if not data.allowLocal or not port or port < 1024 or port in blocked:
                raise HTTPException(
                    400, "로컬 주소를 허용하고 개발 서버의 포트를 입력하세요."
                )
        else:
            if port not in (None, 443 if u.scheme == "https" else 80):
                raise ValueError
            try:
                addr = ipaddress.ip_address(host)
            except ValueError:
                if "." not in host or host.endswith(
                    (".local", ".internal", ".localhost")
                ):
                    raise ValueError from None
            else:
                if not addr.is_global or addr.is_multicast:
                    raise ValueError
        return u._replace(query="", fragment="").geturl()
    except ValueError:
        raise HTTPException(
            400, "공개 HTTP(S) 주소나 허용한 로컬 개발 주소를 입력하세요."
        ) from None


def view(row):
    if not row:
        raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
    record = dict(row)
    for key in (
        "full",
        "useAI",
        "verifyAI",
        "learnedOnly",
        "multiLabel",
        "siglip",
        "semantic",
        "focus",
        "regions",
        "intent",
        "objects",
        "interactions",
        "hasParams",
    ):
        record[key] = bool(record[key])
    if record.get("result"):
        record["result"] = json.loads(record["result"])
    return record


def one(i, detail=False):
    fields = COLUMNS + (",result,confirmed" if detail else "")
    with db() as c:
        c.execute("BEGIN")
        result = view(
            c.execute(f"SELECT {fields} FROM web_runs WHERE id=?", (i,)).fetchone()
        )
        if detail:
            result["confirmed"] = bool(result["confirmed"])
            result["correction"], result["duplicateCorrection"] = site_feedback.details(
                c, i
            )
        return result


def learning_ready():
    if not screen_search.available():
        return False
    try:
        return bool(screen_search.index().items)
    except _AI_ERRORS:
        return False


@router.get("")
def runs():
    with db() as c:
        items = [
            view(r)
            for r in c.execute(f"SELECT {COLUMNS} FROM web_runs ORDER BY id DESC")
        ]
        review_queue = acquisition.queue(c)
    ready = bool(runtime())
    multi_count = multi.available() if learning_ready() else 0
    web_count = webmodel.available() if learning_ready() else 0
    semantic_count = semantics.available() if web_count else 0
    focus_count = focused.available() if semantic_count else 0
    region_count = regional.available() if focus_count else 0
    intent_count = intentional.available() if region_count else 0
    object_count = detection.available() if intent_count else 0
    action_count = interaction_model.available() if object_count else 0
    return {
        "ready": ready,
        "multiReady": bool(multi_count),
        "multiCount": multi_count,
        "siglipReady": bool(web_count),
        "siglipCount": web_count,
        "semanticReady": bool(semantic_count),
        "semanticCount": semantic_count,
        "regionsReady": bool(region_count),
        "interactionsReady": bool(action_count),
        "interactionsCount": action_count,
        "objectsReady": bool(object_count),
        "objectsCount": object_count,
        "intentReady": bool(intent_count),
        "intentCount": intent_count,
        "regionsCount": region_count,
        "reviewQueue": review_queue,
        "focusCount": focus_count,
        "focusReady": bool(focus_count),
        "aiReady": default_classifier.available() or learning_ready(),
        "qwenReady": default_classifier.available(),
        "learningReady": learning_ready(),
        "runs": items,
        "message": ""
        if ready
        else "Node.js 22.13 이상을 설치하고 Framepick 폴더에서 ./setup-web.sh를 실행한 뒤 앱을 다시 여세요.",
    }


@router.post("", status_code=202)
def submit(data: Target):
    url = history_url(data)
    if data.interactions and not data.objects:
        raise HTTPException(422, "조작 분석은 객체 탐지와 함께 사용하세요.")
    if data.objects and not data.intent:
        raise HTTPException(422, "객체 탐지는 모달 목적 분석과 함께 사용하세요.")
    if data.intent and not data.regions:
        raise HTTPException(422, "모달 목적 분석은 영역별 분석과 함께 사용하세요.")
    if data.regions and not data.focus:
        raise HTTPException(422, "영역별 분석은 모달 분리와 함께 사용하세요.")
    if data.focus and not data.semantic:
        raise HTTPException(
            422, "모달 분리·대조 학습은 이미지·텍스트 비교와 함께 사용하세요."
        )
    if data.semantic and not data.siglip:
        raise HTTPException(
            422, "이미지·텍스트 비교는 SigLIP 웹에서 사용할 수 있습니다."
        )
    if data.siglip and not data.multiLabel:
        raise HTTPException(422, "SigLIP 웹은 다중 유형을 켜고 사용하세요.")
    if data.multiLabel:
        if not data.useAI or data.verifyAI:
            raise HTTPException(
                422, "다중 유형은 AI를 켜고 교차 확인을 해제한 뒤 사용하세요."
            )
        if data.siglip and (not learning_ready() or not webmodel.available()):
            raise HTTPException(503, "SigLIP 웹 모델과 로컬 실행 환경을 확인하세요.")
        if data.interactions and not interaction_model.available():
            raise HTTPException(503, "조작 모델을 불러올 수 없습니다.")
        if data.objects and not detection.available():
            raise HTTPException(503, "객체 분류기를 불러올 수 없습니다.")
        if data.intent and not intentional.available():
            raise HTTPException(503, "모달 행동 분류기를 불러올 수 없습니다.")
        if data.regions and not regional.available():
            raise HTTPException(503, "영역 분석 모델을 불러올 수 없습니다.")
        if data.focus and not focused.available():
            raise HTTPException(503, "모달 분리·대조 학습 모델을 확인하세요.")
        if data.semantic and not semantics.available():
            raise HTTPException(503, "이미지·텍스트 비교 모델을 확인하세요.")
        if not data.siglip and (not learning_ready() or not multi.available()):
            raise HTTPException(503, "다중 유형 학습 자료를 확인하세요.")
    if data.learnedOnly:
        if not data.useAI or data.verifyAI:
            raise HTTPException(
                422,
                "학습 모델 단독 검사와 교차 확인 또는 AI 끄기를 함께 선택할 수 없습니다.",
            )
        if not learning_ready():
            raise HTTPException(
                503, "학습 모델을 찾을 수 없습니다. 로컬 색인을 확인하세요."
            )
    if not runtime():
        raise HTTPException(503, "먼저 ./setup-web.sh를 실행하고 앱을 다시 여세요.")
    with _lock:
        if not _pool or len(_pending) >= 8:
            raise HTTPException(
                429, "검사 대기열이 가득 찼습니다. 잠시 후 다시 시도하세요."
            )
        with db() as c:
            i = c.execute(
                """INSERT INTO web_runs
                (url,device,full,useAI,verifyAI,learnedOnly,multiLabel,siglip,semantic,focus,regions,intent,objects,interactions,hasParams,expectText,created,status,stage)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'queued','검사 대기 중')""",
                (
                    url,
                    data.device,
                    data.full,
                    data.useAI,
                    data.useAI and data.verifyAI,
                    data.learnedOnly,
                    data.multiLabel,
                    data.siglip,
                    data.semantic,
                    data.focus,
                    data.regions,
                    data.intent,
                    data.objects,
                    data.interactions,
                    url != data.url,
                    data.expectText.strip(),
                    datetime.now(UTC).isoformat(),
                ),
            ).lastrowid
        stop = _pending[i] = threading.Event()
        _pool.submit(work, i, data, stop)
    return one(i)


@router.get("/reference/{key}")
def reference(key: str):
    try:
        if (screen_search.MODEL.parent / "withheld" / (key + ".jpg")).is_file():
            raise HTTPException(404, "미리보기를 제공하지 않는 화면입니다.")
        raw = screen_search.preview(key)
    except _AI_ERRORS:
        raw = None
    if raw is None:
        raise HTTPException(404, "참고 화면을 찾을 수 없습니다.")
    return Response(raw, media_type="image/jpeg")


@router.get("/{i}")
def get(i: int):
    return one(i, True)


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: bool = Field(strict=True)


@router.post("/{i}/review")
def confirm(i: int, data: Confirmation):
    """Acknowledge a review without manufacturing a training example."""
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            """SELECT regions, status, CASE WHEN json_valid(result)
            THEN json_extract(result,'$.learning.regions.review') END
            FROM web_runs WHERE id=?""",
            (i,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
        if (
            not row[0]
            or row[1] != "done"
            or row[2] != 1
            or site_feedback.correction(c, i)
        ):
            raise HTTPException(
                409, "수정되지 않은 검토 추천 기록에서만 확인할 수 있습니다."
            )
        c.execute("UPDATE web_runs SET confirmed=? WHERE id=?", (data.confirmed, i))
    return {"id": i, "confirmed": data.confirmed}


@router.get("/{i}/image")
def image(i: int):
    with db() as c:
        row = c.execute(
            "SELECT image FROM web_runs WHERE id=? AND status='done'", (i,)
        ).fetchone()
    if not row or not row[0]:
        raise HTTPException(404, "캡처가 없습니다.")
    return Response(row[0], media_type="image/png")


@router.post("/{i}/cancel")
def cancel(i: int):
    with _lock:
        if stop := _pending.get(i):
            stop.set()
        with db() as c:
            c.execute(
                """UPDATE web_runs SET status='canceled',stage='검사를 취소했습니다.'
                      WHERE id=? AND status IN ('queued','running')""",
                (i,),
            )
    return one(i)


@router.post("/{i}/delete")
def discard(i: int):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT status FROM web_runs WHERE id=?", (i,)).fetchone()
        if not row:
            raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
        if row[0] in ("running", "queued"):
            raise HTTPException(409, "검사를 먼저 취소하세요.")
        site_feedback.drop(c, i)
        c.execute("DELETE FROM web_runs WHERE id=?", (i,))
    return {"id": i}


@router.post("/{i}/import")
def save_capture(i: int):
    from server import add

    run = one(i)
    label = (run["title"] or urlsplit(run["url"]).hostname or "웹 화면").strip()
    return add(image(i).body, label[:96] or "웹 화면", source="web")


class CheckFailed(Exception):
    """Contains only a user-facing diagnosis, never browser stderr."""


def browser(data, stop, stage):
    with TemporaryDirectory(prefix="framepick-site-") as folder:
        cmd = [runtime(), str(ROOT / "audit/run.mjs"), folder]
        with subprocess.Popen(
            cmd,
            cwd=ROOT,
            env=env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as process:
            errors = []

            def read():
                for line in process.stdout:
                    text = line.decode("utf-8", errors="replace").strip()
                    if text.startswith("!"):
                        errors.append(text[1:141])
                    elif text and not stop.is_set():
                        stage(text[:100])

            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            try:
                process.stdin.write(data.model_dump_json().encode())
                process.stdin.close()
                deadline = time.monotonic() + 83
                while process.poll() is None:
                    if stop.wait(0.1):
                        raise CheckFailed("검사가 취소됐습니다.")
                    if time.monotonic() > deadline:
                        partial = Path(folder) / "partial.json"
                        if data.full and partial.is_file():
                            saved = json.loads(partial.read_text())
                            spent = saved["timings"]
                            spent["lighthouse"] = max(0, 83000 - sum(spent.values()))
                            if data.objects:
                                detection.read_early(partial.parent, saved)
                            return saved, (partial.parent / "screen.png").read_bytes()
                        raise CheckFailed(
                            "검사 시간 제한을 초과했습니다. 주소와 연결 상태를 확인하세요."
                        )
            finally:
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    if process.poll() is not None:
                        break
                    try:
                        os.killpg(process.pid, sig)
                        process.wait(timeout=3)
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass
                reader.join(timeout=2)
            if process.returncode:
                raise CheckFailed(
                    errors[-1]
                    if errors
                    else "브라우저 검사에 실패했습니다. 설정과 주소를 확인하세요."
                )
        root = Path(folder)
        saved = json.loads((root / "result.json").read_text())
        if getattr(data, "objects", False):
            detection.read_early(root, saved)
        return saved, (root / "screen.png").read_bytes()


_AI_ERRORS = (
    EOFError,
    zipfile.BadZipFile,
    zlib.error,
    OverflowError,
    AttributeError,
    RuntimeError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    OSError,
    subprocess.SubprocessError,
)


# Use the routing policy evaluated on a separate set of public sites.
AUTO_LEARNED = True


class Analysis(dict):
    """Only the worker reads this attribute. API responses exclude the vector."""

    vector = None


def demo_origin(data, result):
    """Never associate a local demonstration with a redirected origin."""
    if not getattr(data, "allowLocal", False):
        return ""
    try:
        initial = urlsplit(data.url)
        final = urlsplit(result.get("finalUrl") or "")
        if (
            initial.scheme == final.scheme == "http"
            and initial.hostname in {"127.0.0.1", "localhost", "::1"}
            and initial.hostname == final.hostname
            and initial.port
            and initial.port == final.port
            and final.username is None
            and final.password is None
        ):
            return "http://" + initial.netloc
    except (AttributeError, TypeError, ValueError):
        pass
    return ""


def analyze(data, stop, stage):
    result, png = browser(data, stop, stage)
    evidence = result.pop("evidence", None)
    observation = None
    object_info = object_data = None
    if isinstance(evidence, dict) and "interactions" in evidence:
        evidence = dict(evidence)
        observation = evidence.pop("interactions")
    if isinstance(evidence, dict) and "objects" in evidence:
        evidence = dict(evidence)
        object_data = evidence.pop("objects")
    field_groups = None
    full_vectors = []
    if isinstance(evidence, dict) and "fieldGroups" in evidence:
        evidence = dict(evidence)
        field_groups = evidence.pop("fieldGroups")
    source_dom = evidence
    if stop.is_set() or not data.useAI:
        return result, png
    can_learn = learning_ready()
    can_qwen = default_classifier.available() and not data.learnedOnly
    use_multi = getattr(data, "multiLabel", False)
    use_siglip = getattr(data, "siglip", False)
    text_info = focus_info = region_info = intent_info = None
    inference_png = png
    if use_multi and not can_learn:
        result["warning"] = (
            result["warning"]
            + " 기본 색인을 읽지 못해 다중 유형을 분석하지 못했습니다."
        ).strip()
    if not (can_learn or can_qwen):
        if data.learnedOnly and not use_multi:
            result["warning"] = (
                result["warning"] + " 학습 모델을 찾지 못했습니다."
            ).strip()
        return result, png
    start = time.monotonic()
    expanded = multi_scores = None
    pred = qwen = base_category = None
    if can_learn:
        stage("학습 모델로 분류하고 유사 화면 검색 중")
        try:
            pred = screen_search.classify(png, evidence, stop)
            base_category = pred.category
            result = Analysis(result)
            result["trainingCount"] = 0
            if hasattr(pred, "features"):
                idx = pred.index
                vector = site_training.project(idx, pred.features)
                result.vector = (
                    site_training.signature(idx),
                    site_training.encode(vector),
                )
                if use_multi:
                    try:
                        if (
                            use_siglip
                            and getattr(data, "focus", False)
                            and getattr(data, "semantic", False)
                        ):
                            if (
                                getattr(data, "objects", False)
                                and getattr(data, "intent", False)
                                and getattr(data, "regions", False)
                            ):
                                stage("영역별 객체 탐지 및 모달 전후 비교 중")
                                obj = detection.current(idx)
                                (
                                    pred,
                                    multi_scores,
                                    text_info,
                                    focus_info,
                                    inference_png,
                                    evidence,
                                    region_info,
                                    intent_info,
                                    object_info,
                                ) = obj.predict(
                                    pred,
                                    vector,
                                    png,
                                    evidence,
                                    stop,
                                    object_data,
                                    **(
                                        {"full_vectors": full_vectors}
                                        if field_groups is not None
                                        else {}
                                    ),
                                )
                                expanded = obj.head
                            elif getattr(data, "intent", False) and getattr(
                                data, "regions", False
                            ):
                                stage("모달 안의 작업과 부가 유형 분석 중")
                                intent_model = intentional.current(idx)
                                (
                                    pred,
                                    multi_scores,
                                    text_info,
                                    focus_info,
                                    inference_png,
                                    evidence,
                                    region_info,
                                    intent_info,
                                ) = intent_model.predict(
                                    pred, vector, png, evidence, stop
                                )
                                expanded = intent_model.head
                            elif getattr(data, "regions", False):
                                stage(
                                    "프레임과 화면 영역을 분리하고 검토 우선순위 계산 중"
                                )
                                regional_model = regional.current(idx)
                                (
                                    pred,
                                    multi_scores,
                                    text_info,
                                    focus_info,
                                    inference_png,
                                    evidence,
                                    region_info,
                                ) = regional_model.predict(
                                    pred, vector, png, evidence, stop
                                )
                                expanded = regional_model.head
                            else:
                                stage("활성 모달 분리 및 대조 학습 모델로 유형 분석 중")
                                active = focused.current(idx)
                                (
                                    pred,
                                    multi_scores,
                                    text_info,
                                    focus_info,
                                    inference_png,
                                    evidence,
                                ) = active.predict(pred, vector, png, evidence, stop)
                                expanded = active
                        elif use_siglip and getattr(data, "semantic", False):
                            stage("SigLIP으로 웹 화면과 유형별 설명 비교 중")
                            enhanced = semantics.current(idx)
                            pred, multi_scores, text_info = enhanced.predict(
                                pred, vector, png
                            )
                            expanded = enhanced.classifier.head
                        elif use_siglip:
                            stage("SigLIP으로 웹 화면 특징 분석 중")
                            web = webmodel.current(idx)
                            pred, multi_scores = web.predict(pred, vector, png)
                            expanded = web.head
                        else:
                            candidate = multi.current(idx)
                            pred, multi_scores = candidate.predict(pred, vector)
                            expanded = candidate
                    except webmodel.ERRORS:
                        result["warning"] = (
                            result["warning"]
                            + " 다중 유형 모델을 읽지 못해 기본 모델로 분류했습니다."
                        ).strip()
                    payload, count = None, 0
                else:
                    payload, count = site_feedback.active(idx)
                if payload:
                    try:
                        pred = site_training.apply(pred, vector, payload)
                        result["trainingCount"] = count
                    except _AI_ERRORS:
                        result["warning"] = (
                            result["warning"]
                            + " 재학습 모델을 읽지 못해 기본 모델을 사용했습니다."
                        ).strip()
                pred.ms = round((time.monotonic() - start) * 1000)
        except _AI_ERRORS:
            result["warning"] = (
                result["warning"]
                + " 학습 모델 분류와 유사 화면 검색을 완료하지 못했습니다."
            ).strip()
    relation = None
    skip_for_relation = False
    keep_review = False
    if (
        pred is not None
        and expanded is not None
        and full_vectors
        and object_info
        and focus_info
        and not focus_info["modal"]
        and isinstance(source_dom, dict)
        and getattr(data, "interactions", False)
        and isinstance(observation, dict)
        and observation.get("mode") == "offline-observe"
        and not stop.is_set()
        and not data.verifyAI
        and (AUTO_LEARNED or data.learnedOnly)
    ):
        try:
            joint_params = interaction_model.current().params
            model = joint_params.get("joint")
            if model is not None:
                context = {
                    **source_dom,
                    "fieldGroups": field_groups,
                    "objects": object_data,
                    "interactions": observation,
                }
                relation = interaction_model.joint.predict(
                    model, context, full_vectors[0]
                )
                _, skip_for_relation = interaction_model.joint.primary(
                    relation, model[1], pred.category
                )
                # A correlated agreement can repeat a weak initial guess. Retain the
                # original hybrid vote when it would otherwise be bypassed.
                if (
                    joint_params.get("keep_review")
                    and skip_for_relation
                    and relation["primary"] == pred.category
                ):
                    keep_review = True
                    skip_for_relation = False
        except _AI_ERRORS:
            relation = None
    use_early = (
        pred is not None and pred.decisive and AUTO_LEARNED and not data.verifyAI
    )
    compact_size = 0
    stable_vote = False
    if (
        can_qwen
        and not use_early
        and not stop.is_set()
        and AUTO_LEARNED
        and not data.verifyAI
        and pred is not None
        and object_info
        and getattr(data, "interactions", False)
        and focus_info
        and not focus_info["modal"]
    ):
        try:
            params = interaction_model.current().params
            target = params.get("roles", params.get("controls", {}))
            compact_size = target.get("compact", 0)
            stable_vote = "roles" in params and interaction_model.roles.invariant(pred)
        except _AI_ERRORS:
            pass
    if (
        can_qwen
        and not use_early
        and not stable_vote
        and not skip_for_relation
        and not stop.is_set()
    ):
        stage("로컬 Qwen 4B로 화면 유형 분류 중")
        try:
            if compact_size:
                try:
                    inference_png = interaction_model.family.compact(
                        inference_png, compact_size
                    )
                except _AI_ERRORS:
                    pass
            qwen, _ = default_classifier.classify(inference_png, evidence, stop)
            result.update(category=qwen, classifier="full-dom-v1")
        except _AI_ERRORS:
            result["warning"] = (
                result["warning"] + " AI 유형 분류를 완료하지 못했습니다."
            ).strip()
    if pred is not None:
        if not qwen:
            mode = "primary"
            result.update(category=pred.category, classifier="visual-index-v1")
        elif AUTO_LEARNED and not data.verifyAI:
            mode = "hybrid"
            result.update(category=pred.combine(qwen), classifier="visual-hybrid-v1")
        else:
            # Cross-check compares the two original Qwen modes, independent of the learned vote.
            mode = "assist"
        if relation is not None:
            previous = result["category"]
            updated, _ = interaction_model.joint.primary(relation, model[1], previous)
            if keep_review and qwen:
                updated = previous
                relation["retainedReview"] = True
            relation.update(
                previous=previous,
                final=updated,
                changed=updated != previous,
                skippedQwen=bool(
                    can_qwen and not use_early and not stable_vote and skip_for_relation
                ),
            )
            result["category"] = updated
        result["learning"] = pred.display(mode, qwen)
        if mode == "primary" and relation is not None and relation["changed"]:
            # The learned-only API and the similar-screen panel show the same
            # final class. Keep the original image-only vote for diagnostics.
            result["learning"]["preRelationCategory"] = pred.category
            result["learning"]["category"] = result["category"]
        if stable_vote:
            result["learning"]["stableVote"] = True
        if expanded is not None:
            result["categories"] = expanded.labels(result["category"], multi_scores)
            result["classifier"] = "multi-" + result["classifier"]
            result["learning"].update(
                model="Vision · Multi-label Ridge", multiId=expanded.model_id
            )
            if use_siglip:
                result["classifier"] = "siglip-" + result["classifier"]
                result["learning"].update(
                    model="SigLIP · Web Ridge",
                    siglipId=webmodel.encoder.signature()[:16],
                )
                if text_info:
                    result["classifier"] = "text-" + result["classifier"]
                    result["learning"].update(
                        model="SigLIP · Image + Text", semantic=text_info
                    )
                    if focus_info:
                        focus_info["secondary"] = expanded.secondary(
                            result["category"], multi_scores
                        )
                        if focus_info["modal"]:
                            focus_info["foreground"] = result["category"]
                        result["classifier"] = "focus-" + result["classifier"]
                        result["learning"].update(
                            model="SigLIP · Contrastive", focus=focus_info
                        )
                        if region_info:
                            region_info["items"][0]["category"] = result["category"]
                            result["classifier"] = "regions-" + result["classifier"]
                            result["learning"].update(
                                model="SigLIP · Regions", regions=region_info
                            )
                            if intent_info:
                                result["classifier"] = "intent-" + result["classifier"]
                                result["learning"].update(
                                    model="SigLIP · Intent", intent=intent_info
                                )
        if object_info and expanded is not None:
            object_info["reviewCandidates"] = [
                k
                for k in object_info.get("reviewCandidates", [])
                if k not in result["categories"] and result["category"] != "기타"
            ][:2]
            transition = object_info["transition"]
            if transition["compared"]:
                transition["after"] = result["category"]
            result["classifier"] = "objects-" + result["classifier"]
            result["learning"].update(model="SigLIP · Objects", objects=object_info)
            if getattr(data, "interactions", False) and not stop.is_set():
                try:
                    stage("조작 대상과 독립적인 부가 기능 확인 중")
                    start_action = time.monotonic()
                    details, chosen = interaction_model.current().evaluate(
                        png,
                        source_dom,
                        object_data,
                        observation,
                        result["category"],
                        result["categories"],
                        focus_info["modal"],
                        demo_origin(data, result),
                        **({"relation": relation} if relation is not None else {}),
                        **(
                            {
                                "field_groups": field_groups,
                                "full_vector": full_vectors[0]
                                if full_vectors
                                else None,
                            }
                            if field_groups is not None
                            else {}
                        ),
                    )
                    details["analysisMs"] = round(
                        1000 * (time.monotonic() - start_action)
                    )
                    if details["enabled"]:
                        focus_info["secondary"] = chosen
                        result["categories"] = [result["category"]] + [
                            v["category"] for v in chosen
                        ]
                        object_info["reviewCandidates"] = [
                            v
                            for v in object_info["reviewCandidates"]
                            if v not in result["categories"]
                        ]
                    result["classifier"] = "interactions-" + result["classifier"]
                    result["learning"].update(
                        model="SigLIP · Interactions", interactions=details
                    )
                except _AI_ERRORS:
                    result["warning"] = (
                        result["warning"]
                        + " 조작 정보를 확인하지 못해 기존 분류를 유지했습니다."
                    ).strip()
        if result["trainingCount"]:
            # This is the standalone score, not a simulated Qwen response.
            result["learning"]["baseCategory"] = base_category
    if data.verifyAI and not stop.is_set():
        check = {"status": "unavailable", "category": None}
        if qwen:
            stage("보이는 본문과 조작부로 유형 교차 확인 중")
            try:
                second, _ = viewport_classifier.classify(png, evidence, stop)
            except _AI_ERRORS:
                pass
            else:
                check["category"] = second
                check["status"] = "agree" if second == qwen else "disagree"
        result["crossCheck"] = check
    result["timings"]["ai"] = round((time.monotonic() - start) * 1000)
    return result, png


def work(i, data, stop):
    def stage(text):
        with db() as c:
            c.execute(
                """UPDATE web_runs SET status='running',stage=?
                      WHERE id=? AND status IN ('queued','running')""",
                (text, i),
            )

    try:
        if stop.is_set():
            return
        start = time.monotonic()
        stage("브라우저 준비 중")
        error = title = payload = png = None
        try:
            result, png = analyze(data, stop, stage)
            payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
            title = result["title"]
        except CheckFailed as exc:
            error = str(exc)
        except Exception:  # noqa: BLE001
            # A failed background job must reach a terminal state. Don't log
            # page content, credentials or browser stderr from unknown errors.
            error = "검사를 마치지 못했습니다. ./setup-web.sh 설치와 브라우저 상태를 확인하세요."
        elapsed = round(1000 * (time.monotonic() - start))
        if stop.is_set():
            return
        with db() as c:
            changed = c.execute(
                """UPDATE web_runs SET status=?,stage=?,elapsed_ms=?,title=?,error=?,result=?,image=?
                      WHERE id=? AND status='running'""",
                (
                    "failed" if error else "done",
                    "검사 실패" if error else "검사 완료",
                    elapsed,
                    title,
                    error,
                    None if error else payload,
                    None if error else png,
                    i,
                ),
            )
            if changed.rowcount and not error and getattr(result, "vector", None):
                try:
                    site_feedback.save_vector(c, i, result.vector)
                except sqlite3.Error:
                    if not c.in_transaction:
                        raise
                    # The saved screenshot remains usable via the legacy OCR path.
                    result["warning"] = (
                        result.get("warning", "")
                        + " 화면 특징을 저장하지 못했습니다. 수정 시 캡처에서 다시 추출합니다."
                    ).strip()
                    c.execute(
                        "UPDATE web_runs SET result=? WHERE id=?",
                        (json.dumps(result, ensure_ascii=False), i),
                    )
    except sqlite3.Error:
        with db() as c:
            c.execute(
                """UPDATE web_runs SET status='failed',stage='검사 실패',error='검사 결과를 저장하지 못했습니다.'
                WHERE id=? AND status IN ('running','queued')""",
                (i,),
            )
    finally:
        with _lock:
            _pending.pop(i, None)

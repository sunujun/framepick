"""Local screen reviews using pixels, local OCR anchors, theme and user focus."""

import hashlib
import json
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from statistics import median
from threading import Event, Lock
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

import adaptive_review
import verify_pass
import vl_engine
from review_checks import check_display, layout_hint
from vision import CATEGORIES


@dataclass
class _Pending:
    screen: int
    stop: Event = field(default_factory=Event)
    finished: Event = field(default_factory=Event)


router = APIRouter(prefix="/api/ai")
_pool: ThreadPoolExecutor | None = None
_lock = Lock()
_pending: dict[int, _Pending] = {}
_LIMIT = 12


def _db():
    from server import db

    return db()


def _now():
    return datetime.now(UTC).isoformat()


def _mark_interrupted(c):
    c.execute(
        """UPDATE ai_runs SET status='canceled', error=?
           WHERE status IN ('running','queued')""",
        ("서버가 종료되어 분석이 중단됐습니다. 다시 실행해 주세요.",),
    )


def init():
    global _pool
    with _lock:
        if _pool is not None:
            return
        with _db() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS ai_runs(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    screen INTEGER NOT NULL REFERENCES screens(id) ON DELETE CASCADE,
                    status TEXT NOT NULL, created TEXT NOT NULL, model TEXT NOT NULL,
                    prompt_version TEXT NOT NULL, variant TEXT NOT NULL, focus TEXT NOT NULL,
                    result TEXT, prediction TEXT, elapsed_ms INTEGER, input_tokens INTEGER,
                    output_tokens INTEGER, error TEXT, feedback TEXT,
                    correction TEXT, vote INTEGER, corrected_at TEXT,
                    feedback_revision INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS ai_corrected ON ai_runs(screen,corrected_at DESC,id DESC)
                    WHERE correction IS NOT NULL;
                CREATE INDEX IF NOT EXISTS ai_screen ON ai_runs(screen,id DESC);
                CREATE INDEX IF NOT EXISTS ai_success ON ai_runs(screen,variant,id DESC)
                    WHERE status='done';
            """)
            if "feedback_revision" not in {
                row["name"] for row in c.execute("PRAGMA table_info(ai_runs)")
            }:
                c.execute(
                    "ALTER TABLE ai_runs ADD COLUMN feedback_revision INTEGER NOT NULL DEFAULT 0"
                )
            if "input_key" not in {
                row["name"] for row in c.execute("PRAGMA table_info(ai_runs)")
            }:
                c.execute(
                    "ALTER TABLE ai_runs ADD COLUMN input_key TEXT NOT NULL DEFAULT ''"
                )
            # A crashed process has no live inference thread. Never replay it implicitly.
            _mark_interrupted(c)
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="framepick-ai")


def shutdown():
    global _pool
    with _lock:
        if _pool is None:
            return
        pool, _pool = _pool, None
        if _pending:
            with _db() as c:
                _mark_interrupted(c)
            for task in _pending.values():
                task.stop.set()
                task.finished.set()
    # Never wait for the worker while holding the registry lock.
    pool.shutdown(wait=True)
    vl_engine.shutdown()


def cancel_screen(i: int):
    """Called immediately after deleting a screen. SQLite already removed its jobs."""
    with _lock:
        for task in _pending.values():
            if task.screen == i:
                task.stop.set()
                task.finished.set()


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    variant: Literal["overview", "usability"] = "overview"
    focus: str = Field(default="", max_length=240)
    force: bool = False
    verify: bool | Literal["auto"] = False


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: str | None = None
    helpful: bool | None = None
    note: str = Field(default="", max_length=500)
    revision: int | None = Field(default=None, ge=0)


class Output(BaseModel):
    model_config = ConfigDict(strict=True)
    result: vl_engine.CheckedReview
    elapsed_ms: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


_COLS = """id,screen,status,created,variant,focus,model,elapsed_ms,input_tokens,
    output_tokens,error,result,feedback,feedback_revision,prompt_version"""


def _serialize(row):
    item = dict(row)
    version = item.get("prompt_version") or ""
    item["automatic"] = version.endswith(adaptive_review.SUFFIX)
    for key in ("result", "feedback"):
        if item[key] is not None:
            item[key] = json.loads(item[key])
    # When the purpose and the visual explanation explicitly name a different
    # task, surface the conflict without replacing a prediction or user label.
    result = item.get("result") or {}
    item["verified"] = version.endswith(verify_pass.SUFFIX) or bool(
        result.get("verification")
    )
    purpose = result.get("purpose", "").strip(" .")
    if (
        purpose in CATEGORIES
        and purpose != result.get("category")
        and purpose in (result.get("cue") or "")
    ):
        item["review_candidate"] = purpose
    return item


def _read(c, number):
    row = c.execute(
        f"SELECT {_COLS},input_key FROM ai_runs WHERE id=?", (number,)
    ).fetchone()
    if not row:
        raise HTTPException(404, "분석 기록을 찾을 수 없습니다.")
    item = _serialize(row)
    key = item.pop("input_key")
    if (
        (item["result"] or {}).get("anchored")
        and item["prompt_version"]
        == _prompt_version("auto" if item["automatic"] else item["verified"])
        and item["model"] == vl_engine.MODEL
    ):
        context, current = _review_input(c, item["screen"])
        if key == current:
            item["result"] = check_display(item["result"], context)
    return item


def _ensure_screen(c, i):
    if not c.execute("SELECT 1 FROM screens WHERE id=?", (i,)).fetchone():
        raise HTTPException(404, "화면이 삭제되었거나 존재하지 않습니다.")


def _prompt_version(verify=False):
    base = str(getattr(vl_engine, "PROMPT_VERSION", "1"))
    if verify == "auto":
        return base + adaptive_review.SUFFIX
    return base + verify_pass.SUFFIX if verify else base


def _review_input(c, i):
    raw = json.loads(
        c.execute("SELECT report FROM screens WHERE id=?", (i,)).fetchone()[0]
    )
    context = {"theme": raw.get("theme", "미분류"), "regions": raw.get("regions", [])}
    if hint := layout_hint(context["regions"]):
        context["layout_hint"] = hint
    key = hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()
    return context, key


def _run(number, variant, focus, stop, context, verify):
    try:
        _process(number, variant, focus, stop, context, verify)
    finally:
        with _lock:
            _pending.pop(number).finished.set()


def _process(number, variant, focus, stop, context, verify):
    try:
        with _db() as c:
            if not c.execute(
                "UPDATE ai_runs SET status='running' WHERE id=? AND status='queued'",
                (number,),
            ).rowcount:
                return
        # Do not keep a lock or SQLite transaction open while decoding or generating.
        with _db() as c:
            media = c.execute(
                "SELECT image FROM media JOIN ai_runs ON media.id=ai_runs.screen WHERE ai_runs.id=?",
                (number,),
            ).fetchone()
        if not media:
            raise RuntimeError("분석할 이미지가 없습니다.")
        if not stop.is_set():
            output = Output.model_validate(
                vl_engine.analyze(
                    media["image"],
                    variant,
                    focus,
                    stop,
                    context,
                    **({"verify": verify} if verify else {}),
                )
            )
            content = output.result.model_dump_json(exclude_none=True)
            if len(content) > 64000:
                raise ValueError("size")
            if not stop.is_set():
                with _db() as c:
                    # A completed cancellation always wins over a late response.
                    c.execute(
                        """UPDATE ai_runs SET status='done',result=?,prediction=?,elapsed_ms=?,
                           input_tokens=?,output_tokens=? WHERE id=? AND status='running'""",
                        (
                            content,
                            output.result.category,
                            output.elapsed_ms,
                            output.input_tokens,
                            output.output_tokens,
                            number,
                        ),
                    )
                return
        error = None
    except RuntimeError as exc:
        error = str(exc)[:360] or "분석을 완료하지 못했습니다."
    except ValueError:
        error = "모델의 응답 형식이 맞지 않습니다. 다시 분석해 주세요."
    except Exception:  # noqa: BLE001 - isolate a model failure and never leak its raw input
        error = "로컬 분석을 완료하지 못했습니다. 모델 상태를 확인해 주세요."

    with _db() as c:
        canceled = stop.is_set()
        c.execute(
            """UPDATE ai_runs SET status=?,error=? WHERE id=? AND status='running'""",
            ("canceled" if canceled else "failed", None if canceled else error, number),
        )


@router.get("/screens/{i}")
def history(i: int):
    engine = vl_engine.status()
    jobs, current_job_ids = [], []
    key = None
    with _db() as c:
        c.execute("BEGIN")
        _ensure_screen(c, i)
        for row in c.execute(
            f"SELECT {_COLS},input_key FROM ai_runs WHERE screen=? ORDER BY id DESC LIMIT 20",
            (i,),
        ):
            item = _serialize(row)
            input_key = item.pop("input_key")
            jobs.append(item)
            if (
                not input_key
                or item["model"] != engine["model"]
                or item["prompt_version"]
                != _prompt_version("auto" if item["automatic"] else item["verified"])
            ):
                continue
            # Hash OCR once, only when history contains a potential match.
            if key is None:
                context, key = _review_input(c, i)
            if input_key == key:
                current_job_ids.append(item["id"])
                item["result"] = check_display(item["result"], context)
    return {"engine": engine, "jobs": jobs, "current_job_ids": current_job_ids}


@router.get("/jobs/{number}")
def job(number: int, wait_ms: Annotated[int, Query(ge=0, le=2000)] = 0):
    if wait_ms:
        with _lock:
            task = _pending.get(number)
        # Workers signal after commit. Never hold a connection or lock while waiting.
        if task:
            task.finished.wait(wait_ms / 1000)
    with _db() as c:
        return _read(c, number)


@router.post("/screens/{i}")
def submit(i: int, params: ReviewRequest):
    status = vl_engine.status()
    model = status["model"]
    if params.verify == "auto" and "4B" not in model:
        raise HTTPException(422, "자동 재검토는 4B 모델에서만 선택할 수 있습니다.")
    version = _prompt_version(params.verify)
    focus = unicodedata.normalize("NFC", params.focus.strip())
    with _lock:
        if _pool is None:
            raise HTTPException(503, "서버를 다시 시작한 후 시도하세요.")
        with _db() as c:
            c.execute("BEGIN IMMEDIATE")
            _ensure_screen(c, i)
            context, key = _review_input(c, i)
            prior = c.execute(
                """SELECT id FROM ai_runs WHERE screen=? AND model=? AND prompt_version=?
                   AND variant=? AND focus=? AND input_key=? AND (status IN ('running','queued')
                   OR (? AND status='done')) ORDER BY id DESC LIMIT 1""",
                (i, model, version, params.variant, focus, key, not params.force),
            ).fetchone()
            if prior:
                return _read(c, prior["id"])
            if not status["ready"]:
                raise HTTPException(
                    503, status["message"] or "로컬 모델을 준비해 주세요."
                )
            if sum(not task.stop.is_set() for task in _pending.values()) >= _LIMIT:
                raise HTTPException(
                    429, "분석 대기열이 가득 찼습니다. 잠시 뒤 다시 시도하세요."
                )
            number = c.execute(
                """INSERT INTO ai_runs(screen,status,created,model,prompt_version,variant,focus,input_key)
                   VALUES(?,'queued',?,?,?,?,?,?)""",
                (i, _now(), model, version, params.variant, focus, key),
            ).lastrowid
            queued = _read(c, number)
        task = _Pending(i)
        _pending[number] = task
        _pool.submit(
            _run, number, params.variant, focus, task.stop, context, params.verify
        )
        return queued


@router.post("/jobs/{number}/cancel")
def cancel(number: int):
    with _lock:
        with _db() as c:
            c.execute("BEGIN IMMEDIATE")
            item = _read(c, number)
            if item["status"] == "canceled":
                return item
            if item["status"] not in ("queued", "running"):
                raise HTTPException(409, "이미 종료된 분석입니다.")
            c.execute("UPDATE ai_runs SET status='canceled' WHERE id=?", (number,))
            item["status"] = "canceled"
        if task := _pending.get(number):
            task.stop.set()
            task.finished.set()
        return item


@router.post("/jobs/{number}/feedback")
def feedback(number: int, item: Feedback):
    if item.category is not None and item.category not in CATEGORIES:
        raise HTTPException(400, "목록에 있는 화면 유형을 선택하세요.")
    item.note = item.note.strip()
    empty = item.category is None and item.helpful is None and not item.note
    with _db() as c:
        c.execute("BEGIN IMMEDIATE")
        previous = _read(c, number)
        if previous["status"] != "done":
            raise HTTPException(409, "완료된 분석에만 피드백을 남길 수 있습니다.")
        if item.revision is not None and previous["feedback_revision"] != item.revision:
            raise HTTPException(
                409,
                "다른 창에서 피드백을 수정했습니다. 최신 내용을 확인한 뒤 다시 저장하세요.",
            )
        # Editing only a vote/note on an old run must not re-promote its historic label.
        c.execute(
            """UPDATE ai_runs SET feedback=?, vote=?,
               corrected_at=CASE WHEN correction IS ? THEN corrected_at ELSE ? END,
               correction=?,feedback_revision=feedback_revision+1 WHERE id=?""",
            (
                None if empty else item.model_dump_json(exclude={"revision"}),
                item.helpful,
                item.category,
                _now() if item.category else None,
                item.category,
                number,
            ),
        )
        return _read(c, number)


def _stats(rows):
    samples = [r for r in rows if r["reference"] is not None]
    votes = [r["vote"] for r in rows if r["vote"] is not None]
    return {
        "screens": len(rows),
        "reviewed": len(samples),
        "correct": sum(r["prediction"] == r["reference"] for r in samples),
        "votes": len(votes),
        "helpful": sum(votes),
        "median_ms": round(median(r["elapsed_ms"] for r in rows)) if rows else None,
        "input_tokens": sum(r["input_tokens"] for r in rows),
        "output_tokens": sum(r["output_tokens"] for r in rows),
    }


@router.get("/report")
def report():
    # One latest successful result per screen and variant, never retries as
    # extra samples. Prefer an explicit correction over a verified OCR label.
    buckets = {"overview": {}, "usability": {}}
    with _db() as c:
        for row in c.execute("""
            WITH last_run AS (
                SELECT max(id) AS id FROM ai_runs WHERE status='done' GROUP BY screen,variant
            )
            SELECT r.screen,r.variant,r.focus,r.model,r.prompt_version,r.input_key,r.prediction,r.vote,
                   r.elapsed_ms,r.input_tokens,r.output_tokens,
                   coalesce((SELECT correction FROM ai_runs a WHERE a.screen=r.screen
                             AND a.correction IS NOT NULL ORDER BY corrected_at DESC,id DESC LIMIT 1),
                            CASE WHEN s.verified=1 THEN s.category END) AS reference
            FROM last_run l JOIN ai_runs r ON r.id=l.id JOIN screens s ON s.id=r.screen
        """):
            buckets[row["variant"]][row["screen"]] = row
    a, b = buckets.values()
    paired = [
        i
        for i in a.keys() & b.keys()
        if all(
            a[i][key] == b[i][key]
            for key in ("model", "focus", "prompt_version", "input_key")
        )
    ]
    result = {variant: _stats(rows.values()) for variant, rows in buckets.items()}
    # A disagreement is a request to verify, never a new reference label.
    result["disagreements"] = [
        {"screen": i, "overview": a[i]["prediction"], "usability": b[i]["prediction"]}
        for i in sorted(paired, reverse=True)
        if a[i]["reference"] is None
        and a[i]["prediction"] != b[i]["prediction"]
        and a[i]["prompt_version"]
        in {_prompt_version(), _prompt_version(True), _prompt_version("auto")}
    ]
    result["paired"] = {
        "screens": len(paired),
        **{
            variant: _stats([rows[i] for i in paired])
            for variant, rows in buckets.items()
        },
    }
    return result


def activity_map(c):
    return {
        str(row[0]): ("running" if row[1] else "done")
        for row in c.execute("""SELECT screen,max(status IN ('queued','running'))
        FROM ai_runs WHERE status IN ('queued','running','done') GROUP BY screen""")
    }


@router.get("/activity")
def activity():
    with _db() as c:
        return activity_map(c)

"""Per-library web type corrections and atomic publication of a fitted classifier."""

import hashlib
import json
import sqlite3
import threading
import time
import zipfile
import zlib
from datetime import UTC, datetime

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

import screen_search as base
import site_experiments as tracking
import site_training as model
import site_tuning as tuning
import site_validation as validation

router = APIRouter()
_fitting = threading.Lock()


def db():
    from server import db as connect

    return connect()


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS web_vectors(
          run_id INTEGER PRIMARY KEY REFERENCES web_runs(id) ON DELETE CASCADE,
          signature TEXT NOT NULL, vector BLOB NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS web_feedback(
          run_id INTEGER PRIMARY KEY REFERENCES web_runs(id) ON DELETE CASCADE,
          digest TEXT NOT NULL UNIQUE, original TEXT NOT NULL, category TEXT NOT NULL,
          updated TEXT NOT NULL, applied INTEGER NOT NULL DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS web_training(
          id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL DEFAULT 0,
          signature TEXT, payload BLOB)""")
    c.execute("INSERT OR IGNORE INTO web_training(id) VALUES(1)")
    c.execute("""CREATE TABLE IF NOT EXISTS web_experiments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT UNIQUE NOT NULL, summary TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS web_publications(
            run_id TEXT PRIMARY KEY REFERENCES web_experiments(run_id) ON DELETE CASCADE,
            outcome TEXT NOT NULL)""")
    sync_publications(c)


def sync_publications(c, client=None):
    """Only committed decisions may be marked applied. Retry after a crash on startup."""
    pending = c.execute("SELECT run_id,outcome FROM web_publications").fetchall()
    if not pending:
        return
    from server import DATA

    try:
        if client is None:
            client = tracking.client_for(DATA)
        for run_id, outcome in pending:
            client.set_tag(run_id, "publication", outcome)
            c.execute("DELETE FROM web_publications WHERE run_id=?", (run_id,))
    except Exception:  # noqa: BLE001 - the local decision is durable, retry delivery later
        return


def save_vector(c, i, packed):
    c.execute("INSERT OR REPLACE INTO web_vectors VALUES(?,?,?)", (i, *packed))


def active(idx):
    with db() as c:
        row = c.execute(
            """SELECT payload,(SELECT count(*) FROM web_feedback WHERE applied=1)
            FROM web_training WHERE id=1 AND signature=?""",
            (model.signature(idx),),
        ).fetchone()
    return (row[0], row[1]) if row and row[0] else (None, 0)


def valid_payload(c):
    if not ready():
        return False
    idx = base.index()
    row = c.execute(
        "SELECT payload FROM web_training WHERE signature=?", (model.signature(idx),)
    ).fetchone()
    if not row or not row[0]:
        return False
    try:
        model.unpack(idx, row[0])
    except (
        OSError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        EOFError,
        zipfile.BadZipFile,
        AttributeError,
        zlib.error,
        OverflowError,
    ):
        return False
    return True


def details(c, i):
    own = correction(c, i)
    if own:
        own["applied"] = own["applied"] and valid_payload(c)
        return own, None
    if not c.execute("SELECT 1 FROM web_feedback LIMIT 1").fetchone():
        return None, None
    row = c.execute(
        "SELECT image FROM web_runs WHERE id=? AND status='done'", (i,)
    ).fetchone()
    if not row or not row[0]:
        return None, None
    digest = hashlib.sha256(row[0]).hexdigest()
    match = c.execute(
        "SELECT run_id,category,applied FROM web_feedback WHERE digest=?", (digest,)
    ).fetchone()
    if not match:
        return None, None
    return None, {
        "id": match[0],
        "category": match[1],
        "applied": bool(match[2]) and valid_payload(c),
    }


def correction(c, i):
    row = c.execute(
        "SELECT category,applied FROM web_feedback WHERE run_id=?", (i,)
    ).fetchone()
    return {"category": row[0], "applied": bool(row[1])} if row else None


def invalidate(c):
    c.execute("UPDATE web_training SET payload=NULL,signature=NULL WHERE id=1")
    c.execute("UPDATE web_feedback SET applied=0 WHERE applied=1")


def bump(c):
    c.execute("UPDATE web_training SET revision=revision+1 WHERE id=1")


def drop(c, i):
    entry = correction(c, i)
    if entry:
        if entry["applied"]:
            invalidate(c)
        c.execute("DELETE FROM web_feedback WHERE run_id=?", (i,))
        bump(c)


def ready():
    from site_review import learning_ready

    return learning_ready()


@router.get("/training/state")
def state():
    available = ready()
    with db() as c:
        c.execute("BEGIN")
        revision = c.execute("SELECT revision FROM web_training").fetchone()[0]
        valid = available and valid_payload(c)
        history = [
            json.loads(row[0])
            for row in c.execute(
                "SELECT summary FROM web_experiments ORDER BY id DESC LIMIT 20"
            )
        ]
        entries = [
            {
                "id": r["run_id"],
                "title": r["title"] or "제목 없음",
                "original": r["original"],
                "category": r["category"],
                "updated": r["updated"],
                "applied": valid and bool(r["applied"]),
            }
            for r in c.execute("""SELECT f.*,r.title FROM web_feedback f JOIN web_runs r ON r.id=f.run_id
                               ORDER BY f.updated DESC, f.run_id DESC""")
        ]
    count = sum(int(r["applied"]) for r in entries)
    return {
        "ready": available,
        "labels": base.LABELS,
        "revision": revision,
        "active": count,
        "dirty": len(entries) != count,
        "busy": _fitting.locked(),
        "changes": entries,
        "experiments": history,
        "validationReady": available and tuning.ready(),
    }


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: str | None
    replaceId: int | None = Field(default=None, gt=0)
    revision: int | None = Field(default=None, ge=0)


class Version(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=0)


def check_revision(c, expected):
    if c.execute("SELECT revision FROM web_training").fetchone()[0] != expected:
        raise HTTPException(
            409, "수정 목록이 바뀌었습니다. 최신 내용을 확인하고 다시 시도하세요."
        )


def vector(idx, raw):
    try:
        return model.from_image(idx, raw)
    except (RuntimeError, OSError, ValueError, TypeError, KeyError, IndexError):
        raise HTTPException(
            422, "저장된 이미지에서 화면 특징을 읽지 못했습니다."
        ) from None


@router.post("/{i}/correction")
def edit(i: int, data: Edit):
    label = data.category
    if label is None:
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            if data.revision is not None:
                check_revision(c, data.revision)
            if not c.execute("SELECT 1 FROM web_runs WHERE id=?", (i,)).fetchone():
                raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
            drop(c, i)
        return state()
    if label not in base.LABELS:
        raise HTTPException(422, "목록에 있는 유형을 선택하세요.")
    if not ready():
        raise HTTPException(409, "기본 학습 모델을 먼저 준비하세요.")
    idx = base.index()
    sig = model.signature(idx)
    with db() as c:
        c.execute("BEGIN")
        rev = c.execute("SELECT revision FROM web_training").fetchone()[0]
        if data.revision is not None:
            check_revision(c, data.revision)
        row = c.execute(
            """SELECT r.status,r.result,r.image,v.vector FROM web_runs r LEFT JOIN web_vectors v
            ON v.run_id=r.id AND v.signature=? WHERE r.id=?""",
            (sig, i),
        ).fetchone()
    if not row:
        raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
    original = (json.loads(row["result"] or "{}") or {}).get("category")
    if row["status"] != "done" or not row["image"] or original not in base.LABELS:
        raise HTTPException(409, "유형 분류를 마친 검사만 수정할 수 있습니다.")
    if label == original:
        raise HTTPException(422, "다른 유형을 선택하거나 수정을 철회하세요.")
    digest = hashlib.sha256(row["image"]).hexdigest()
    with db() as c:
        existing = c.execute(
            "SELECT run_id,category FROM web_feedback WHERE digest=?", (digest,)
        ).fetchone()
    if existing and existing[1] == label:
        return state()
    if existing and existing[0] != i and data.replaceId != existing[0]:
        raise HTTPException(
            409, "같은 화면에 저장한 다른 수정이 있습니다. 학습 관리에서 확인하세요."
        )
    if data.replaceId is not None and (not existing or existing[0] != data.replaceId):
        raise HTTPException(409, "수정 기록이 바뀌었습니다. 최신 내용을 확인하세요.")
    features = row["vector"] or vector(idx, row["image"])
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        check_revision(c, rev)
        if not c.execute("SELECT 1 FROM web_runs WHERE id=?", (i,)).fetchone():
            raise HTTPException(404, "검사 기록을 찾을 수 없습니다.")
        previous = c.execute(
            "SELECT run_id,category,applied FROM web_feedback WHERE digest=?", (digest,)
        ).fetchone()
        if (
            not previous
            and c.execute("SELECT count(*) FROM web_feedback").fetchone()[0]
            >= model.MAX_CORRECTIONS
        ):
            raise HTTPException(
                409,
                "수정 목록이 가득 찼습니다. 오래된 수정을 철회한 뒤 다시 저장하세요.",
            )
        if not previous or previous[0] != i or previous[1] != label:
            if previous and previous[2]:
                invalidate(c)
            c.execute("UPDATE web_runs SET confirmed=0 WHERE id=?", (i,))
            if not row["vector"]:
                save_vector(c, i, (sig, features))
            c.execute(
                """INSERT INTO web_feedback(run_id,digest,original,category,updated)
                VALUES (?,?,?,?,?) ON CONFLICT(digest) DO UPDATE SET
                run_id=excluded.run_id,original=excluded.original,category=excluded.category,
                updated=excluded.updated,applied=0""",
                (i, digest, original, label, datetime.now(UTC).isoformat()),
            )
            bump(c)
    return state()


@router.post("/training/reset")
def reset(data: Version):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        check_revision(c, data.revision)
        invalidate(c)
        bump(c)
    return state()


def refit(expected):
    if not ready():
        raise HTTPException(409, "기본 학습 모델을 먼저 준비하세요.")
    idx = base.index()
    sig = model.signature(idx)
    with db() as c:
        c.execute("BEGIN")
        check_revision(c, expected)
        previous = None
        if valid_payload(c):
            previous = c.execute(
                "SELECT payload FROM web_training WHERE id=1"
            ).fetchone()[0]
        rows = c.execute(
            """SELECT f.run_id,f.digest,f.category,v.vector,r.url,json_extract(r.result,'$.finalUrl') AS destination FROM web_feedback f
            JOIN web_runs r ON r.id=f.run_id
            LEFT JOIN web_vectors v ON v.run_id=f.run_id AND v.signature=?
            ORDER BY f.digest""",
            (sig,),
        ).fetchall()
    if not rows:
        raise HTTPException(409, "먼저 잘못된 유형을 수정하세요.")
    samples = {}
    refreshed = {}
    for i, digest, label, v, _, _ in rows:
        if v is None:
            with db() as c:
                row = c.execute(
                    "SELECT image FROM web_runs WHERE id=?", (i,)
                ).fetchone()
            if not row:
                raise HTTPException(409, "검사 기록이 바뀌었습니다. 다시 시도하세요.")
            refreshed[i] = v = vector(idx, row[0])
        samples[digest] = (label, v)
    from server import DATA

    try:
        client, run_id = tracking.create(DATA, f"web-fit-r{expected}", "validation")
    except Exception:  # noqa: BLE001 - local tracking adapters raise backend-specific errors
        raise HTTPException(
            503, "MLflow 기록을 시작하지 못해 기존 모델을 유지했습니다."
        ) from None
    try:
        urls = [url for row in rows for url in (row["url"], row["destination"]) if url]
        try:
            reference = tuning.reference(idx, samples, urls)
            search, history = tuning.optimize(idx, samples, urls, reference)
            start = time.perf_counter()
            payload = model.train(
                idx,
                samples,
                search["params"],
                (reference["x"], reference["y"], reference["q"]),
            )
        except validation.Unavailable:
            raise
        except (
            ValueError,
            RuntimeError,
            MemoryError,
            zlib.error,
            np.linalg.LinAlgError,
        ):
            raise HTTPException(
                422,
                "재학습에 실패해 기존 모델을 유지했습니다. 수정한 화면을 확인하세요.",
            ) from None
        trained = time.perf_counter()
        trial = validation.compare(
            idx,
            previous,
            payload,
            samples,
            urls,
        )
        trial.update(
            tuning=search,
            runId=run_id,
            created=datetime.now(UTC).isoformat(),
            revision=expected,
            count=len(samples),
            fitMs=round((trained - start) * 1000),
            validationMs=round((time.perf_counter() - trained) * 1000),
            baseline=hashlib.sha256(previous).hexdigest() if previous else sig,
            candidate=hashlib.sha256(payload).hexdigest(),
        )
        tracking.record(client, run_id, trial, idx)
        tracking.log_search(client, run_id, history)
        # Training and the validation replay run without a write lock. Reject
        # stale results if a concurrent edit, deletion or reset changed the model.
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            check_revision(c, expected)
            if idx is not base.index():
                raise HTTPException(409, "기본 모델이 변경됐습니다. 다시 시도하세요.")
            if trial["decision"] == "accepted":
                for i, v in refreshed.items():
                    save_vector(c, i, (sig, v))
                c.execute(
                    "UPDATE web_training SET signature=?,payload=? WHERE id=1",
                    (sig, payload),
                )
                c.execute("UPDATE web_feedback SET applied=1")
            bump(c)
            c.execute(
                "INSERT INTO web_experiments(run_id,summary) VALUES(?,?)",
                (run_id, json.dumps(trial, ensure_ascii=False, allow_nan=False)),
            )
            outcome = "applied" if trial["decision"] == "accepted" else "kept_current"
            c.execute(
                "INSERT INTO web_publications(run_id,outcome) VALUES(?,?)",
                (run_id, outcome),
            )
            client.set_terminated(run_id, status="FINISHED")
    except (HTTPException, validation.Unavailable) as exc:
        tracking.fail(client, run_id)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(422, str(exc)) from None
    except Exception:  # noqa: BLE001 - local tracking adapters raise backend-specific errors
        tracking.fail(client, run_id)
        raise HTTPException(
            503, "검증 또는 실험 기록에 실패해 기존 모델을 유지했습니다."
        ) from None

    # MLflow is a separate database. A delayed tag must not roll back a committed model.
    try:
        with db() as c:
            sync_publications(c, client)
    except sqlite3.Error:
        return


@router.post("/training/fit")
def fit(data: Version):
    if not _fitting.acquire(blocking=False):
        raise HTTPException(409, "이미 재학습 중입니다.")
    try:
        refit(data.revision)
    finally:
        _fitting.release()
    return state()

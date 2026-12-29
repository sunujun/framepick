"""Local reference/implementation comparisons. Re-scoring never revisits the URL."""

import base64
import io
import json
import os
import re
import signal
import subprocess
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Form, HTTPException, Response, UploadFile
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator

import visual_diff
import visual_review

ROOT = Path(__file__).resolve().parent
slots = BoundedSemaphore(2)
review_slot = BoundedSemaphore(1)
MAX_BYTES = 20 * 1024 * 1024
SCHEMA = """
CREATE TABLE IF NOT EXISTS visual_runs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    screen INTEGER NOT NULL REFERENCES screens(id) ON DELETE CASCADE,
    created TEXT NOT NULL,
    url TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    details TEXT NOT NULL,
    report TEXT NOT NULL,
    settings TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    image BLOB NOT NULL,
    overlay BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS visual_screen ON visual_runs(screen,id DESC);
CREATE TABLE IF NOT EXISTS visual_reviews(
    run INTEGER PRIMARY KEY REFERENCES visual_runs(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    version TEXT NOT NULL,
    result TEXT NOT NULL
);
"""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Box(Strict):
    x: int = Field(ge=0, lt=2560)
    y: int = Field(ge=0, lt=3000)
    w: int = Field(gt=0, le=2560)
    h: int = Field(gt=0, le=3000)


class Options(Strict):
    threshold: int = Field(ge=0, le=120, default=26)
    masks: list[Box] = Field(default_factory=list, max_length=40)


class Revision(Strict):
    revision: int = Field(ge=1)


class Change(Options, Revision):
    pass


class Target(Options):
    screen: int = Field(gt=0, lt=2**63)
    url: str = Field(min_length=1, max_length=1024)
    width: int = Field(ge=320, le=2560)
    height: int = Field(ge=320, le=3000)

    @model_validator(mode="after")
    def local(self):
        # Chromium enforces the same-origin proxy policy again on each request.
        if not re.fullmatch(
            r"http://(?:127\.0\.0\.1|localhost):[1-9][0-9]{3,4}(?:[/?#][^\s\\]*)?",
            self.url,
        ):
            raise ValueError("로컬 개발 서버 주소를 입력하세요.")
        u = urlsplit(self.url)
        if (
            not u.port
            or u.port < 1024
            or u.port
            in {
                4699,
                4806,
                4807,
                5054,
                9222,
                9229,
                9230,
                9515,
                int(os.getenv("FRAMEPICK_PORT") or 4699),
                int(os.getenv("FRAMEPICK_TRACKING_PORT") or 4807),
            }
        ):
            raise ValueError("검사할 수 없는 포트입니다.")
        for query in (u.query, u.fragment.rsplit("?", 1)[-1]):
            if any(
                re.search(
                    "token|secret|password|authorization|^auth$|passwd|api.?key|signature",
                    k,
                    re.IGNORECASE,
                )
                for k, _ in parse_qsl(query, keep_blank_values=True)
            ):
                raise ValueError("인증 정보가 없는 주소를 사용하세요.")
        return self


@contextmanager
def capacity():
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "두 화면을 처리하고 있어요. 잠시 후 다시 시도하세요.")
    try:
        yield
    finally:
        slots.release()


def capture(spec):
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        in (
            "PATH",
            "HOME",
            "TMPDIR",
            "USER",
            "LANG",
            "PLAYWRIGHT_BROWSERS_PATH",
            "FRAMEPICK_PORT",
            "FRAMEPICK_TRACKING_PORT",
        )
    }
    try:
        proc = subprocess.Popen(
            ["node", str(ROOT / "audit/visual-capture.mjs")],
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        raise HTTPException(
            503, "Node.js를 찾을 수 없습니다. 설치 상태를 확인하세요."
        ) from None
    try:
        raw, _ = proc.communicate(
            spec.model_dump_json(include={"url", "width", "height"}).encode(),
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        raise HTTPException(
            504,
            "화면이 30초 안에 열리지 않았어요. 서버 상태를 확인하거나 이미지를 올려 주세요.",
        ) from None
    try:
        item = json.loads(raw)
        if item.get("error"):
            raise HTTPException(422, str(item["error"])[:250])
        img = base64.b64decode(item.pop("png"), validate=True)
        with Image.open(io.BytesIO(img), formats=["PNG"]) as src:
            if src.size != (spec.width, spec.height):
                raise ValueError("capture size")
        keys = ("overflowX", "overflow", "elements", "unstable", "blocked")
        return img, {k: item[k] for k in keys}
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        raise HTTPException(
            502, "화면을 가져오지 못했어요. Chromium 설치와 로컬 서버를 확인하세요."
        ) from None


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def options(body):
    return body.model_dump(include={"threshold", "masks"})


def compare(ref, img, settings):
    try:
        report, overlay = visual_diff.compare(ref, img, **settings)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return report, overlay


def routes(db, decode):
    api = APIRouter(prefix="/api/visual")

    def reference(screen):
        with db() as con:
            row = con.execute(
                "SELECT image FROM media WHERE id=?", (screen,)
            ).fetchone()
        if not row:
            raise HTTPException(404, "레퍼런스가 삭제됐어요. 다른 화면을 선택하세요.")
        return row[0]

    def get(con, key, columns="id", rev=None):
        row = con.execute(
            f"SELECT {columns} FROM visual_runs WHERE id=?", (key,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "비교 기록을 찾을 수 없어요.")
        if rev is not None and row["revision"] != rev:
            raise HTTPException(409, "다른 창에서 변경한 기록입니다. 새로고침하세요.")
        return row

    def save(screen, ref, img, url, details, settings):
        report, overlay = compare(ref, img, settings)
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute(
                "SELECT 1 FROM screens WHERE id=?", (screen,)
            ).fetchone():
                raise HTTPException(404, "비교 중 레퍼런스가 삭제됐어요.")
            key = con.execute(
                """INSERT INTO visual_runs
                (screen,created,url,width,height,details,report,settings,image,overlay)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    screen,
                    datetime.now(UTC).isoformat(),
                    url,
                    report["width"],
                    report["height"],
                    encode(details),
                    encode(report),
                    encode(settings),
                    img,
                    overlay,
                ),
            ).lastrowid
        return {"id": key}

    @api.get("")
    def index():
        with db() as con:
            return [
                dict(r)
                for r in con.execute("""SELECT v.id,screen,s.title,v.created,url,
                v.width,v.height,v.revision,json_extract(v.report,'$.changePercent') AS changePercent
                FROM visual_runs v JOIN screens s ON v.screen=s.id ORDER BY v.id DESC""")
            ]

    @api.post("")
    def run(body: Target):
        with capacity():
            ref = reference(body.screen)
            img, details = capture(body)
            return save(body.screen, ref, img, body.url, details, options(body))

    @api.post("/upload")
    def manual(
        file: UploadFile,
        screen: int = Form(gt=0),
        threshold: int = Form(26, ge=0, le=120),
    ):
        with capacity():
            ref = reference(screen)
            w, h, img, _ = decode(file.file.read(MAX_BYTES + 1))
            if w > 2560 or h > 3000:
                raise HTTPException(
                    422,
                    "구현 이미지는 가로 2,560px, 세로 3,000px까지 비교할 수 있어요.",
                )
            return save(
                screen,
                ref,
                img,
                "",
                {
                    "overflowX": None,
                    "overflow": [],
                    "elements": [],
                    "unstable": [],
                    "blocked": 0,
                },
                options(Options(threshold=threshold)),
            )

    def cached_review(con, key, revision):
        row = con.execute(
            "SELECT result FROM visual_reviews WHERE run=? AND revision=? AND version=?",
            (key, revision, visual_review.VERSION),
        ).fetchone()
        return json.loads(row["result"]) if row else None

    @api.get("/{key}")
    def result(key: int):
        with db() as con:
            # Read the review and the corresponding settings in the same snapshot.
            con.execute("BEGIN")
            row = dict(
                get(
                    con,
                    key,
                    "id,screen,created,url,width,height,details,report,settings,revision",
                )
            )
            for name in ("details", "report", "settings"):
                row[name] = json.loads(row[name])
            row["review"] = cached_review(con, key, row["revision"])
            if row["url"]:
                prior = con.execute(
                    """SELECT id,json_extract(report,'$.changePercent') AS changePercent
                    FROM visual_runs WHERE id<? AND screen=? AND url=? AND width=? AND height=?
                    AND settings=? ORDER BY id DESC LIMIT 1""",
                    (
                        key,
                        row["screen"],
                        row["url"],
                        row["width"],
                        row["height"],
                        encode(row["settings"]),
                    ),
                ).fetchone()
                if prior:
                    row["prior"] = dict(prior)
        row["ai"] = visual_review.status()
        return row

    @api.post("/{key}/review")
    def review(key: int, body: Revision):
        # A cache hit does not need a free model or even an installed model.
        claimed = review_slot.acquire(blocking=False)
        try:
            with db() as con:
                con.execute("BEGIN")
                get(con, key, "revision", body.revision)
                saved = cached_review(con, key, body.revision)
                if saved is not None:
                    return saved
                if not claimed:
                    raise HTTPException(
                        429, "다른 비교를 분석 중입니다. 잠시 후 다시 시도하세요."
                    )
                row = con.execute(
                    """SELECT m.image AS reference, r.image, r.report, r.details, r.settings
                    FROM visual_runs r JOIN media m ON m.id=r.screen WHERE r.id=?""",
                    (key,),
                ).fetchone()
                if not row:
                    raise HTTPException(404, "저장한 레퍼런스를 찾지 못했어요.")
            # Use only the saved capture. Keep SQLite available while Qwen runs.
            try:
                output = visual_review.analyze(
                    row["reference"],
                    row["image"],
                    json.loads(row["report"]),
                    json.loads(row["details"]),
                    json.loads(row["settings"]),
                )
            except TimeoutError:
                raise HTTPException(
                    429, "로컬 AI가 사용 중입니다. 잠시 후 다시 시도하세요."
                ) from None
            except RuntimeError:
                state = visual_review.status()
                message = (
                    "로컬 AI 분석을 완료하지 못했어요. 잠시 후 다시 시도하세요."
                    if state["ready"]
                    else state["message"]
                )
                raise HTTPException(503, message) from None
            payload = encode(output)
            with db() as con:
                con.execute("BEGIN IMMEDIATE")
                get(con, key, "revision", body.revision)
                con.execute(
                    """INSERT INTO visual_reviews(run,revision,version,result) VALUES(?,?,?,?)
                    ON CONFLICT(run) DO UPDATE SET revision=excluded.revision,
                    version=excluded.version, result=excluded.result""",
                    (key, body.revision, visual_review.VERSION, payload),
                )
            return output
        finally:
            if claimed:
                review_slot.release()

    @api.get("/{key}/{kind}")
    def image(key: int, kind: Literal["image", "overlay"], v: int | None = None):
        with db() as con:
            row = get(con, key, kind + ",revision", v if kind == "overlay" else None)
        return Response(row[kind], media_type="image/png")

    @api.post("/{key}/settings")
    def adjust(key: int, body: Change):
        with capacity():
            with db() as con:
                row = get(con, key, "image,screen,revision", body.revision)
            settings = options(body)
            report, overlay = compare(reference(row["screen"]), row["image"], settings)
            with db() as con:
                con.execute("BEGIN IMMEDIATE")
                get(con, key, "revision", body.revision)
                con.execute(
                    """UPDATE visual_runs SET report=?,settings=?,overlay=?,
                    revision=revision+1 WHERE id=?""",
                    (encode(report), encode(settings), overlay, key),
                )
                con.execute("DELETE FROM visual_reviews WHERE run=?", (key,))
        return {"id": key}

    @api.post("/{key}/delete")
    def remove(key: int, body: Revision):
        with db() as con:
            con.execute("BEGIN IMMEDIATE")
            get(con, key, "revision", body.revision)
            con.execute("DELETE FROM visual_runs WHERE id=?", (key,))
        return {"id": key}

    return api

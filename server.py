"""Private, single-user UI library. Images and labels never leave this machine."""

import hashlib
import io
import json
import os
import sqlite3
import unicodedata
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore, Lock
from typing import Annotated

import numpy as np
from fastapi import FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import ai_review
import qa_api
import visual_api
import journey_api
import qa_jobs
import classify_screen
import site_multilabel as multi
import site_review
from compare_api import comparison_routes
from compare_jobs import jobs as comparison_jobs
from vision import CATEGORIES

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("FRAMEPICK_DATA") or ROOT / ".local").resolve()
KINDS = list(CATEGORIES)
COLORS = ["#6655da", "#168f75", "#e37939", "#3682d5", "#ba5091", "#667284"]
MAX = 20 * 1024 * 1024
# Bound decoded raster memory, even under a large parallel drag-and-drop batch.
# Distinct pools avoid lock-order cycles when canonical and raw digests collide.
imports = BoundedSemaphore(2)
models = BoundedSemaphore(2)
raw_locks = [Lock() for _ in range(64)]
pixel_locks = [Lock() for _ in range(64)]


def now():
    return datetime.now(UTC).isoformat()


def js(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False)


@contextmanager
def db():
    con = sqlite3.connect(DATA / "library.sqlite3", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def folded(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def search_text(report, notes):
    # A wrapped phrase may span OCR lines, but never an OCR/notes boundary.
    return folded(report.get("text", "")) + "\n" + folded(notes)


def index_report(c, i, report, notes="", raw_digest=None):
    """Write the query projection in the same transaction as its source report."""
    c.execute(
        """
        INSERT INTO screen_index(screen,theme,colors,engine,search,embedding,raw_digest)
        VALUES(?,?,?,?,?,?,?)
        ON CONFLICT(screen) DO UPDATE SET
            theme=excluded.theme, colors=excluded.colors, engine=excluded.engine,
            search=excluded.search, embedding=excluded.embedding
        """,
        (
            i,
            report.get("theme", "혼합"),
            js(report["colors"]),
            report["engine"],
            search_text(report, notes),
            np.asarray(report["embedding"], dtype="<f4").tobytes(),
            raw_digest,
        ),
    )


def init():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as con:
        con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS boards(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE COLLATE NOCASE, color TEXT, revision INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS screens(id INTEGER PRIMARY KEY AUTOINCREMENT, digest TEXT UNIQUE, title TEXT, width INT, height INT, created TEXT, favorite INT DEFAULT 0, report TEXT, category TEXT, tags TEXT, verified INT DEFAULT 0, notes TEXT DEFAULT '', revision INT DEFAULT 1, source TEXT);
        CREATE TABLE IF NOT EXISTS media(id INTEGER PRIMARY KEY REFERENCES screens(id) ON DELETE CASCADE, image BLOB, thumb BLOB);
        CREATE TABLE IF NOT EXISTS pins(screen INTEGER REFERENCES screens(id) ON DELETE CASCADE, board INTEGER REFERENCES boards(id) ON DELETE CASCADE, PRIMARY KEY(screen,board));
        CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY,screen INTEGER REFERENCES screens(id) ON DELETE CASCADE, predicted TEXT, actual TEXT,old_tags TEXT,new_tags TEXT,created TEXT);
        CREATE TABLE IF NOT EXISTS screen_index(
            screen INTEGER PRIMARY KEY REFERENCES screens(id) ON DELETE CASCADE,
            theme TEXT, colors TEXT, engine TEXT, search TEXT, embedding BLOB, raw_digest TEXT);
        CREATE INDEX IF NOT EXISTS screen_index_digest ON screen_index(raw_digest) WHERE raw_digest IS NOT NULL;
        CREATE INDEX IF NOT EXISTS feedback_screen ON feedback(screen,id DESC);
        CREATE INDEX IF NOT EXISTS pins_board ON pins(board);
        """)
        con.executescript(visual_api.SCHEMA)
        # Upgrade old libraries lazily, without re-running OCR or touching media.
        con.execute("BEGIN IMMEDIATE")
        if "revision" not in {
            r["name"] for r in con.execute("PRAGMA table_info(boards)")
        }:
            con.execute(
                "ALTER TABLE boards ADD COLUMN revision INTEGER NOT NULL DEFAULT 1"
            )
        if con.execute("PRAGMA user_version").fetchone()[0] < 1:
            # Update only the derived search field. Preserve digests, reports and
            # reviewed labels. This transaction is safe to retry on interruption.
            for row in con.execute("""
                SELECT id, report, notes FROM screens
                WHERE id IN (SELECT screen FROM screen_index)"""):
                text = search_text(json.loads(row["report"]), row["notes"])
                con.execute(
                    "UPDATE screen_index SET search=? WHERE screen=?", (text, row["id"])
                )
            con.execute("PRAGMA user_version=1")
        for row in con.execute("""
            SELECT s.id,s.report,s.notes FROM screens AS s
            LEFT JOIN screen_index AS x ON x.screen=s.id
            WHERE x.screen IS NULL"""):
            index_report(con, row["id"], json.loads(row["report"]), row["notes"])


@asynccontextmanager
async def lifespan(app):
    init()
    ai_review.init()
    site_review.init()
    try:
        yield
    finally:
        qa_jobs.shutdown()
        journey_api.shutdown()
        comparison_jobs.shutdown()
        site_review.shutdown()
        ai_review.shutdown()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(ai_review.router)
app.include_router(qa_api.routes(lambda: DATA))
app.include_router(journey_api.routes(lambda: DATA))
app.include_router(site_review.router)
app.include_router(comparison_routes(lambda: DATA))
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)


@app.middleware("http")
async def guard(req: Request, next_call):
    if req.method not in ("GET", "HEAD"):
        if req.headers.get("x-framepick") != "local" or req.headers.get(
            "origin"
        ) not in {None, str(req.base_url).rstrip("/")}:
            return JSONResponse(
                {"detail": "로컬 앱에서만 변경할 수 있습니다."}, status_code=403
            )
        length = req.headers.get("content-length", "")
        # A bodyless local QA history deletion may omit Content-Length.
        if (req.method == "DELETE" and req.url.path.startswith(("/api/qa/", "/api/journeys/"))
                and "content-length" not in req.headers and "transfer-encoding" not in req.headers):
            length = "0"
        if not length.isdigit() or int(length) > MAX + 8192:
            return JSONResponse(
                {"detail": "20MB 이하의 이미지를 선택하세요."}, status_code=413
            )
    res = await next_call(req)
    res.headers.setdefault(
        "Cache-Control",
        "private, no-store"
        if not req.url.path.endswith((".woff2", ".svg"))
        else "private, max-age=3600",
    )
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    return res


@app.exception_handler(OverflowError)
async def bad_id(req: Request, exc):
    return JSONResponse({"detail": "요청한 값이 너무 큽니다."}, status_code=422)


def required(c, i, revision=None):
    row = c.execute("SELECT * FROM screens WHERE id=?", (i,)).fetchone()
    if row is None:
        raise HTTPException(404, "이 화면을 찾을 수 없습니다. 목록을 새로고침하세요.")
    if revision is not None and row["revision"] != revision:
        raise HTTPException(409, "다른 곳에서 변경한 화면입니다. 다시 열어 확인하세요.")
    return dict(row)


def board(c, i, revision=None):
    current = c.execute("SELECT revision FROM boards WHERE id=?", (i,)).fetchone()
    if not current:
        raise HTTPException(404, "보드가 없습니다.")
    if revision is not None and current[0] != revision:
        raise HTTPException(
            409, "다른 창에서 변경한 보드입니다. 최신 내용을 확인한 뒤 다시 시도하세요."
        )


def title(t):
    t = unicodedata.normalize("NFC", t.strip())
    if not t or len(t) > 96:
        raise HTTPException(400, "이름은 1~96자로 입력하세요.")
    return t


def analyze(img):
    import vision

    with TemporaryDirectory(prefix="fp-analysis-") as tmp, models:
        path = Path(tmp) / "screen.png"
        path.write_bytes(img)
        try:
            report = vision.analyze(path)
        except Exception as e:
            raise HTTPException(
                422,
                "이미지를 분석하지 못했습니다. 비전 엔진과 이미지 형식을 확인하세요.",
            ) from e
    report["rawCategory"] = report["category"]
    return report


def personalize(c, r, exclude=None):
    import vision

    examples = [
        (np.frombuffer(row["embedding"], dtype="<f4"), row["category"])
        for row in c.execute(
            """SELECT x.embedding,s.category FROM screens s
            JOIN screen_index x ON s.id=x.screen
            WHERE s.verified=1 AND s.id IS NOT ?
            ORDER BY (SELECT MAX(f.id) FROM feedback f WHERE f.screen=s.id) DESC,s.id DESC LIMIT 300""",
            (exclude,),
        )
    ]
    return vision.personalize(r, examples) if examples else r


def normalize_pixels(src):
    # PNG grayscale16 is loaded as raw 0…65535. A direct RGB conversion in
    # Pillow clips everything above 255, falsely merging different captures.
    profile = src.info.get("icc_profile")
    if src.mode == "I;16":
        values = np.asarray(src)
        transparent = src.info.get("transparency")
        src = Image.fromarray((values >> 8).astype(np.uint8))
        if transparent is not None:
            src.putalpha(
                Image.fromarray((values != transparent).astype(np.uint8) * 255)
            )
    if src.mode != "RGBA" and ("A" in src.getbands() or "transparency" in src.info):
        src = src.convert("RGBA")
    elif src.mode not in {"L", "RGB", "RGBA", "CMYK"}:
        src = src.convert("RGB")
    if profile:
        # Mac screenshots often use Display P3. Convert to sRGB before
        # stripping the profile so CSS swatches and pixel identity agree.
        try:
            from PIL import ImageCms
        except ImportError:
            pass
        else:
            try:
                inplace = src.mode in {"RGB", "RGBA"}
                converted = ImageCms.profileToProfile(
                    src,
                    io.BytesIO(profile),
                    ImageCms.createProfile("sRGB"),
                    outputMode=src.mode if inplace else "RGB",
                    inPlace=inplace,
                )
                if converted is not None:
                    src = converted
            except (ImageCms.PyCMSError, ValueError, OSError):
                # A broken embedded profile should not prevent decoding.
                pass
    if src.mode == "RGBA":
        flat = Image.new("RGB", src.size, "white")
        flat.paste(src, mask=src)
        src = flat
    elif src.mode != "RGB":
        src = src.convert("RGB")
    src.info.clear()
    return src


def decode(raw):
    if len(raw) > MAX:
        raise HTTPException(413, "20MB 이하의 이미지를 선택하세요.")
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as src:
            if src.width * src.height > 24000000 or min(src.size) < 32:
                raise HTTPException(
                    422, "이미지는 가로·세로 32px 이상, 2,400만 화소 이하만 지원합니다."
                )
            if getattr(src, "is_animated", False):
                raise HTTPException(
                    422, "움직이는 이미지는 한 프레임으로 저장한 후 올려주세요."
                )
            ImageOps.exif_transpose(src, in_place=True)
            img = normalize_pixels(src)
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        ValueError,
        OSError,
        SyntaxError,
    ) as e:
        raise HTTPException(422, "PNG, JPG, WebP 화면을 올려주세요.") from e
    w, h = img.size
    out = io.BytesIO()
    img.save(out, "PNG", compress_level=3)
    img.thumbnail((960, 1060))
    preview = io.BytesIO()
    img.save(preview, "WEBP", quality=89, method=3)
    return w, h, out.getvalue(), preview.getvalue()


def reuse(c, board_id, raw_digest, digest=None):
    if board_id is not None:
        board(c, board_id)
    if digest is None:
        prev = c.execute(
            "SELECT screen FROM screen_index WHERE raw_digest=?", (raw_digest,)
        ).fetchone()
    else:
        prev = c.execute("SELECT id FROM screens WHERE digest=?", (digest,)).fetchone()
    if not prev:
        return None
    if digest is not None:
        # The original file hash is unknown on migrated libraries.
        c.execute(
            "UPDATE screen_index SET raw_digest=? WHERE screen=? AND raw_digest IS NULL",
            (raw_digest, prev[0]),
        )
    if (
        board_id is not None
        and c.execute(
            "INSERT OR IGNORE INTO pins VALUES (?,?)", (prev[0], board_id)
        ).rowcount
    ):
        c.execute("UPDATE screens SET revision=revision+1 WHERE id=?", (prev[0],))
    return {"id": prev[0], "duplicate": True}


def add(raw, label, board_id=None, source="upload"):
    if len(raw) > MAX:
        raise HTTPException(413, "20MB 이하의 이미지를 선택하세요.")
    label = title(label)
    raw_digest = hashlib.sha256(raw).hexdigest()
    # Exact repeats avoid decoding. Different encodings of identical pixels
    # converge on the second guard. SQLite still arbitrates between processes.
    with raw_locks[int(raw_digest[:2], 16) % len(raw_locks)], imports:
        with db() as c:
            if board_id is not None:
                c.execute("BEGIN IMMEDIATE")
            if dup := reuse(c, board_id, raw_digest):
                return dup
        w, h, image, thumb = decode(raw)
        digest = hashlib.sha256(image).hexdigest()
        with pixel_locks[int(digest[:2], 16) % len(pixel_locks)]:
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                if dup := reuse(c, board_id, raw_digest, digest):
                    return dup
            r = analyze(image)
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                if dup := reuse(c, board_id, raw_digest, digest):
                    return dup
                r = personalize(c, r)
                i = c.execute(
                    """INSERT INTO screens(digest,title,width,height,created,report,category,tags,source) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        digest,
                        label,
                        w,
                        h,
                        now(),
                        js(r),
                        r["category"],
                        js(r["tags"]),
                        source,
                    ),
                ).lastrowid
                index_report(c, i, r, raw_digest=raw_digest)
                c.execute("INSERT INTO media VALUES(?,?,?)", (i, image, thumb))
                if board_id is not None:
                    c.execute("INSERT INTO pins VALUES (?,?)", (i, board_id))
                return {"id": i, "duplicate": False}


@app.post("/api/import")
def upload(file: UploadFile, boardId: Annotated[int | None, Form()] = None):
    label = (
        unicodedata.normalize(
            "NFC",
            Path((file.filename or "붙여넣은 화면").replace("\\", "/")).stem.strip(),
        )[:96]
        or "새 화면"
    )
    return add(file.file.read(MAX + 1), label, boardId)


def summary(row, report=None):
    d = {
        k: row[k]
        for k in [
            "id",
            "title",
            "width",
            "height",
            "created",
            "favorite",
            "verified",
            "category",
            "source",
            "revision",
        ]
    }
    d.update(
        tags=json.loads(row["tags"]),
        theme=row["theme"] if report is None else report.get("theme", "혼합"),
        colors=json.loads(row["colors"]) if report is None else report["colors"],
        platform="모바일" if row["width"] / row["height"] < 0.78 else "웹",
        engine=row["engine"] if report is None else report["engine"],
        boards=[],
    )
    return d


@app.get("/api/library")
def library() -> dict:
    multi_count = multi.available()
    with db() as c:
        c.execute("BEGIN")
        boards = [dict(v) for v in c.execute("SELECT * FROM boards ORDER BY id")]
        items = {
            v["id"]: summary(v)
            for v in c.execute("""SELECT s.id,s.title,s.width,s.height,s.created,s.favorite,s.verified,
            s.category,s.source,s.revision,s.tags,x.theme,x.colors,x.engine
            FROM screens s JOIN screen_index x ON x.screen=s.id ORDER BY s.id DESC""")
        }
        for v in c.execute("SELECT * FROM pins"):
            if v[0] in items:
                items[v[0]]["boards"].append(v[1])
        feedback = [
            dict(v) for v in c.execute("SELECT * FROM feedback ORDER BY id DESC")
        ]
        return {
            "items": list(items.values()),
            "multiReady": bool(multi_count),
            "cascadeReady": classify_screen.ready(),
            "consensusReady": classify_screen.signals_ready(),
            "multiCount": multi_count,
            "analysis": ai_review.activity_map(c),
            "boards": boards,
            "feedback": feedback,
            "categories": KINDS,
            "colors": COLORS,
        }


@app.get("/api/search")
def search(q: str) -> list[int]:
    if len(unicodedata.normalize("NFC", q)) > 160:
        raise HTTPException(400, "검색어가 너무 깁니다.")
    with db() as c:
        return [
            v[0]
            for v in c.execute(
                "SELECT screen FROM screen_index WHERE instr(search,?)>0",
                (folded(q),),
            )
        ]


@app.get("/api/screens/{i}")
def detail(i: int) -> dict:
    import vision

    with db() as c:
        c.execute("BEGIN")
        d = required(c, i)
        r = json.loads(d["report"])
        emb = np.asarray(r.pop("embedding"), dtype=np.float32)
        r = {**vision.retarget(r, d["category"]), "category": r["category"]}
        matches = []
        for v in c.execute(
            "SELECT screen AS id,embedding FROM screen_index WHERE screen!=?",
            (i,),
        ):
            score = vision.similarity(emb, np.frombuffer(v["embedding"], dtype="<f4"))
            matches.append({"id": v["id"], "score": float(score)})
        return {
            **summary(d, r),
            "notes": d["notes"],
            "report": r,
            "boards": [
                v[0] for v in c.execute("SELECT board FROM pins WHERE screen=?", (i,))
            ],
            "similar": sorted(matches, key=lambda x: -x["score"])[:8],
        }


@app.get("/media/{i}/{kind}")
def media(i: int, kind: str, request: Request):
    if kind not in ("image", "thumb"):
        raise HTTPException(404)
    with db() as c:
        headers = {}
        if kind == "thumb":
            c.execute("BEGIN")
            source = c.execute("SELECT digest FROM screens WHERE id=?", (i,)).fetchone()
            if not source:
                raise HTTPException(404)
            # Weak validator for the normalized image's WebP rendition. Always
            # revalidate so deleting a screen cannot serve a stale thumbnail.
            tag = f'"thumb-v1-{source[0]}"'
            headers = {
                "Cache-Control": "private, no-cache, must-revalidate",
                "ETag": "W/" + tag,
            }
            validators = request.headers.get("if-none-match", "").split(",")
            if any(
                value.strip().removeprefix("W/") in {"*", tag} for value in validators
            ):
                return Response(status_code=304, headers=headers)
        v = c.execute(f"SELECT {kind} FROM media WHERE id=?", (i,)).fetchone()
        if not v:
            raise HTTPException(404)
        return Response(
            v[0],
            headers=headers,
            media_type="image/" + ("png" if kind == "image" else "webp"),
        )


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Revision(Body):
    revision: int | None = None


class Classification(Revision):
    consensus: bool = False
    calibrated: bool = False
    evidence: bool = False
    fused: bool = False
    banner: bool = False
    search: bool = False
    surface: bool = False
    pixel: bool = False
    detector: bool = False
    spatial: bool = False
    refined: bool = False
    semantic: bool = False
    utility: bool = False
    focus: bool = False
    origin: bool = False
    layers: bool = False
    purpose: bool = False
    structure: bool = False
    joint: bool = False
    transition: bool = False
    motion: bool = False
    locality: bool = False
    contest: bool = False
    veto: bool = False
    stable: bool = False
    results: bool = False
    before_id: str | None = None
    refresh: bool = False


class Edit(Revision):
    title: str | None = None
    category: str | None = None
    notes: str | None = Field(default=None, max_length=3000)
    tags: list[str] | None = Field(default=None, max_length=24)
    favorite: bool | None = None
    boards: list[int] | None = Field(default=None, max_length=100)
    verify: bool = False


@app.post("/api/screens/{i}")
def update(i: int, b: Edit):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        d = required(c, i, b.revision)
        if b.favorite is not None:
            d["favorite"] = int(b.favorite)
        if b.title is not None:
            d["title"] = title(b.title)
        if b.boards is not None:
            for bid in set(b.boards):
                board(c, bid)
            c.execute("DELETE FROM pins WHERE screen=?", (i,))
            c.executemany(
                "INSERT INTO pins VALUES(?,?)", [(i, bid) for bid in set(b.boards)]
            )
        if b.notes is not None and d["notes"] != b.notes.strip():
            d["notes"] = b.notes.strip()
            c.execute(
                "UPDATE screen_index SET search=? WHERE screen=?",
                (search_text(json.loads(d["report"]), d["notes"]), i),
            )
        cat = d["category"] if b.category is None else b.category
        if cat not in KINDS:
            raise HTTPException(400, "화면 유형을 선택하세요.")
        tags = (
            json.loads(d["tags"])
            if b.tags is None
            else list(
                dict.fromkeys(
                    unicodedata.normalize("NFC", t.strip()) for t in b.tags if t.strip()
                )
            )
        )
        if any(len(t) > 36 for t in tags):
            raise HTTPException(400, "태그 길이는 36자까지 가능합니다.")
        if (
            (b.verify and not d["verified"])
            or cat != d["category"]
            or tags != json.loads(d["tags"])
        ):
            r = json.loads(d["report"])
            c.execute(
                "INSERT INTO feedback(screen,predicted,actual,old_tags,new_tags,created) VALUES(?,?,?,?,?,?)",
                (i, r["category"], cat, js(r["tags"]), js(tags), now()),
            )
            d["verified"] = 1
        c.execute(
            "UPDATE screens SET title=?,favorite=?,category=?,tags=?,notes=?,verified=?,revision=revision+1 WHERE id=?",
            (d["title"], d["favorite"], cat, js(tags), d["notes"], d["verified"], i),
        )
    return {"id": i, "revision": d["revision"] + 1}


@app.post("/api/screens/{i}/classify")
def classify_primary(i: int, b: Classification):
    # This suggestion is intentionally read-only, even for unreviewed screens.
    with db() as c:
        c.execute("BEGIN")
        revision = required(c, i, b.revision)["revision"]
        row = c.execute("SELECT image FROM media WHERE id=?", (i,)).fetchone()
        previous=None
        if b.before_id is not None:
            if not (b.transition or b.motion or b.locality or b.contest or b.veto or b.stable or b.results) or b.before_id==str(i):
                raise HTTPException(422,"다른 화면을 비교 대상으로 선택하세요.")
            previous=c.execute("SELECT image FROM media WHERE id=?", (b.before_id,)).fetchone()
            if not previous:
                raise HTTPException(404,"비교할 이전 화면을 찾을 수 없습니다.")
    if not row:
        raise HTTPException(404, "원본 화면을 찾을 수 없습니다.")
    if sum((b.calibrated, b.consensus, b.evidence, b.fused, b.banner, b.search, b.surface, b.pixel, b.detector, b.spatial, b.refined, b.semantic, b.utility, b.focus, b.origin, b.layers, b.purpose, b.structure, b.joint, b.transition, b.motion, b.locality, b.contest, b.veto, b.stable, b.results)) > 1:
        raise HTTPException(422, "한 가지 재검토 기준만 선택하세요.")
    if b.refresh and not (b.semantic or b.utility or b.focus or b.origin or b.layers or b.purpose or b.structure or b.joint or b.transition or b.motion or b.locality or b.contest or b.veto or b.stable or b.results):
        raise HTTPException(422, "UI 의미·추가 확인, 오류 예측·비용 고려, 창 내부·변경 근거에서만 다시 분석할 수 있습니다.")
    if not classify_screen.ready():
        raise HTTPException(503, "4B와 8B 모델을 설치한 뒤 다시 시도하세요.")
    try:
        if b.consensus and not classify_screen.signals_ready():
            raise HTTPException(503, "화면 분류기와 SigLIP 학습 파일을 확인하세요.")
        result = classify_screen.from_library(
            DATA, row[0], **({"previous":previous[0]} if previous else {}), enhanced=b.consensus, calibrated=b.calibrated, evidence=b.evidence, fused=b.fused, banner=b.banner, search=b.search, surface=b.surface, pixel=b.pixel, detector=b.detector, spatial=b.spatial, refined=b.refined, semantic=b.semantic, utility=b.utility, focus=b.focus, origin=b.origin, layers=b.layers, purpose=b.purpose, structure=b.structure, joint=b.joint, transition=b.transition, motion=b.motion, locality=b.locality, contest=b.contest, veto=b.veto, stable=b.stable, results=b.results, refresh=b.refresh
        )
    except (ValueError, RuntimeError, OSError):
        raise HTTPException(
            409,
            "진행 중인 모델 비교가 끝났는지, 설치 파일과 메모리가 충분한지 확인하세요.",
        ) from None
    with db() as c:
        required(c, i, revision)
    return result


@app.post("/api/screens/{i}/multi-label")
def classify_image(i: int, b: Revision):
    with models:
        with db() as c:
            c.execute("BEGIN")
            required(c, i, b.revision)
            row = c.execute("SELECT image FROM media WHERE id=?", (i,)).fetchone()
        if not row:
            raise HTTPException(404, "원본 화면을 찾을 수 없습니다.")
        if not multi.available():
            raise HTTPException(503, "다중 유형 모델을 확인하세요.")
        try:
            result = multi.inspect_image(row[0])
        except multi.ERRORS:
            raise HTTPException(422, "화면 유형을 분석할 수 없습니다.") from None
        with db() as c:
            required(c, i, b.revision)
        return result


@app.post("/api/screens/{i}/reanalyze")
def rerun(i: int, b: Revision | None = None):
    with db() as c:
        c.execute("BEGIN")
        d = required(c, i, b.revision if b else None)
        raw = c.execute("SELECT image FROM media WHERE id=?", (i,)).fetchone()[0]
    r = analyze(raw)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        current = required(c, i)
        if current["revision"] != d["revision"]:
            raise HTTPException(409, "분석 도중 수정됐습니다. 다시 시도하세요.")
        old = json.loads(current["report"])
        # A temporary Vision outage should not silently demote an existing
        # capture to the offline fallback and remove it from text searches.
        if (old.get("text") and not r.get("text")) or (
            len(old["embedding"]) > 192 and len(r["embedding"]) <= 192
        ):
            raise HTTPException(
                422,
                "문자나 이미지 특징을 다시 읽지 못해 이전 분석을 유지했습니다. 잠시 후 다시 시도하세요.",
            )
        r = personalize(c, r, i)
        index_report(c, i, r, d["notes"])
        cat, tags = (
            (d["category"], d["tags"])
            if d["verified"]
            else (r["category"], js(r["tags"]))
        )
        c.execute(
            "UPDATE screens SET report=?,category=?,tags=?,revision=revision+1 WHERE id=?",
            (js(r), cat, tags, i),
        )
    return {"id": i}


@app.post("/api/screens/{i}/delete")
def delete(i: int, b: Revision | None = None):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        required(c, i, b.revision if b else None)
        c.execute("DELETE FROM screens WHERE id=?", (i,))
    ai_review.cancel_screen(i)
    return {"id": i}


class Board(Revision):
    title: str
    color: str = COLORS[0]


@app.post("/api/boards")
@app.post("/api/boards/{i}")
def save_board(b: Board, i: int | None = None):
    if b.color not in COLORS:
        raise HTTPException(400, "색상을 선택하세요.")
    with db() as c:
        try:
            if i is None:
                i = c.execute(
                    "INSERT INTO boards(title,color) VALUES(?,?)",
                    (title(b.title), b.color),
                ).lastrowid
            else:
                c.execute("BEGIN IMMEDIATE")
                board(c, i, b.revision)
                c.execute(
                    "UPDATE boards SET title=?,color=?,revision=revision+1 WHERE id=?",
                    (title(b.title), b.color, i),
                )
        except sqlite3.IntegrityError as e:
            raise HTTPException(409, "같은 이름의 보드가 있습니다.") from e
    return {"id": i}


@app.post("/api/boards/{i}/delete")
def delete_board(i: int, b: Revision | None = None):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if b and b.revision is not None:
            board(c, i, b.revision)
        c.execute(
            "UPDATE screens SET revision=revision+1 WHERE id IN (SELECT screen FROM pins WHERE board=?)",
            (i,),
        )
        c.execute("DELETE FROM boards WHERE id=?", (i,))
    return {"id": i}


app.include_router(visual_api.routes(db, decode))
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")

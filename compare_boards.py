"""Create a local benchmark only from reviewed items in one selected board."""

import hashlib
import io
import sqlite3
from contextlib import closing, contextmanager

import compare_store as store
from compare_inference import CLASSES


@contextmanager
def library(data):
    uri = (data / "library.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        yield db


def _version(db, board_id):
    # Detect same-count swaps or changed labels while the picker was open.
    h = hashlib.sha256()
    for row in db.execute(
        """SELECT s.id,s.revision,s.category FROM pins p
        JOIN screens s ON s.id=p.screen WHERE p.board=? AND s.verified=1 ORDER BY s.id""",
        (board_id,),
    ):
        h.update(f"{row['id']}|{row['revision']}|{row['category']}\n".encode())
    return h.hexdigest()


def boards(data):
    with library(data) as db:
        return [
            {**dict(row), "version": _version(db, row["id"])}
            for row in db.execute("""
            SELECT b.id,b.title,count(s.id) AS total,coalesce(sum(s.verified=1),0) AS verified
            FROM boards b LEFT JOIN pins p ON p.board=b.id LEFT JOIN screens s ON s.id=p.screen
            GROUP BY b.id ORDER BY b.id DESC
        """)
        ]


def freeze(data, board_id, expected, target, version):
    """One SQLite read snapshot; no titles, history, OCR, URLs or user notes."""
    samples, seen = [], set()
    target.mkdir(mode=0o700)
    with library(data) as db:
        rows = db.execute(
            """SELECT s.id,s.category FROM pins p
            JOIN screens s ON s.id=p.screen WHERE p.board=? AND s.verified=1
            ORDER BY s.id LIMIT ?""",
            (board_id, store.MAX_SAMPLES + 1),
        ).fetchall()
        if (
            len(rows) != expected
            or not 1 <= expected <= store.MAX_SAMPLES
            or _version(db, board_id) != version
        ):
            raise ValueError(
                "보드의 화면이나 분류가 바뀌었습니다. 보드를 다시 선택하세요."
            )
        for index, row in enumerate(rows, 1):
            key = f"{index:03}"
            raw = db.execute(
                "SELECT image FROM media WHERE id=?", (row["id"],)
            ).fetchone()
            if raw is None or row["category"] not in CLASSES.values():
                raise ValueError("저장한 이미지와 분류를 다시 확인하세요.")
            encoded = store.encode(io.BytesIO(raw[0]))
            digest = hashlib.sha256(encoded).hexdigest()
            if digest in seen:
                raise ValueError(
                    "이미지 크기를 맞춘 뒤 중복되는 화면이 있습니다. 보드에서 중복을 정리하세요."
                )
            seen.add(digest)
            (target / (key + ".jpg")).write_bytes(encoded)
            samples.append(
                {
                    "id": key,
                    "label": row["category"],
                    "host": "",
                    "note": "",
                    "sha256": digest,
                }
            )
    return samples, store.dataset_digest(samples)

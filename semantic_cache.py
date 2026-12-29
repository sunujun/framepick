"""Private, size-bounded exact cache of successful normalized-image decisions."""

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

LIMIT = 1024
VERSION = "semantic-1"


def identity(mode="semantic"):
    import compare_run

    # Always fingerprint the same order. Dataset, file and user metadata
    # have no place in the key or value.
    params = compare_run.entry(mode, 1)["params"]
    return hashlib.sha256(
        json.dumps([VERSION, params], sort_keys=True).encode()
    ).hexdigest()


def key(signature, digest):
    return hashlib.sha256((signature + ":" + digest).encode()).hexdigest()


def connect(root):
    folder = Path(root) / "cache"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(folder / "semantic.sqlite", timeout=0.25)
    try:
        db.execute(
            "CREATE TABLE IF NOT EXISTS results(k TEXT PRIMARY KEY, payload TEXT NOT NULL, checksum TEXT NOT NULL, created INTEGER NOT NULL)"
        )
        return db
    except BaseException:
        db.close()
        raise


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 3)


def get(root, signature, digest, start):
    k = key(signature, digest)
    try:
        with closing(connect(root)) as db:
            pair = db.execute(
                "SELECT payload, checksum FROM results WHERE k=?", (k,)
            ).fetchone()
        if not pair or hashlib.sha256((k + pair[0]).encode()).hexdigest() != pair[1]:
            return None
        row = json.loads(pair[0])
        if not isinstance(row, dict) or not row.get("predicted") or row.get("error"):
            return None
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return None
    for field in list(row):
        if field.endswith(("_ms", "_mib")):
            row[field] = 0 if row[field] is not None else None
    ms = elapsed(start)
    row.update(cache_hit=True, cache_ms=ms, wall_ms=ms, ms=ms, wait_ms=0)
    return row


def put(root, signature, digest, result):
    if (
        not result.get("predicted")
        or any(result.get(k) for k in ("error", "review_error", "first_error"))
        or result.get("retry_status") == "failed"
        or result.get("banner_signal") == "unavailable"
    ):
        return False
    import review_banner
    import review_detector
    import review_evidence
    import review_fused
    import review_pixel
    import review_refined
    import review_search
    import review_focus
    import review_origin
    import review_layers
    import review_purpose
    import review_structure
    import review_joint
    import review_stable
    from compare_models import RESULT_FIELDS
    import review_utility
    import review_semantic
    import review_spatial
    import review_surface

    fields = {
        *RESULT_FIELDS,
        "predicted",
        "confidence",
        "first",
        "reviewed",
        "high_review",
        "effective_threshold",
        "first_error",
        "review_error",
        "error",
        "threshold",
        "load_mode",
        "first_image_max_tokens",
        "review_image_max_tokens",
    }
    for module in (
        review_stable,
        review_joint,
        review_structure,
        review_purpose,
        review_layers,
        review_origin,
        review_focus,
        review_utility,
        review_semantic,
        review_refined,
        review_detector,
        review_spatial,
        review_surface,
        review_search,
        review_banner,
        review_evidence,
        review_fused,
        review_pixel,
    ):
        fields.update(module.FIELDS)
    k = key(signature, digest)
    try:
        value = json.dumps(
            {n: v for n, v in result.items() if n in fields},
            ensure_ascii=False,
            allow_nan=False,
        )
        checksum = hashlib.sha256((k + value).encode()).hexdigest()
        with closing(connect(root)) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO results VALUES (?,?,?,?)",
                (k, value, checksum, time.time_ns()),
            )
            db.execute(
                "DELETE FROM results WHERE rowid IN (SELECT rowid FROM results ORDER BY created DESC LIMIT -1 OFFSET ?)",
                (LIMIT,),
            )
        return True
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return False

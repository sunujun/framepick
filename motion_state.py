"""Estimate the ordered visual event using only the two normalized screenshots."""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

import search_transition as prior

KINDS = ("open", "stay", "close", "banner", "control")
SCORES = tuple("motion_" + k for k in KINDS)
WEIGHTS = Path(__file__).with_name("models") / "motion_state.json"


def features(before, after):
    """Keep the old opening score reproducible while also extracting direction and locality."""
    base = prior.features(before, after)
    if base is None:
        return None, None
    _, a = prior._thumbnail(before)
    _, b = prior._thumbnail(after)
    delta = b - a
    mask = np.abs(delta) > .07
    # A narrow moving strip and a dimming layer have different spatial support.
    rows, cols = mask.mean(axis=1), mask.mean(axis=0)
    mass = max(1e-8, rows.sum())
    cumulative = np.cumsum(rows) / mass
    out = [rows[:40].sum()/mass, rows[-40:].sum()/mass,
           np.max(np.convolve(rows, np.ones(22), mode="valid"))/mass,
           (rows>.012).mean(), (cols>.012).mean(), (rows>.3).mean(), (cols>.3).mean(),
           (cumulative<.05).mean(), (cumulative>.95).mean()]
    for section in (slice(0, 50), slice(50, 150), slice(150, 200)):
        for img in (a[section], b[section]):
            # Edge density, uniform bands, text and potential input boundaries.
            grad = np.diff(img, axis=0)
            edges = (np.abs(grad) > .12).mean(axis=1)
            out.extend([img.std(axis=1).mean(), (edges>.3).mean(),
                        (grad>.18).mean(axis=1).max(), (grad<-.18).mean(axis=1).max()])
        changed = delta[section]
        out.extend([np.mean(changed>.07), np.mean(changed<-.07),
                    np.abs(changed.mean()), np.mean(np.abs(changed))])
    return base, np.concatenate((base, out))


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if (m["version"] != 1 or tuple(m["classes"]) != KINDS or not m["trees"]
            or any(not tree or any(
                (len(n) != 6 or min(n[1:]) < 0 or not math.isclose(sum(n[1:]), 1, abs_tol=1e-6))
                if n[0] == -1 else
                (len(n) != 4 or not 0 <= n[0] < m["size"] or not math.isfinite(n[1])
                 or not all(i < j < len(tree) for j in n[2:]))
                for i,n in enumerate(tree)) for tree in m["trees"])):
        raise ValueError("화면 변화 분류 모델을 확인하세요.")
    return m, hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def score(values, model=None):
    model = model or load()[0]
    x = np.asarray(values, dtype=np.float32)
    if len(x) != model["size"] or not np.isfinite(x).all():
        raise ValueError("화면 변화 특징을 확인하세요.")
    totals = [0.] * len(KINDS)
    for tree in model["trees"]:
        node = tree[0]
        while node[0] != -1:
            node = tree[node[2] if float(x[node[0]]) <= node[1] else node[3]]
        for i, value in enumerate(node[1:]):
            totals[i] += value
    return [v / len(model["trees"]) for v in totals]


def describe(values):
    if values is None:
        return dict.fromkeys(SCORES) | {"motion_kind": "unknown"}
    p = [round(float(x), 7) for x in values]
    return dict(zip(SCORES, p, strict=True)) | {"motion_kind": KINDS[p.index(max(p))]}


def detect(before, after):
    x, v = (None, None) if before is None else features(before, after)
    if x is None:
        return dict(change_status="missing" if before is None else "mismatch",
                    change_ratio=None, open_score=None, **describe(None))
    return dict(change_status="paired", change_ratio=round(float(x[0]), 7),
                open_score=round(prior.score(x), 7), **describe(score(v)))

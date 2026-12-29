"""Predict first-pass errors. Every input is observable before the 8B request."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_name("models") / "error_predictor.json"


def observation(row):
    # Primary and archived records use different field names. No labels,
    # second opinions, timing information or site metadata are features.
    return {
        key: row.get(primary) or row.get(key) or ""
        for primary, key in (
            ("category", "first"),
            ("page", "page4"),
            ("overlay", "overlay4"),
            ("layer", "layer4"),
            ("visual", "visual_layer"),
            ("search_state", "search_state"),
            ("banner_signal", "banner_signal"),
            ("task_signal", "task_signal"),
        )
    }


def features(row):
    values = observation(row)
    token = row.get("confidence")
    score = float(token) if token not in (None, "") else 0.0
    if not 0 <= score <= 1:
        raise ValueError("4B 신뢰 점수 오류")
    out = {f"{k}={v}": 1 for k, v in values.items() if v and v != "none"}
    # Near-one confidences are common. Retain the difference between
    # e.g. 0.999 and 0.99999 without assigning infinite weight to 1.
    out["certainty"] = -math.log10(max(1e-7, 1 - score)) / 3
    out["uncertain"] = 1 - score
    for key in ("visual_layer", "layer4", "page4", "search_state", "task_signal"):
        if values[key] and values[key] != "none":
            out[f"{key}:{values[key]}:{values['first']}"] = 1
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if (
        m["version"] != 1
        or not 0 < m["threshold"] < 1
        or not 0 <= m["min_gain_per_second"] < 1
        or not all(
            math.isfinite(v)
            for v in (m["bias"], *m["weights"].values(), *m["calibration"])
        )
        or not all(
            0 <= p <= 1 and 0 <= q <= 1 and 0 < s < 300
            for p, q, s in m["profiles"].values()
        )
    ):
        raise ValueError("오류 예측 모델 파일을 확인하세요.")
    return m, hashlib.sha256(raw).hexdigest()


def logit(row, model):
    return model["bias"] + math.fsum(
        model["weights"].get(k, 0.0) * v for k, v in features(row).items()
    )


def risk(row, model=None):
    model = load()[0] if model is None else model
    slope, bias = model["calibration"]
    z = slope * logit(row, model) + bias
    return round(1 / (1 + math.exp(-min(60, max(-60, z)))), 6)


def benefit(row, model=None):
    """Expected accuracy delta (fraction) and service seconds, excluding queue."""
    model = load()[0] if model is None else model
    p = risk(row, model)
    obs = observation(row)
    prof = model["profiles"]
    key = obs["visual_layer"] + ":" + obs["first"]
    fix, loss, seconds = prof.get(key, prof.get(obs["visual_layer"], prof["all"]))
    return round(p * fix - (1 - p) * loss, 6), round(seconds, 6)

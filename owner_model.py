"""Estimate whether selectable items belong to the active search surface.

Called after the first 8B observation, before changing the initial decision.
The score is conditional on an open search surface. It is not an open-search
detector and cannot associate items with arbitrary non-search dialogs.
"""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_name("models") / "owner_model.json"
VERSION = 1
OBSERVATIONS = (
    "field_box", "modal_box", "region_box", "region_kind", "result_box",
    "relation_score", "field_score", "element_role", "element_score",
    "task_signal", "surface_kind", "overlay4", "overlay8", "page4", "page8",
)


def _box(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("영역 좌표는 x, y, 너비, 높이 순입니다.")
    x, y, w, h = value
    if not (
        all(type(n) in (int, float) and 0 <= n <= 1 for n in value)
        and min(w, h) > 0
        and max(x + w, y + h) <= 1.00001
    ):
        raise ValueError("영역 좌표를 확인하세요.")
    return x, y, w, h


def _score(value):
    if value in (None, ""):
        return 0.0
    n = float(value)
    if isinstance(value, bool) or not 0 <= n <= 1:
        raise ValueError("소속 확률의 입력 점수는 0과 1 사이여야 합니다.")
    return n


def _cover(a, b):
    """Fraction of child b that falls within a on each axis."""
    return tuple(
        max(0, min(a[i] + a[i + 2], b[i] + b[i + 2]) - max(a[i], b[i])) / b[i + 2]
        for i in (0, 1)
    )


def features(row):
    # No labels, post-guard decisions, retry output, latency or metadata.
    get = row.get
    field, result = _box(get("field_box")), _box(get("result_box"))
    panel = _box(get("modal_box"))
    if not panel and get("region_kind") == "search":
        panel = _box(get("region_box"))
    role, task = get("element_role"), get("task_signal")
    rel = _score(get("relation_score"))
    out = {
        "link": rel,
        "field_confidence": _score(get("field_score")),
        "field": int(bool(field)),
        "items": int(bool(result)),
        "panel": int(bool(panel)),
    }
    if role in ("query", "results"):
        score = _score(get("element_score"))
        out[role + "_confidence"] = score
        out[role + "_link"] = rel
    if task in ("empty", "unclear", "terms", "items"):
        out["text_" + task] = 1
    if get("surface_kind") in ("bar", "dialog", "side", "expanded"):
        out["surface_" + get("surface_kind")] = 1
    if panel:
        out["panel_height"] = panel[3]
        if field:
            cx, cy = _cover(panel, field)
            out["field_in_panel"] = cx * cy
            out["space_after_field"] = (
                max(0, panel[1] + panel[3] - field[1] - field[3]) / panel[3]
            )
        if result:
            cx, cy = _cover(panel, result)
            out["items_in_panel"] = cx * cy
            out["items_outside_panel"] = 1 - cx * cy
    if field and result:
        out["items_under_field"] = _cover(field, result)[0]
        out["gap"] = result[1] - field[1] - field[3]
    for size in ("4", "8"):
        front, back = get("overlay" + size), get("page" + size)
        if front == "peers":
            out["front_" + size] = 1
        if front == "empty_search":
            out["query_" + size] = 1
        if back == "peers" and front != "peers":
            out["behind_" + size] = 1
            out["behind_link_" + size] = rel
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (
        model.get("version") != VERSION
        or not model["weights"]
        or len(model["calibration"]) != 2
        or not all(
            math.isfinite(v)
            for v in (model["bias"], *model["calibration"], *model["weights"].values())
        )
    ):
        raise ValueError("검색 결과 소속 모델을 확인하세요.")
    digest = hashlib.sha256(Path(__file__).read_bytes() + b"\0" + raw).hexdigest()
    return model, digest


def signature():
    return load()[1]


def logit(row, model):
    return model["bias"] + math.fsum(
        model["weights"].get(name, 0.0) * value for name, value in features(row).items()
    )


def predict(row, model=None):
    """P(selectable results inside search | open search, initial observations)."""
    model = load()[0] if model is None else model
    slope, bias = model["calibration"]
    z = slope * logit(row, model) + bias
    return round(1 / (1 + math.exp(-max(-60.0, min(60.0, z)))), 6)

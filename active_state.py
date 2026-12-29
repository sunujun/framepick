"""Resolve an active search surface, a different blocking dialog or the base page.

Uses only observations available after the first optional 8B pass. Training and
inference share the same whitelist. An ordinary field behind a blocking dialog
does not receive the "inline" class. Banners are an independent attribute.
"""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path


CLASSES = ("search", "modal", "inline", "other")
WEIGHTS = Path(__file__).with_name("models") / "active_state.json"
VERSION = 1

CATEGORIES = (
    "first", "reviewer", "layer4", "layer8", "page4", "page8", "overlay4",
    "overlay8", "visual_layer", "search_signal", "surface_kind", "task_signal",
    "pixel_cue", "banner_signal", "banner_position", "region_kind", "element_role",
)
BOXES = ("modal_box", "region_box", "field_box", "result_box", "interior_box")
SCORES = ("region_score", "field_score", "relation_score", "element_score")
FLAGS = ("pixel_field", "pixel_icon", "region_used")
OBSERVATIONS = (*CATEGORIES, *BOXES, *SCORES, *FLAGS, "search_state", "modal_active", "is_banner")


def _box(value):
    if value is None:
        return None
    if not isinstance(value, (tuple, list)) or len(value) != 4:
        raise ValueError("패널 좌표 형식 오류")
    x, y, w, h = value
    if not (
        all(type(n) in (float, int) and 0 <= n <= 1 for n in value)
        and min(w, h) > 0
        and max(x + w, y + h) <= 1.00001
    ):
        raise ValueError("패널 좌표 범위 오류")
    return x, y, w, h


def _score(value):
    if value is None:
        return 0.0
    if type(value) not in (float, int) or not 0 <= value <= 1:
        raise ValueError("탐지 점수 범위 오류")
    return value


def features(row):
    """Raw votes, layout and their corroboration, before any retry or veto."""
    # Archived rows may carry the revised layer. Only use its saved initial
    # observation, never the final decision, label, source, timing or sample ID.
    layer = row.get("pre_guard_layer") or row
    active = layer.get("search_state") == "active"
    modal = layer.get("modal_active") is True
    banner = layer.get("is_banner") is True
    out = {
        "open": int(active),
        "unblocked_input": int(layer.get("search_state") == "inline" and not modal),
        "dialog": int(modal and not active),
        "edge": int(banner),
    }
    for k in CATEGORIES:
        if row.get(k):
            out[k + "=" + row[k]] = 1
    for k in FLAGS:
        if row.get(k) is True:
            out[k] = 1
    for k in SCORES:
        out[k] = _score(row.get(k))
    boxes = {k: _box(row.get(k)) for k in BOXES}
    for k, box in boxes.items():
        if box is None:
            continue
        x, y, w, h = box
        out.update({
            k: 1,
            k + "_width": w,
            k + "_height": h,
            k + "_top": y,
            k + "_area": w * h,
            k + "_offset": abs(x + w / 2 - 0.5),
        })
    role = row.get("element_role")
    kind = row.get("region_kind")
    first = row.get("layer4")
    second = row.get("layer8")
    panel = row.get("visual_layer") == "panel"
    if role:
        out["role_confidence=" + role] = out["element_score"]
    if kind in ("search", "banner"):
        out["detection=" + kind] = out["region_score"]
    if kind == "search":
        # Search proposals near the detector's confidence ceiling behave
        # differently from boxes that barely passed its candidate threshold.
        out["search_strength"] = -math.log10(max(1e-4, 1 - out["region_score"]))
        out["search_uncertainty"] = 1 - out["region_score"]
    if active and row.get("search_signal") == "drawer":
        if row.get("pixel_cue") == "none":
            out["drawer_without_visual_opening"] = 1
        if role:
            out["drawer_role=" + role] = 1
        if first == second == "modal":
            out["drawer_modal"] = 1
    if first == second == "modal":
        out["both_modals"] = 1
    if panel and first == "modal":
        out["panel_modal"] = 1
    if first == "modal" and row.get("visual_layer") == "unknown":
        out["uncertain_modal"] = 1
    if role in ("settings", "query", "results", "inline", "background"):
        out["role_layer=" + role + ":" + str(first)] = 1
    if active:
        out["open_pixel"] = int(row.get("pixel_cue") in ("close", "drawer", "shade", "dialog"))
        out["open_edge"] = int(row.get("banner_position") in ("top", "bottom", "corner"))
        if role:
            out["open_role=" + role] = 1
        if row.get("pixel_cue") == "none" and boxes["modal_box"]:
            _, _, w, h = boxes["modal_box"]
            out["unconfirmed_area"] = 1 - w * h
            out["unconfirmed_compact"] = (1 - w) * (1 - h)
    if row.get("search_signal") == "field":
        if role:
            out["field_role=" + role] = 1
        if first == "modal":
            out["field_with_modal"] = 1
    if first == "modal" and row.get("overlay8") == "preferences":
        out["preferences_edge"] = int(banner)
        out["preferences_panel"] = int(panel)
        out["preferences_no_edge"] = int(row.get("banner_signal") == "none")
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (
        model.get("version") != VERSION
        or model.get("classes") != list(CLASSES)
        or not model["weights"]
        or not all(
            len(v) == len(CLASSES) and all(math.isfinite(x) for x in v)
            for v in (model["bias"], *model["weights"].values())
        )
    ):
        raise ValueError("활성 상태 분류 모델을 확인하세요.")
    digest = hashlib.sha256(Path(__file__).read_bytes() + b"\0" + raw).hexdigest()
    return model, digest


def signature():
    return load()[1]


def predict(row, model=None):
    """Normalized multinomial scores. Use a margin to abstain on close calls."""
    model = load()[0] if model is None else model
    z = list(model["bias"])
    for name, value in features(row).items():
        column = model["weights"].get(name)
        if column is not None and value:
            for i, w in enumerate(column):
                z[i] += w * value
    shift = max(z)
    scores = [math.exp(x - shift) for x in z]
    denom = math.fsum(scores)
    return dict(zip(CLASSES, (x / denom for x in scores), strict=True))

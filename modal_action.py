"""Confirm a preference-setting task from independent panel and action cues.

This specialist can recommend a privacy, language or region setting. Unknown
tasks abstain instead of converting every active panel to a setting.
"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_name("models") / "modal_action.json"
VERSION = 1
TARGET = "설정"
CUES = ("overlay4", "overlay8", "layer4", "layer8", "element_role",
        "first", "reviewer", "banner_signal", "task_signal", "pixel_cue")
FIELDS = CUES + ("modal_box", "interior_box", "element_score", "review_view")
PROTECTED = ("credentials", "transaction", "subscription", "empty_search")


def _bounds(row):
    box = row.get("interior_box")
    if box is None:
        box = row.get("modal_box")
    if box is not None and not (
        isinstance(box, (list, tuple)) and len(box) == 4
        and all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
        and min(box[2:]) > 0 and max(box[0]+box[2], box[1]+box[3]) <= 1.00001
    ):
        raise ValueError("잘못된 작업 영역")
    return box


def features(row):
    """Read only raw model and vision outputs shared across training and replay."""
    values = {key + "=" + str(row[key]): 1. for key in CUES if row.get(key)}
    box = _bounds(row)
    if box is not None:
        x, y, w, h = box
        values.update(panel=1., width=w, height=h, area=w*h,
                      central_x=1-abs(2*x+w-1), central_y=1-abs(2*y+h-1),
                      horizontal_strip=float(w > .7 and h < .2))
    role = row.get("element_role")
    score = row.get("element_score")
    if score is not None:
        if type(score) not in (int, float) or not 0 <= score <= 1:
            raise ValueError("작업 단서 점수 오류")
        if role:
            values["role_strength=" + role] = score
    both = row.get("layer4") == row.get("layer8") == "modal"
    isolated = row.get("review_view") == "interior" and row.get("interior_box") is not None
    values.update(
        agreement=int(both), isolated=int(isolated),
        panel_agreement=int(both and box is not None),
        controls_inside=int(role == "settings" and box is not None),
        options_inside=int(row.get("overlay8") == "preferences" and box is not None),
        explicit_choice=int(TARGET in (row.get("reviewer"), row.get("first"))),
        uncertain_notice=int(row.get("overlay8") in ("peers", "notice", "unclear")),
    )
    return values


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (model["version"] != VERSION or not 0 < model["panel_threshold"] <= model["threshold"] < 1
            or not model["weights"] or not math.isfinite(model["bias"])
            or not all(math.isfinite(w) for w in model["weights"].values())):
        raise ValueError("모달 작업 모델을 확인하세요.")
    digest = hashlib.sha256(Path(__file__).read_bytes() + b"\0" + raw).hexdigest()
    return model, digest


def signature():
    return load()[1]


def predict(row, model=None):
    if model is None:
        model = load()[0]
    score = model["bias"] + math.fsum(
        model["weights"].get(k, 0.) * v for k, v in features(row).items()
    )
    p = 1 / (1 + math.exp(-max(-50, min(50, score))))
    cue = row.get("overlay8")
    # Never override a login, transaction, subscription or explicit search.
    # A list of choices may be a country selector, but a search result list
    # must retain its original action.
    backed = (
        row.get("state_choice") == "modal" and row.get("first") and row.get("reviewer")
        and row.get("layer8") == "modal" and cue not in PROTECTED
        and row.get("reviewer") != "로그인"
        and (cue == "preferences" or (
            cue in ("peers", "notice", "unclear", "none")
            and row.get("element_role") == "settings"
            and row.get("layer4") == "modal"
            and _bounds(row) is not None
            and row.get("task_signal") != "items"
        ))
    )
    # Require a higher score when the panel has no independent boundary.
    threshold = model["panel_threshold" if _bounds(row) is not None else "threshold"]
    apply = bool(backed and p >= threshold)
    return dict(category=TARGET if apply else None, score=p, apply=apply)

"""Learn when the 4B answer is safer than a proposed pre-retry change.

The binary probability is conditional on exactly one answer being right.
A tie (both wrong) has zero effect on accuracy and no binary winner.
"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from conflict_ranker import CUES

WEIGHTS = Path(__file__).with_name("models") / "protect_model.json"


def features(row, candidate):
    """Allow only inference-time evidence, with explicit layer attribution."""
    first = row["first"]
    score = float(row["confidence"])
    if not 0 <= score <= 1:
        raise ValueError("4B 신뢰 점수 오류")
    obs = {k: CUES.get(row.get(k)) for k in ("page4", "page8", "overlay4", "overlay8")}
    obs["review"] = row.get("reviewer")
    layer4, layer8 = row.get("layer4"), row.get("layer8")
    active = row.get("search_state") == "active"
    modal = row.get("modal_active") is True
    visual = row.get("visual_layer") == "panel"
    out = {
        "confidence": -math.log10(max(1e-7, 1 - score)) / 3,
        "uncertainty": 1 - score,
        "layer_agreement": int(layer4 == layer8),
        "visual_panel": int(visual),
        "modal": int(modal),
        "active": int(active),
    }
    # A tiny, unsupported field and a full-width drawer can both be
    # labelled modal. Width and close/shade cues distinguish the two.
    box = row.get("modal_box")
    if box is not None:
        width, height = box[2:4]
        if not (0 <= width <= 1 and 0 <= height <= 1):
            raise ValueError("창 영역 오류")
        out.update(width=width, height=height, area=width * height)
        if active:
            out["opening_support"] = max(width, height)
            if row.get("pixel_cue") == "none" and not row.get("result_box"):
                out["no_pixel_support"] = 1 - width * height
    for k in ("layer4", "layer8", "task_signal", "pixel_cue"):
        if row.get(k):
            out[f"{k}={row[k]}"] = 1
    for name, label in (("keep", first), ("change", candidate)):
        out[f"{name}={label}"] = 1
        for k, value in obs.items():
            if value == label:
                out[f"{name}.{k}"] = 1
        if obs["page4"] == obs["page8"] == label:
            out[f"{name}.pages"] = 1
            if not modal or "modal" not in (layer4, layer8):
                out[f"{name}.unblocked_pages"] = 1
        if obs["overlay4"] == obs["overlay8"] == label:
            out[f"{name}.overlays"] = 1
        if modal and obs["overlay8"] == label:
            out[f"{name}.modal_overlay"] = 1
        if active and obs["page8"] == label and obs["overlay8"] != label:
            out[f"{name}.search_background"] = 1
        if obs["review"] == label and obs["overlay8" if modal else "page8"] == label:
            out[f"{name}.supported_review"] = 1
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (model["version"] != 1 or not 0.5 < model["threshold"] < 1
            or not model["weights"]
            or not all(math.isfinite(x) for x in (model["bias"], *model["weights"].values()))):
        raise ValueError("첫 답 보호 모델 형식을 확인하세요.")
    return model, hashlib.sha256(raw).hexdigest()


def signature():
    h = hashlib.sha256(Path(__file__).read_bytes())
    h.update(json.dumps(CUES, sort_keys=True).encode())
    h.update(load()[1].encode())
    return h.hexdigest()


def predict(row, candidate, model=None):
    """Return 0 outside the domain of proposals to reverse a valid first vote."""
    if (not candidate or not row.get("first") or candidate == row["first"]
            or not row.get("reviewer") or row.get("confidence") is None):
        return 0.0
    if model is None:
        model = load()[0]
    terms = features(row, candidate)
    z = model["bias"] + math.fsum(model["weights"].get(k, 0) * v for k, v in terms.items())
    return round(1 / (1 + math.exp(-max(-60, min(60, z)))), 6)


def veto(row, candidate):
    return predict(row, candidate) >= load()[0]["threshold"]

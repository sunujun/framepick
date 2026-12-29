"""Learn which conflicts warrant replacing the resolved active surface.

The candidate is the raw joint-state argmax. The incumbent is joint-v1's
decision after spatial checks. Agreement requires no model evaluation.
"""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import active_state
import joint_state

WEIGHTS = Path(__file__).with_name("models") / "retention_gate.json"


def incumbent(row):
    keep = row["state_choice"]
    if keep in ("search", "modal"):
        return keep
    if keep not in ("inline", "other"):
        raise ValueError("현재 화면 상태를 확인하세요.")
    return "banner" if row["is_banner"] else "page"


def features(row, probabilities):
    """Small signed contrasts keep feature count independent of the number of state pairs."""
    keep = incumbent(row)
    raw = max(probabilities, key=probabilities.get)
    best, previous = probabilities[raw], probabilities[keep]
    step = {k: int(raw == k) - int(keep == k) for k in joint_state.CLASSES}
    b, m, s = step["banner"], step["modal"], step["search"]
    layers = row.get("layer4"), row.get("layer8")
    control = row.get("element_role")
    strip = active_state._box(row.get("strip_box"))
    strength = active_state._score(row.get("strip_score"))
    panel = active_state._box(row.get("interior_box") or row.get("panel_box"))
    field = active_state._box(row.get("field_box") or
                              (row.get("region_box") if row.get("region_kind") == "search" else None))
    data = {
        "margin": best - previous,
        "support": best,
        "other_mass": 1 - best - previous,
        "log_odds": min(5., math.log(max(best, 1e-8)/max(previous, 1e-8))),
        "layer_modal": m * (layers == ("modal", "modal")),
        "layer_banner": b * ("banner" in layers),
        "banner_text": b * (row.get("banner_signal") not in ("none", "unavailable", None)),
        "banner_detector": b * (row.get("region_kind") == "banner"),
        "banner_strength": b * (2 * strength - 1),
        "modal_controls": m * (control == "settings" or row.get("overlay8") == "credentials"),
        "isolated": m * bool(panel),
        "open_search": s * (row.get("search_signal") in ("drawer", "dismiss", "suggestions")),
        "query": s * (control in ("query", "results") or row.get("overlay8") == "empty_search"),
        "input": s * bool(field),
    }
    for name, v in step.items():
        data["direction="+name] = v
    if strip:
        _, top, width, height = strip
        # Thin full-width edge notices can be genuine even when no OCR
        # consent token was read. A large rectangular candidate may be a card.
        data.update(strip_width=b * width, strip_height=b * height, strip_top=b * top,
                    strip_bottom=b * (top+height), strip_slim=b * strength * width * (1-height),
                    strip_edge=b * max(0., 1 - min(top, 1-top-height)*4),
                    strip_aspect=b * strength * min(1., width / (height*10.)),
                    edge_confidence=b * strength * max(0., 1 - min(top, 1-top-height)*4),
                    banner_clue=b * strength * int(row.get("banner_signal") not in ("none","unavailable",None)))
        for key, box in (("panel", panel), ("field", field)):
            if box:
                rel = joint_state.relations(box, strip)
                data[key+"_coverage"] = b * rel["cover"]
                data[key+"_separate"] = b * rel["separate"]
    return data


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (model["version"] != 1 or not model["weights"] or not 0 < model["threshold"] < 1
            or not all(math.isfinite(v) for v in (model["bias"], *model["weights"].values()))):
        raise ValueError("상태 유지 모델을 확인하세요.")
    digest = hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw+joint_state.signature().encode())
    return model, digest.hexdigest()


def signature():
    return load()[1]


def evaluate(row, probabilities, model):
    raw = max(probabilities, key=probabilities.get)
    if raw == incumbent(row) or row.get("retry_status") == "changed" or row.get("error"):
        return raw, None, False
    x = features(row, probabilities)
    z = model["bias"] + math.fsum(v*model["weights"].get(k, 0.) for k,v in x.items())
    score = round(1 / (1 + math.exp(-max(-50., min(50., z)))), 6)
    return raw, score, score >= model["threshold"]


def decide(row):
    # Reuse the logged state scores if present so the decision is replayable.
    scores = {k: row.get("joint_"+k) for k in joint_state.CLASSES[:3]}
    if any(v is None for v in scores.values()):
        scores = joint_state.predict(row)
    else:
        if any(type(v) not in (float, int) or not 0 <= v <= 1 for v in scores.values()):
            raise ValueError("활성 상태 점수를 확인하세요.")
        total = math.fsum(scores.values())
        if total > 1. + 1e-8:
            raise ValueError("활성 상태 점수 합계를 확인하세요.")
        scores["page"] = max(0., 1. - total)
    return evaluate(row, scores, load()[0])

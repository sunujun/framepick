"""Estimate missing answer risk from already observed image-only evidence."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import conflict_ranker as rank

WEIGHTS = Path(__file__).with_name("models") / "candidate_gap.json"


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (
        model["version"] != 1
        or not 0 < model["threshold"] < 1
        or not all(
            math.isfinite(x) for x in [model["bias"], *model["weights"].values()]
        )
    ):
        raise ValueError("후보 부족 모델을 확인하세요.")
    return model, hashlib.sha256(raw).hexdigest()


def features(row):
    labels = set(rank.options(row))
    features = {
        "diversity": len(labels) / 4,
        "weak_first": 1 - float(row.get("confidence") or 0),
    }
    for key in (
        "first",
        "reviewer",
        "page4",
        "page8",
        "overlay4",
        "overlay8",
        "layer4",
        "layer8",
        "visual_layer",
        "search_state",
        "task_signal",
        "banner_signal",
        "review_view",
    ):
        if row.get(key):
            features[f"{key}={row[key]}"] = 1
    for k in ("page4", "page8", "overlay4", "overlay8"):
        cue = rank.CUES.get(row.get(k))
        if cue:
            features[k + "_unsupported"] = int(cue not in labels)
    if row["first"] == row["reviewer"]:
        features["agreed"] = 1
        features["pair=" + row["first"]] = 1
    if row.get("page4") == row.get("page8"):
        features["matched_pages"] = 1
    if row.get("layer4") != row.get("layer8"):
        features["mixed_layers"] = 1
    return features


def risk(row, model=None):
    if not row.get("reviewer"):
        return None
    if model is None:
        model = load()[0]
    logit = model["bias"] + sum(
        model["weights"].get(k, 0) * v for k, v in features(row).items()
    )
    return round(1 / (1 + math.exp(-max(-80, min(80, logit)))), 6)


def reason(row, role, score):
    if not row.get("first") or not row.get("reviewer"):
        return "none"
    if risk(row) >= load()[0]["threshold"]:
        return "low_support"
    if score >= 0.60 and (
        (role == "settings" and row["predicted"] != "설정")
        or (
            role == "results"
            and row["search_state"] == "active"
            and row["predicted"] != "목록"
        )
        or (
            role == "query"
            and row["search_state"] == "active"
            and row["predicted"] != "기타"
        )
    ):
        return "role_conflict"
    if row.get("conflict_score") is not None and row["conflict_score"] < 0.32:
        return "weak_consensus"
    return "none"

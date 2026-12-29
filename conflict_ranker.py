"""Reconcile observed answers. No access to filenames, ground truth or the image."""

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_name("models") / "conflict_ranker.json"
SOURCES = (
    ("keep", "predicted"),
    ("review", "reviewer"),
    ("first", "first"),
    ("foreground", "foreground"),
    ("background", "background"),
)
CUES = dict(
    zip(
        [
            "metrics",
            "peers",
            "one_item",
            "credentials",
            "preferences",
            "workspace",
            "schedule",
            "intro",
            "utility",
            "subscription",
            "transaction",
            "empty_search",
            "notice",
        ],
        [
            "대시보드",
            "목록",
            "상세",
            "로그인",
            "설정",
            "편집",
            "캘린더",
            "랜딩",
            "도구",
            "기타",
            "기타",
            "기타",
            "기타",
        ],
        strict=True,
    )
)


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if (
        model["version"] != 1
        or not 0 <= model["margin"] <= 1
        or not all(
            math.isfinite(x) for x in [model["bias"], *model["weights"].values()]
        )
    ):
        raise ValueError("판정 조정 모델 형식을 확인하세요.")
    return model, hashlib.sha256(raw).hexdigest()


def options(row):
    out = {}
    for choice, key in SOURCES:
        if row.get(key):
            out.setdefault(row[key], choice)
    return out


def features(row, label):
    """The same whitelist of observations is used for training and inference."""
    flags = {name: row.get(key) == label for name, key in SOURCES}
    for key in ("page4", "page8", "overlay4", "overlay8"):
        flags[key] = CUES.get(row.get(key)) == label
    flags["model_pair"] = flags["review"] and flags["first"]
    flags["both_pages"] = flags["page4"] and flags["page8"]
    flags["both_overlays"] = flags["overlay4"] and flags["overlay8"]
    score = float(row.get("confidence") or 0)
    out = {"label=" + label: 1, "confidence4": flags["first"] * score}
    conditions = [
        "layer4=" + str(row.get("layer4")),
        "layer8=" + str(row.get("layer8")),
        "visual=" + str(row.get("visual_layer")),
        "confidence="
        + ("high" if score >= 0.998 else "medium" if score >= 0.9 else "low"),
    ]
    for k in (
        "search_state",
        "task_signal",
        "banner_signal",
        "review_view",
        "region_kind",
    ):
        if row.get(k) not in (None, "", "unknown", "none", "unavailable"):
            conditions.append(k + "=" + row[k])
    for k in ("modal_active", "is_banner", "region_used", "pixel_icon", "pixel_field"):
        if row.get(k) in (True, "True"):
            conditions.append(k)
    for k, v in flags.items():
        if v:
            out[k] = 1
            out[k + "@" + label] = 1
            for flag in conditions:
                out[k + "|" + flag] = 1
    return out


def score(row, label, model):
    z = model["bias"] + sum(
        model["weights"].get(k, 0) * v for k, v in features(row, label).items()
    )
    return 1 / (1 + math.exp(-max(-80, min(80, z))))


def choose(row, model=None):
    base = row["predicted"]
    if not (row.get("reviewer") and row.get("first") and base):
        return base, "skip", None
    candidates = options(row)
    if len(candidates) == 1:
        return base, "agree", None
    if model is None:
        model = load()[0]
    scores = {k: score(row, k, model) for k in candidates}
    top = max(scores, key=scores.get)
    if scores[top] - scores[base] <= model["margin"]:
        top = base
    return top, candidates[top], round(scores[top], 6)

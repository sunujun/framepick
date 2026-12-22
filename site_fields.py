"""Bounded role, topic and spatial features for composite controls on one page."""

from collections import Counter

import numpy as np

KINDS = ("select", "toggle", "input", "disclosure", "button", "caption")
FACETS = (
    "조건",
    "분류",
    "지역",
    "날짜·시간",
    "인원",
    "언어",
    "가격",
    "수준·범위",
    "표시",
    "속성",
    "정렬",
    "페이지",
    "검색",
)


# A tag is an observed type of text, not evidence that a click occurred.
def sanitize(raw):
    if not isinstance(raw, dict) or raw.get("version") != 1:
        return None
    items = raw.get("items")
    if not isinstance(items, list) or len(items) > 96:
        return None
    clean = []
    for obj in items:
        if not isinstance(obj, dict) or obj.get("kind") not in KINDS:
            return None
        box, tags = obj.get("box"), obj.get("tags")
        if not (
            isinstance(box, list)
            and len(box) == 4
            and all(type(v) is int and 0 <= v <= 1000 for v in box)
            and 0 < box[2] <= 1001 - box[0]
            and 0 < box[3] <= 1001 - box[1]
            and isinstance(tags, list)
            and len(tags) <= 4
            and all(type(i) is int and 0 <= i < len(FACETS) for i in tags)
            and all(
                type(obj.get(k)) is bool for k in ("edge", "panel", "hint", "shadow")
            )
        ):
            return None
        if not obj["edge"]:
            clean.append(
                (
                    obj["kind"],
                    tuple(box),
                    frozenset(tags),
                    obj["panel"],
                    obj["hint"],
                    obj["shadow"],
                )
            )
    return clean


def inspection(raw):
    """Return only bounded counts for possible controls, separate from predictions."""
    if not isinstance(raw, dict) or raw.get("version") != 1:
        return {}
    hints = raw.get("hints")
    details = {"truncated": True} if raw.get("truncated") is True else {}
    items = raw.get("items")
    if isinstance(items, list) and len(items) <= 96:
        groups = Counter(
            v["choiceGroup"]
            for v in items
            if isinstance(v, dict)
            and v.get("kind") == "toggle"
            and not v.get("edge")
            and type(v.get("choiceGroup")) is int
            and 1 <= v["choiceGroup"] <= 96
        )
        counts_by_group = [n for n in groups.values() if n >= 2]
        if counts_by_group:
            details["choices"] = {
                "groups": len(counts_by_group),
                "options": sum(counts_by_group),
            }
    if not isinstance(hints, dict):
        return details
    counts = {key: hints.get(key, 0) for key in ("collapsed", "focusable", "pointer")}
    if (
        all(type(n) is int and 0 <= n <= 48 for n in counts.values())
        and 0 < sum(counts.values()) <= 48
    ):
        details["unverified"] = counts
    return details


def pair_evidence(items):
    """Collect independent form dimensions on the same row or in a vertical group."""
    useful = []
    for kind, box, labels, panel, hint, _ in items:
        topics = labels.intersection(range(1, 10))
        if topics and (kind != "caption" or hint or panel) and len(topics) <= 2:
            useful.append((box, topics))
    for i, ((x, y, w, h), tags) in enumerate(useful):
        for (u, v, a, b), other in useful[:i]:
            if not tags.isdisjoint(other):
                continue
            horizontal = (
                abs(y - v) <= max(35, min(h, b))
                and abs(x - u) <= 500
                and (x + w <= u + 8 or u + a <= x + 8)
            )
            vertical = (
                abs(x - u) <= 60
                and abs(y - v) <= 350
                and (y + h <= v + 8 or v + b <= y + 8)
            )
            if horizontal or vertical:
                return True
    return False


def features(items):
    # Look at related controls within the same band and neighboring rows.
    vec = []
    facets = set()
    for section in (
        items,
        [o for o in items if o[3] or o[4]],
        [o for o in items if o[0] != "caption"],
    ):
        count = Counter(o[0] for o in section)
        tags = Counter(t for o in section for t in o[2])
        facets.update(tags)
        vec.extend(count[k] for k in KINDS)
        vec.extend(tags[k] for k in range(len(FACETS)))
        vec.extend(
            [
                len(section),
                len(tags),
                len(set(tags) & set(range(1, 11))),
                sum(o[3] for o in section),
                sum(o[4] for o in section),
                sum(bool(o[2]) for o in section),
                sum(o[0] in ("select", "toggle", "disclosure") for o in section),
            ]
        )
    for axis in (0, 1):
        best = [0] * 7
        for _, box, *_ in items:
            near = [
                o
                for o in items
                if abs(o[1][axis] - box[axis]) <= (42 if axis == 0 else 33)
                and abs(o[1][1 - axis] - box[1 - axis]) <= 495
            ]
            types = {t for o in near for t in o[2]}
            cluster = [
                len(near),
                len({o[0] for o in near}),
                len(types),
                len(types & set(range(1, 11))),
                sum(o[4] for o in near),
                sum(o[0] in ("select", "toggle", "disclosure") for o in near),
                len({round(o[1][1 - axis] / 30) for o in near if o[2]}),
            ]
            best = list(map(max, best, cluster))
        vec.extend(best)
    summary = {
        "controls": len(items),
        "paired": pair_evidence(items),
        "facets": [FACETS[j] for j in sorted(facets)][:13],
        "panels": sum(bool(o[3] or o[4]) for o in items),
        "captions": sum(o[0] == "caption" for o in items),
        "shadow": sum(o[5] for o in items),
    }
    return np.log1p(np.asarray(vec, dtype=np.float32)), summary


DIM = len(features([])[0])


def load(f):
    coef = f["field_coef"]
    params = f["field_calibration"]
    if (
        coef.shape != (DIM,)
        or params.shape != (4,)
        or not all(
            x.dtype.kind == "f" and np.isfinite(x).all() and np.max(np.abs(x)) < 100
            for x in (coef, params)
        )
        or not (0 <= params[1] <= 1 and 0 < params[2] < 1 and params[3] > 0)
    ):
        raise ValueError("입력 영역 학습 계수 오류")
    support = f["field_pair"]
    if (
        support.shape != (2,)
        or support.dtype.kind != "f"
        or not np.isfinite(support).all()
        or (support < 0).any()
        or (support > 1).any()
    ):
        raise ValueError("조합 학습 수치 오류")
    return coef, params, support


def combine(model, items, prior):
    x, summary = features(items)
    if not items:
        return prior, summary
    coef, (bias, weight, cut, anchor), (paired_rate, pair_cut) = model
    evidence = 1 / (1 + np.exp(-np.clip(x @ coef + bias, -30, 30)))
    # Keep the published v4 threshold scale for comparison with every other task.
    corrected = np.clip(
        anchor + (1 - weight) * prior + weight * evidence - cut, 0.0, 1.0
    )
    if summary["paired"] and paired_rate >= pair_cut:
        corrected = max(corrected, anchor + min(1 - anchor, paired_rate - pair_cut))
    summary.update(signal=round(float(evidence), 5), prior=round(float(prior), 5))
    return float(corrected), summary

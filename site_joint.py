"""Shared task, region and primary-page scores from the same browser observation."""

import re
import unicodedata
import zlib

import numpy as np

import site_choices
import site_fields
import site_purpose
import site_relations
import vision

WORDS = re.compile(r"[^\W\d_]{2,30}")
BINS = 1536
LABELS = vision.CATEGORIES
ROLES = site_purpose.NAMES
VISUAL = 768
WIDTHS = (VISUAL, BINS, site_relations.SIZE, site_choices.DIM)
DIM = sum(WIDTHS) + 1
K = len(LABELS)
OUTPUTS = K + len(ROLES) + 1


def _unit(v):
    return v / max(float(np.linalg.norm(v)), 1e-6)


def encode(ev, visual):
    """Fixed normalization. No domain IDs, query strings or per-site dictionaries."""
    v = np.asarray(visual, dtype=np.float32)
    if v.shape != (VISUAL,) or not np.isfinite(v).all():
        raise ValueError("화면 벡터를 확인하세요.")
    text = np.zeros(BINS, dtype=np.float32)
    for name, weight in (("heading", 2), ("fields", 2), ("actions", 1), ("layout", 1)):
        seq = ev.get(name)
        if not isinstance(seq, list):
            continue
        for line in seq[:28]:
            if not isinstance(line, str):
                continue
            norm = unicodedata.normalize("NFKC", line[:250]).casefold()
            for word in WORDS.findall(norm)[:28]:
                idx = zlib.crc32(word.encode()) % BINS
                text[idx] += weight
    geometry, info = site_relations.features(ev)
    raw = ev.get("fieldGroups")
    items = site_fields.sanitize(raw)
    if items is None:
        raw, items = {"items": []}, []
    choice, counts = site_choices.features(ev, raw, items)
    vec = np.concatenate(
        (_unit(v), _unit(np.sqrt(text)), _unit(geometry), _unit(choice), [1.0])
    )
    if vec.shape != (DIM,) or not np.isfinite(vec).all():
        raise ValueError("영역 특징을 확인하세요.")
    return vec, info, counts


def load(f):
    weights = f["joint_weights"]
    rule = f["joint_policy"]
    if (
        np.asarray(f["joint_roles"]).shape != (len(ROLES),)
        or tuple(f["joint_roles"]) != ROLES
    ):
        raise ValueError("작업 목적 순서가 다릅니다.")
    for value, shape in ((weights, (DIM, OUTPUTS)), (rule, (7,))):
        if (
            value.shape != shape
            or value.dtype.kind != "f"
            or not np.isfinite(value).all()
            or np.max(np.abs(value)) > 100
        ):
            raise ValueError("영역 관계 모델을 읽을 수 없습니다.")
    if not np.all((rule >= 0) & (rule <= 1)) or rule[2] >= rule[3]:
        raise ValueError("영역 관계 기준이 올바르지 않습니다.")
    return weights, rule


def predict(model, ev, visual):
    x, info, counts = encode(ev, visual)
    weights, rule = model
    scores = x @ weights
    order = np.argsort(-scores[:K], kind="stable")
    a, b = order[:2]
    margin = float(scores[a] - scores[b])
    roles = scores[K:-1]
    role = int(roles.argmax())
    task = float((1 - rule[6]) * scores[-1] + rule[6] * sum(roles[:2]))
    return {
        **info,
        "role": ROLES[role],
        "description": site_purpose.DESCRIPTIONS[role],
        "primary": LABELS[a],
        "margin": round(margin, 6),
        "setting": round(float(np.clip(task, 0, 1)), 6),
        "groups": counts["groups"],
        "options": counts["options"],
        "observed": counts["observed"],
    }


def primary(info, rule, prior):
    # Margins are ranking differences, never probabilities. Leave small classes alone.
    if info["primary"] not in (
        "목록",
        "랜딩",
        "도구",
        "상세",
        "편집",
        "대시보드",
    ) or prior not in ("목록", "랜딩", "도구", "상세", "편집", "대시보드", "기타"):
        return prior, False
    if info["primary"] == prior:
        return prior, info["margin"] >= rule[1]
    if info["margin"] >= rule[0]:
        return info["primary"], True
    return prior, False


def refine(info, rule, old, anchor, task):
    signal = info["setting"]
    _, _, lo, hi, down, up, _ = rule
    score = site_choices.decide(
        (0, lo, hi, down, up), signal, old, anchor, info["observed"]
    )
    if score != old:
        task["beforeChoice"] = round(float(old), 5)
    return score, {
        **info,
        "prior": round(float(old), 5),
        "signal": signal,
        "action": "add" if score > old else "remove" if score < old else "keep",
    }

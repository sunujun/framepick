"""Detect UI elements using hard-negative retraining and box correction.

Only numeric weights, grayscale pixels and the original spatial feature
extractor are needed at inference. Coordinates are fractions of the image.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

import spatial_detector as spatial
import ui_detector

WEIGHTS = Path(__file__).with_name("models") / "refined_regions.json"
VERSION = 1
OBJECTS = spatial.OBJECTS


def unpack(raw):
    model = json.loads(raw)
    if (
        model["version"] != VERSION
        or set(model["heads"]) != {*OBJECTS, "relation"}
        or set(model["offsets"]) != set(OBJECTS)
    ):
        raise ValueError("정밀 위치 모델 버전을 확인하세요.")
    for head in model["heads"].values():
        head["trees"] = [np.asarray(t, dtype=float) for t in head["trees"]]
    return model


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    return unpack(raw), hashlib.sha256(raw).hexdigest()


def offset(forest, row):
    """Average the four offsets stored at each leaf of a regression forest."""
    values = []
    for nodes in forest:
        node = nodes[0]
        while node[0] >= 0:
            feature, threshold, left, right = node
            node = nodes[left if float(row[feature]) <= threshold else right]
        values.append(node[1:])
    return np.mean(values, axis=0)


def decode(boxes, deltas, strength):
    """Deltas use normalized center displacement and logarithmic width/height."""
    if not strength:
        return boxes.copy()
    centers = boxes[..., :2] + boxes[..., 2:] * 0.5
    moved = centers + np.clip(deltas[..., :2], -0.55, 0.55) * strength * boxes[..., 2:]
    size = boxes[..., 2:] * np.exp(np.clip(deltas[..., 2:], -1.0, 1.0) * strength)
    origin = np.maximum(0.0, moved - size * 0.5)
    extent = np.minimum(1.0, moved + size * 0.5) - origin
    return np.concatenate([origin, extent], axis=-1)


def detect(gray, *, audit=None):
    """Rank on unmodified proposals, then correct the selected boxes only."""
    if audit is not None:
        audit.update(dict.fromkeys(OBJECTS))
    model, _ = load()
    boxes, matrix = spatial.features(gray)
    if matrix is None:
        return {}
    if matrix.shape[1] != model["width"]:
        raise ValueError("객체 탐지기 특징 수가 다릅니다.")
    heads = model["heads"]
    scores = {k: ui_detector.evaluate(heads[k], matrix) for k in OBJECTS}
    fields = np.argsort(-scores["field"])[:8]
    panels = np.argsort(-scores["search"])[:16]
    p = boxes[panels, None, :]
    f = boxes[None, fields, :]
    centers = f[..., :2] + f[..., 2:] / 2
    match = (
        np.all((p[..., :2] <= centers) & (centers <= p[..., :2] + p[..., 2:]), axis=2)
        & (centers[..., 1] <= p[..., 1] + np.minimum(0.19, p[..., 3]))
        & (f[..., 2] <= p[..., 2] * 1.25)
    )
    ranked = (
        scores["search"][panels, None] + 0.19 * scores["field"][None, fields] * match
    )
    i, j = np.unravel_index(np.argmax(ranked), ranked.shape)
    pi, fi = panels[i], fields[j] if match[i, j] else fields[0]
    ri = np.argsort(-scores["result"])[:20]
    values = spatial.relation_features(boxes, matrix, np.full(len(ri), fi), ri)
    relation = ui_detector.evaluate(heads["relation"], values)
    possible = (boxes[ri, 1] >= boxes[fi, 1] + 0.4 * boxes[fi, 3]) & (
        boxes[ri, 3] >= 0.08
    )
    joint = np.where(possible, np.sqrt(scores["result"][ri] * relation), 0)
    best = joint.argmax()

    def hit(kind, index):
        box = boxes[index]
        if audit is not None:
            audit[kind] = box.tolist()
        spec = model["offsets"][kind]
        delta = offset(spec["trees"], matrix[index])
        corrected = decode(box, delta, spec["strength"])
        return round(float(scores[kind][index]), 6), corrected.tolist()

    return {
        "search": hit("search", pi),
        "banner": hit("banner", scores["banner"].argmax()),
        "field": hit("field", fi),
        "result": hit("result", ri[best]),
        "relation": round(float(joint[best]), 6),
    }

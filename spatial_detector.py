"""Localize UI elements and associate result regions with their query fields.

The inference path sees one grayscale screenshot. No browser metadata, OCR or
training library is required for proposals, scores, or field/result matching.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage

import pixel_geometry
import ui_detector

WEIGHTS = Path(__file__).with_name("models") / "spatial_regions.json"
OBJECTS = ("field", "search", "banner", "result")
VERSION = 1


def candidates(gray, lenses, closes, fields):
    """Supplement existing panel anchors with thin fields and result columns."""
    h, w = gray.shape
    boxes = ui_detector.proposals(gray, lenses, closes, fields).tolist()

    def add(x, y, r, b):
        x, y = max(x, 0), max(y, 0)
        r, b = min(r, 1), min(b, 1)
        if r - x >= 0.075 and b - y >= 0.016:
            boxes.append([x, y, r - x, b - y])

    for f in fields[:20]:
        x, y, r, b = f.left / w, f.top / h, f.right / w, f.bottom / h
        if y > 0.55:
            continue
        add(x, y, r, b)
        add(x + 0.025, y + 0.006, r - 0.016, b - 0.006)
        for end in (0.28, 0.53, 0.82, 1):
            add(x, b + 0.012, r, end)
    for width in (0.29, 0.45, 0.57, 0.72, 0.92):
        x = 0.5 - width / 2
        for y in (0.012, 0.062, 0.11, 0.17, 0.225):
            add(x, y, 1 - x, y + 0.05)
            add(x, y, 1 - x, y + 0.08)
    for x, r in (
        (0, 1),
        (0.045, 0.95),
        (0.26, 0.98),
        (0.19, 0.81),
        (0.25, 0.75),
        (0.66, 1),
        (0, 0.37),
    ):
        for y in (0.11, 0.21, 0.32):
            for height in (0.22, 0.44, 0.69):
                add(x, y, r, y + height)
    # Edges around uniform floating regions, including low-contrast dark panels.
    reduced = gray[::3, ::3]
    for mask in (reduced > 239, reduced < 39):
        labels, _ = ndimage.label(mask)
        for rows, cols in ndimage.find_objects(labels):
            if cols.stop - cols.start < w * 0.04 or rows.stop - rows.start < h * 0.006:
                continue
            if rows.start * 3 / h > 0.53:
                continue
            x, y, r, b = (
                cols.start * 3 / w,
                rows.start * 3 / h,
                cols.stop * 3 / w,
                rows.stop * 3 / h,
            )
            if (r - x) * (b - y) > 0.8:
                continue
            add(x, y, r, b)
            if b - y > 0.14:
                add(x + 0.015, y + 0.009, r - 0.015, y + 0.073)
                add(x, y + 0.085, r, b)
    return np.unique(np.round(boxes, 5), axis=0)


def features(gray):
    """Sample the interior, boundary and surroundings of every proposed object."""
    h, w = gray.shape
    if min(h, w) < 80:
        return np.empty((0, 4)), None
    lenses, closes = pixel_geometry._symbols(gray)
    fields = pixel_geometry._fields(gray)
    boxes = candidates(gray, lenses, closes, fields)
    boxes[:, 2:] = np.minimum(boxes[:, 2:], 1 - boxes[:, :2])
    x, y, bw, bh = boxes.T
    right, bottom = x + bw, y + bh
    xs = np.minimum(
        w - 1, ((x[:, None] + bw[:, None] * (np.arange(36) + 0.5) / 36) * w).astype(int)
    )
    ys = np.minimum(
        h - 1, ((y[:, None] + bh[:, None] * (np.arange(14) + 0.5) / 14) * h).astype(int)
    )
    patch = gray[ys[:, :, None], xs[:, None, :]].astype(np.float32) / 255
    values = [
        x,
        y,
        bw,
        bh,
        right,
        bottom,
        bw * bh,
        bw / bh,
        np.abs(x + right - 1),
        np.minimum(1 - bottom, y),
    ]
    for tile in (patch, patch[:, :4], patch[:, 4:]):
        dx = np.abs(np.diff(tile, axis=2))
        dy = np.abs(np.diff(tile, axis=1))
        values.extend(
            [
                tile.mean((1, 2)),
                tile.std((1, 2)),
                (tile > 0.88).mean((1, 2)),
                (tile < 0.16).mean((1, 2)),
                dx.mean((1, 2)),
                dy.mean((1, 2)),
                (dx > 0.055).mean((1, 2)),
                (dy > 0.055).mean((1, 2)),
                (np.ptp(tile, axis=1) < 0.04).mean(1),
                (np.ptp(tile, axis=2) < 0.04).mean(1),
            ]
        )
    for img, pos, sign, idx in (
        (gray, y, 1, xs),
        (gray, bottom, -1, xs),
        (gray.T, x, 1, ys),
        (gray.T, right, -1, ys),
    ):
        n = len(img)
        axis = (pos * n).astype(int)[:, None]
        for scale in (0.006, 0.031):
            pad = max(1, round(n * scale)) * sign
            inner = img[np.clip(axis + pad, 0, n - 1), idx] / 255
            outer = img[np.clip(axis - pad, 0, n - 1), idx] / 255
            values.extend(
                [
                    np.abs(inner - outer).mean(1),
                    (np.abs(inner - outer) > 0.06).mean(1),
                    outer.std(1),
                    outer.mean(1),
                ]
            )
    for pts in (lenses, closes, [(f.left, f.y) for f in fields]):
        px, py = np.array(pts[:32] or [(-w, -h)], dtype=float).T
        rx = (px[None, :] / w - x[:, None]) / bw[:, None]
        ry = (py[None, :] / h - y[:, None]) / bh[:, None]
        inside = (rx >= -0.06) & (rx <= 1.06) & (ry >= -0.06) & (ry <= 1.06)
        values.extend(
            [
                inside.sum(1),
                np.min(np.where(inside, ry, 1), axis=1),
                (inside & (rx < 0.25)).any(1),
                (inside & (rx > 0.7)).any(1),
                np.full(len(boxes), len(px) if pts else 0),
            ]
        )
    for data in (gray[::4, ::4] / 255,):
        values.extend(
            [
                np.full(len(x), data.std()),
                patch.mean((1, 2)) - data.mean(),
                (patch > 0.9).mean((1, 2)) - (data > 0.9).mean(),
                (patch < 0.16).mean((1, 2)) - (data < 0.16).mean(),
            ]
        )
    ink = (np.abs(ndimage.uniform_filter(gray, size=7) - gray) > 22)[
        ys[:, :, None], xs[:, None, :]
    ]
    values.extend([ink.mean(2).max(1), ink.mean(1).std(1), ink.mean(2).std(1)])
    for tile in (ink[:, :, :6], ink[:, :, 6:26], ink[:, :, 26:]):
        values.extend([tile.mean((1, 2)), tile.mean(2).std(1)])
    return boxes, np.column_stack(values).astype(np.float32)


def relation_features(boxes, matrix, fields, results):
    """Choose among competing result blocks below and beside an input."""
    x, y, w, h = boxes[fields].T
    a, b, c, d = boxes[results].T
    common = np.maximum(0, np.minimum(x + w, a + c) - np.maximum(x, a))
    gap = b - y - h
    values = [
        gap,
        gap / h,
        gap / d,
        common / c,
        common / w,
        c / w,
        d / h,
        a - x,
        a + c - x - w,
        np.abs(a + c / 2 - x - w / 2),
        b + d - y,
        (b - y) / h,
        x,
        y,
        w,
        h,
        a,
        b,
        c,
        d,
    ]
    for k in (10, 11, 12, 13, 14, 15, 18, 19, 40, 41, 43, 45, 47, 56, 57, 59, 64, 65):
        values.extend(
            [matrix[results, k], np.abs(matrix[fields, k] - matrix[results, k])]
        )
    return np.column_stack(values).astype(np.float32)


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    if model["version"] != VERSION or set(model["heads"]) != {*OBJECTS, "relation"}:
        raise ValueError("영역 관계 모델 버전을 확인하세요.")
    for head in model["heads"].values():
        head["trees"] = [np.array(t, dtype=float) for t in head["trees"]]
    return model, hashlib.sha256(raw).hexdigest()


def contains(box, child):
    x, y, w, h = box
    a, b, c, d = child
    return x <= a + c / 2 <= x + w and y <= b + d / 2 <= y + h


def detect(gray):
    model, _ = load()
    b, x = features(gray)
    if x is None:
        return {}
    if x.shape[1] != model["width"]:
        raise ValueError("객체 탐지기 특징 수가 다릅니다.")
    heads = model["heads"]
    scores = {k: ui_detector.evaluate(heads[k], x) for k in OBJECTS}
    # Rank a panel together with a possible field near its top. Keep the
    # two raw scores separate, since a generic form can look like a query.
    fields = np.argsort(-scores["field"])[:8]
    panels = np.argsort(-scores["search"])[:16]

    def aligned(i, j):
        return (
            contains(b[i], b[j])
            and b[j, 1] + b[j, 3] / 2 <= b[i, 1] + min(0.19, b[i, 3])
            and b[j, 2] <= b[i, 2] * 1.25
        )

    pi, fi = max(
        ((i, j) for i in panels for j in fields),
        key=lambda pair: (
            scores["search"][pair[0]] + 0.19 * scores["field"][pair[1]] * aligned(*pair)
        ),
    )

    def hit(k, i):
        return round(float(scores[k][i]), 6), b[i].tolist()

    found = {
        "search": hit("search", pi),
        "banner": hit("banner", scores["banner"].argmax()),
    }
    if not aligned(pi, fi):
        fi = fields[0]
    found["field"] = hit("field", fi)
    ri = np.argsort(-scores["result"])[:20]
    values = relation_features(b, x, np.full(len(ri), fi), ri)
    relation = ui_detector.evaluate(heads["relation"], values)
    # Neither a plausible result card nor proximity alone indicates a match.
    possible = (b[ri, 1] >= b[fi, 1] + 0.4 * b[fi, 3]) & (b[ri, 3] >= 0.08)
    joint = np.where(possible, np.sqrt(scores["result"][ri] * relation), 0)
    best = joint.argmax()
    found["result"] = hit("result", ri[best])
    found["relation"] = round(float(joint[best]), 6)
    return found

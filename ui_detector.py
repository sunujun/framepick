"""Screenshot-only proposal detector. The inference path uses no DOM or OCR."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import ndimage

import pixel_geometry

WEIGHTS = Path(__file__).with_name("models") / "ui_regions.json"
LABELS = ("search", "banner")
VERSION = 1


def proposals(gray, lenses, closes, fields):
    """Generate scale and position candidates independently of training labels."""
    h, w = gray.shape
    boxes = []

    def add(l, t, r, b):
        x, y = max(0.0, l), max(0.0, t)
        a, b = min(1.0, r), min(1.0, b)
        if a - x >= 0.11 and b - y >= 0.025:
            boxes.append((x, y, a - x, b - y))

    # Narrow bars, full-width notices, floating sheets and corner notices.
    for height in (0.045, 0.07, 0.11, 0.16, 0.22, 0.31):
        add(0, 0, 1, height)
        add(0, 1 - height, 1, 1)
        for t in (0.045, 0.09, 0.145, 0.2):
            add(0, t, 1, t + height)
    for size in (0.24, 0.36, 0.55):
        for x in (0, 1 - size):
            for height in (0.16, 0.28, 0.43):
                add(x, 0.985 - height, x + size, 0.985)
            add(x, 0, x + size, 1)
    for size in (0.44, 0.59, 0.76, 0.96):
        for t in (0.075, 0.15, 0.23):
            for height in (0.08, 0.16, 0.32, 0.62, 0.83):
                add(0.5 - size / 2, t, 0.5 + size / 2, t + height)
    # Row changes allow localized bands on pages with arbitrary header heights.
    edge = (np.abs(np.diff(gray, axis=0)) > 14).mean(1)
    indices = np.flatnonzero(
        (edge == ndimage.maximum_filter1d(edge, size=max(3, h // 48))) & (edge > 0.25)
    )
    cuts = sorted((indices[np.argsort(-edge[indices])[:14]] + 1) / h)
    for t in [0.0, *cuts]:
        for b in [*cuts, 1.0]:
            if 0.032 < b - t < 0.34 and (t < 0.33 or b > 0.88):
                add(0, t, 1, b)
    for f in fields[:24]:
        l, t, r, b = f.left / w, f.top / h, f.right / w, f.bottom / h
        if t > 0.47:
            continue
        add(l - 0.014, t - 0.01, r + 0.014, b + 0.01)
        add(l - 0.05, t - 0.025, r + 0.05, b + 0.025)
        for height in (0.15, 0.34, 0.68):
            add(l - 0.022, t - 0.021, r + 0.022, t + height)
        if r - l > 0.64:
            add(0, t - 0.025, 1, b + 0.042)
            add(0, t - 0.025, 1, t + 0.52)
    for a, b in (lenses + closes)[:16]:
        x, y = a / w, b / h
        add(0, y - 0.046, 1, y + 0.046)
        for size in (0.28, 0.48, 0.63):
            left = x - 0.045 if x < 0.5 else x + 0.045 - size
            add(left, y - 0.04, left + size, y + 0.043)
            add(left, y - 0.04, left + size, y + 0.22)
    # Contrasting cards on either light or dark surroundings.
    reduced = gray[::3, ::3]
    for mask in (reduced > 218, reduced < 52):
        labels, _ = ndimage.label(mask)
        for ys, xs in ndimage.find_objects(labels):
            if xs.stop - xs.start < w * 0.06 or ys.stop - ys.start < h * 0.012:
                continue
            if ys.start * 3 > h * 0.5 and ys.stop * 3 < h * 0.86:
                continue
            if (xs.stop - xs.start) * (ys.stop - ys.start) > w * h * 0.1:
                continue
            add(3 * xs.start / w, 3 * ys.start / h, 3 * xs.stop / w, 3 * ys.stop / h)
    return np.unique(np.round(np.array(boxes), 5), axis=0)


def features(gray):
    """Fixed-cost Haar contrasts, edge densities, nearby glyphs and layout cues."""
    h, w = gray.shape
    if min(h, w) < 80:
        return np.empty((0, 4)), None
    lenses, closes = pixel_geometry._symbols(gray)
    fields = pixel_geometry._fields(gray)
    boxes = proposals(gray, lenses, closes, fields)
    x, y, bw, bh = boxes.T
    r = x + bw
    b = y + bh
    xs = np.clip(
        ((x[:, None] + (np.arange(48) + 0.5) / 48 * bw[:, None]) * w).astype(int),
        0,
        w - 1,
    )
    ys = np.clip(
        ((y[:, None] + (np.arange(20) + 0.5) / 20 * bh[:, None]) * h).astype(int),
        0,
        h - 1,
    )
    sample = gray[ys[:, :, None], xs[:, None, :]].astype("f") / 255
    values = [
        x,
        y,
        bw,
        bh,
        r,
        b,
        bw * bh,
        bw / bh,
        np.abs(x + r - 1),
        np.minimum(1 - b, y),
    ]

    def append(tile):
        dx = np.abs(np.diff(tile, axis=2))
        dy = np.abs(np.diff(tile, axis=1))
        values.extend(
            [
                tile.mean((1, 2)),
                tile.std((1, 2)),
                (tile > 0.89).mean((1, 2)),
                (tile < 0.18).mean((1, 2)),
                (dx > 0.055).mean((1, 2)),
                (dy > 0.055).mean((1, 2)),
                dx.mean((1, 2)),
                dy.mean((1, 2)),
                (np.ptp(tile, axis=2) < 0.055).mean(1),
                (np.ptp(tile, axis=1) < 0.055).mean(1),
                np.max((dy > 0.075).mean(2), axis=1),
            ]
        )

    append(sample)
    append(sample[:, :5])
    append(sample[:, 6:])

    # Outside context is not letterboxed or treated as black at the viewport edge.
    def boundary(image, loc, sign, indices):
        dim = image.shape[0]
        middle = (loc * dim).astype(int)
        inset = middle + sign * max(1, dim // 140)
        offset = middle - sign * max(1, dim // 140)
        a = image[np.clip(inset, 0, dim - 1)[:, None], indices] / 255
        c = image[np.clip(offset, 0, dim - 1)[:, None], indices] / 255
        dist = np.abs(a - c)
        values.extend(
            [dist.mean(1), (dist > 0.06).mean(1), a.std(1), c.std(1), c.mean(1)]
        )

    boundary(gray, y, 1, xs)
    boundary(gray, b, -1, xs)
    boundary(gray.T, x, 1, ys)
    boundary(gray.T, r, -1, ys)
    for arr in (lenses, closes):
        xy = np.array(arr[:32] or [(-w, -h)], dtype=float) / [w, h]
        ax, ay = xy.T
        hor = (ax[None, :] - x[:, None]) / bw[:, None]
        vert = (ay[None, :] - y[:, None]) / bh[:, None]
        inside = (hor >= 0) & (hor <= 1) & (vert >= 0) & (vert <= 1)
        values.extend(
            [
                inside.sum(1),
                np.min(np.where(inside, vert, 1), axis=1),
                np.any(inside & (vert < 0.4), axis=1),
                np.any(inside & (hor > 0.7), axis=1),
                np.any(inside & (hor < 0.3), axis=1),
                np.full(len(x), len(arr)),
            ]
        )
    fs = np.array(
        [(u.left / w, u.y / h, u.right / w, u.bounded) for u in fields[:32]]
        or [[-1, -1, -1, 0]]
    )
    left, center, right, bound = fs.T
    overlap = np.maximum(
        0, np.minimum(r[:, None], right) - np.maximum(x[:, None], left)
    )
    delta = (center - y[:, None]) / bh[:, None]
    matched = (
        (delta >= 0) & (delta <= 1) & (overlap > 0.67 * (right - left)) & (right > left)
    )
    values.extend(
        [
            np.min(np.where(matched, delta, 1), 1),
            matched.sum(1),
            np.max(matched * bound, 1),
            np.max(matched * overlap / bw[:, None], 1),
            np.max(matched * overlap, 1),
            np.full(len(x), len(fields)),
        ]
    )
    # Density and horizontal grouping of glyph-sized shapes help distinguish
    # paragraphs plus action buttons from rows of unrelated navigation links.
    patch = gray[ys[:, :, None], xs[:, None, :]]
    ink = np.abs(ndimage.uniform_filter(gray, size=7) - gray) > 22
    text = ink[ys[:, :, None], xs[:, None, :]]
    rows = text.mean(2)
    cols = text.mean(1)
    values.extend(
        [
            rows.std(1),
            rows.max(1),
            cols.std(1),
            cols.max(1),
            (rows > 0.1).mean(1),
            (cols == 0).mean(1),
            np.abs(np.diff(rows, axis=1)).mean(1),
        ]
    )
    for first, last in [(0, 7), (7, 30), (30, 48)]:
        values.extend(
            [text[:, :, first:last].mean((1, 2)), patch[:, :, first:last].std((1, 2))]
        )
    # Identify a foreground panel by comparing its distribution to the rest.
    reduced = gray[::4, ::4] / 255
    for array, portion in [
        (reduced, sample),
        (reduced > 0.89, sample > 0.89),
        (reduced < 0.15, sample < 0.15),
    ]:
        total = array.mean()
        average = portion.mean((1, 2))
        other = (total - average * bw * bh) / np.maximum(0.05, 1 - bw * bh)
        values.extend([np.full(len(x), total), average - total, other])
    return boxes, np.column_stack(values).astype("f")


def iou(boxes, target):
    x, y, w, h = target
    a, b, c, d = boxes.T
    intersection = np.maximum(
        0, np.minimum(x + w, a + c) - np.maximum(x, a)
    ) * np.maximum(0, np.minimum(y + h, b + d) - np.maximum(y, b))
    return intersection / (w * h + c * d - intersection + 1e-9)


def evaluate(model, matrix):
    """Vectorized traversal of numeric boosting trees, without pickle or sklearn."""
    scores = np.full(len(matrix), model["bias"], dtype=float)
    for tree in model["trees"]:
        feature, threshold, left, right, value = tree.T
        nodes = np.zeros(len(matrix), np.int32)
        for _ in range(model["depth"]):
            v = matrix[np.arange(len(matrix)), feature[nodes].astype(int)]
            nodes = np.where(v <= threshold[nodes], left[nodes], right[nodes]).astype(
                np.int32
            )
        scores += value[nodes]
    return 1 / (1 + np.exp(-np.clip(scores, -40, 40)))


def unpack(payload):
    obj = json.loads(payload)
    if obj["version"] != VERSION or set(obj["heads"]) != set(LABELS):
        raise ValueError("영역 탐지 모델 버전을 확인하세요.")
    for model in obj["heads"].values():
        model["trees"] = [np.array(tree, dtype=float) for tree in model["trees"]]
    return obj


@lru_cache(maxsize=1)
def load():
    payload = WEIGHTS.read_bytes()
    return unpack(payload), hashlib.sha256(payload).hexdigest()


def detect(gray):
    model, _ = load()
    boxes, matrix = features(gray)
    if matrix is None:
        return {}
    if matrix.shape[1] != model["width"]:
        raise ValueError("영역 탐지기 특징 수가 다릅니다.")
    result = {}
    for label, head in model["heads"].items():
        scores = evaluate(head, matrix)
        best = int(scores.argmax())
        if scores[best] >= head["threshold"]:
            box = boxes[best].copy()
            box[2:] = np.minimum(box[2:], 1 - box[:2])
            result[label] = (round(float(scores[best]), 6), box.tolist())
    return result

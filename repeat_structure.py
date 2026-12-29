"""Image-only evidence of repeated cards or rows. It can request a second look,
but cannot change a screen label or override a foreground task.
"""
import hashlib
import io
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

WEIGHTS = Path(__file__).with_name("models") / "repeat_structure.json"
VERSION = 1
SIZE = (288, 180)


def _periodicity(block):
    # Compare offsets equivalent to roughly 2–8 tiles. Centre each row so a
    # solid band or full-width rule has no horizontal periodicity. Padding
    # keeps the two outer sides of a page from matching by wrapping around.
    length = block.shape[-1]
    z = block - block.mean(axis=-1, keepdims=True)
    spec = np.fft.rfft(z, n=2*length, axis=-1)
    corr = np.fft.irfft((spec.real**2 + spec.imag**2).sum(axis=-2), n=2*length)
    corr /= corr[..., :1] + .01
    left, right = length//9, length//2
    peaks = corr[..., left:right+1]
    return np.stack((peaks.max(axis=-1), peaks.std(axis=-1),
                     peaks.max(axis=-1)-peaks.mean(axis=-1),
                     np.max(peaks[..., 1:-1] - (peaks[..., :-2]+peaks[..., 2:])/2, axis=-1)),
                    axis=-1)


def features(raw):
    with Image.open(io.BytesIO(raw)) as img:
        if min(img.size) < 48:
            return None
        img.draft("RGB", SIZE)
        a = np.asarray(img.convert("RGB").resize(SIZE, Image.Resampling.BILINEAR), dtype=np.float32)
    # Omit the navigation row. Products in a grid usually have aligned
    # images, gutters, and short high-contrast captions on a shared baseline.
    a = a[24:]
    light = a.mean(axis=2)
    edge = np.maximum(np.abs(np.diff(light, axis=0, prepend=light[:1])),
                      np.abs(np.diff(light, axis=1, prepend=light[:, :1])))
    maps = np.stack((np.minimum(edge/48, 1), (edge > 38), np.ptp(a, axis=2)/255,
                     (light > 232) | (light < 20)))
    tiles = maps.reshape(4, 52, 3, 96, 3).mean(axis=(2, 4))
    # Local means capture the layout, irrespective of the content of each tile.
    rows = tiles.mean(axis=2)
    cols = tiles.mean(axis=1)
    values = [tiles.mean(axis=(1, 2)), tiles.std(axis=(1, 2)), rows.std(axis=1), cols.std(axis=1),
              _periodicity(tiles), _periodicity(tiles.transpose(0, 2, 1)),
              _periodicity(cols[:, None]), _periodicity(rows[:, None])]
    # Keep evidence that occurs only in a single shelf below a large heading.
    bands = tiles.reshape(4, 4, 13, 96)
    local = _periodicity(bands)
    values.extend((local.max(axis=1), local.mean(axis=1),
                   bands.mean(axis=2).std(axis=-1).max(axis=1),
                   bands.mean(axis=3).std(axis=-1).max(axis=1)))
    # Group energy into overlapping shelves. Aligned labels produce short
    # runs of many separate horizontal fragments below product images.
    dense = tiles[1] > .12
    starts = np.diff(dense.astype(float), axis=1, prepend=0) > 0
    counts = starts.sum(axis=1)
    occupied = dense.sum(axis=1)
    values.extend((counts.max(keepdims=True), counts.mean(keepdims=True),
                   (counts >= 5).mean(keepdims=True), (counts >= 9).mean(keepdims=True),
                   (occupied < 2).mean(keepdims=True), occupied.std(keepdims=True)))
    # Locate recurring gutters. Small left/right offsets in artwork should
    # not erase the shared card spacing or y-alignment of captions.
    profiles = np.stack((tiles[:, :26].mean(axis=1), tiles[:, 13:39].mean(axis=1),
                         tiles[:, 26:].mean(axis=1)), axis=1)
    k = np.fft.rfft(profiles-profiles.mean(axis=-1,keepdims=True), n=192, axis=-1)
    power = np.abs(k)**2
    band = power[:, :, 5:17].max(axis=-1)
    prominence = band / (power[:, :, 1:].sum(axis=-1)+.01)
    values.extend((prominence.max(axis=1), prominence.mean(axis=1)))
    return np.concatenate([x.ravel() for x in values]).astype(float)


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    coef = np.asarray(model["weights"], dtype=float)
    if (model["version"] != VERSION or coef.shape != (134,) or not np.all(np.isfinite(coef))
            or not math.isfinite(model["bias"]) or not 0 < model["threshold"] < 1):
        raise ValueError("반복 구조 모델이 올바르지 않습니다.")
    signature = hashlib.sha256(Path(__file__).read_bytes() + b"\0" + raw).hexdigest()
    return coef, model["bias"], model["threshold"], signature


def signature():
    return load()[3]


def score(raw: bytes) -> float:
    try:
        x = features(raw)
    except (TypeError, OSError, ValueError):
        return 0.
    if x is None:
        return 0.
    weights, bias, _, _ = load()
    logit = float(weights @ x + bias)
    return round(1/(1+math.exp(-max(-50, min(50, logit)))), 6)


def request(first_label: str, score: float) -> bool:
    if type(score) not in (int, float) or not 0 <= score <= 1:
        raise ValueError("반복 구조 점수 오류")
    return first_label == "랜딩" and score >= load()[2]

"""Local screen retrieval and supervised classification. No filenames or URLs as features."""

import io
import json
import os
import re
import sys
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

import vision

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "artifacts" / "learning" / "index.npz"
LABELS = vision.CATEGORIES
VERSION = 1
CHANNELS = ("visual", "text", "structure", "layout")
MIN_SCALE = 1e-6


def normalize(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), MIN_SCALE)


def image_data(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.width * im.height > 24000000:
            raise ValueError("이미지가 너무 큽니다.")
        image = ImageOps.exif_transpose(im).convert("RGB")
    image.thumbnail((1440, 1400), Image.Resampling.LANCZOS)
    return image


def describe(image, evidence, vector, rows):
    """Bounded document features, independent of users, reference labels and URLs."""
    visual = np.asarray(vector, dtype=np.float32)
    if (
        visual.ndim != 1
        or visual.size not in (768, 2048)
        or not np.isfinite(visual).all()
    ):
        raise ValueError("Vision 특징을 추출하지 못했습니다.")
    evidence = evidence or {}
    grid = np.zeros((2, 6, 8), np.float32)
    heights = []
    widths = []
    numeric = 0
    terms = Counter()

    def add(label, weight=1):
        text = re.sub(r"(?:https?://|www\.)\S+", " ", str(label)[:240].lower())
        tokens = re.findall(r"[a-z]{2,}|[가-힣]{2,}|[0-9]+", text)[:40]
        last = ""
        for token in tokens:
            token = "#" if token.isdigit() else token[:32]
            terms[token] += weight
            if last:
                terms[last + " " + token] += weight * 0.7
            if len(token) > 3:
                for start in range(len(token) - 2):
                    terms["~" + token[start : start + 3]] += 0.22 * weight
            last = token

    for r in rows[:260]:
        x, y, w, h = (float(r[k]) for k in ("x", "y", "w", "h"))
        col = int(np.clip((x + w / 2) * 8, 0, 7))
        row = int(np.clip((y + h / 2) * 6, 0, 5))
        grid[0, row, col] += 1
        grid[1, row, col] += w * h * 100
        heights.append(h)
        widths.append(w)
        txt = r.get("text", "")
        numeric += int(any(c.isnumeric() for c in txt))
        add(txt, 1 + min(2, h * 20))

    add(evidence.get("title", ""), 3)
    for key, weight in (
        ("heading", 1.8),
        ("fields", 1),
        ("actions", 1.5),
        ("samples", 0.7),
    ):
        if isinstance(evidence.get(key), list):
            for s in evidence[key][:10]:
                add(s, weight)
    structure = Counter()
    for s in evidence.get("elements", [])[:64]:
        if isinstance(s, str):
            structure["type:" + s[:36]] += 1
    layout = evidence.get("layout", [])
    if isinstance(layout, list):
        for s in layout[:14]:
            if not isinstance(s, str):
                continue
            if s.startswith("in view:"):
                for key, count in re.findall(r"([\w-]+)=(\d{1,5})", s[:240]):
                    structure["visible:" + key] = float(count)
            else:
                kind, _, rest = s.partition(" ")
                if kind.isdigit():
                    structure["peers:" + rest.split(":")[0][:30]] += int(kind)
                else:
                    add(rest, 1)
    for key in ("heading", "actions", "samples", "elements", "fields"):
        if isinstance(evidence.get(key), list):
            structure["n:" + key] = len(evidence[key])

    # Distribution of text and contrast. The feature print separately captures semantics.
    luminance = np.asarray(image.convert("L").resize((96, 72)), np.float32) / 255
    blocks = luminance.reshape(6, 12, 8, 12)
    edges = blocks.std(axis=(1, 3))
    geom = np.r_[
        np.log1p(grid).ravel(),
        edges.ravel() * 6,
        np.log1p([len(heights), numeric]),
        numeric / max(1, len(heights)) * 6,
        np.quantile(heights or [0], [0.5, 0.9, 1]) * 65,
        np.quantile(widths or [0], [0.5, 0.9, 1]) * 5,
    ].astype(np.float32)
    return {"visual": visual, "text": terms, "structure": structure, "layout": geom}


def vocabulary(docs, min_count):
    count = Counter(t for doc in docs for t in doc)
    return sorted(t for t, n in count.items() if n >= min_count)


def bag(doc, index):
    v = np.zeros(len(index), np.float32)
    for token, n in doc.items():
        k = index.get(token)
        if k is not None:
            v[k] = np.log1p(n)
    return v


def channels(features):
    state = {}
    for name in CHANNELS:
        values = [v[name] for v in features]
        if name in ("text", "structure"):
            terms = vocabulary(values, 2)
            index = {t: i for i, t in enumerate(terms)}
            data = np.stack([bag(doc, index) for doc in values])
            state[name + "_terms"] = np.array(terms, dtype=str)
            idf = (
                1 + np.log((1 + len(data)) / (1 + np.count_nonzero(data, axis=0)))
            ).astype(np.float32)
            data *= idf
            state[name + "_idf"] = idf
        else:
            data = np.stack(values)
        if name in ("layout", "visual"):
            mean = data.mean(axis=0)
            state[name + "_mean"] = mean
            data = data - mean
        state[name] = normalize(data)
    return state


def sim_matrix(state):
    return np.stack([state[k] @ state[k].T for k in CHANNELS])


def query_scores(state, indices, features):
    scores = []
    for k in CHANNELS:
        value = features[k]
        if k in indices:
            value = bag(value, indices[k]) * state[k + "_idf"]
        else:
            value = value - state[k + "_mean"]
        scores.append(state[k] @ normalize(value))
    return np.stack(scores)


def fit(sim, labels, regularization):
    """Kernel ridge regression to one-hot class targets with an unpenalized intercept."""
    target = np.eye(len(LABELS))[labels]
    mu = target.mean(axis=0)
    center = sim.mean(axis=0)
    kernel = sim - center[None, :] - center[:, None] + center.mean()
    coef = np.linalg.solve(kernel + regularization * np.eye(len(sim)), target - mu)
    return coef, mu - center @ coef


def kernel(matrix, weights):
    return np.tensordot(np.asarray(weights, np.float32), matrix, axes=(0, 0))


def rank(scores, labels, k=7):
    top = np.argsort(-scores, axis=-1, kind="stable")[..., :k]
    values = np.take_along_axis(scores, top, axis=-1)
    votes = np.exp(8 * (values - values.max(axis=-1, keepdims=True)))
    votes /= votes.sum(axis=-1, keepdims=True)
    return (votes[..., None] * np.eye(len(LABELS))[labels[top]]).sum(axis=-2)


class ScreenIndex:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as packed:
            self.state = {k: packed[k] for k in packed.files}
        s = self.state
        self.items = json.loads(str(s["items"]))
        self.ids = {x["id"] for x in self.items}
        n = len(self.items)
        if (
            int(s["version"]) != VERSION
            or tuple(s["classes"]) != LABELS
            or len(self.ids) != n
            or n < 3
            or s["coef"].shape != (n, len(LABELS))
            or any(not re.fullmatch("[0-9a-f]{16}", x) for x in self.ids)
            or any(len(s[k]) != n for k in CHANNELS)
            or any(
                x["category"] != LABELS[int(y)]
                for x, y in zip(self.items, s["y"], strict=True)
            )
        ):
            raise ValueError("유사 화면 색인 형식이 다릅니다.")
        self.indices = {
            k: {t: i for i, t in enumerate(s[k + "_terms"])}
            for k in ("text", "structure")
        }

    def predict(self, features):
        s = self.state
        scores = kernel(query_scores(s, self.indices, features), s["weights"])
        raw = scores @ s["coef"] + s["offset"]
        blend = float(s["blend"])
        if blend:
            raw = (1 - blend) * raw + blend * rank(scores, s["y"])
        if not np.isfinite(raw).all():
            raise ValueError("유효하지 않은 모델 출력")
        top = np.argsort(-scores, kind="stable")[:3]
        neighbors = [
            dict(**self.items[i], similarity=round(float(scores[i].clip(0, 1)), 4))
            for i in top
        ]
        best, second = np.argsort(-raw, kind="stable")[:2]
        return Prediction(
            raw, s, neighbors, bool(raw[best] - raw[second] >= float(s["threshold"]))
        )


class Prediction:
    """Ephemeral scores. Only classes, timings and public references leave this module."""

    def __init__(self, values, state, neighbors, decisive):
        self.values = values
        self.category = LABELS[int(values.argmax())]
        self.decisive = decisive
        self.neighbors = neighbors
        self.count = len(state["y"])
        self.adjustment = state["prior"] * float(state["boost"])
        self.ms = 0

    def combine(self, qwen=None):
        if self.decisive or qwen not in LABELS:
            return self.category
        return LABELS[int((self.values + self.adjustment[LABELS.index(qwen)]).argmax())]

    def display(self, mode, qwen=None):
        return {
            "model": "Vision · Kernel Ridge",
            "count": self.count,
            "category": self.category,
            "ms": self.ms,
            "neighbors": self.neighbors,
            "qwen": qwen,
            "mode": mode,
        }


@lru_cache(maxsize=1)
def _load(path, mtime, size):
    return ScreenIndex(path)


def index():
    info = MODEL.stat()
    return _load(MODEL, info.st_mtime_ns, info.st_size)


def available():
    return (
        sys.platform == "darwin"
        and os.getenv("FRAMEPICK_VISION") != "off"
        and MODEL.is_file()
    )


def classify(raw, evidence=None, cancel=None):
    start = time.monotonic()
    idx = index()
    if cancel is not None and cancel.is_set():
        raise RuntimeError("검사가 취소됐습니다.")
    image = image_data(raw)
    vec, rows, _ = vision._vision(image)
    if cancel is not None and cancel.is_set():
        raise RuntimeError("검사가 취소됐습니다.")
    features = describe(image, evidence, vec, rows)
    result = idx.predict(features)
    # Only the web worker can persist the projected vector. Never expose it via display().
    result.features = features
    result.index = idx
    result.ms = round((time.monotonic() - start) * 1000)
    return result


def preview(key):
    if not re.fullmatch(r"[a-f0-9]{16}", key) or key not in index().ids:
        return None
    path = MODEL.parent / "previews" / (key + ".jpg")
    if not path.is_file() or path.resolve() != path:
        return None
    return path.read_bytes()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="저장된 공개 화면에서 이미지와 비슷한 예시를 검색합니다."
    )
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            classify(args.image.read_bytes()).display("primary"),
            ensure_ascii=False,
            indent=2,
        )
    )

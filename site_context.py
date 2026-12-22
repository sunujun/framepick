"""Text and structural residuals for opt-in classification. Never store page text."""

import re
import unicodedata
import zlib
from dataclasses import dataclass

import numpy as np

import screen_search as base

DIM = 16384
K = len(base.LABELS)


def describe(evidence):
    x = np.zeros(DIM, dtype="f")
    if not isinstance(evidence, dict):
        return x

    def add(block, terms, scale):
        if not terms:
            return
        hashes = np.array(
            [zlib.crc32((block + t).encode()) for t in terms], dtype=np.uint32
        )
        idx, freq = np.unique(hashes % DIM, return_counts=True)
        weight = np.sqrt(freq)
        x[idx] += weight * (scale / np.linalg.norm(weight))

    def fields(k):
        v = evidence.get(k)
        return (
            [s[:120] for s in v[:48] if isinstance(s, str)]
            if isinstance(v, list)
            else []
        )

    layout = fields("layout")
    tags = fields("elements")
    hist = dict(re.findall(r"([a-z0-9_-]+)=(\d{1,4})", layout[0] if layout else ""))
    add("controls", tags, 1.1)
    add("mixed", [a + "-" + b for a in set(tags) for b in set(tags)], 0.45)
    add(
        "shapes",
        [k + str(i) for k, v in hist.items() for i in range(int(v).bit_length())],
        0.85,
    )
    add("layout", [t.split()[0] for t in layout[1:] if t.strip()], 0.45)
    title = evidence.get("title", "")
    for name, lines, weight in [
        (
            "heading",
            ([title[:120]] if isinstance(title, str) else []) + fields("heading"),
            1.3,
        ),
        ("actions", fields("actions") + fields("fields"), 1.05),
        ("body", fields("samples") + layout[1:], 0.8),
    ]:
        words = re.findall(
            r"[^\W\d_]+", unicodedata.normalize("NFKC", " ".join(lines)).casefold()
        )[:140]
        add("lex", words, weight * 0.6)
        add(name, words, weight * 0.65)
        grams = []
        for word in words:
            token = "^" + word[:28] + "$"
            grams.extend(token[i : i + 3] for i in range(len(token) - 2))
        add("char", grams, weight * 0.6)
    return x / max(float(np.linalg.norm(x)), 1e-6)


@dataclass(frozen=True)
class Context:
    weight: np.ndarray
    bias: np.ndarray
    primary: float
    secondary: float
    minimum: float
    strict: bool

    def residual(self, evidence, prior):
        x = describe(evidence)
        if not np.any(x):
            return np.zeros(K), np.zeros(K)
        scores = x @ self.weight + self.bias
        top = np.sort(scores[:K])[-2:]
        if top[1] - top[0] < self.minimum or (
            self.strict and scores[:K].argmax() != np.argmax(prior)
        ):
            return np.zeros(K), np.zeros(K)
        return self.primary * (scores[:K] - scores[:K].mean()), self.secondary * scores[
            K:
        ]


def load(f):
    weight, bias = f["context_weight"], f["context_bias"]
    if (
        weight.shape != (DIM, 2 * K)
        or bias.shape != (2 * K,)
        or any(x.dtype.kind != "f" or not np.isfinite(x).all() for x in (weight, bias))
    ):
        raise ValueError("문맥 모델의 계수를 확인하세요.")
    scales = []
    for key in ("primary", "secondary"):
        v = f["context_" + key]
        if v.shape != () or v.dtype.kind != "f" or not 0 <= float(v) <= 2:
            raise ValueError("문맥 결합 비율 오류")
        scales.append(float(v))
    v = f["minimum"]
    if (
        v.shape != ()
        or v.dtype.kind != "f"
        or not 0 <= float(v) <= 2
        or f["strict"].shape != ()
        or f["strict"].dtype.kind != "b"
    ):
        raise ValueError("문맥 기준 오류")
    return Context(weight, bias, *scales, float(v), bool(f["strict"]))

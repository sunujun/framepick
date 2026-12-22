"""Web classification with frozen SigLIP image and text features.

Build prompt vectors once offline. Runtime needs only the verified fitted file
and the existing image encoder, no tokenizer, model server, or user text.
"""

import hashlib
import io
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

import screen_search as base
import site_sigweb as web
import site_training as single

MODEL = base.MODEL.parent / "siglip-text-v1.npz"
VERSION = 1
CLASSES = len(base.LABELS)


def similarities(images, prompts):
    """Mean of the per-prompt cosine similarities, not softmax probabilities."""
    z = np.asarray(images, dtype=np.float32)
    if (
        z.shape[-1] != web.encoder.DIM
        or z.ndim not in (1, 2)
        or not np.allclose(np.linalg.norm(z, axis=-1), 1, atol=1e-4)
    ):
        raise ValueError("이미지 특징이 유효하지 않습니다.")
    return z @ prompts.mean(axis=1).T


def centered(sim):
    return sim - sim.mean(axis=-1, keepdims=True)


def adjust(raw, sim, origin, spread, strength):
    """Offset primary and membership equally, preserving secondary support."""
    boost = strength * np.clip((centered(sim) - origin) / spread, -3.0, 3.0)
    return raw + np.concatenate((boost, boost), axis=-1)


@dataclass(frozen=True)
class SemanticModel:
    classifier: web.WebModel
    prompts: np.ndarray
    digest: str
    origin: np.ndarray
    spread: np.ndarray
    strength: float

    def predict(self, pred, vector, png):
        z = web.encoder.encode(png)
        x = web.combine(vector, z, self.classifier.weight)
        head = self.classifier.head
        raw = x @ head.weights + head.bias
        sim = similarities(z, self.prompts)
        scores = adjust(raw, sim, self.origin, self.spread, self.strength)
        if not np.isfinite(scores).all():
            raise ValueError("유효하지 않은 화면 분류 점수입니다.")
        primary = single.prediction(pred.index, scores[:CLASSES], pred.neighbors)
        primary.count = head.count
        primary.ms = pred.ms
        detail = {
            "prompts": int(np.prod(self.prompts.shape[:2])),
            "weight": self.strength,
            "textId": self.digest[:16],
            "matches": [
                {"category": base.LABELS[i], "similarity": round(float(sim[i]), 6)}
                for i in np.argsort(-sim, kind="stable")[:3]
            ],
        }
        return primary, scores, detail


def load(idx, raw):
    classifier = web.load(idx, raw)
    with np.load(io.BytesIO(raw), allow_pickle=False) as src:
        bank = src["text_vectors"]
        digest = str(src["text_digest"])
        origin, spread = src["origin"], src["spread"]
        if (
            src["semantic_version"].shape != ()
            or not np.issubdtype(src["semantic_version"].dtype, np.integer)
            or int(src["semantic_version"]) != VERSION
            or not re.fullmatch("[0-9a-f]{64}", digest)
            or bank.shape != (CLASSES, 6, web.encoder.DIM)
            or bank.dtype != np.float32
            or not np.allclose(np.linalg.norm(bank, axis=-1), 1, atol=1e-4)
            or origin.shape != (CLASSES,)
            or spread.shape != (CLASSES,)
            or not np.isfinite(origin).all()
            or not np.isfinite(spread).all()
            or not np.all(spread > 1e-6)
            or src["strength"].shape != ()
            or not 0 < float(src["strength"]) <= 1
            or classifier.head.discount != 1
        ):
            raise ValueError("텍스트 특징 또는 보정값이 올바르지 않습니다.")
        return SemanticModel(
            classifier, bank, digest, origin, spread, float(src["strength"])
        )


@lru_cache(maxsize=2)
def _read(idx, path, stamp):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("이미지·텍스트 분류기 검증에 실패했습니다.")
    return load(idx, raw)


def current(idx):
    stamp = tuple(
        (v.st_ino, v.st_ctime_ns, v.st_size)
        for v in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp)


def available():
    try:
        if base.available() and MODEL.is_file() and web.encoder.available():
            return current(base.index()).classifier.head.count
    except web.ERRORS:
        pass
    return 0

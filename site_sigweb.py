"""Opt-in web-only multi-label classifier with frozen Google SigLIP features."""

import hashlib
import io
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

import screen_search as base
import site_multilabel as multi
import site_siglip as encoder

MODEL = base.MODEL.parent / "siglip-web-v1.npz"
ERRORS = multi.ERRORS + (RuntimeError, ImportError)


def combine(x, embedding, weight):
    """Scale each unit-vector kernel once; same transform for training and serving."""
    if not 0 < weight < 1 or embedding.shape != (*x.shape[:-1], encoder.DIM):
        raise ValueError("SigLIP 특징의 크기와 가중치를 확인하세요.")
    if not np.allclose(np.linalg.norm(embedding, axis=-1), 1, atol=1e-4):
        raise ValueError("SigLIP 이미지 특징이 유효하지 않습니다.")
    return np.concatenate(
        [x * np.float32((1 - weight) ** 0.5), embedding * np.float32(weight**0.5)],
        axis=-1,
    )


@dataclass(frozen=True)
class WebModel:
    head: multi.Model
    weight: float

    def predict(self, pred, vector, png):
        embedding = encoder.encode(png)
        return self.head.predict(pred, combine(vector, embedding, self.weight))


def load(idx, raw):
    with np.load(io.BytesIO(raw), allow_pickle=False) as src:
        if str(src["encoder"]) != encoder.signature() or src["sigweight"].shape != ():
            raise ValueError("SigLIP 모델 버전이 다릅니다.")
        weight = float(src["sigweight"])
        if not 0 < weight < 1:
            raise ValueError("SigLIP 가중치를 확인하세요.")
    return WebModel(multi.load(idx, raw, extra_width=encoder.DIM), weight)


@lru_cache(maxsize=2)
def _read(idx, path, stamp):
    data = path.read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("웹 분류기 검증에 실패했습니다.")
    return load(idx, data)


def current(idx):
    stamp = tuple(
        (st.st_ino, st.st_ctime_ns, st.st_size)
        for st in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp)


def available():
    try:
        if base.available() and MODEL.is_file() and encoder.available():
            return current(base.index()).head.count
    except ERRORS:
        pass
    return 0

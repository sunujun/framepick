"""Multi-output ridge over public screenshot features; no private library inputs."""

import hashlib
import io
import time
import zipfile
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

import screen_search as base
import site_training as single

MODEL = Path(__file__).resolve().parent / "artifacts/learning/multi-v1.npz"
VERSION = 1
OTHER = base.LABELS.index("기타")
ERRORS = (
    OSError,
    OverflowError,
    zlib.error,
    KeyError,
    ValueError,
    TypeError,
    EOFError,
    zipfile.BadZipFile,
    IndexError,
)


def fit(x, primary, positive, sample_weight, regularization):
    """Solve for mutually exclusive primary and independent binary label targets."""
    n = len(x)
    k = len(base.LABELS)
    if (
        not n
        or x.ndim != 2
        or primary.shape != (n,)
        or not np.issubdtype(primary.dtype, np.integer)
        or (primary < 0).any()
        or (primary >= k).any()
        or positive.shape != (n, k)
        or not np.isin(positive, [0, 1]).all()
        or not np.all(positive[np.arange(n), primary])
        or not np.isfinite(x).all()
        or sample_weight.shape != (n,)
        or not np.all(sample_weight > 0)
        or not np.isfinite(sample_weight).all()
        or regularization <= 0
        or not np.isfinite(regularization)
    ):
        raise ValueError("다중 유형 학습 데이터를 확인하세요.")
    gram = np.ones((n + 1, n + 1), np.float64)
    gram[:-1, :-1] = x @ x.T
    gram[np.arange(n), np.arange(n)] += regularization / sample_weight
    gram[n, n] = 0
    y = np.zeros((n + 1, 2 * k))
    y[np.arange(n), primary] = 1
    y[:n, k:] = positive
    solution = np.linalg.solve(gram, y)
    return (x.T @ solution[:-1]).astype(np.float32), solution[-1]


def decode(primary, scores, threshold, discount):
    """Discount the primary component of membership. Do not fill empty slots."""
    if primary == OTHER:
        return [primary]
    top, member = np.split(scores, 2)
    support = member - discount * top
    return [primary] + [
        int(i)
        for i in np.argsort(-support, kind="stable")
        if i not in (primary, OTHER) and support[i] >= threshold
    ][:2]


@dataclass(frozen=True)
class Model:
    weights: np.ndarray
    bias: np.ndarray
    count: int
    threshold: float
    discount: float
    model_id: str

    def predict(self, pred, vec):
        scores = vec @ self.weights + self.bias
        if not np.isfinite(scores).all():
            raise ValueError("유효하지 않은 유형 점수입니다.")
        primary = single.prediction(
            pred.index, scores[: len(base.LABELS)], pred.neighbors
        )
        primary.count = self.count
        primary.ms = pred.ms
        return primary, scores

    def labels(self, category, scores):
        return [
            base.LABELS[i]
            for i in decode(
                base.LABELS.index(category), scores, self.threshold, self.discount
            )
        ]


def load(idx, raw, *, extra_width=0):
    with np.load(io.BytesIO(raw), allow_pickle=False) as src:
        for field in ("count", "version"):
            if src[field].shape != () or not np.issubdtype(
                src[field].dtype, np.integer
            ):
                raise ValueError("모델 정보가 잘못되었습니다.")
        w, b, count = src["weights"], src["bias"], int(src["count"])
        threshold, discount = float(src["threshold"]), float(src["discount"])
        if (
            int(src["version"]) != VERSION
            or tuple(src["labels"]) != base.LABELS
            or str(src["signature"]) != single.signature(idx)
            or count < 1
            or w.shape != (single.dimension(idx) + extra_width, 2 * len(base.LABELS))
            or b.shape != (2 * len(base.LABELS),)
            or not np.isfinite(w).all()
            or not np.isfinite(b).all()
            or not 0 < threshold <= 1
            or not 0 <= discount <= 1
        ):
            raise ValueError("현재 색인과 다중 유형 모델이 맞지 않습니다.")
    return Model(w, b, count, threshold, discount, hashlib.sha256(raw).hexdigest()[:16])


@lru_cache(maxsize=2)
def _read(idx, path, mtime_ns, size):
    data = path.read_bytes()
    if (
        hashlib.sha256(data).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("다중 유형 모델 파일이 손상됐습니다.")
    return load(idx, data)


def current(idx):
    info = MODEL.stat()
    digest = MODEL.with_suffix(".sha256").stat()
    return _read(idx, MODEL, (info.st_mtime_ns, digest.st_mtime_ns), info.st_size)


def available():
    try:
        return current(base.index()).count if base.available() else 0
    except ERRORS:
        return 0


def inspect_image(raw):
    """Standalone screenshot inference. No DOM, network, image retention or feedback."""
    start = time.monotonic()
    pred = base.classify(raw)
    model = current(pred.index)
    primary, scores = model.predict(pred, single.project(pred.index, pred.features))
    return {
        "categories": model.labels(primary.category, scores),
        "category": primary.category,
        "multiId": model.model_id,
        "count": model.count,
        "ms": round((time.monotonic() - start) * 1000),
    }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description="기기에 저장한 앱·웹 화면의 대표 유형과 부가 유형을 추정합니다."
    )
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    if not available():
        parser.error("다중 유형 모델과 macOS Vision을 확인하세요.")
    try:
        print(
            json.dumps(
                inspect_image(args.image.read_bytes()), ensure_ascii=False, indent=2
            )
        )
    except ERRORS:
        parser.error("이미지나 학습 모델을 읽지 못했습니다.")

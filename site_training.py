"""Refit the local web classifier, keeping the public retrieval index immutable."""

import hashlib
import io
import zlib
from functools import lru_cache

import numpy as np

import screen_search as base

# v1 settings remain available for reproducibility. Interactive fits use Optuna.
REGULARIZATION = 1.5
CORRECTION_WEIGHT = 2
MAX_CORRECTIONS = 1500
MAX_REFERENCE = 50
PRIOR_SUPPORT = 12.0


@lru_cache(maxsize=2)
def signature(idx):
    h = hashlib.sha256(b"framepick-feedback-v1")
    for key, array in sorted(idx.state.items()):
        h.update(key.encode())
        h.update(array.tobytes())
    return h.hexdigest()


def dimension(idx):
    return sum(idx.state[k].shape[1] for k in base.CHANNELS)


def project(idx, features):
    """Use exactly the same vocabulary, IDF and geometry as the original kernel."""
    s = idx.state
    blocks = []
    for name, weight in zip(base.CHANNELS, s["weights"], strict=True):
        v = features[name]
        if name in idx.indices:
            v = base.bag(v, idx.indices[name]) * s[name + "_idf"]
        else:
            v = v - s[name + "_mean"]
        blocks.append(base.normalize(v) * np.sqrt(weight))
    vector = np.concatenate(blocks).astype("<f4")
    if vector.shape != (dimension(idx),) or not np.isfinite(vector).all():
        raise ValueError("화면 특징이 올바르지 않습니다.")
    return vector


def encode(vector):
    return zlib.compress(vector.astype("<f4", copy=False).tobytes(), level=1)


def from_image(idx, raw):
    # Older libraries dropped the DOM after each check. Never revisit the URL.
    image = base.image_data(raw)
    vec, rows, _ = base.vision._vision(image)
    return encode(project(idx, base.describe(image, {}, vec, rows)))


def decode(idx, data):
    n = dimension(idx) * 4
    reader = zlib.decompressobj()
    raw = reader.decompress(data, n + 1)
    if not reader.eof or len(raw) != n:
        raise ValueError("저장된 화면 특징이 손상됐습니다.")
    return np.frombuffer(raw, dtype="<f4")


def dataset(idx, samples):
    """Replace exact duplicates before computing class frequencies."""
    if not 0 < len(samples) <= MAX_CORRECTIONS:
        raise ValueError("학습할 수정 수를 확인하세요.")
    s = idx.state
    replaced = {key[:16] for key in samples}
    keep = [i for i, item in enumerate(idx.items) if item["id"] not in replaced]
    original = np.concatenate(
        [
            s[k][keep] * np.sqrt(w)
            for k, w in zip(base.CHANNELS, s["weights"], strict=True)
        ],
        axis=1,
    )
    x = np.vstack([original, *(decode(idx, v) for _, v in samples.values())])
    if not np.isfinite(x).all():
        raise ValueError("유효하지 않은 학습 입력")
    y = [*s["y"][keep], *(base.LABELS.index(label) for label, _ in samples.values())]
    return x, np.asarray(y), len(keep)


def sample_weights(y, kept, params):
    """Dampen repeated feedback within a label, then rebalance effective mass."""
    labels = base.LABELS
    original = np.bincount(y[:kept], minlength=len(labels))
    edits = np.bincount(y[kept:], minlength=len(labels))
    per_edit = params["correction_weight"] / np.maximum(edits, 1) ** params["decay"]
    mass = original + edits * per_edit
    factors = np.ones(len(labels))
    present = mass > 0
    factors[present] = np.clip(
        (mass[present].mean() / mass[present]) ** params["balance"], 0.5, 2.0
    )
    weights = factors[y].copy()
    weights[kept:] *= per_edit[y[kept:]]
    details = [
        {
            "label": label,
            "base": int(original[i]),
            "corrections": int(edits[i]),
            "classWeight": float(factors[i]),
            "feedbackWeight": float(per_edit[i] * factors[i]),
        }
        for i, label in enumerate(labels)
    ]
    return weights, details


def solve(gram, y, kept, params):
    """Weighted kernel ridge with an unpenalized bias. Reuse Gram across trials."""
    n = len(y)
    weights, _ = sample_weights(y, kept, params)
    a = np.ones((n + 1, n + 1), np.float64)
    a[:n, :n] = gram
    a[n, n] = 0
    penalty = params["regularization"] / weights
    a[np.arange(n), np.arange(n)] += penalty
    target = np.zeros((n + 1, len(base.LABELS)))
    target[np.arange(n), y] = 1
    return np.linalg.solve(a, target)


def augment(x, y, kept, extra):
    """Append eligible public reference rows before the block of user edits."""
    xx, yy, _ = extra
    return (
        np.vstack((x[:kept], xx, x[kept:])),
        np.concatenate((y[:kept], yy, y[kept:])),
        kept + len(yy),
    )


def calibrate(idx, truth, answers):
    """Shrink sparse Qwen answer rows toward the original public confusion matrix."""
    counts = idx.state["prior"].astype(np.float64) * PRIOR_SUPPORT
    np.add.at(counts, (answers, truth), 1)
    return counts / counts.sum(axis=1, keepdims=True)


def train(idx, samples, params=None, extra=None):
    """Export only the chosen primal coefficients, never feedback images."""
    if params is None:
        params = {
            "balance": 0,
            "decay": 0,
            "correction_weight": CORRECTION_WEIGHT,
            "regularization": REGULARIZATION,
        }
    x, y, kept = dataset(idx, samples)
    policy = {}
    if extra is not None:
        x, y, kept = augment(x, y, kept, extra)
        policy = {
            "posterior": calibrate(idx, extra[1], extra[2]),
            "strength": params["fusion_strength"],
            "reference": len(extra[1]),
            "fusion_version": 1,
        }
    n = len(y)
    solution = solve(x @ x.T, y, kept, params)
    weights = (x.T @ solution[:-1]).astype(np.float32)
    if not np.isfinite(weights).all() or not np.isfinite(solution[-1]).all():
        raise ValueError("유효하지 않은 계수")
    out = io.BytesIO()
    np.savez(
        out,
        weights=weights,
        bias=solution[-1],
        count=n,
        signature=signature(idx),
        **policy,
    )
    return out.getvalue()


def unpack(idx, payload, *, with_policy=False):
    with np.load(io.BytesIO(payload), allow_pickle=False) as data:
        weights, bias, count = data["weights"], data["bias"], int(data["count"])
        policy = None
        reference = 0
        if set(data.files) & {"fusion_version", "posterior", "strength", "reference"}:
            if not {"fusion_version", "posterior", "strength", "reference"}.issubset(
                data.files
            ):
                raise ValueError("결합 설정이 손상됐습니다.")
            posterior = data["posterior"]
            strength = float(data["strength"])
            reference = int(data["reference"])
            if (
                int(data["fusion_version"]) != 1
                or not 0 < reference <= MAX_REFERENCE
                or posterior.shape != (len(base.LABELS), len(base.LABELS))
                or not np.isfinite(posterior).all()
                or (posterior < 0).any()
                or not np.allclose(posterior.sum(axis=1), 1)
                or not 0 < strength <= 1
            ):
                raise ValueError("잘못된 결합 설정입니다.")
            policy = (posterior, strength)
        if (
            str(data["signature"]) != signature(idx)
            or weights.shape != (dimension(idx), len(base.LABELS))
            or bias.shape != (len(base.LABELS),)
            or not reference < count <= len(idx.items) + MAX_CORRECTIONS + reference
        ):
            raise ValueError("현재 기본 모델과 호환되지 않습니다.")
    if not np.isfinite(weights).all() or not np.isfinite(bias).all():
        raise ValueError("유효하지 않은 계수")
    if with_policy:
        return weights, bias, count, policy
    return weights, bias, count


def prediction(idx, scores, neighbors, policy=None):
    """Same fast path and fusion for fold evaluation, publication and live use."""
    top = np.sort(scores)[-2:]
    margin = float(top[1] - top[0])
    threshold = float(idx.state["threshold"])
    result = base.Prediction(scores, idx.state, neighbors, margin >= threshold)
    if policy is not None and not result.decisive:
        posterior, strength = policy
        # Give the additional signal most weight on near ties. The original
        # skip threshold stays fixed across both versions for comparability.
        scale = strength * (1 - 0.5 * (margin / threshold) ** 2)
        result.adjustment = posterior * scale
    return result


def apply(pred, vector, payload):
    idx = pred.index
    weights, bias, count, policy = unpack(idx, payload, with_policy=True)
    scores = vector @ weights + bias
    if not np.isfinite(scores).all():
        raise ValueError("유효하지 않은 예측")
    result = prediction(idx, scores, pred.neighbors, policy)
    result.count = count
    result.ms = pred.ms
    return result

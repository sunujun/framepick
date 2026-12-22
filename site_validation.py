"""Compare current and proposed models on public screens reserved for validation.

Scoring is offline. Each screen has an independent label, its original query
vector and base scores, and one frozen answer from the site's local Qwen path.
"""

import hashlib
import io
from functools import lru_cache
from urllib.parse import urlsplit

import numpy as np

import screen_search as base
import site_training as model

DATASET = base.MODEL.parent / "web-validation-v1.npz"
SHA = "6d4157a464720cfaa89936bb70d07c3cca9ba164c73e0403eede5b360e791cb6"
MIN_SIZE = 30


class Unavailable(ValueError):
    pass


def domain(url):
    host = (urlsplit(url).hostname or "").lower().rstrip(".").split(".")
    multi = (
        len(host) > 2
        and len(host[-1]) == 2
        and host[-2]
        in [
            "ac",
            "co",
            "or",
            "go",
            "re",
            "ne",
            "com",
            "gob",
            "edu",
            "net",
            "org",
            "gov",
            "lg",
            "pe",
            "mil",
        ]
    )
    return ".".join(host[-3:] if multi else host[-2:])


@lru_cache(maxsize=2)
def _read(path, digest, signature, dimension, mtime_ns, size):
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise Unavailable("검증 자료의 무결성을 확인할 수 없습니다.")
    with np.load(io.BytesIO(content), allow_pickle=False) as source:
        data = {k: source[k] for k in source.files}
    n = len(data["y"])
    if (
        str(data["signature"]) != signature
        or tuple(data["labels"]) != base.LABELS
        or data["x"].shape != (n, dimension)
        or data["scores"].shape != (n, len(base.LABELS))
        or n < MIN_SIZE
        or len(set(data["digest"])) != n
        or any(data[k].shape != (n,) for k in ("y", "q", "digest", "domain", "final"))
        or any(
            np.any((data[k] < 0) | (data[k] >= len(base.LABELS))) for k in ("y", "q")
        )
        or not all(np.isfinite(data[k]).all() for k in ("scores", "x"))
    ):
        raise Unavailable("검증 자료가 현재 분류기와 호환되지 않습니다.")
    return data


def corpus(idx, path=None, digest=None):
    path = DATASET if path is None else path
    digest = SHA if digest is None else digest
    try:
        info = path.stat()
        d = _read(
            path,
            digest,
            model.signature(idx),
            model.dimension(idx),
            info.st_mtime_ns,
            info.st_size,
        )
        if any(s[:16] in idx.ids for s in d["digest"]):
            raise Unavailable("기본 학습 자료와 검증 화면이 겹칩니다.")
        return d
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        raise Unavailable(
            "고정 검증 자료가 없거나 현재 모델과 맞지 않습니다. 기존 모델을 유지했습니다."
        ) from exc


def ready():
    try:
        corpus(base.index())
        return True
    except (Unavailable, OSError, ValueError):
        return False


def scores(idx, data, mask, payload):
    """Follow the application's fast/combined path, reusing fixed Qwen answers."""
    raw = data["scores"][mask]
    policy = None
    if payload is not None:
        weights, bias, _, policy = model.unpack(idx, payload, with_policy=True)
        raw = np.stack([x @ weights + bias for x in data["x"][mask]])
    if not np.isfinite(raw).all():
        raise Unavailable("유효하지 않은 검증 점수입니다.")
    auto, local, calls = predictions(idx, raw, data["q"][mask], policy)
    y = data["y"][mask]
    return int(np.sum(y == auto)), int(np.sum(y == local)), calls


def predictions(idx, raw, answers, policy=None):
    local = raw.argmax(axis=1)
    auto = []
    calls = 0
    for row, answer in zip(raw, answers, strict=True):
        p = model.prediction(idx, row, [], policy)
        auto.append(base.LABELS.index(p.combine(base.LABELS[int(answer)])))
        calls += int(not p.decisive)
    return np.asarray(auto), local, calls


def eligible(d, samples, urls):
    domains = {domain(url) for url in urls}
    # A correction for a.example also excludes b.example and c.example
    # when the reference set contains a -> b and b -> c (in any order).
    links = list(zip(d["digest"], d["domain"], d["final"], strict=True))
    changed = True
    while changed:
        old = len(domains)
        for digest, start, final in links:
            if digest in samples or start in domains or final in domains:
                domains.update((start, final))
        changed = len(domains) != old
    mask = np.array(
        [start not in domains and final not in domains for _, start, final in links],
        bool,
    )
    size = int(mask.sum())
    if size < MIN_SIZE:
        raise Unavailable(
            "수정 화면과 겹치지 않는 검증 자료가 부족합니다. 기존 모델을 유지했습니다."
        )
    return mask


def compare(idx, previous, candidate, samples, urls):
    d = corpus(idx)
    mask = eligible(d, samples, urls)
    size = int(mask.sum())
    before, local_before, old_calls = scores(idx, d, mask, previous)
    after, local_after, new_calls = scores(idx, d, mask, candidate)
    drops = []
    if after < before:
        drops.append("자동 분류")
    if local_after < local_before:
        drops.append("단독 분류")
    return {
        "decision": "rejected" if drops else "accepted",
        "size": size,
        "before": before,
        "after": after,
        "localBefore": local_before,
        "localAfter": local_after,
        "callsBefore": old_calls,
        "callsAfter": new_calls,
        "reason": (
            " · ".join(drops) + "의 일치율이 낮아 기존 모델을 유지했습니다."
            if drops
            else "두 분류 방식 모두 일치율이 유지되거나 높아져 새 모델을 적용했습니다."
        ),
        "validationId": hashlib.sha256(
            (SHA + "|".join(d["digest"][mask])).encode()
        ).hexdigest(),
    }

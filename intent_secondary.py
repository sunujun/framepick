"""Learn each secondary action independently on source-disjoint training folds."""

import json
from pathlib import Path

import numpy as np

from focus_learning import OTHER, K, base, solve

REVIEW = Path(__file__).resolve().parent / "artifacts/intentdata/secondary/review.json"


def _targets(rows, folds, records):
    n = len(rows)
    y = np.empty(n, dtype=int)
    label = np.zeros((n, K), bool)
    confidence = np.ones((n, K))
    groups = []
    partition = {}
    for i, (row, f) in enumerate(zip(rows, folds, strict=True)):
        group = row["group"]
        sha = row.get("sha")
        if not group:
            raise ValueError("출처가 없습니다.")
        for key in [("group", group), ("sha", sha)]:
            if key[1] and partition.setdefault(key, f) != f:
                raise ValueError("같은 출처 또는 이미지가 교차 검증에 섞여 있습니다.")
        groups.append(group)
        primary, *extra = row["labels"]
        y[i] = base.LABELS.index(primary)
        review = records.get(sha)
        # Never overwrite a subsequent user correction to either label.
        if review and primary == review["primary"] and extra == review["before"]:
            extra = review["after"]
            c = float(review["confidence"])
            if not 0 < c <= 1:
                raise ValueError("부가 유형 신뢰도가 잘못되었습니다.")
        else:
            c = 1.0
        for name in extra:
            j = base.LABELS.index(name)
            if j != OTHER and j != y[i]:
                label[i, j] = True
                confidence[i, j] = c
    return y, label, confidence, np.unique(groups, return_inverse=True)[1]


def _density(gram, groups):
    """Shrink near-identical views within each training source, never across folds."""
    norm = np.maximum(gram.diagonal(), 1e-12) ** 0.5
    count = np.ones(len(groups))
    for g in np.unique(groups):
        idx = np.flatnonzero(groups == g)
        if len(idx) > 1:
            sim = gram[np.ix_(idx, idx)] / np.outer(norm[idx], norm[idx])
            count[idx] = np.maximum((sim >= 0.94).sum(1), 1)
    return count**-0.5


def _threshold(scores, target, groups, confidence):
    """Optimize weighted F1 with reduced influence of repeated source examples."""
    if len(np.unique(groups[target])) < 2:
        return 0.5
    # Give a source with many nearly identical positives diminishing influence.
    mass = confidence / np.sqrt(np.bincount(groups)[groups])
    pos = mass[target].sum()
    candidates = []
    for t in np.arange(8, 91, 2) / 100:
        found = scores >= t
        tp = mass[found & target].sum()
        fp = mass[found & ~target].sum()
        if tp > 0:
            candidates.append((2 * tp / (pos + tp + fp), float(t)))
    return max(candidates, default=(0, 0.5))[1]


def fit(x, rows, sw, folds):
    """Return coefficients, biases, thresholds and OOF diagnostics in focus format."""
    x = np.asarray(x, dtype="f")
    sw = np.asarray(sw, dtype=float)
    folds = np.asarray(folds)
    n = len(rows)
    if (
        x.ndim != 2
        or len(x) != n
        or sw.shape != (n,)
        or folds.shape != (n,)
        or np.unique(folds).size < 2
        or not np.isfinite(x).all()
        or not np.isfinite(sw).all()
        or np.any(sw <= 0)
    ):
        raise ValueError("부가 학습 자료를 확인하세요.")
    records = (
        json.loads(REVIEW.read_text(encoding="utf-8"))["records"]
        if REVIEW.is_file()
        else {}
    )
    y, label, confidence, groups = _targets(rows, folds, records)
    gram = x @ x.T
    density = _density(gram, groups)
    coef = np.zeros((n, K))
    bias = np.zeros(K)
    limits = np.full(K, 2.0)
    stats = {}
    for j, name in enumerate(base.LABELS):
        if j == OTHER:
            continue
        eligible = (y != j) & (y != OTHER)
        truth = label[:, j] & eligible
        pos = int(truth.sum())
        if not pos or pos == eligible.sum():
            continue

        def train(ids, j=j, truth=truth):
            weight = sw[ids] * density[ids] * confidence[ids, j]
            target = truth[ids]
            boost = np.clip(
                np.sqrt(weight[~target].sum() / max(weight[target].sum(), 1e-8)), 1, 8
            )
            return solve(
                gram[np.ix_(ids, ids)],
                target[:, None],
                weight * np.where(target, boost, 1.0),
                1.25,
            )

        scores = np.zeros(n)
        for f in np.unique(folds):
            trainids = eligible & (folds != f)
            testids = eligible & (folds == f)
            if not testids.any() or not truth[trainids].any():
                continue
            w, b = train(trainids)
            scores[testids] = (gram[np.ix_(testids, trainids)] @ w + b).ravel()
        t = _threshold(
            scores[eligible],
            truth[eligible],
            groups[eligible],
            confidence[eligible, j] * density[eligible],
        )
        limits[j] = t
        found = (scores >= t) & eligible
        tp = int((found & truth).sum())
        fp = int((found & ~truth).sum())
        w, b = train(eligible)
        coef[eligible, j] = w[:, 0]
        bias[j] = b[0]
        stats[name] = {
            "positive": pos,
            "threshold": t,
            "oofF1": 2 * tp / (pos + tp + fp),
            "truePositive": tp,
            "falsePositive": fp,
        }
    return (x.T @ coef).astype("f"), bias, limits, stats

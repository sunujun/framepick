"""Train the optional web model on labeled public captures only.

The image and text towers stay frozen. A linear projection learns from
cross-domain triplets. Separate binary regressions learn secondary roles.
"""

import numpy as np

import screen_search as base

K = len(base.LABELS)
OTHER = base.LABELS.index("기타")
RANK = 64


def solve(gram, y, weight, penalty):
    """Weighted kernel ridge with an unpenalized bias."""
    n = len(y)
    a = np.ones((n + 1, n + 1), np.float64)
    a[:-1, :-1] = gram
    a[-1, -1] = 0
    a[np.arange(n), np.arange(n)] += penalty / weight
    target = np.zeros((n + 1, y.shape[1]))
    target[:n] = y
    coef = np.linalg.solve(a, target)
    return coef[:n], coef[n]


def mine(gram, y, groups, weight, prior, folds):
    """Use real historical mistakes first, then group-out predictions."""
    n = len(y)
    prior = np.asarray(prior)
    if prior.shape != (n,) or np.any((prior < -1) | (prior >= K)):
        raise ValueError("판정 기록이 올바르지 않습니다.")
    oof = np.full(n, -1)
    ids = np.asarray(groups)
    for f in np.unique(folds):
        train = folds != f
        if set(ids[train]) & set(ids[~train]):
            raise ValueError("같은 출처가 교차 검증에 섞여 있습니다.")
        w, b = solve(
            gram[np.ix_(train, train)], np.eye(K)[y[train]], weight[train], 1.25
        )
        oof[~train] = (gram[np.ix_(~train, train)] @ w + b).argmax(1)
    result = []
    for a in range(n):
        actual = prior[a] >= 0 and prior[a] != y[a]
        wrong = prior[a] if actual else oof[a]
        if wrong == y[a]:
            continue
        candidates = ids != ids[a]
        pos = np.where(candidates & (y == y[a]))[0]
        neg = np.where(candidates & (y == wrong))[0]
        if not len(pos) or not len(neg):
            continue
        # The negative is the nearest example of the class mistaken for the target.
        neg = neg[np.argsort(-gram[a, neg], kind="stable")[:2]]
        pos = pos[np.argsort(-gram[a, pos], kind="stable")[:2]]
        for j in range(min(len(pos), len(neg))):
            result.append((a, pos[j], neg[j], int(actual)))
    if not result:
        raise ValueError("학습할 오분류 사례가 없습니다.")
    return np.array(result, dtype=int), oof


def triplet_fit(x, examples, epochs=32, margin=0.2):
    """Minimize max(0, margin + cos(a,n) - cos(a,p)) by full-batch Adam."""
    center = x.mean(0)
    x = x - center
    a, p, n, real = examples.T
    scale = np.where(real, 3.0, 1.0).astype("f")
    scale /= scale.sum()
    w = (
        np.random.default_rng(684).standard_normal((x.shape[1], RANK)).astype("f")
        * 0.06
    )
    moment = np.zeros_like(w)
    variance = np.zeros_like(w)
    history = []
    for epoch in range(epochs + 1):
        z = x @ w
        norm = np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-6)
        h = z / norm
        loss = margin + (h[a] * (h[n] - h[p])).sum(1)
        history.append(float(scale @ np.maximum(0, loss)))
        if epoch == epochs:
            break
        v = (scale * (loss > 0))[:, None]
        g = np.zeros_like(h)
        np.add.at(g, a, v * (h[n] - h[p]))
        np.add.at(g, n, v * h[a])
        np.add.at(g, p, -v * h[a])
        grad = x.T @ ((g - (g * h).sum(1, keepdims=True) * h) / norm)
        moment = 0.9 * moment + 0.1 * grad
        variance = 0.999 * variance + 0.001 * grad**2
        lr = 0.0015 * (1 - 0.999 ** (epoch + 1)) ** 0.5 / (1 - 0.9 ** (epoch + 1))
        w -= lr * moment / (variance**0.5 + 1e-8)
    if not np.isfinite(history).all() or history[-1] >= history[0]:
        raise ValueError("대조 학습의 손실이 줄지 않았습니다.")
    return center, w, h, history


def secondary_fit(x, y, membership, weights, folds):
    """Fit one classifier per non-Other secondary label.

    Exclude examples whose primary is this class, since they are neither
    positive nor negative examples of this class as a secondary task.
    """
    gram = x @ x.T
    coef = np.zeros((len(y), K))
    bias = np.zeros(K)
    limits = np.full(K, 2.0)
    stats = {}
    for i, name in enumerate(base.LABELS):
        if i == OTHER:
            continue
        eligible = (y != i) & (y != OTHER)
        truth = membership[:, i].astype(bool) & eligible
        pos = truth.sum()
        if not pos:
            continue

        def train(ids, truth=truth):
            count = int(truth[ids].sum())
            boost = min(8.0, max(1.0, ((ids.sum() - count) / max(count, 1)) ** 0.5))
            wt = weights[ids] * np.where(truth[ids], boost, 1)
            return solve(gram[np.ix_(ids, ids)], truth[ids, None], wt, 1.25)

        estimates = np.zeros(len(y))
        for f in np.unique(folds):
            trainids = eligible & (folds != f)
            testids = eligible & (folds == f)
            w, b = train(trainids)
            estimates[testids] = (gram[np.ix_(testids, trainids)] @ w + b).ravel()
        candidates = []
        # Balance under-reporting and mistakes. Do not tune on a new test screen.
        for t in np.arange(0.08, 0.901, 0.02):
            found = (estimates >= t) & eligible
            tp = int((found & truth).sum())
            fp = int((found & ~truth).sum())
            f1 = 2 * tp / max(1, pos + tp + fp)
            candidates.append((float(f1), float(t), tp, fp))
        score, t, tp, fp = max(candidates)
        limits[i] = t if tp else 0.5
        w, b = train(eligible)
        coef[eligible, i] = w[:, 0]
        bias[i] = b[0]
        stats[name] = {
            "positive": int(pos),
            "threshold": float(limits[i]),
            "oofF1": score,
            "truePositive": tp,
            "falsePositive": fp,
        }
    return (x.T @ coef).astype("f"), bias, limits, stats

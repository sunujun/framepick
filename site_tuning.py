"""Deterministic Optuna search on public data separate from the promotion check."""

import hashlib
import time
from importlib.util import find_spec

import numpy as np

import screen_search as base
import site_training as model
import site_validation as validation

DATASET = base.MODEL.parent / "web-tuning-v1.npz"
SHA = "5b904f7d209d1bfd37e25468880e43d0c24797c07bb81c6ecf9bdbd8478e758f"
SEED = 42
TRIALS = 40
FOLDS = 5


def corpus(idx):
    check = validation.corpus(idx)
    try:
        search = validation.corpus(idx, DATASET, SHA)
    except validation.Unavailable as exc:
        raise validation.Unavailable(
            "탐색 자료를 확인하지 못해 기존 모델을 유지했습니다."
        ) from exc

    def domains(d):
        return set(d["domain"]) | set(d["final"])

    if domains(check) & domains(search) or set(check["digest"]) & set(search["digest"]):
        raise validation.Unavailable("탐색 자료와 채택 검증 자료가 겹칩니다.")
    return search


def ready():
    if find_spec("optuna") is None or find_spec("mlflow") is None:
        return False
    try:
        corpus(base.index())
        return True
    except (validation.Unavailable, OSError, ValueError):
        return False


def evaluate(y, auto, local):
    counts = np.bincount(y)
    present = counts > 0

    def balanced(pred):
        hits = np.bincount(y[pred == y], minlength=len(counts))
        return float((hits[present] / counts[present]).mean())

    a = float(np.mean(auto == y))
    b = balanced(auto)
    c = float(np.mean(local == y))
    d = balanced(local)
    return {
        "accuracy": a,
        "balancedAccuracy": b,
        "localAccuracy": c,
        "localBalancedAccuracy": d,
        "score": (4 * b + 3 * a + 2 * d + c) / 10,
    }


def partitions(domains, destinations, truth):
    """Group linked domains, including transitive redirects. Never split a group."""
    groups = []
    for i, (host, end) in enumerate(zip(domains, destinations, strict=True)):
        names = {host, end}
        members = [i]
        for j in range(len(groups) - 1, -1, -1):
            if names & groups[j][0]:
                aliases, rows = groups.pop(j)
                names.update(aliases)
                members.extend(rows)
        groups.append((names, members))
    if len(groups) < FOLDS:
        raise validation.Unavailable(
            "교차 검증에 필요한 서로 다른 도메인이 부족합니다."
        )
    buckets = [[] for _ in range(FOLDS)]
    counts = np.zeros((FOLDS, len(base.LABELS)), dtype=int)
    # Large groups first. Break equal-size ties by class coverage, then fold size.
    for _, members in sorted(
        groups, key=lambda g: (-len(g[1]), int(truth[g[1][0]]), sorted(g[0]))
    ):
        hist = np.bincount(truth[members], minlength=len(base.LABELS))
        f = min(
            range(FOLDS),
            key=lambda i: (int(hist @ counts[i]) + len(buckets[i]), len(buckets[i]), i),
        )
        buckets[f].extend(members)
        counts[f] += hist
    assignment = np.empty(len(truth), dtype=int)
    for i, rows in enumerate(buckets):
        if not rows:
            raise validation.Unavailable("교차 검증 묶음을 나눌 수 없습니다.")
        assignment[rows] = i
    return assignment


def reference(idx, samples, urls):
    data = corpus(idx)
    mask = validation.eligible(data, samples, urls)
    if mask.sum() > model.MAX_REFERENCE:
        raise validation.Unavailable("지원하지 않는 교차 검증 자료입니다.")
    return {k: data[k][mask] for k in ("x", "y", "q", "domain", "final", "digest")}


def split_matrices(idx, x, y, kept, ref, folds):
    """Keep public+feedback rows in every fit. Reference labels stay fold-local."""
    gram = x @ x.T
    for fold in range(FOLDS):
        leave = np.flatnonzero(folds == fold)
        include = np.flatnonzero(folds != fold)
        rows = np.r_[
            np.arange(kept), kept + include, np.arange(kept + len(folds), len(y))
        ]
        prior = model.calibrate(idx, ref["y"][include], ref["q"][include])
        yield (
            leave,
            gram[np.ix_(rows, rows)],
            gram[np.ix_(kept + leave, rows)],
            y[rows],
            kept + len(include),
            prior,
        )


def cross_validate(splits, truth, answers, idx, params):
    auto = np.empty_like(truth)
    local = np.empty_like(truth)
    summary = []
    for number, (leave, gram, cross, labels, kept, prior) in enumerate(splits, 1):
        coef = model.solve(gram, labels, kept, params)
        raw = cross @ coef[:-1] + coef[-1]
        if not np.isfinite(raw).all():
            raise ValueError("교차 검증 점수 오류")
        policy = (prior, params["fusion_strength"])
        auto[leave], local[leave], calls = validation.predictions(
            idx, raw, answers[leave], policy
        )
        summary.append(
            {
                "number": number,
                "size": len(leave),
                "trainSize": len(truth) - len(leave),
                "hits": int((auto[leave] == truth[leave]).sum()),
                "localHits": int((local[leave] == truth[leave]).sum()),
                "calls": calls,
            }
        )
    return evaluate(truth, auto, local), summary


def optimize(idx, samples, urls, ref=None):
    started = time.perf_counter()
    if ref is None:
        ref = reference(idx, samples, urls)
    try:
        import optuna
    except ImportError as exc:
        raise validation.Unavailable(
            "Optuna 설치를 확인하세요. ./setup.sh 실행 후 앱을 다시 열어 주세요."
        ) from exc

    x, y, kept = model.dataset(idx, samples)
    truth, answers = ref["y"], ref["q"]
    x, y, all_kept = model.augment(x, y, kept, (ref["x"], truth, answers))
    assignment = partitions(ref["domain"], ref["final"], truth)
    splits = list(split_matrices(idx, x, y, kept, ref, assignment))
    history = []

    def objective(trial):
        params = {
            "balance": trial.suggest_float("balance", 0.05, 0.95),
            "decay": trial.suggest_float("decay", 0.35, 1.0),
            "correction_weight": trial.suggest_float(
                "correction_weight", 0.15, 2.5, log=True
            ),
            "regularization": trial.suggest_float("regularization", 0.5, 3.0, log=True),
            "fusion_strength": trial.suggest_float("fusion_strength", 0.10, 0.36),
        }
        metrics, folds = cross_validate(splits, truth, answers, idx, params)
        calls = sum(f["calls"] for f in folds)
        history.append(
            dict(
                number=trial.number, params=params, calls=calls, folds=folds, **metrics
            )
        )
        return metrics["score"]

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=SEED, n_startup_trials=10),
    )
    study.enqueue_trial(
        {
            "balance": 0.2,
            "decay": 0.5,
            "correction_weight": 2.0,
            "regularization": 1.5,
            "fusion_strength": 0.2,
        }
    )
    study.optimize(objective, n_trials=TRIALS, n_jobs=1)
    winner = history[study.best_trial.number]
    _, classes = model.sample_weights(y, all_kept, winner["params"])
    subset = hashlib.sha256(
        (
            SHA + "|".join(ref["digest"]) + assignment.astype("u1").tobytes().hex()
        ).encode()
    ).hexdigest()
    return dict(
        **winner,
        bestTrial=winner["number"],
        size=len(truth),
        trials=len(history),
        seed=SEED,
        threshold=float(idx.state["threshold"]),
        classes=classes,
        searchId=subset,
        version=optuna.__version__,
        ms=round((time.perf_counter() - started) * 1000),
    ), history

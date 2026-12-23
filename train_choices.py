"""Fit a small setting-candidate correction from reviewed public captures.

Inputs are a domain-disjoint training manifest and a v6.2 bundle (no new test rows).
Cross-fitted estimates used for parameter selection are development metrics only.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import site_choices as choices
import site_fields


def counts(y, pred):
    tp = int((y & pred).sum())
    fp = int((~y & pred).sum())
    fn = int((y & ~pred).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "f1": 2 * tp / max(1, 2 * tp + fn + fp)}


def matrix(rows, grouped):
    data = []
    for row in rows:
        ev = json.loads(Path(row["path"]).read_text())["evidence"]
        raw = ev["fieldGroups"]
        if not grouped:
            raw = {
                **raw,
                "items": [
                    {k: v for k, v in o.items() if k != "choiceGroup"}
                    for o in raw["items"]
                ],
            }
        data.append(choices.features(ev, raw, site_fields.sanitize(raw))[0])
    return np.stack(data)


def fit(x, y, fold, prior, observed, anchor):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    def learn(train, c, hard):
        scale = StandardScaler().fit(x[train])
        # Bound amplification for rare hints in small folds.
        sd = np.maximum(scale.scale_, 0.23)
        scaled = (x - scale.mean_) / sd
        # Extra weight is computed only from each training fold's previous mistakes.
        sample_weight = 1 + hard * ((prior[train] >= anchor) != y[train])
        clf = LogisticRegression(
            alpha=1 / c, class_weight="balanced", max_iter=500
        ).fit(scaled[train], y[train], sample_weight=sample_weight)
        w = clf.coef_[0] / sd
        return w, float(clf.intercept_[0] - scale.mean_ @ w)

    start = prior >= anchor
    base = counts(y, start)
    best = None
    import itertools

    for hard, c in itertools.product((0, 1, 2, 4), (0.015, 0.04, 0.10, 0.25, 0.6)):
        prob = np.zeros(len(y))
        for k in range(5):
            mask = fold != k
            w, b = learn(mask, c, hard)
            prob[~mask] = 1 / (1 + np.exp(-np.clip(x[~mask] @ w + b, -30, 30)))
        for lo in (0.12, 0.20, 0.28, 0.36, 0.44):
            for hi in (0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
                for down in (0.08, 0.18, 0.32, 0.55):
                    for up in (0.08, 0.13, 0.20, 0.28):
                        pred = (
                            start & (observed | (prob > lo) | (prior > anchor + down))
                        ) | ((~start) & (prob >= hi) & (prior >= anchor - up))
                        stats = counts(y, pred)
                        if stats["fn"] > base["fn"] or stats["fp"] > base["fp"]:
                            continue
                        # Prefer fewer new errors when several policies have similar F1.
                        cost = int(((y == start) & (pred != start)).sum())
                        key = (
                            stats["f1"] - cost * 0.001,
                            -cost,
                            -(up + down),
                            hi - lo,
                            -c,
                        )
                        if best is None or best[0] < key:
                            best = (
                                key,
                                dict(
                                    **stats,
                                    c=c,
                                    hard=hard,
                                    low=lo,
                                    high=hi,
                                    down=down,
                                    up=up,
                                    regressions=cost,
                                ),
                                pred.copy(),
                                prob.copy(),
                            )
    if not best:
        raise ValueError("교차 검증을 통과한 후보가 없습니다.")
    _, report, pred, prob = best
    w, b = learn(np.ones(len(y), dtype=bool), report["c"], report["hard"])
    policy = np.array([b, report["low"], report["high"], report["down"], report["up"]])
    return report, w, policy, pred, prob


def calibrate_grouped(y, prior, observed, grouped, anchor, policy, oof, prob):
    """v7.1 experiment: use only held-out fold scores of grouped candidates."""
    source = grouped & (prior >= anchor) & ~observed
    negative, positive = prob[source & ~y], prob[source & y]
    if min(len(negative), len(positive)) < 2 or negative.max() >= positive.min():
        raise ValueError("선택 묶음의 양성·음성 검증 자료가 부족하거나 겹칩니다.")
    cut = min(0.5, float((negative.max() + positive.min()) / 2))
    updated = oof & ~(source & (prob <= cut) & (prior <= anchor + policy[1, 3]))
    old, new = counts(y, oof), counts(y, updated)
    if cut <= policy[1, 1] or new["fp"] >= old["fp"] or new["fn"] > old["fn"]:
        raise ValueError("선택 묶음의 교차 검증 기준을 통과하지 못했습니다.")
    adjusted = policy.copy()
    adjusted[1, 1] = cut
    return adjusted, updated


def train(manifest, prior_model, dest, *, calibrate_groups=False):
    rows = json.loads(manifest.read_text())
    if len({r["domain"] for r in rows}) != len(rows) or len(
        {r["sha"] for r in rows}
    ) != len(rows):
        raise ValueError("중복 화면 또는 도메인")
    fold = np.array([r["fold"] for r in rows])
    if set(fold) != set(range(5)):
        raise ValueError("5개의 검증 그룹이 필요합니다.")
    y = np.array([r["label"] for r in rows], bool)
    observed = np.array([r["observed"] for r in rows], bool)
    prior = np.array([r["prior"] for r in rows])
    with np.load(prior_model, allow_pickle=False) as f:
        if int(f["version"]) != 7 or bool(f["enabled"]):
            raise ValueError("검토 전용 v6.2 모델이 필요합니다.")
        old = dict(f)
    import site_controls

    anchor = float(old["role_cut"][site_controls.SETTING])
    x = matrix(rows, True)
    fixed = matrix(rows, False)
    subset = np.array([r["groups"] > 0 for r in rows])
    args = (y, fold, prior, observed, anchor)
    report, w, p, oof, prob = fit(x, *args)
    baseline, wb, pb, nogroups, baseprob = fit(fixed, *args)
    # Preserve the structure-only fit when no shared choice identity is known.
    oof = np.where(subset, oof, nogroups)
    prob = np.where(subset, prob, baseprob)
    w = np.stack([wb, w])
    p = np.stack([pb, p])
    stripped = prior >= anchor
    if calibrate_groups:
        p, oof = calibrate_grouped(y, prior, observed, subset, anchor, p, oof, prob)
    # Remove group identity from the exact same validation rows and refit the head.
    meta = {
        "variant": "v7.1" if calibrate_groups else "v7",
        "groupCut": float(p[1, 1]),
        "screens": len(y),
        "positive": int(y.sum()),
        "grouped": int(subset.sum()),
        "options": sum(r["options"] for r in rows),
        "prior": counts(y, stripped),
        "selected": counts(y, oof),
        "groupModel": report,
        "withoutGroups": baseline,
        "sparse": {
            k: counts(y[subset], v[subset])
            for k, v in (("prior", stripped), ("ungrouped", nogroups), ("grouped", oof))
        },
        "priorDigest": hashlib.sha256(prior_model.read_bytes()).hexdigest(),
    }
    d = dict(old, version=8, choice_coef=w, choice_policy=p)
    choices.load(d)
    dest.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(dest / "ready.npz", **d)
    np.savez_compressed(
        dest / "oof.npz",
        before=stripped,
        after=oof,
        ablation=nogroups,
        signals=prob,
        group=subset,
    )
    meta["digest"] = hashlib.sha256((dest / "ready.npz").read_bytes()).hexdigest()
    (dest / "ready.sha256").write_text(meta["digest"] + "\n")
    (dest / "model.json").write_text(json.dumps(meta, indent=2))
    print(meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "prior_model", "dest"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--calibrate-groups",
        action="store_true",
        help="v7.1: 교차 검증에서 얻은 선택 묶음 점수로 제거 기준을 보정합니다.",
    )
    train(**vars(parser.parse_args()))

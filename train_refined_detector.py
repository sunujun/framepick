"""Mine false proposals out of group and fit normalized anchor offsets."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.model_selection import GroupKFold

import spatial_detector as spatial
import train_spatial_detector as previous
import train_ui_detector as trainer
import ui_detector as trees

MIN_OVERLAP = {"field": 0.39, "search": 0.54, "banner": 0.53, "result": 0.4}
SEED = 431


def mine(scores, negative, indices, limit=3):
    """Bound the influence of any single screenshot with multiple lookalikes."""
    selected = np.zeros(len(negative), dtype=bool)
    for ix in indices:
        candidates = ix[negative[ix] & (scores[ix] >= 0.10)]
        if candidates.size:
            rank = np.argsort(-scores[candidates], kind="stable")
            selected[candidates[rank[:limit]]] = True
    return selected


def fit(x, y, usable, mask, mined=None):
    rows = mask & usable
    pos, neg = np.flatnonzero(rows & y), np.flatnonzero(rows & ~y)
    if not len(pos) or not len(neg):
        raise ValueError("그룹별 학습에 객체와 배경 예시가 필요합니다.")
    if len(neg) > 30000:
        neg = np.random.default_rng(91).choice(neg, 30000, replace=False)
    if mined is not None:
        if np.any(mined & ~(rows & ~y)):
            raise ValueError("다른 그룹이나 양성 후보가 오탐에 포함됐습니다.")
        neg = np.union1d(neg, np.flatnonzero(mined))
    ids = np.r_[pos, neg]
    weights = np.where(y[ids], min(14.0, max(1.0, len(neg) / len(pos) / 3)), 1.0)
    if mined is not None:
        weights[mined[ids]] = 2.5
    return trainer.fit(x[ids], y[ids], weights)


def cross_mine(x, y, usable, ids, sites, samples, indices):
    """Never use the outer validation partition, even to pick hard examples."""
    scores = np.zeros(len(x))
    for tr, va in GroupKFold(n_splits=2, shuffle=True, random_state=93).split(
        samples, groups=sites[samples]
    ):
        tr_mask = np.isin(ids, samples[tr])
        heldout = np.isin(ids, samples[va]) & usable & ~y
        model = fit(x, y, usable, tr_mask)
        if heldout.any():
            scores[heldout] = model.predict_proba(x[heldout])[:, 1]
    return mine(scores, usable & ~y, indices)


def labels(items, kind, ids, boxes, indices):
    key = "banner" if kind == "banner" else "search"
    eligible = np.array([key not in row.get("skip", []) for row in items])
    target = np.array([item.get(kind) is not None for item in items])
    overlap = np.zeros(len(boxes))
    for i in np.flatnonzero(target):
        ix = indices[i]
        overlap[ix] = trees.iou(boxes[ix], items[i][kind])
    positive = overlap >= MIN_OVERLAP[kind]
    usable = eligible[ids] & ((overlap <= 0.16) | positive)
    return target & eligible, eligible, overlap, positive, usable


def classify(inputs, labels_for_head, indices, sites, folds):
    _, x, ids = inputs
    target, eligible, overlap, y, usable = labels_for_head
    scores = np.zeros(len(ids))
    screen_counts = []
    for tr, va in folds:
        hard = cross_mine(x, y, usable, ids, sites, tr, indices)
        model = fit(x, y, usable, np.isin(ids, tr), hard)
        mask = np.isin(ids, va)
        scores[mask] = model.predict_proba(x[mask])[:, 1]
        screen_counts.append(len(np.unique(ids[hard])))
    # Repeat the same two-way mining pass on the entire training pool.
    hard = cross_mine(x, y, usable, ids, sites, np.arange(len(sites)), indices)
    final = fit(x, y, usable, np.ones(len(ids), dtype=bool), hard)
    head = trainer.export(final)
    saved = {**head, "trees": [np.asarray(t) for t in head["trees"]]}
    np.testing.assert_allclose(
        trees.evaluate(saved, x), final.predict_proba(x)[:, 1], rtol=1e-6, atol=1e-7
    )
    best, strict, peaks, _ = trainer.calibration(scores, target, overlap, ids, eligible)
    head.update(threshold=best["threshold"], strict=max(strict, best["threshold"]))
    stats = dict(
        eligible=int(eligible.sum()),
        positive=int(target.sum()),
        hard_negative_count=int(hard.sum()),
        hard_screens=len(np.unique(ids[hard])),
        inner_hard_screens=screen_counts,
        strict=head["strict"],
        **best,
    )
    return head, stats, peaks


def splits(items, ids):
    sites = np.array([r["group"] for r in items])
    folds = list(
        GroupKFold(n_splits=5, shuffle=True, random_state=SEED).split(
            items, groups=sites
        )
    )
    indices = np.split(np.arange(len(ids)), np.flatnonzero(np.diff(ids)) + 1)
    if len(indices) != len(items):
        raise ValueError("이미지와 후보 수를 확인하세요.")
    return sites, folds, indices


def encode(boxes, truth):
    displacement = (
        truth[:, :2] - boxes[:, :2] + 0.5 * (truth[:, 2:] - boxes[:, 2:])
    ) / boxes[:, 2:]
    return np.column_stack((displacement, np.log(truth[:, 2:] / boxes[:, 2:])))


def export_offsets(model):
    """Serialize splits and leaves only. Input rows match sklearn's float32 dtype."""
    trees = []
    for estimator in model.estimators_:
        nodes = estimator.tree_
        tree = []
        for i, feature in enumerate(nodes.feature):
            if feature < 0:
                tree.append([-1, *nodes.value[i, :, 0].round(7).tolist()])
            else:
                tree.append(
                    [
                        int(feature),
                        float(nodes.threshold[i]),
                        int(nodes.children_left[i]),
                        int(nodes.children_right[i]),
                    ]
                )
        trees.append(tree)
    return trees


def regression(inputs, items, kind, target, overlap, peaks, indices, folds):
    import refined_detector as refined

    boxes, x, ids = inputs
    truth = np.asarray([row.get(kind) or [0.0, 0.0, 0.0, 0.0] for row in items])
    # A partial match is informative about how to move an anchor, even if
    # its overlap is insufficient to count as a classification positive.
    matches = []
    for i in np.flatnonzero(target):
        ix = indices[i]
        possible = ix[overlap[ix] >= 0.22]
        matches.extend(possible[np.argsort(-overlap[possible])[:40]])
    if not matches:
        raise ValueError("위치 보정에 필요한 일치 영역이 없습니다.")
    match = np.array(matches)
    screen = ids[match]
    offsets = encode(boxes[match], truth[screen])
    weights = 1 / np.bincount(screen)[screen]

    def fit_on(train):
        mask = np.isin(screen, train)
        if not mask.any():
            raise ValueError("그룹별 위치 보정에 일치 영역이 필요합니다.")
        return ExtraTreesRegressor(
            n_estimators=24,
            max_depth=7,
            min_samples_leaf=5,
            max_features=0.45,
            random_state=311,
            n_jobs=1,
        ).fit(x[match[mask]], offsets[mask], sample_weight=weights[mask])

    predicted = np.zeros((len(peaks), 4))
    for tr, va in folds:
        predicted[va] = fit_on(tr).predict(x[peaks[va]])
    trial = []
    for strength in (0.0, 0.25, 0.5, 0.75, 1.0):
        rect = refined.decode(boxes[peaks[target]], predicted[target], strength)
        iou = trees.iou(rect, truth[target].T)
        trial.append(
            {
                "strength": strength,
                "iou": float(iou.mean()),
                "iou50": int((iou >= 0.5).sum()),
            }
        )
    chosen = max(trial, key=lambda a: a["iou"] + 0.25 * a["iou50"] / target.sum())
    full = fit_on(np.arange(len(items)))
    forest = export_offsets(full)
    replay = np.array([refined.offset(forest, row) for row in x[peaks]])
    np.testing.assert_allclose(replay, full.predict(x[peaks]), atol=1e-7)
    return {"trees": forest, "strength": chosen["strength"]}, {
        "proposals": len(match),
        "screens": len(np.unique(screen)),
        "trial": trial,
        "selected": chosen,
    }


def train(items, inputs):
    import refined_detector as refined

    boxes, x, ids = inputs
    sites, folds, indices = splits(items, ids)
    model = {
        "version": refined.VERSION,
        "width": x.shape[1],
        "heads": {},
        "offsets": {},
    }
    report = {
        "groups": len(set(sites)),
        "screens": len(items),
        "proposals": len(boxes),
        "folds": len(folds),
    }
    overlaps = {}
    for kind in spatial.OBJECTS:
        dataset = labels(items, kind, ids, boxes, indices)
        target, eligible, overlap, _, _ = dataset
        overlaps[kind] = overlap
        head, stats, peaks = classify(inputs, dataset, indices, sites, folds)
        offsets, metrics = regression(
            inputs, items, kind, target, overlap, peaks, indices, folds
        )
        model["heads"][kind] = head
        model["offsets"][kind] = offsets
        report[kind] = {**stats, "regression": metrics}
        print(kind, report[kind], flush=True)
    # Match a field and result in the proposal frame before adjusting boxes.
    rx, ry, mask, samples = previous.pairs(indices, overlaps, boxes, x, eligible)
    relation, _ = previous.fit_head(rx, ry, mask, samples, folds)
    model["heads"]["relation"] = relation
    report["relation"] = {
        "pairs": int(mask.sum()),
        "positive": int(ry.sum()),
        "positive_screens": len(set(samples[ry])),
        "features": rx.shape[1],
    }
    return model, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()
    samples, digest = previous.read_manifest(args.manifest)
    model, report = train(samples, previous.extract(args.manifest, samples))
    report.update(
        images_sha256=digest,
        manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(model, separators=(",", ":"), allow_nan=False) + "\n"
    )
    args.audit.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

"""Train screenshot-only search-panel and banner detectors from annotated JPEGs."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold

import ui_detector as detector


def extract(manifest):
    items = json.loads(manifest.read_text())
    samples = []
    seen = set()
    for i, item in enumerate(items):
        label = item["label"]
        box = item["box"]
        if (
            not item["group"]
            or label not in ("none", *detector.LABELS)
            or (label == "none") != (box is None)
        ):
            raise ValueError("각 화면에 group, label, box를 지정하세요.")
        if box is not None and (
            len(box) != 4
            or not all(0 <= v <= 1 for v in box)
            or min(box[2:]) <= 0
            or box[0] + box[2] > 1.000001
            or box[1] + box[3] > 1.000001
        ):
            raise ValueError("정규화된 위치와 크기를 확인하세요.")
        path = manifest.parent / item["image"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            raise ValueError("같은 학습 화면이 두 번 들어갔습니다.")
        seen.add(digest)
        with Image.open(path) as source:
            im = source.convert("L")
            im.thumbnail((864, 864), Image.Resampling.LANCZOS)
            boxes, x = detector.features(np.asarray(im, np.int16))
        if x is None:
            raise ValueError("너무 작은 학습 화면입니다.")
        samples.append((x, boxes, np.full(len(x), i)))
    return (
        items,
        tuple(map(np.concatenate, zip(*samples, strict=True))),
        hashlib.sha256("".join(sorted(seen)).encode()).hexdigest(),
    )


def fit(x, y, weights):
    return HistGradientBoostingClassifier(
        learning_rate=0.13,
        max_iter=65,
        max_depth=5,
        max_leaf_nodes=16,
        min_samples_leaf=10,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=84,
    ).fit(x, y, sample_weight=weights)


def export(model):
    # Only numerical arrays leave the trainer. Leaf nodes transition to themselves.
    trees = []
    for (tree,) in model._predictors:
        nodes = []
        for i, row in enumerate(tree.nodes):
            if row["is_leaf"]:
                nodes.append([0, 0, i, i, float(row["value"])])
            else:
                nodes.append(
                    [
                        int(row["feature_idx"]),
                        float(row["num_threshold"]),
                        int(row["left"]),
                        int(row["right"]),
                        0,
                    ]
                )
        trees.append(nodes)
    return {
        "depth": model.max_depth,
        "bias": float(model._baseline_prediction.item()),
        "trees": trees,
    }


def calibration(scores, labels, overlap, ids, usable):
    peaks = np.array(
        [np.where(ids == i)[0][scores[ids == i].argmax()] for i in range(len(labels))]
    )
    candidates = []
    for level in np.arange(0.05, 0.999, 0.01):
        chosen = (scores[peaks] >= level) & usable
        tp = int((chosen & labels).sum())
        fp = int((chosen & ~labels).sum())
        hits = int((chosen & (overlap[peaks] >= 0.5)).sum())
        candidates.append(
            {
                "threshold": round(float(level), 2),
                "tp": tp,
                "fp": fp,
                "localized": hits,
                "precision": tp / max(1, tp + fp),
                "recall": tp / int(labels.sum()),
            }
        )
    # Prioritize high precision for candidates that would change an existing decision.
    best = max(
        candidates,
        key=lambda c: (
            c["tp"] + 0.6 * c["localized"] - 3 * c["fp"],
            c["precision"],
            c["threshold"],
        ),
    )
    # F0.75 selects the proposal threshold. Unsupported proposals must
    # separately clear the stricter false-positive penalty above.
    proposal = max(
        candidates,
        key=lambda c: c["tp"] / (0.75**2 * int(labels.sum()) + c["tp"] + c["fp"]),
    )
    return proposal, best["threshold"], peaks, candidates


def train(items, inputs):
    x, boxes, ids = inputs
    groups = np.array([v["group"] for v in items])
    folds = list(
        GroupKFold(n_splits=5, shuffle=True, random_state=211).split(
            items, groups=groups
        )
    )
    model = {"version": detector.VERSION, "width": x.shape[1], "heads": {}}
    audit = {}
    for label in detector.LABELS:
        positive = np.array([t["label"] == label for t in items])
        overlap = np.zeros(len(x))
        for i in np.where(positive)[0]:
            idx = np.flatnonzero(ids == i)
            overlap[idx] = detector.iou(boxes[idx], items[i]["box"])
        usable = np.array([label not in t.get("skip", []) for t in items])
        trainable = usable[ids] & ((overlap <= 0.18) | (overlap >= 0.45))
        y = overlap >= 0.45
        weight = np.where(y, 12.0, 1.0)
        scores = np.zeros(len(x))
        if any(len(np.unique(y[trainable & np.isin(ids, a)])) < 2 for a, _ in folds):
            raise ValueError("각 학습 분할에 객체와 배경이 모두 필요합니다.")
        for a, b in folds:
            tr = np.isin(ids, a) & trainable
            test = np.isin(ids, b)
            assert not set(groups[a]).intersection(groups[b])
            scores[test] = fit(x[tr], y[tr], weight[tr]).predict_proba(x[test])[:, 1]
        best, strict, peaks, levels = calibration(
            scores, positive, overlap, ids, usable
        )
        print(label, int(positive.sum()), int(y.sum()), best, flush=True)
        print(
            [(v["threshold"], v["tp"], v["fp"], v["localized"]) for v in levels[5::10]],
            flush=True,
        )
        clf = fit(x[trainable], y[trainable], weight[trainable])
        head = dict(
            **export(clf),
            threshold=best["threshold"],
            strict=max(strict, best["threshold"]),
        )
        model["heads"][label] = head
        testmodel = {
            **head,
            "trees": [np.array(tree, dtype=float) for tree in head["trees"]],
        }
        assert np.allclose(
            detector.evaluate(testmodel, x),
            clf.predict_proba(x)[:, 1],
            rtol=1e-6,
            atol=1e-7,
        )
        audit[label] = dict(
            positive=int(positive.sum()),
            positive_candidates=int(y.sum()),
            **best,
            strict=head["strict"],
            levels=levels,
            eligible=int(usable.sum()),
            heldout=[
                {
                    "sample": i,
                    "eligible": bool(usable[i]),
                    "score": float(scores[p]),
                    "iou": float(overlap[p]),
                    "positive": bool(positive[i]),
                    "box": boxes[p].tolist(),
                }
                for i, p in enumerate(peaks)
            ],
        )
    return model, dict(
        groups=len(set(groups)), screens=len(items), proposals=len(x), folds=5, **audit
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()
    items, inputs, digest = extract(args.manifest)
    model, audit = train(items, inputs)
    audit.update(
        images_sha256=digest,
        manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(model, separators=(",", ":"), allow_nan=False) + "\n"
    )
    args.audit.write_text(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()

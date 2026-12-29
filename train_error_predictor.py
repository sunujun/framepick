"""Fit and cross-calibrate a local first-pass error and review value model."""

import argparse
import csv
import hashlib
import json
import statistics
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import error_predictor as gate
from train_candidate_gap import ARCHIVES

BATCHES = (*ARCHIVES, "semantic")


def history(root):
    rows = []
    sources = {}
    for name in BATCHES:
        path = root / (name + ".csv")
        sources[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as f:
            data = list(csv.DictReader(f))
        subset = [r for r in data if r["model"] == data[-1]["model"]]
        if (
            len(subset) != 50
            or len({x["sample"] for x in subset}) != 50
            or not all(r["first"] for r in subset)
        ):
            raise ValueError("중복되거나 누락된 첫 판정")
        rows.extend({**r, "batch": name} for r in subset)
    return rows, sources


def wrong(r):
    return r["first"] != r["label"]


def fixed(r):
    return wrong(r) and r["predicted"] == r["label"]


def lost(r):
    return not wrong(r) and r["predicted"] != r["label"]


def seconds(r):
    # Exclude the previous method's optional follow-up question.
    return (
        float(r["review_ms"]) - float(r.get("retry_ms") or 0) + float(r["switch_ms"])
    ) / 1000


def profile(rows, parent=None):
    # Hierarchical shrinkage keeps rare classes from dominating decisions.
    n = len(rows)
    misses = sum(map(wrong, rows))
    f, l, t = parent or (0.0, 0.0, 0.0)
    pseudo = 16 if parent else 0
    return [
        (sum(map(fixed, rows)) + pseudo * f) / (misses + pseudo),
        (sum(map(lost, rows)) + pseudo * l) / (n - misses + pseudo),
        (sum(map(seconds, rows)) + pseudo * t) / (n + pseudo),
    ]


def fit(rows):
    enc = DictVectorizer()
    X = enc.fit_transform([gate.features(r) for r in rows])
    lr = LogisticRegression(alpha=4, max_iter=400).fit(X, list(map(wrong, rows)))
    return {
        "version": 1,
        "bias": float(lr.intercept_[0]),
        "weights": dict(zip(enc.feature_names_, lr.coef_[0].tolist(), strict=True)),
    }


def calibrate(rows):
    model = fit(rows)
    # The calibrator sees scores only from out-of-batch predictions.
    pairs = []
    for name in sorted({r["batch"] for r in rows}):
        inner = fit([r for r in rows if r["batch"] != name])
        pairs.extend(
            (gate.logit(r, inner), wrong(r)) for r in rows if r["batch"] == name
        )
    lr = LogisticRegression(alpha=1, max_iter=200).fit(
        np.asarray([[x] for x, _ in pairs]), [y for _, y in pairs]
    )
    model["calibration"] = [float(lr.coef_[0, 0]), float(lr.intercept_[0])]
    reviews = [r for r in rows if r["reviewer"]]
    base = profile(reviews)
    groups = {"all": base}
    for visual in sorted({r["visual_layer"] for r in reviews}):
        sub = [r for r in reviews if r["visual_layer"] == visual]
        groups[visual] = profile(sub, base)
        for k in sorted({r["first"] for r in sub}):
            groups[visual + ":" + k] = profile(
                [r for r in sub if r["first"] == k], groups[visual]
            )
    model.update(profiles=groups, fix_rate=base[0], loss_rate=base[1], cost=base[2])
    return model


def train(root):
    rows, sources = history(root)
    pred = []
    for b in BATCHES:
        m = calibrate([r for r in rows if r["batch"] != b])
        pred.extend(
            (r, gate.risk(r, m), *gate.benefit(r, m)) for r in rows if r["batch"] == b
        )
    scores = [x for _, x, _, _ in pred]
    y = [wrong(r) for r, _, _, _ in pred]
    held = [x for x in pred if not x[0]["reviewer"]]
    # Screen the riskiest tenth among historically unreviewed observations.
    threshold = round(float(np.quantile([s for _, s, _, _ in held], 0.9)), 6)
    reviewed = [x for x in pred if x[0]["reviewer"]]
    trade = []
    for price in (0.0, 0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05):
        skipped = [
            r
            for r, _, gain, time in reviewed
            if gain < price * time
            and r["visual_layer"] != "panel"
            and r.get("search_state") != "active"
        ]
        trade.append(
            {
                "min_gain_per_second": price,
                "skipped": len(skipped),
                "net_missed": sum(map(fixed, skipped)) - sum(map(lost, skipped)),
                "estimated_seconds_saved": round(sum(map(seconds, skipped)), 3),
            }
        )
    # Points are compared only where actual 8B feedback exists. Do not
    # credit hypothetical corrections on previously unreviewed images.
    price = min(
        trade,
        key=lambda point: (point["net_missed"], -point["estimated_seconds_saved"]),
    )["min_gain_per_second"]
    model = calibrate(rows)
    model.update(threshold=threshold, min_gain_per_second=price)
    audit = {
        "sources": sources,
        "screens": len(rows),
        "reviews": len(reviewed),
        "folds": len(BATCHES),
        "errors": sum(y),
        "fixed": sum(fixed(r) for r, *_ in reviewed),
        "lost": sum(lost(r) for r, *_ in reviewed),
        "roc_auc": roc_auc_score(y, scores),
        "brier": statistics.mean(
            (p - err) ** 2 for p, err in zip(scores, y, strict=True)
        ),
        "brier_token": statistics.mean(
            (1 - float(r["confidence"]) - wrong(r)) ** 2 for r, *_ in pred
        ),
        "brier_constant": statistics.mean(y) * (1 - statistics.mean(y)),
        "threshold": threshold,
        "misses_before": sum(wrong(r) for r, *_ in held),
        "flagged": sum(p >= threshold for r, p, *_ in held),
        "flagged_errors": sum(p >= threshold and wrong(r) for r, p, *_ in held),
        "min_gain_per_second": price,
        "operating_points": trade,
        "note": "Nested leave-one-batch-out estimates. Operating points selected on these historical folds only; observational costs, no counterfactual benefit assigned for new reviews.",
    }
    return model, audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()
    model, audit = train(args.root)
    args.output.write_text(
        json.dumps(model, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n"
    )
    args.audit.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n")

"""Fit a regularized evidence ranker on one historical policy per website."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import conflict_ranker as rank

# surface_followup is a rerun of surface; it must not count as another 50.
BATCHES = (
    "fused",
    "banner",
    "search",
    "surface_followup",
    "pixel",
    "pixel_check",
    "detector",
    "spatial",
)


def history(root):
    rows = []
    sources = {}
    for batch in BATCHES:
        path = root / (batch + ".csv")
        sources[batch] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as f:
            records = list(csv.DictReader(f))
        chosen = records[-1]["model"]
        screens = [r for r in records if r["model"] == chosen]
        if len(screens) != 50 or len({r["sample"] for r in screens}) != 50:
            raise ValueError("비교 자료의 화면 순번을 확인하세요.")
        rows.extend(
            (batch, r)
            for r in screens
            if r["reviewer"] and r["first"] and len(rank.options(r)) > 1
        )
    return rows, sources


def fit(rows):
    X, y, w = [], [], []
    for _, row in rows:
        options = rank.options(row)
        for label in options:
            X.append(rank.features(row, label))
            y.append(row["label"] == label)
            w.append(1 / len(options))
    encoder = DictVectorizer()
    data = encoder.fit_transform(X)
    lr = LogisticRegression(alpha=1 / 0.45, max_iter=800, random_state=42).fit(
        data, y, sample_weight=w
    )
    return {
        "version": 1,
        "bias": float(lr.intercept_[0]),
        "weights": dict(zip(encoder.feature_names_, lr.coef_[0].tolist(), strict=True)),
        "margin": 0,
    }


def train(root):
    rows, sources = history(root)
    folds = []
    for name in BATCHES:
        model = fit([r for r in rows if r[0] != name])
        folds.extend((row, model) for batch, row in rows if batch == name)
    results = []
    for margin in (0, 0.025, 0.05, 0.1, 0.15, 0.20, 0.3, 0.5, 1.0):
        fixed = lost = changed = 0
        for r, m in folds:
            pred, _, _ = rank.choose(r, {**m, "margin": margin})
            if pred != r["predicted"]:
                changed += 1
                fixed += pred == r["label"]
                lost += r["predicted"] == r["label"]
        results.append(
            {"margin": margin, "fixed": fixed, "lost": lost, "changed": changed}
        )
    best = max(
        results,
        key=lambda x: (x["fixed"] - x["lost"], -x["lost"], -x["changed"], -x["margin"]),
    )
    model = fit(rows)
    model["margin"] = best["margin"]
    audit = {
        "sources": sources,
        "folds": len(BATCHES),
        "screens": 50 * len(BATCHES),
        "conflicts": len(rows),
        "candidates": sum(len(rank.options(r)) for _, r in rows),
        "grid": results,
        "selected": best,
    }
    return model, audit


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--audit", required=True, type=Path)
    args = p.parse_args()
    model, audit = train(args.root)
    args.output.write_text(
        json.dumps(model, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
    )
    args.audit.write_text(json.dumps(audit, indent=2) + "\n")
    print(audit["conflicts"], audit["grid"])

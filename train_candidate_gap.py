"""Estimate missing-candidate risk on one archived policy per site."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import candidate_gap as gap
import conflict_ranker as rank
from train_conflict_ranker import BATCHES

ARCHIVES = (*BATCHES, "refined")


def history(root):
    cases = []
    sources = {}
    for name in ARCHIVES:
        path = root / (name + ".csv")
        sources[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        batch = [r for r in rows if r["model"] == rows[-1]["model"]]
        if len({r["sample"] for r in batch}) != len(batch) or len(batch) != 50:
            raise ValueError("평가 순번 중복 또는 누락")
        for r in batch:
            if not r["reviewer"]:
                continue
            if r.get("pre_conflict"):
                r["predicted"] = r["pre_conflict"]
            cases.append((name, r, r["label"] not in rank.options(r)))
    return cases, sources


def fit(cases):
    enc = DictVectorizer()
    x = enc.fit_transform([gap.features(r) for _, r, _ in cases])
    lr = LogisticRegression(alpha=4, max_iter=500).fit(x, [y for _, _, y in cases])
    return {
        "version": 1,
        "weights": dict(zip(enc.feature_names_, lr.coef_[0].tolist(), strict=True)),
        "bias": float(lr.intercept_[0]),
    }


def train(root):
    cases, sources = history(root)
    pairs = []
    for batch in ARCHIVES:
        model = fit([c for c in cases if c[0] != batch])
        pairs.extend(
            (gap.risk(r, model), int(y)) for name, r, y in cases if name == batch
        )
    # Limit the risk trigger to the top 12% of historical out-of-fold scores.
    threshold = sorted([s for s, _ in pairs], reverse=True)[
        max(0, int(len(pairs) * 0.12) - 1)
    ]
    audit = {
        "screens": 50 * len(sources),
        "reviews": len(pairs),
        "missing": sum(y for _, y in pairs),
        "flagged": sum(s >= threshold for s, y in pairs),
        "found": sum(y for s, y in pairs if s >= threshold),
        "threshold": threshold,
        "sources": sources,
    }
    return {**fit(cases), "threshold": threshold}, audit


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

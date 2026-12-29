"""Fit a card/row repetition classifier from archived, decoded screenshots.

Run from the repository root. Archive identifiers are fixed so new evaluation
screens cannot slip into training. No domain, HTML, OCR, or model vote is used
as a feature. The model learns list vs. landing only on non-blocked screens.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score

import repeat_structure as repeat
from train_modal_action import SOURCES as ARCHIVES

SOURCES = (*ARCHIVES, ("purposegate50", "20261227-020345-595eadc8", "purpose"))


def history(root):
    seen, digests = set(), set()
    rows, feats, inputs = [], [], {}
    for batch, run, mode in SOURCES:
        folder = root / ".local" / "comparisons" / run
        raw = (folder / "report.json").read_bytes()
        labels = (root / "artifacts" / batch / "layers.json").read_bytes()
        report, refs = json.loads(raw), json.loads(labels)
        samples = {s["id"]: s for s in report["samples"]}
        arm = report["models"][-1]
        if (report["status"] != "complete" or report["id"] != run or arm["id"] != mode
                or arm["status"] != "complete" or len(samples) != 50 or len(arm["rows"]) != 50
                or set(samples) != set(refs) or {r["id"] for r in arm["rows"]} != set(samples)):
            raise ValueError("학습 이미지와 판정 기록이 맞지 않습니다.")
        inputs[batch] = dict(report=hashlib.sha256(raw).hexdigest(),
                             layers=hashlib.sha256(labels).hexdigest())
        for row in arm["rows"]:
            sid = row["id"]
            sample = samples[sid]
            host = sample["host"].lower().strip(".").removeprefix("www.")
            data = (folder / "images" / (sid + ".jpg")).read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if (not host or host in seen or sha in digests or sha != sample["sha256"]
                    or row["label"] != sample["label"] or type(refs[sid]["active"]) is not bool):
                raise ValueError("잘못된 레이블 또는 중복 이미지")
            seen.add(host)
            digests.add(sha)
            feats.append(repeat.features(data))
            rows.append(dict(group=batch, sample=sid, label=row["label"], active=refs[sid]["active"],
                             first=row["first"], reviewed=row["reviewed"]))
    return rows, np.asarray(feats), inputs


def fit(x, y):
    scale = StandardScaler().fit(x)
    model = LogisticRegression(alpha=24, max_iter=400, tol=1e-7).fit(scale.transform(x), y)
    weights = model.coef_[0] / scale.scale_
    bias = model.intercept_[0] - weights @ scale.mean_
    if not np.allclose(1 / (1+np.exp(-(x @ weights + bias))),
                       model.predict_proba(scale.transform(x))[:, 1], atol=1e-9, rtol=0):
        raise ValueError("반복 구조 점수 내보내기 오류")
    return weights, float(bias)


def select_cut(y, p):
    # Allocate an approximate 10% extra-review budget on actual landing
    # pages, using only the inner held-out scores.
    return round(float(np.quantile(p[~y], .9, method="higher")), 6)


def folds(rows, x):
    group = np.array([r["group"] for r in rows])
    use = np.array([r["label"] in ("랜딩", "목록") and not r["active"] for r in rows])
    target = np.array([r["label"] == "목록" for r in rows])
    # Pairwise held-out fits keep every outer batch out of both the scaler
    # and cutoff estimation. Cache inner fits shared by two outer folds.
    cache = {}

    def predictions(excluded):
        if excluded not in cache:
            mask = use & ~np.isin(group, list(excluded))
            w, b = fit(x[mask], target[mask])
            cache[excluded] = (1 / (1 + np.exp(-np.clip(x @ w + b, -50, 50)))).round(6)
        return cache[excluded]

    oof = np.zeros(len(rows))
    out = []
    for batch, _, _ in SOURCES:
        valid = group == batch
        oof[valid] = predictions(frozenset([batch]))[valid]
        inner = np.zeros(len(rows))
        for other, _, _ in SOURCES:
            if other != batch:
                mask = group == other
                inner[mask] = predictions(frozenset([batch, other]))[mask]
        train = use & ~valid
        cut = select_cut(target[train], inner[train])
        for idx in np.flatnonzero(valid):
            out.append(dict(**rows[idx], fit_example=bool(use[idx]), score=float(oof[idx]), threshold=cut))
    weights, bias = fit(x[use], target[use])
    return out, dict(version=repeat.VERSION, weights=weights.tolist(), bias=bias,
                     threshold=select_cut(target[use], oof[use]))


def summary(rows):
    relevant = [r for r in rows if r["fit_example"]]
    y = [r["label"] == "목록" for r in relevant]
    scores = [r["score"] for r in relevant]
    pred = [r["score"] >= r["threshold"] for r in relevant]
    skipped = [r for r in rows if r["first"] == "랜딩" and not r["reviewed"]]
    extra = [r for r in skipped if r["score"] >= r["threshold"]]
    return dict(n=len(rows), fit_n=len(y), lists=sum(y), landing=len(y)-sum(y),
                auc=float(roc_auc_score(y, scores)) if len(set(y)) == 2 else None,
                tp=sum(a and b for a, b in zip(y, pred)), fp=sum(not a and b for a, b in zip(y, pred)),
                skipped_landing=len(skipped), missed_lists=sum(r["label"] == "목록" for r in skipped),
                added=len(extra), added_lists=sum(r["label"] == "목록" for r in extra),
                added_other_errors=sum(r["label"] not in ("목록", "랜딩") for r in extra),
                added_correct=sum(r["label"] == "랜딩" for r in extra))


def train(root, output, audit):
    rows, feats, inputs = history(root)
    oof, model = folds(rows, feats)
    output.write_text(json.dumps(model, sort_keys=True, allow_nan=False)+"\n")
    stats = dict(folds=len(SOURCES), sources=inputs, threshold=model["threshold"],
                 weights_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                 method="Ridge logistic regression on image tile repetition, edge alignment and "
                        "layout. Fit on non-blocked lists and landing pages. Hold out each whole "
                        "collection and choose the 90th percentile of true landing scores from "
                        "inner leave-collection-out folds. Refit on all historical fit examples. "
                        "Coverage is additional review opportunity under archived policies, "
                        "not 8B accuracy. These development folds informed feature design.",
                 grouped=summary(oof),
                 groups={k: summary([r for r in oof if r["group"] == k]) for k, _, _ in SOURCES})
    audit.mkdir(exist_ok=True, parents=True)
    for name, payload in [("oof", oof), ("audit", stats)]:
        (audit/(name+".json")).write_text(json.dumps(payload, indent=2, allow_nan=False)+"\n")
    print(stats["threshold"], stats["grouped"], stats["groups"]["purposegate50"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).parent)
    p.add_argument("--output", type=Path, default=repeat.WEIGHTS)
    p.add_argument("--audit-dir", type=Path, default=Path("artifacts/repeat_fit"))
    args = p.parse_args()
    train(args.root, args.output, args.audit_dir)

"""Train the search-item ownership head using frozen historical observations.

Each source has a single run and an independent pre-inference annotation file.
We use the *task inside the open panel* as weak supervision for ownership:
independently selectable targets vs an empty field or suggested phrases.
No ground-truth bounding boxes enter the model. Entire historical batches are
left out for evaluation and for fitting each probability calibration.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import owner_model as owner

# Freeze the training boundary explicitly; a fresh comparison cannot enter it.
SOURCES = (
    ("spatial50", "20261226-222043-568261c2", "spatial"),
    ("refine50", "20261226-224403-c3169d4a", "refined"),
    ("semantic50", "20261226-230810-3cac7c60", "semantic"),
    ("utility50", "20261227-000033-60556ac6", "utility"),
    ("interior50", "20261227-002808-a4696ee5", "focus"),
    ("guarded50", "20261227-004411-0dd56c91", "focus"),
)


def history(root):
    records, hashes = [], {}
    sites, images = set(), set()
    for name, run, mode in SOURCES:
        report = (root / ".local" / "comparisons" / run / "report.json").read_bytes()
        labels = (root / "artifacts" / name / "layers.json").read_bytes()
        result = json.loads(report)
        layers = json.loads(labels)
        hashes[name] = {
            "report": hashlib.sha256(report).hexdigest(),
            "layers": hashlib.sha256(labels).hexdigest(),
        }
        if result["id"] != run or result["status"] != "complete":
            raise ValueError("실험 기록을 확인하세요.")
        by_id = {s["id"]: s for s in result["samples"]}
        (selected,) = [m["rows"] for m in result["models"] if m["id"] == mode]
        if (
            len(by_id) != 50 or len(selected) != 50 or set(layers) != set(by_id)
            or {e["id"] for e in selected} != set(by_id)
        ):
            raise ValueError("대응하는 기준 화면 50장이 필요합니다.")
        for row in selected:
            ref = by_id[row["id"]]
            host = ref["host"].lower().removeprefix("www.")
            sha = ref["sha256"]
            if not host or host in sites or not sha or sha in images:
                raise ValueError("동일한 호스트나 이미지가 다시 등장했습니다.")
            sites.add(host)
            images.add(sha)
            layer = layers[row["id"]]
            if layer["search"] != "active":
                continue
            if not layer["active"] or ref["label"] not in ("목록", "기타") or ref["label"] != row["label"]:
                raise ValueError("검색창 내부의 기준 작업을 확인하세요.")
            obs = {k: row.get(k) for k in owner.OBSERVATIONS}
            records.append((name, ref["id"], obs, int(ref["label"] == "목록")))
    return records, hashes


def fit(records):
    vectorizer = DictVectorizer()
    x = vectorizer.fit_transform([owner.features(r) for _, _, r, _ in records])
    y = [v for _, _, _, v in records]
    reg = LogisticRegression(alpha=1, max_iter=500, tol=1e-8).fit(x, y)
    model = {
        "version": owner.VERSION,
        "weights": dict(zip(vectorizer.feature_names_, reg.coef_[0].tolist(), strict=True)),
        "bias": float(reg.intercept_[0]),
    }
    logits = [owner.logit(r, model) for _, _, r, _ in records]
    if not np.allclose(logits, reg.decision_function(x), atol=1e-10, rtol=0):
        raise ValueError("순수 Python 추론 점수가 학습 모델과 다릅니다.")
    return model


def folds(records):
    for source in sorted({s for s, *_ in records}):
        train = [r for r in records if r[0] != source]
        test = [r for r in records if r[0] == source]
        yield train, test


def calibrated(records):
    logits, y = [], []
    for train, test in folds(records):
        base = fit(train)
        for _, _, r, label in test:
            logits.append([owner.logit(r, base)])
            y.append(label)
    lr = LogisticRegression(alpha=1, max_iter=500, tol=1e-8).fit(logits, y)
    return {**fit(records), "calibration": [float(lr.coef_[0, 0]), float(lr.intercept_[0])]}


def diagnostics(pairs):
    y = [e["owns"] for e in pairs]
    p = [e["probability"] for e in pairs]
    pos = sum(y)
    return {
        "screens": len(y),
        "owned": pos,
        "empty_or_terms": len(y) - pos,
        "correct_at_half": sum((s >= 0.5) == v for s, v in zip(p, y, strict=True)),
        "roc_auc": float(roc_auc_score(y, p)) if 0 < pos < len(y) else None,
        "brier": sum((s - v) ** 2 for s, v in zip(p, y, strict=True)) / len(y),
        "prevalence_brier": pos / len(y) * (1 - pos / len(y)),
        "bands": [
            dict(lower=lo, upper=hi, screens=len(part), owned=sum(e["owns"] for e in part))
            for lo, hi in ((0, .2), (.2, .35), (.35, .5), (.5, .65), (.65, .8), (.8, 1.000001))
            for part in [[e for e in pairs if lo <= e["probability"] < hi]]
        ],
    }


def train(records, hashes):
    pairs = []
    for train, test in folds(records):
        model = calibrated(train)
        for source, idx, row, owned in test:
            pairs.append(dict(source=source, sample=idx, owns=owned,
                              probability=owner.predict(row, model)))
    model = calibrated(records)
    audit = {
        "sources": hashes,
        "features": len(model["weights"]),
        "folds": len(hashes),
        "target": "Selectable results vs empty input and terms, conditional on actual active search. Panel-level weak labels, no box supervision.",
        "held_out": diagnostics(pairs),
        "per_batch": {
            k: diagnostics([p for p in pairs if p["source"] == k]) for k in hashes
        },
    }
    return model, audit, pairs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).parent)
    p.add_argument("--output", type=Path, default=owner.WEIGHTS)
    p.add_argument("--audit-dir", type=Path, default=Path("artifacts/owner_fit"))
    args = p.parse_args()
    records, hashes = history(args.root)
    model, audit, pairs = train(records, hashes)
    args.output.write_text(json.dumps(model, sort_keys=True, allow_nan=False) + "\n")
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    audit["weights_sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    for name, obj in (("audit", audit), ("oof", pairs)):
        (args.audit_dir / f"{name}.json").write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
    print(json.dumps(audit["held_out"], indent=2))


if __name__ == "__main__":
    main()

"""Train the preference-action specialist using only archived reviewed evidence."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import modal_action as action
from train_active_state import SOURCES as PREVIOUS


SOURCES = (
    ("fused50", "20261226-191629-1dbd06e2", "fused"),
    ("banner50", "20261226-200040-4b0683ff", "banner"),
    *PREVIOUS,
    ("state50", "20261227-014327-d3a28ed3", "layers"),
)
THRESHOLD = .80
PANEL_THRESHOLD = .65


def history(root):
    rows, hashes = [], {}
    hosts, seen = set(), set()
    for batch, run, mode in SOURCES:
        raw = (root / ".local" / "comparisons" / run / "report.json").read_bytes()
        labels = (root / "artifacts" / batch / "layers.json").read_bytes()
        hashes[batch] = dict(report=hashlib.sha256(raw).hexdigest(),
                             layers=hashlib.sha256(labels).hexdigest())
        report, layers = json.loads(raw), json.loads(labels)
        arm = report["models"][-1]
        samples = {s["id"]:s for s in report["samples"]}
        if (report["status"] != "complete" or report["id"] != run or arm["id"] != mode
                or arm["status"] != "complete" or len(samples) != 50 or len(arm["rows"]) != 50
                or set(samples) != set(layers) or {r["id"] for r in arm["rows"]} != set(samples)):
            raise ValueError("과거 실험 원본과 기준이 다릅니다.")
        for row in arm["rows"]:
            sid = row["id"]
            sample, ref = samples[sid], layers[sid]
            host = sample["host"].strip(".").lower().removeprefix("www.")
            sha = sample["sha256"]
            if not host or not sha or host in hosts or sha in seen:
                raise ValueError("동일 호스트 또는 이미지가 중복되었습니다.")
            hosts.add(host)
            seen.add(sha)
            if row["label"] != sample["label"] or type(ref["active"]) is not bool:
                raise ValueError("잘못된 기준")
            if not row["reviewed"] or not row["reviewer"] or row["error"] or row["review_error"]:
                continue
            obs = {name: row.get(name) for name in action.FIELDS}
            target = ref["active"] and sample["label"] == action.TARGET
            # Evaluate the action head independently by offering all reviewed
            # rows, including false modal detections and background banners.
            rows.append(dict(source=batch, sample=sid, obs=obs, target=int(target),
                             negative=None if target else "banner" if ref.get("banner")
                             else "active" if ref["active"] else "background"))
    return rows, hashes


def fit(rows):
    vec = DictVectorizer()
    matrix = vec.fit_transform([action.features(r["obs"]) for r in rows])
    y = np.array([r["target"] for r in rows])
    estimator = LogisticRegression(alpha=1, tol=1e-7, max_iter=500).fit(matrix, y)
    model = dict(version=action.VERSION, bias=float(estimator.intercept_[0]),
                 weights=dict(zip(vec.feature_names_, estimator.coef_[0].tolist(), strict=True)),
                 threshold=THRESHOLD, panel_threshold=PANEL_THRESHOLD)
    scores = [action.predict(r["obs"], model)["score"] for r in rows]
    if not np.allclose(estimator.predict_proba(matrix)[:, 1], scores, rtol=0, atol=1e-9):
        raise ValueError("내보낸 모델의 점수가 학습 모델과 다릅니다.")
    return model


def evaluate(rows):
    n = len(rows)
    tp = sum(r["apply"] and r["target"] for r in rows)
    fp = sum(r["apply"] and not r["target"] for r in rows)
    pos = sum(r["target"] for r in rows)
    return dict(n=n, positive=pos, tp=tp, fp=fp, fn=pos-tp, tn=n-pos-fp,
                precision=tp/max(1,tp+fp), recall=tp/max(1,pos),
                brier=sum((r["score"]-r["target"])**2 for r in rows)/n)


def train(rows, hashes):
    oof = []
    for batch in hashes:
        model = fit([r for r in rows if r["source"] != batch])
        for r in rows:
            if r["source"] != batch:
                continue
            pred = action.predict(dict(r["obs"], state_choice="modal"), model)
            oof.append(dict(source=batch, sample=r["sample"], target=r["target"],
                            negative=r["negative"], score=pred["score"], apply=pred["apply"]))
    model = fit(rows)
    audit = dict(sources=hashes, folds=len(hashes), features=len(model["weights"]),
                 threshold=model["threshold"], panel_threshold=model["panel_threshold"],
                 target="active panel with settings action",
                 method="Hold out a whole historical batch per fit. Test the head on all reviewed rows, even those rejected by the state gate. Application only on confirmed nonsearch modals.",
                 limitations="Only settings versus abstention. Other tasks retain their prior classifier. Thresholds explored on these folds. Development estimates only. Upstream observations come from historical policies.",
                 negatives=dict(Counter(r["negative"] for r in rows if not r["target"])),
                 held_out=evaluate(oof),
                 per_batch={name:evaluate([r for r in oof if r["source"] == name]) for name in hashes})
    return model, audit, oof


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).parent)
    p.add_argument("--output", type=Path, default=action.WEIGHTS)
    p.add_argument("--audit-dir", type=Path, default=Path("artifacts/action_fit"))
    args = p.parse_args()
    model, audit, oof = train(*history(args.root))
    args.output.write_text(json.dumps(model, sort_keys=True, allow_nan=False) + "\n")
    audit["weights_sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    for name, obj in (("audit", audit), ("oof", oof)):
        (args.audit_dir / f"{name}.json").write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
    print(audit["held_out"])


if __name__ == "__main__":
    main()

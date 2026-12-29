"""Fit a 4B reversal guard from completed historical comparison reports."""
import argparse
import hashlib
import json
import statistics
from pathlib import Path

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

import protect_model as guard

# A fixed allowlist avoids accidentally reading later evaluations. Use only
# the final policy per site to avoid double counting both comparison arms.
BATCHES = (
    ("20261226-191629-1dbd06e2", "fused"),
    ("20261226-200040-4b0683ff", "banner"),
    ("20261226-202229-e101c2dd", "search"),
    ("20261226-204859-71d6e05d", "surface"),
    ("20261226-211518-cf7e9b70", "pixel"),
    ("20261226-213006-b40beca0", "pixel"),
    ("20261226-215521-d20e234e", "detector"),
    ("20261226-222043-568261c2", "spatial"),
    ("20261226-224403-c3169d4a", "refined"),
    ("20261226-230810-3cac7c60", "semantic"),
    ("20261227-000033-60556ac6", "utility"),
    ("20261227-002808-a4696ee5", "focus"),
    ("20261227-004411-0dd56c91", "focus"),
)
# Demanding a 14-point margin above an even contest limits vetoes.
THRESHOLD = 0.64


def history(root):
    seen_host, seen_image = set(), set()
    records, sources = [], {}
    for batch, policy in BATCHES:
        body = (root / batch / "report.json").read_bytes()
        report = json.loads(body)
        arm = report["models"][-1]
        samples = {x["id"]: x for x in report["samples"]}
        rows = arm["rows"]
        if (report["status"] != "complete" or arm["id"] != policy or report["id"] != batch
                or len(report["samples"]) != 50 or len(rows) != 50 or len(samples) != 50
                or {r["id"] for r in rows} != set(samples)):
            raise ValueError("비교 원본의 표본과 정책을 확인하세요.")
        sources[batch] = hashlib.sha256(body).hexdigest()
        for row in rows:
            sample = samples[row["id"]]
            host = sample["host"].lower().strip(".")
            sha = sample["sha256"]
            if not host or not sha or host in seen_host or sha in seen_image:
                raise ValueError("기존 화면이 중복되었습니다.")
            seen_host.add(host)
            seen_image.add(sha)
            if sample["label"] != row["label"] or not sample["label"]:
                raise ValueError("정답 불일치")
            if not row.get("reviewer") or not row.get("first") or row.get("confidence") is None:
                continue
            # No second question existed before the semantic policy.
            if policy in ("semantic", "utility", "focus"):
                candidate = row["pre_retry"]
            else:
                if "retry_status" in row or "pre_retry" in row:
                    raise ValueError("예상하지 못한 재질문 기록")
                candidate = row["predicted"]
            if candidate and candidate != row["first"]:
                winner = (1 if row["label"] == row["first"] else
                          0 if row["label"] == candidate else None)
                records.append((batch, row, candidate, winner))
    return records, sources


def fit(records):
    decisive = [(guard.features(row, candidate), y)
                for _, row, candidate, y in records if y is not None]
    features, labels = zip(*decisive, strict=True)
    vectorizer = DictVectorizer()
    x = vectorizer.fit_transform(features)
    lr = LogisticRegression(alpha=1, max_iter=500, tol=1e-7).fit(x, labels)
    return {
        "version": 1,
        "threshold": THRESHOLD,
        "weights": dict(zip(vectorizer.feature_names_, lr.coef_[0].tolist(), strict=True)),
        "bias": float(lr.intercept_[0]),
    }


def evaluate(pairs):
    decisive = [(p, y) for p, y in pairs if y is not None]
    probs, labels = zip(*decisive, strict=True)
    passed = [y for p, y in pairs if p >= THRESHOLD]
    return dict(proposals=len(pairs), decisive=len(labels), retained_wins=sum(labels),
                candidate_wins=len(labels)-sum(labels), neither=len(pairs)-len(labels),
                brier=statistics.mean((p-y)**2 for p,y in decisive),
                brier_constant=statistics.mean(labels)*(1-statistics.mean(labels)),
                auc=roc_auc_score(labels, probs) if len(set(labels))==2 else None,
                veto_count=len(passed), recovered=passed.count(1), missed=passed.count(0),
                neutral=passed.count(None))


def train(root):
    records, sources = history(root)
    held = []
    by_batch = {}
    for batch, _ in BATCHES:
        m = fit([item for item in records if item[0] != batch])
        pairs = [(guard.predict(row, c, m), y) for name, row, c, y in records if name == batch]
        held.extend(pairs)
        by_batch[batch] = evaluate(pairs)
    result = fit(records)
    result.update(batches=len(sources), screens=len(sources) * 50, changes=len(records),
                  decisive=sum(y is not None for _, _, _, y in records),
                  sources_sha256=hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest())
    audit = dict(sources=sources, screens=len(sources)*50, threshold=THRESHOLD,
                 validation="leave one historical batch out, one policy per image and host",
                 target="first is correct given exactly one answer is correct. Two incorrect answers are neutral for the accuracy comparison.",
                 pooled=evaluate(held), by_batch=by_batch)
    return result, audit


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--audit", type=Path, required=True)
    args = p.parse_args()
    model, audit = train(args.root)
    args.output.write_text(json.dumps(model, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")
    args.audit.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n")

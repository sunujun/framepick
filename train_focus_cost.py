"""Fit retry priors using one policy per disjoint, pre-focus capture batch.

The small retry sample pools the older action/category and single-cue prompts.
It is observational and selection-biased. We never count unanswered questions
as failed attempts, or credit hypothetical benefits on unreviewed screenshots.
"""

import csv
import hashlib
import json
import statistics
from pathlib import Path

import error_predictor
import focus_cost
import utility_policy

ROOT = Path(__file__).resolve().parent / "evaluation" / "benchmarks"
BATCHES = ("semantic", "utility")


def history(root):
    reviewed, sources = [], {}
    for name in BATCHES:
        path = root / (name + ".csv")
        sources[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = [r for r in csv.DictReader(stream) if r["model"] == name]
        if len(rows) != 50 or len({r["sample"] for r in rows}) != 50:
            raise ValueError("학습용 화면 누락 또는 중복")
        for row in rows:
            if not row["reviewer"]:
                continue
            for k in ("confidence", "element_score", "conflict_score"):
                row[k] = float(row[k]) if row[k] else None
            row.update(utility_policy.route(row))
            reviewed.append(row)
    return reviewed, sources


def train(root=ROOT):
    reviews, sources = history(root)
    attempts = [r for r in reviews if r["retry_status"] != "skip"]
    wrong = [r for r in reviews if r["first"] != r["label"]]
    right = [r for r in reviews if r["first"] == r["label"]]
    changed = [r for r in wrong if r["pre_retry"] != r["first"]]
    errors = [r for r in attempts if r["pre_retry"] != r["label"]]
    correct = [r for r in attempts if r["pre_retry"] == r["label"]]
    fixed = sum(r["predicted"] == r["label"] for r in errors)
    lost = sum(r["predicted"] != r["label"] for r in correct)
    model = {
        "version": 1,
        "sources": sources,
        "risk_sha256": error_predictor.load()[1],
        "reviews": len(reviews),
        "attempts": len(attempts),
        "errors": len(errors),
        "fixed": fixed,
        "lost": lost,
        "retry_seconds": round(statistics.mean(float(r["retry_ms"]) for r in attempts) / 1000, 6),
        # Laplace smoothing keeps the posterior well-defined at both ends.
        "change_wrong": (len(changed) + 1) / (len(wrong) + 2),
        "change_right": (sum(r["pre_retry"] != r["first"] for r in right) + 1) / (len(right) + 2),
        "still_wrong": (sum(r["pre_retry"] != r["label"] for r in changed) + 1) / (len(changed) + 2),
        # A symmetric, weakly conservative prior on changing correctness.
        # Five pseudocases with 10% rate on either side have zero net gain
        # at equal risk and prevent a zero estimated regression probability.
        "fix": (fixed + 0.5) / (len(errors) + 5),
        "loss": (lost + 0.5) / (len(correct) + 5),
    }
    # Reprice candidate questions before observing the retry result. Forecast
    # their probability and *unconditional* extra gain by first-pass stratum.
    # Shrink rare cohorts to the global mean with 16 pseudo-observations.
    cases = [(focus_cost.group(r), focus_cost.incremental(r, model)) for r in reviews]
    profiles = {}
    for group in ("all", "active", "panel", "page"):
        cohort = [q for g, q in cases if group in ("all", g)]
        eligible = [q["retry_gain"] for q in cohort if q["reason"] != "none"]
        weight = 16 if group != "all" else 0
        p, gain = profiles.get("all", (0, 0))
        profiles[group] = [
            (len(eligible) + weight * p) / (len(cohort) + weight),
            (sum(eligible) + weight * gain) / (len(cohort) + weight),
        ]
    return {**model, "profiles": profiles}


if __name__ == "__main__":
    focus_cost.WEIGHTS.write_text(
        json.dumps(train(), indent=2, allow_nan=False, sort_keys=True) + "\n"
    )

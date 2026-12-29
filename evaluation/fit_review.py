"""Rebuild Qwen4 score calibration from five independent historical batches.

Input is restricted to one 4B prediction per historical screenshot. Never fit
from the current evaluation, from 8B predictions, or from repeated runs.
"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "benchmarks"
SOURCES = {"cascade": "cascade", "signals": "cascade", "lazy": "cascade",
           "windowed": "windowed", "mapped": "mapped"}
# Log-spaced bins in residual score, fixed before the prospective comparison.
EDGES = (0.999, 0.9995, 0.9999, 0.99995, 0.99999, 0.999995, 0.999999, 0.9999995, 1.0)
MIN_SUPPORT = 4
PRIOR = 2
MIN_RISK = 0.25


def history():
    rows = []
    for name, strategy in SOURCES.items():
        with (ROOT / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            group = [r for r in csv.DictReader(f) if r["model"] == strategy]
        if [int(r["sample"]) for r in group] != list(range(1, 51)):
            raise ValueError("과거 실험의 입력 순서와 중복을 확인하세요.")
        for r in group:
            score = float(r["confidence"])
            if not 0 <= score <= 1:
                raise ValueError("4B 토큰 점수의 범위를 확인하세요.")
            rows.append((name, r["first"], score, r["first"] != r["label"]))
    return rows


def blocks(rows):
    """Pool adjacent bins until observed error is non-increasing with score."""
    result = []
    for low, high in zip(EDGES, EDGES[1:]):
        values = [bad for _, _, score, bad in rows if low <= score < high]
        if not values:
            continue
        result.append((low, high, len(values), sum(values)))
        while len(result) > 1:
            a, b = result[-2:]
            if a[3] * b[2] > b[3] * a[2]:
                break
            result[-2:] = [(a[0], b[1], a[2] + b[2], a[3] + b[3])]
    return result


def fit(rows):
    limits = {}
    for category in sorted({r[1] for r in rows}):
        own = [r for r in rows if r[1] == category]
        for low, high, count, errors in blocks(own):
            others = [bad for _, label, score, bad in rows
                      if label != category and low <= score < high]
            prior = sum(others) / len(others) if others else 0
            risk = (errors + PRIOR * prior) / (count + PRIOR)
            if count < MIN_SUPPORT or not errors or risk < MIN_RISK:
                break
            limits[category] = high
    return limits


def replay(rows, limits):
    high = [r for r in rows if r[2] >= EDGES[0]]
    selected = [r for r in high if r[2] < limits.get(r[1], EDGES[0])]
    return (len(high), sum(r[3] for r in high), len(selected), sum(r[3] for r in selected))


def snapshot():
    rows = history()
    settings = dict(edges=EDGES, min_support=MIN_SUPPORT, prior=PRIOR, min_risk=MIN_RISK)
    digest = hashlib.sha256(json.dumps([settings, rows], separators=(",", ":")).encode()).hexdigest()
    return {"sha256": digest, "samples": len(rows), "limits": fit(rows)}


if __name__ == "__main__":
    data = history()
    print(snapshot())
    print("high scores, missed errors, extra reviews, detected errors")
    print("refit", replay(data, fit(data)))
    for source in SOURCES:
        limits = fit([r for r in data if r[0] != source])
        print(source, replay([r for r in data if r[0] == source], limits), limits)

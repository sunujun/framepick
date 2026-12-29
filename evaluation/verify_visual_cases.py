"""Recompute the visual benchmark counts, without screenshots, external sites or AI."""

import csv
from collections import Counter
from pathlib import Path

SOURCE = Path(__file__).with_name("visual-cases.csv")
PHASES = ("old", "first", "retest")


def load():
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate pair")
    splits = {}
    for row in rows:
        group = splits.setdefault(row["project"], row["split"])
        if group != row["split"]:
            raise ValueError("project overlap")
        if row["first_version"] != ("1.2" if group == "blind" else "1.1"):
            raise ValueError("unexpected review version")
        for phase in PHASES:
            label = row[f"{phase}_prediction"]
            if label not in ("data", "design", "uncertain", "render"):
                raise ValueError("unknown prediction")
            remaining = row[f"{phase}_remaining"]
            if bool(remaining) != bool(row[f"{phase}_css"]) or (
                remaining and int(remaining) < 0
            ):
                raise ValueError("missing trial or invalid pixel count")
    return rows


def summarize(rows, phase):
    counts = Counter()
    for row in rows:
        truth = row["truth"]
        counts["total"] += 1
        counts["correct"] += row[f"{phase}_prediction"] == truth
        counts["all_match"] += int(row[f"{phase}_all_match"])
        if truth == "data":
            counts["data_with_design"] += int(row[f"{phase}_design_flag"])
        value = row[f"{phase}_remaining"]
        if not value:
            continue
        counts["applied"] += 1
        counts["applied_to_data"] += truth == "data"
        before, after = int(row["pixels"]), int(value)
        counts["fixed"] += after == 0
        counts["partial"] += 0 < after < before
        counts["worse"] += after > before
    return counts


if __name__ == "__main__":
    rows = load()
    print("주요 영역 정답 수 | 기존 → 첫 검증 → 동일 자료 재검사")
    for split in ("holdout", "blind", "development", "real"):
        group = [r for r in rows if r["split"] == split]
        print(
            split,
            " → ".join(
                f"{summarize(group, p)['correct']}/{len(group)}" for p in PHASES
            ),
        )
    for phase in PHASES:
        s = summarize(rows, phase)
        print(
            f"{phase}: 모든 영역 일치 {s['all_match']}/{s['total']} · 데이터 변경에 디자인 표시 {s['data_with_design']}건 · "
            f"CSS 적용 {s['applied']}건 · 차이 해소 {s['fixed']}건 · 일부 감소 {s['partial']}건 · 악화 {s['worse']}건"
        )

"""Recalculate historical counts from de-identified pairs, offline."""

import csv
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
LABELS = {"설정", "편집", "도구", "목록", "대시보드", "랜딩", "상세"}
FOCUS = {
    "calculator": "계산·변환",
    "filter": "필터",
    "navigation": "메뉴 탐색",
    "search": "단일 검색",
    "other": "기타",
}


def labels(value):
    if not value:
        return set()
    parts = value.split("|")
    if len(parts) != len(set(parts)) or not set(parts) <= LABELS:
        raise ValueError(f"잘못된 부가 유형 {value!r}")
    return set(parts)


def load(sample):
    with (HERE / f"{sample}.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if sample == "focused":
        # Expand only the paired setting flags, not the full label sets.
        expanded = []
        for row in rows:
            count = int(row["count"])
            if row["group"] not in FOCUS or not 1 <= count <= 32:
                raise ValueError("유효하지 않은 점검 그룹입니다.")
            flags = {
                k: {"0": "", "1": "설정"}[row[k]] for k in ("gold", "before", "after")
            }
            expanded.extend([dict(flags, group=row["group"])] * count)
        if len(expanded) != 32:
            raise ValueError("추가 점검의 표본 수가 다릅니다.")
        return expanded
    if len(rows) != 50 or any(r["primary_hit"] not in ("0", "1") for r in rows):
        raise ValueError("50건의 비교 기록과 대표 유형 판정을 확인하세요.")
    return rows


@dataclass(frozen=True)
class Counts:
    tp: int
    fp: int
    fn: int

    @property
    def precision(self):
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self):
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self):
        denominator = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / denominator if denominator else None


def score(rows, column, settings_only=False):
    """Micro-average over (screen, secondary label) pairs."""
    tp = fp = fn = 0
    for row in rows:
        truth, predicted = labels(row["gold"]), labels(row[column])
        if settings_only:
            truth &= {"설정"}
            predicted &= {"설정"}
        tp += len(truth & predicted)
        fp += len(predicted - truth)
        fn += len(truth - predicted)
    return Counts(tp, fp, fn)


def exact(rows, column):
    return sum(
        row["primary_hit"] == "1" and labels(row[column]) == labels(row["gold"])
        for row in rows
    )


def mean_ms(rows, column):
    return mean(int(row[column + "_ms"]) for row in rows)


def pct(value):
    return "—" if value is None else f"{value:.1%}"


def describe(label, counts):
    print(
        f"  {label}  {counts.tp}/{counts.fp}/{counts.fn}   "
        f"정밀도 {pct(counts.precision)}   재현율 {pct(counts.recall)}   F1 {pct(counts.f1)}"
    )


def compare(name, title, version):
    rows = load(name)
    print(f"\n{title} · {len(rows)}곳")
    primary = sum(int(row["primary_hit"]) for row in rows)
    print(f"대표 유형 일치 {primary}/50   자동 확정 전체 일치 {exact(rows, 'auto')}/50")
    for col, tag in (("before", "v5"), ("after", version)):
        print(
            f"{tag}   대표+후보 전체 일치 {exact(rows, col)}/50   평균 분류 {mean_ms(rows, col):,.2f} ms"
        )
        describe("부가 후보", score(rows, col))
        describe("설정 후보", score(rows, col, True))

    if name == "replay":
        for group, heading in (("calculator", "계산기"), ("word_search", "단어 검색")):
            subset = [r for r in rows if r["group"] == group]
            a, b = (score(subset, key, True) for key in ("before", "after"))
            print(f"{heading} {len(subset)}곳의 설정 오탐   {a.fp} → {b.fp}")
        print("같은 표본의 중간 비교 · v6.1 미채택")
        for col, tag in (("v6", "v6"), ("v6_1", "v6.1")):
            describe(tag + " 설정 후보", score(rows, col, True))


def main():
    print("세 숫자는 순서대로 정답(TP) / 오탐(FP) / 누락(FN)입니다.")
    compare("initial", "첫 평가", "v6")
    compare("replay", "두 번째 표본 재평가", "v6.2")
    rows = load("focused")
    print("\n별도 점검 · 32장 · 설정 후보만 비교")
    for col, tag in (("before", "v6"), ("after", "v6.2")):
        describe(tag, score(rows, col, True))
    for group, heading in FOCUS.items():
        subset = [r for r in rows if r["group"] == group]
        a, b = (score(subset, key, True) for key in ("before", "after"))
        print(
            f"  {heading} {len(subset)}장   오탐 {a.fp} → {b.fp}   누락 {a.fn} → {b.fn}"
        )


if __name__ == "__main__":
    main()

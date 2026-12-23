"""Recalculate historical counts from de-identified pairs, offline."""

import csv
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
LABELS = {
    "설정",
    "편집",
    "도구",
    "목록",
    "대시보드",
    "랜딩",
    "상세",
    "로그인",
    "기타",
    "캘린더",
}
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


# The later models may change the primary label, including during a rerun.
# Keep every version in the same row so regressions and syntax can be checked.
VERSIONS = {"v62": "v6.2", "v7": "v7", "v71": "v7.1", "v8": "v8", "v81": "v8.1 재실행"}
SERIES = {
    "relations": ("영역 관계 · 첫 평가 및 동일 화면 재실행", 50, ("v62", "v8", "v81")),
    "relations_holdout": ("영역 관계 · 보류 표본", 34, ("v62", "v8")),
    "relations_probe": ("영역 관계 · 조작 중심 별도 표본", 41, ("v62", "v8")),
    "choices": ("선택지 묶음 · 첫 평가", 50, ("v62", "v7")),
}


def read_rows(name, expected):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != expected:
        raise ValueError(f"{name}의 표본 수가 {expected}개와 다릅니다.")
    return rows


def split_labels(cell):
    primary, _, secondary = cell.partition("|")
    if not primary or len(labels(cell)) > 3:
        raise ValueError(f"잘못된 유형 조합 {cell!r}")
    return primary, secondary


def predictions(rows, version):
    """Return secondary labels separately from the primary decision."""
    result = []
    for row in rows:
        truth, gold = split_labels(row["gold"])
        primary, candidate = split_labels(row[version])
        auto = row[version + "_auto"]
        auto_labels = labels(auto)
        if primary in auto_labels or len(auto_labels) > 2:
            raise ValueError("자동 확정한 부가 유형을 확인하세요.")
        result.append(
            {
                "primary_hit": str(int(primary == truth)),
                "gold": gold,
                "pred": candidate,
                "auto": auto,
            }
        )
    return result


def paired_tasks(rows, versions):
    # Omitted predictions must not become negative votes. "0" is an answer.
    keys = [v + "_task" for v in versions]
    both = [r for r in rows if all(r[k] != "" for k in keys)]
    return len(both), [sum(int(r[k]) for r in both) for k in keys]


def timing(rows, version):
    times = sorted(int(r[version + "_ms"]) for r in rows)
    qwen = sum(int(r[version + "_qwen"]) for r in rows)
    return qwen, mean(times), median(times), times[ceil(0.9 * len(times)) - 1]


def qwen_savings(rows):
    """Attribute the paired time difference to screens, not to individual calls."""
    skipped = [r for r in rows if r["v62_qwen"] == "1" and r["v8_qwen"] == "0"]

    def savings(group):
        return sum(int(r["v62_ms"]) - int(r["v8_ms"]) for r in group)

    return len(skipped), savings(skipped), savings(rows)


def recent(name):
    title, n, versions = SERIES[name]
    rows = read_rows(name, n)
    print(f"\n{title} · {n}곳")
    for version in versions:
        results = predictions(rows, version)
        primary = sum(int(r["primary_hit"]) for r in results)
        qwen, avg, mid, p90 = timing(rows, version)
        print(
            f"{VERSIONS[version]}   대표 {primary}/{n}   대표+후보 {exact(results, 'pred')}/{n}"
            f"   대표+자동 {exact(results, 'auto')}/{n}"
        )
        print(
            f"  Qwen {qwen}회   평균 {avg:,.2f} ms   중앙값 {mid:,} ms   P90 {p90:,} ms"
        )
        describe("부가 후보", score(results, "pred"))
        describe("설정 후보", score(results, "pred", True))
        describe("설정 자동 확정", score(results, "auto", True))

    if name == "choices":
        print(f"선택 묶음이 있는 화면 {sum(int(r['groups']) for r in rows)}곳")
        return
    common, counts = paired_tasks(rows, versions)
    print(
        "조작 목적 · 공통 응답",
        "  ".join(
            f"{VERSIONS[v]} {hits}/{common}" for v, hits in zip(versions, counts)
        ),
    )
    if name == "relations":
        old = timing(rows, "v62")[1]
        new = timing(rows, "v8")[1]
        print(f"첫 평가 평균 시간 변화 {new - old:+,.2f} ms ({new / old - 1:+.1%})")
        count, saved, total = qwen_savings(rows)
        print(
            f"Qwen 호출을 생략한 {count}곳의 시간 단축 합계 "
            f"{saved:,} / {total:,} ms ({pct(saved / total if total else None)})"
        )
        retained = sum(int(r["retained"]) for r in rows)
        print(f"v8.1에서 재검토를 복구한 화면 {retained}곳")
        for rater in ("a", "b"):
            totals = sum(int(r[rater + "_setting"]) for r in rows)
            hits = [
                sum(
                    int(r[rater + "_setting"])
                    for r in rows
                    if "설정" in labels(split_labels(r[v])[1])
                )
                for v in ("v62", "v8")
            ]
            print(
                f"판독 {rater.upper()} 기준 설정 검출   v6.2 {hits[0]}/{totals}   v8 {hits[1]}/{totals}"
            )


def choice_probe():
    rows = read_rows("choice_probe", 65)
    grouped = [r for r in rows if r["groups"] == "1"]
    print("\n선택지 묶음 · 별도 65곳 · Qwen 제외")
    for version in ("v62", "v7", "v71"):
        times = [float(r[version + "_ms"]) for r in rows]
        describe(
            VERSIONS[version] + f" 평균 {mean(times):,.2f} ms",
            binary_settings(rows, version),
        )
    print(f"묶음이 있는 {len(grouped)}곳 · 같은 v7에서 묶음 정보 유무만 비교")
    for version, title in (("stripped", "제거"), ("v7", "유지")):
        describe(title, binary_settings(grouped, version))


def binary_settings(rows, version):
    flags = {"0": "", "1": "설정"}
    return score(
        [{"gold": flags[r["gold"]], "pred": flags[r[version]]} for r in rows],
        "pred",
    )


def main():
    print("세 숫자는 순서대로 정답(TP) / 오탐(FP) / 누락(FN)입니다.")
    for name in SERIES:
        recent(name)
    choice_probe()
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

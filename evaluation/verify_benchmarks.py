"""Recompute the four independent, anonymized screenshot benchmarks offline."""

import csv
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent / "benchmarks"
MODELS = {
    "models": ("qwen4", "gemma4", "intern2", "qwen8"),
    "cascade": ("qwen4", "qwen8", "cascade"),
    "signals": ("cascade", "consensus"),
    "lazy": ("cascade", "lazy", "queued"),
}
LABELS = set("로그인 랜딩 목록 상세 대시보드 편집 도구 캘린더 설정 기타".split())
BASE = "sample model label predicted correct ms peak_mib".split()
ROUTE = "first confidence reviewed first_ms review_ms".split()
VOTES = "classifier siglip classifier_gap siglip_gap signal_ms".split()
SIGNALS = VOTES + ["effective_threshold"]
SWITCH = "switch_ms load4_ms load8_ms unload_ms wait_ms peak4_mib peak8_mib".split()
BATCH = ["prepare_ms", "batch_wall_ms"]
EXTRA = {"models": [], "cascade": ROUTE, "signals": ROUTE + SIGNALS,
         "lazy": ROUTE + SWITCH + BATCH}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(s):
    check(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s), "잘못된 측정값")
    value = float(s)
    check(math.isfinite(value), "측정 범위 초과")
    return value


def read(name):
    with (ROOT / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == BASE + EXTRA[name], "열 이름이나 순서가 다릅니다")
        return list(reader)


def threshold(row):
    """Rebuild the historic policy from the two archived votes."""
    score = row["confidence"]
    if not 0.95 <= score < 0.9999:
        check(not any(row[k] is not None for k in VOTES), "불필요한 보조 판정")
        return 0.999
    check(all(row[k] is not None for k in VOTES) and row["signal_ms"] > 0, "보조 판정 누락")
    a, b, first = row["classifier"], row["siglip"], row["first"]
    if a == b:
        return 0.95 if a == first else 0.9999
    if (a == first and row["classifier_gap"] >= 0.05) or (
        b == first and row["siglip_gap"] >= 0.5
    ):
        return 0.98
    return 0.999


def parse(raw, name):
    model = raw["model"]
    route = model in ("cascade", "consensus", "lazy", "queued")
    active = set(BASE)
    if route:
        active.update(ROUTE)
    if model == "consensus":
        active.update(SIGNALS)
    if model in ("lazy", "queued"):
        active.update(SWITCH)
    if name == "lazy" and raw["sample"] == "1":
        active.update(BATCH)
    check(set(raw) == set(BASE + EXTRA[name]), "행의 열 수가 다릅니다")
    check(all(v == "" for k, v in raw.items() if k not in active), "해당하지 않는 값")
    check(raw["label"] in LABELS and raw["predicted"] in LABELS, "유형 오류")
    check(raw["correct"] == str(int(raw["label"] == raw["predicted"])), "정답 여부 오류")
    row = {}
    for k in active:
        value = raw[k]
        if k in ("label", "predicted", "first", "classifier", "siglip"):
            check(value in LABELS or (k in VOTES and value == ""), "허용되지 않은 유형")
            row[k] = value or None
        elif k == "reviewed":
            check(value in ("True", "False"), "재검토 표시 누락")
            row[k] = value == "True"
        elif k not in ("sample", "model", "correct"):
            optional = k in VOTES or k in ("review_ms", "peak8_mib")
            row[k] = None if optional and value == "" else number(value)
    check(row["ms"] > 0 and row["peak_mib"] > 0, "시간 또는 메모리 누락")
    if route:
        check(0 <= row["confidence"] <= 1, "점수 범위 오류")
        limit = threshold(row) if model == "consensus" else 0.999
        check(row.get("effective_threshold", limit) == limit, "적용 기준 오류")
        review = row["reviewed"]
        check(review == (row["confidence"] < limit), "재검토 기준 불일치")
        check(review == (row["review_ms"] is not None), "재검토 시간 오류")
        check(review or row["first"] == row["predicted"], "재검토 없이 판정 변경")
        cost = sum(row.get(k) or 0 for k in ("first_ms", "review_ms", "signal_ms", "switch_ms"))
        check(row["ms"] + 0.05 >= cost, "처리 시간 합계 오류")
    return row


def check_switches(rows, immediate):
    reviews = [i for i, r in enumerate(rows) if r["reviewed"]]
    for i, row in enumerate(rows):
        review = row["reviewed"]
        reload4 = immediate and i > 0 and rows[i - 1]["reviewed"]
        load8 = review and (immediate or i == reviews[0])
        unload = review and (immediate or i in (reviews[0], reviews[-1]))
        check((row["load4_ms"] > 0) == reload4, "4B 재시작 오류")
        check((row["load8_ms"] > 0) == load8, "8B 시작 오류")
        check((row["unload_ms"] > 0) == unload, "종료 시간 오류")
        check((row["wait_ms"] > 0) == (review and not immediate), "대기 시간 오류")
        total = row["load4_ms"] + row["load8_ms"] + row["unload_ms"]
        check(abs(total - row["switch_ms"]) < 0.02, "교체 시간 합계 오류")
        check(row["peak4_mib"] > 0 and review == bool(row["peak8_mib"]), "모델별 메모리 오류")
        check(max(row["peak4_mib"], row["peak8_mib"] or 0) == row["peak_mib"], "최대 메모리 오류")


def paired(name, raw):
    groups = {m: {} for m in MODELS[name]}
    for r in raw:
        model, index = r["model"], r["sample"]
        check(model in groups, "알 수 없는 방식")
        check(index not in groups[model], "중복 표본")
        groups[model][index] = parse(r, name)
    indices = [str(i) for i in range(1, 51)]
    check(all(set(g) == set(indices) for g in groups.values()), "표본 수 또는 순번 오류")
    groups = {m: [g[i] for i in indices] for m, g in groups.items()}
    for rows in zip(*groups.values()):
        check(len({r["label"] for r in rows}) == 1, "방식별 기준 유형 불일치")
        if name == "cascade":
            four, eight, mixed = rows
            check(mixed["first"] == four["predicted"], "4B 판정 불일치")
            if mixed["reviewed"]:
                check(mixed["predicted"] == eight["predicted"], "8B 판정 불일치")
        if name in ("signals", "lazy"):
            for k in ("first", "confidence", "reviewed", "predicted"):
                check(len({r[k] for r in rows}) == 1, f"실험에서 관측한 일치 조건 위반: {k}")
    if name == "lazy":
        check_switches(groups["lazy"], True)
        check_switches(groups["queued"], False)
        for rows in groups.values():
            active = sum(r["ms"] for r in rows)
            check(rows[0]["batch_wall_ms"] >= rows[0]["prepare_ms"] + active, "전체 시간 오류")
    return groups


def summarize(rows):
    actual = Counter(r["label"] for r in rows)
    guesses = Counter(r["predicted"] for r in rows)
    correct = Counter(r["label"] for r in rows if r["label"] == r["predicted"])
    times = sorted(r["ms"] for r in rows)
    stats = dict(
        correct=sum(correct.values()),
        accuracy=100 * sum(correct.values()) / len(rows),
        macro_f1=mean(200 * correct[k] / (actual[k] + guesses[k]) for k in actual),
        mean_ms=mean(times), median_ms=median(times), p90_ms=times[math.ceil(len(times) * 0.9) - 1],
        peak_mib=max(r["peak_mib"] for r in rows),
    )
    if "first" in rows[0]:
        reviews = [r for r in rows if r["reviewed"]]
        errors = [r for r in rows if r["first"] != r["label"]]
        stats.update(
            first_correct=len(rows) - len(errors),
            reviewed=len(reviews), routed_errors=sum(r["reviewed"] for r in errors),
            fixed=sum(r["predicted"] == r["label"] for r in errors),
            regressed=sum(r["first"] == r["label"] != r["predicted"] for r in reviews),
        )
    if "signal_ms" in rows[0]:
        calls = [r["signal_ms"] for r in rows if r["signal_ms"] is not None]
        stats.update(signal_count=len(calls), signal_mean_ms=mean(calls),
                     threshold_changes=sum(r["effective_threshold"] != 0.999 for r in rows))
    if "prepare_ms" in rows[0]:
        stats.update({k: rows[0][k] for k in BATCH})
    if "wait_ms" in rows[0]:
        waits = [r["wait_ms"] for r in reviews]
        stats.update(
            switch_total_ms=sum(r["switch_ms"] for r in rows),
            load8_count=sum(r["load8_ms"] > 0 for r in rows),
            reload4_count=sum(r["load4_ms"] > 0 for r in rows),
            wait_mean_ms=mean(waits) if waits else None, wait_max_ms=max(waits, default=None),
        )
    return stats


def calculate():
    return {name: {m: summarize(rows) for m, rows in paired(name, read(name)).items()}
            for name in MODELS}


def main():
    results = calculate()
    for name, group in results.items():
        print(f"\n{name} · 정답, 일치율, Macro F1, 평균/중앙값/P90(초), 최대 메모리(GiB)")
        for model, r in group.items():
            print(f"{model:10} {r['correct']}/50  {r['accuracy']:.0f}%  {r['macro_f1']:.1f}%  "
                  f"{r['mean_ms']/1000:.2f} / {r['median_ms']/1000:.2f} / {r['p90_ms']/1000:.2f}  "
                  f"{r['peak_mib']/1024:.2f}")
            if "reviewed" in r:
                print("  첫 정답 {first_correct}장 · 재검토 {reviewed}장 중 첫 오답 {routed_errors}장"
                      " · 오답→정답 {fixed}장 · 정답→오답 {regressed}장".format(**r))
            if "signal_count" in r:
                print("  보조 판정 {signal_count}장 · 기준 변경 {threshold_changes}장"
                      " · 평균 {signal_mean_ms:.2f}ms".format(**r))
            if "batch_wall_ms" in r:
                print(f"  초기 준비 포함 전체 {r['batch_wall_ms']/1000:.2f}초")
            if "load8_count" in r:
                print(f"  8B 시작 {r['load8_count']}회 · 4B 재시작 {r['reload4_count']}회"
                      f" · 교체 합계 {r['switch_total_ms']/1000:.2f}초")
            if r.get("wait_max_ms"):
                print(f"  재검토 대기 평균 {r['wait_mean_ms']/1000:.2f}초"
                      f" · 최대 {r['wait_max_ms']/1000:.2f}초")
    lazy = results["lazy"]
    reduction = 1 - lazy["queued"]["peak_mib"] / lazy["cascade"]["peak_mib"]
    print(f"\n동시 로드 대비 일괄 재검토 최대 메모리 감소 {reduction:.1%}")


if __name__ == "__main__":
    main()

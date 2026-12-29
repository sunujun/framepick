"""Recompute focus, ownership and layer comparisons from anonymized rows, with no ML libraries."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

ARCHIVE = Path(__file__).with_name("benchmarks") / "focus.csv"
MODES = ("utility", "focus")
ORIGIN_MODES = ("focus", "origin")
LAYER_MODES = ("origin", "layers")
PURPOSE_MODES = ("layers", "purpose")
STRUCTURE_MODES = ("purpose", "structure")
JOINT_MODES = ("structure", "joint")
TRANSITION_MODES = ("joint", "transition")
MOTION_MODES = ("transition", "motion")
LOCALITY_MODES = ("motion", "locality")
RESULTS_MODES = ('stable', 'results')
STABLE_MODES = ('veto', 'stable')
VETO_MODES = ('contest', 'veto')
CONTEST_MODES = ('locality', 'contest')
COMPARISONS = {pair[0]: pair for pair in (
    MODES, ORIGIN_MODES, LAYER_MODES, PURPOSE_MODES, STRUCTURE_MODES, JOINT_MODES, TRANSITION_MODES, MOTION_MODES, LOCALITY_MODES, CONTEST_MODES, VETO_MODES, STABLE_MODES, RESULTS_MODES
)}
GUARDED_MODES = frozenset(pair[1] for pair in COMPARISONS.values())
VERDICT_MODES = frozenset(JOINT_MODES + TRANSITION_MODES + MOTION_MODES + LOCALITY_MODES + CONTEST_MODES + VETO_MODES + STABLE_MODES + RESULTS_MODES)
BOOL = """reviewed modal_reference banner_reference is_banner modal_active
    interior_used""".split()
NUM = """ms first_ms review_ms switch_ms wait_ms retry_ms peak_mib peak_rss_mib
    expected_seconds expected_gain error_risk marginal_seconds marginal_gain retry_probability
    question_gain question_seconds""".split()
TEXT = """sample model label predicted first reviewer search_reference search_state
    search_task banner_signal banner_position overlay8 route_kind guard_action pre_guard
    pre_retry retry_reason retry_status retry_evidence question_candidate review_view""".split()
FIELDS = TEXT + BOOL + NUM + ["batch_wall_ms"]


def check(test, message):
    if not test:
        raise ValueError(message)


def read(path=ARCHIVE):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        check(data.fieldnames in (FIELDS, FIELDS + ["prior_verdict"],
                                   FIELDS + ["prior_verdict", "before_transition"]), "잘못된 열")
        rows = []
        for r in data:
            for key in BOOL:
                check(r[key] in ("True", "False"), key)
                r[key] = r[key] == "True"
            for key in NUM:
                r[key] = float(r[key])
            r["batch_wall_ms"] = float(r["batch_wall_ms"]) if r["batch_wall_ms"] else None
            rows.append(r)
    return rows


def ok(row):
    return row["label"] == row["predicted"]


def validate(rows):
    check(len(rows) == 100, "50장씩 두 번 필요합니다.")
    modes = COMPARISONS.get(rows[0]["model"])
    check(modes is not None, "잘못된 비교 방식")
    for i, r in enumerate(rows):
        check(r["model"] == modes[i // 50] and r["sample"] == f"{1+i%50:03d}", "방식 또는 입력 순서 오류")
        check(all(math.isfinite(r[k]) and (r[k] >= 0 or k.endswith("gain")) for k in NUM), "잘못된 수치")
        check(r["ms"] > 0 and r["peak_mib"] > 0 and r["peak_rss_mib"] > 0, "측정 누락")
        check(r["expected_seconds"] > 0 and 0 <= r["error_risk"] <= 1, "오류 가능성 또는 시간 오류")
        check(bool(r["first"] and r["label"] and r["predicted"]), "판정 누락")
        check(r["reviewed"] == bool(r["reviewer"]) == (r["review_ms"] > 0), "재검토 오류")
        # Only a temporal arm can revise an unreviewed first answer.
        before = r["predicted"]
        if modes in (TRANSITION_MODES, MOTION_MODES, LOCALITY_MODES, CONTEST_MODES, VETO_MODES, STABLE_MODES, RESULTS_MODES):
            before = r.get("before_transition")
            check(bool(before) and (r["model"] in MOTION_MODES + LOCALITY_MODES + CONTEST_MODES + VETO_MODES + STABLE_MODES + RESULTS_MODES or before == r["predicted"]),
                  "화면 전환 분석 전 판정 오류")
        else:
            check("before_transition" not in r, "비교 방식과 열 불일치")
        check(r["reviewed"] or (r["first"] == before and not r["wait_ms"]), "재검토 생략 오류")
        check(r["retry_status"] in ("skip", "changed", "kept"), "재질문 실패")
        check((r["retry_status"] == "skip") == (r["retry_ms"] == 0) == (r["retry_reason"] == "none"), "재질문 비용 오류")
        after_retry = r.get("prior_verdict") if r["model"] in VERDICT_MODES else r["predicted"]
        check(bool(after_retry) and r.get("prior_verdict", after_retry) == after_retry,
              "최종 조정 전 유형 오류")
        check((r["retry_status"] == "changed") == (after_retry != r["pre_retry"]), "재질문 결과 오류")
        check(r["review_ms"] >= r["retry_ms"], "질문 시간 오류")
        check(r["search_reference"] in ("active", "absent", "inline"), "검색 기준 오류")
        check(not (r["modal_reference"] and r["banner_reference"]), "전면 창과 배너 기준 중복")
        check(r["search_reference"] != "active" or r["modal_reference"], "검색창 상태 오류")
        check(r["interior_used"] == (r["review_view"] == "interior"), "영역 기록 오류")
        if r["interior_used"]:
            check(r["model"] in GUARDED_MODES and r["reviewed"] and not r["retry_ms"]
                  and not r["marginal_seconds"] and not r["retry_probability"], "내부 분석 중복")
        if r["model"] in GUARDED_MODES:
            check(0 <= r["retry_probability"] <= 1 and r["marginal_seconds"] < r["expected_seconds"], "기대 시간 오류")
            check(bool(r["guard_action"]) and bool(r["pre_guard"]), "판정 변경 근거 누락")
            if r["retry_ms"]:
                check(r["question_gain"] >= .02 * r["question_seconds"] > 0, "추가 질문 기준 위반")
        check((i % 50 == 0) == (r["batch_wall_ms"] is not None), "전체 시간 기록 오류")
        if i % 50 == 0:
            check(math.isfinite(r["batch_wall_ms"]) and r["batch_wall_ms"] > 0, "전체 시간 오류")
        if i >= 50:
            check(all(r[k] == rows[i-50][k] for k in (
                "label","modal_reference","search_reference","banner_reference")), "기준 불일치")


def p90(values):
    return sorted(values)[math.ceil(.9 * len(values)) - 1]


def stats(rows, shared, matched):
    reviews = [x for x in rows if x["reviewed"]]
    waits = [x["wait_ms"] for x in reviews]
    service = [x["ms"] for x in rows]
    first_bad = [x for x in rows if x["first"] != x["label"]]
    retried = [x for x in rows if x["retry_ms"]]
    s = {
        "accuracy": 100 * sum(map(ok, rows)) / len(rows),
        "correct": sum(map(ok, rows)),
        "mean_ms": statistics.mean(service),
        "p90_ms": p90(service),
        "reviewed": len(reviews),
        "wait_mean_ms": statistics.mean(waits),
        "wait_p90_ms": p90(waits),
        "wait_max_ms": max(waits),
        "shared_review_wait_mean_ms": statistics.mean(x["wait_ms"] for x in reviews if x["sample"] in shared),
        "all_ready_mean_ms": statistics.mean(x["ms"] + x["wait_ms"] for x in rows),
        "reviewed_elapsed_mean_ms": statistics.mean(x["ms"] + x["wait_ms"] for x in reviews),
        "peak_mib": max(x["peak_mib"] for x in rows),
        "peak_rss_mib": max(x["peak_rss_mib"] for x in rows),
        "batch_wall_ms": rows[0]["batch_wall_ms"],
        "first_errors": len(first_bad),
        "missed": sum(not x["reviewed"] for x in first_bad),
        "regressed": sum(not ok(x) and x["first"] == x["label"] for x in reviews),
        "fixed": sum(ok(x) and x["reviewed"] for x in first_bad),
        "retry_count": len(retried),
        "retry_fixed": sum(x["pre_retry"] != x["label"] == x.get("prior_verdict", x["predicted"]) for x in retried),
        "retry_lost": sum(x["pre_retry"] == x["label"] != x.get("prior_verdict", x["predicted"]) for x in retried),
        "retry_total_ms": round(sum(x["retry_ms"] for x in retried), 2),
        "total_8b_requests": len(reviews) + len(retried),
        "review_service_total_ms": sum(x["review_ms"] for x in reviews),
        "matched_ocr_correct": sum(ok(x) and x["sample"] in matched for x in rows),
        "scan_unavailable": sum(x["banner_signal"] == "unavailable" for x in rows),
        "interior_correct": sum(x["interior_used"] and ok(x) for x in rows),
        "interior_n": sum(x["interior_used"] for x in rows),
        "cost_mae_seconds": statistics.mean(abs(x["expected_seconds"] - (x["review_ms"] + x["switch_ms"])/1000) for x in reviews),
        "expected_service_seconds": sum(x["expected_seconds"] for x in reviews),
        "observed_service_seconds": sum(x["review_ms"] + x["switch_ms"] for x in reviews)/1000,
    }
    if rows[0]["model"] in MOTION_MODES + LOCALITY_MODES + CONTEST_MODES + VETO_MODES + STABLE_MODES + RESULTS_MODES:
        # "fixed" and "regressed" in the application refer to 8B-reviewed
        # rows. A paired visual correction can also bypass 8B entirely.
        s["direct_fixed"] = sum(ok(x) and not x["reviewed"] for x in first_bad)
        s["direct_regressed"] = sum(not ok(x) and x["first"] == x["label"] and not x["reviewed"] for x in rows)
        s["all_fixed"] = s["fixed"] + s["direct_fixed"]
        s["all_regressed"] = s["regressed"] + s["direct_regressed"]
    if rows[0]["model"] == "utility" or rows[0]["model"] in GUARDED_MODES:
        def resolved(x):
            if x["search_state"] == "active" and x["retry_status"] == "changed":
                return {"목록": "results", "기타": "query"}.get(x.get("prior_verdict", x["predicted"]), x["search_task"])
            return x["search_task"]
        for task in ("query", "results"):
            s["final_search_" + task + "_count"] = sum(resolved(x)==task for x in rows)
    for name in ("search", "banner", "modal"):
        def truth(x):
            return x["search_reference"] == "active" if name == "search" else x[name+"_reference"]
        def detected(x):
            return x["search_state"] == "active" if name == "search" else x["is_banner" if name == "banner" else "modal_active"]
        pos = sum(map(truth, rows))
        tp = sum(truth(x) and detected(x) for x in rows)
        fp = sum(not truth(x) and detected(x) for x in rows)
        check(pos > 0, "양성 사례 없음")
        s.update({name+"_"+k:v for k,v in dict(reference_n=pos, true_positive=tp, false_positive=fp,
             recall_pct=100*tp/pos, precision_pct=100*tp/max(1,tp+fp),
             matched_positive=sum(truth(x) and x["sample"] in matched for x in rows),
             matched_hits=sum(truth(x) and detected(x) and x["sample"] in matched for x in rows),
             task_correct=sum(truth(x) and ok(x) for x in rows)).items()})
    for label, name in (("설정","settings"),("목록","list"),("랜딩","landing"),("기타","other"),("상세","detail")):
        s["class_"+name+"_n"] = sum(x["label"] == label for x in rows)
        s["class_"+name+"_correct"] = sum(x["label"] == label and ok(x) for x in rows)
    return s


def summarize(rows):
    validate(rows)
    a, b = rows[:50], rows[50:]
    pairs = list(zip(a,b))
    shared = {x["sample"] for x,y in pairs if x["reviewed"] and y["reviewed"]}
    matched = {x["sample"] for x,y in pairs if "unavailable" not in (x["banner_signal"], y["banner_signal"])
               and (x["banner_signal"], x["banner_position"]) == (y["banner_signal"], y["banner_position"])}
    better = sum(not ok(x) and ok(y) for x,y in pairs)
    worse = sum(ok(x) and not ok(y) for x,y in pairs)
    discordant = better + worse
    p = min(1., 2*sum(math.comb(discordant,i) for i in range(min(better,worse)+1))/2**discordant)
    changes = dict(shared_reviews=len(shared), matched_ocr_n=len(matched), better=better, worse=worse,
        paired_exact_p=p, first_changed=sum(x["first"]!=y["first"] for x,y in pairs),
        new_reviews=sum(y["reviewed"] and not x["reviewed"] for x,y in pairs),
        skipped_reviews=sum(x["reviewed"] and not y["reviewed"] for x,y in pairs),
        saved_but_lost=sum(x["reviewed"] and not y["reviewed"] and ok(x) and not ok(y) for x,y in pairs))
    modes = (a[0]["model"],b[0]["model"])
    results = {key:stats(group, shared, matched) for key,group in zip(modes, (a,b))}
    for k,prev in results[modes[0]].items():
        changes["delta_"+k] = results[modes[1]][k] - prev
    return {**results, "paired":changes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="익명화된 Framepick 재검토 비교 100행 검산")
    local = Path(__file__).with_name("focus.csv")
    parser.add_argument("csv_path", nargs="?", type=Path, default=local if local.is_file() else ARCHIVE)
    args = parser.parse_args()
    print(json.dumps(summarize(read(args.csv_path)), ensure_ascii=False, indent=2))

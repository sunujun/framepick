"""Replay both temporal decision policies from the anonymous benchmark.

Only the standard library and existing benchmark readers are required. The
stored model scores are observations. This verifies the decisions made from
them and the resulting counts, without regenerating pixels or model outputs.
"""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_focus as bench, verify_joint as joint, verify_transition as prior
except ImportError:
    import verify_focus as bench
    import verify_joint as joint
    import verify_transition as prior

ARCHIVE = bench.ARCHIVE.with_name("motion.csv")
DECISIONS = ARCHIVE.with_name("motion_decisions.json")
MODES = bench.MOTION_MODES
EVENTS = ("open", "stay", "close", "banner", "control")
THRESHOLD = {"transition": .55, "motion": .666667}
check = bench.check

FLAGS = ("gate_override", "opened_by_change", "transition_state_changed",
         "transition_banner_changed", "search_corroborated", "image_identical")
COUNTERS = """paired_frames transition_ms change_ms_max gate_scored gate_retained gate_overrides
    gate_corrected gate_harmed gate_conflicts initial_surface_correct after_gate_correct
    transition_fixes transition_losses opened_by_change change_open_tp change_open_fp
    foreground_correct passive_changed_fp passive_static_fp""".split()


def _event(trace):
    scores = [trace["motion_" + kind] for kind in EVENTS]
    check(all(joint.probability(v) and round(v, 7) == v for v in scores)
          and abs(math.fsum(scores) - 1.) <= 1e-6, "전후 변화 점수 오류")
    # The exported event is the first maximum of the rounded scores.
    kind = EVENTS[scores.index(max(scores))]
    check(trace["motion_kind"] == kind, "변화 유형과 점수 불일치")
    return kind


def _candidate(p, incumbent, event, locked):
    raw = max(prior.SURFACES, key=p.get)
    if not event or locked:
        return raw
    if event == "open" and incumbent != "search":
        return "search"
    if event == "close" and incumbent == "search":
        return max(("page", "banner", "modal"), key=p.get)
    if event == "banner" and incumbent == "page":
        return "banner"
    return raw


def _decision(row, trace, mode, event, *, candidate=_candidate):
    """Check the two independent paths, including the blocked search case."""
    keep = prior.surface(trace["prior_state"], trace["prior_banner"])
    p = trace["proposal_scores"]
    check(isinstance(p, dict) and set(p) == set(prior.SURFACES)
          and all(joint.probability(v) for v in p.values())
          and math.isclose(math.fsum(p.values()), 1., abs_tol=1e-7), "상태 후보 점수 오류")
    locked = row["retry_status"] == "changed"
    rival = candidate(p, keep, event, locked)
    check(trace["gate_candidate"] == rival, "변경 후보 오류")
    score = trace["gate_score"]
    check((score is not None) == (not locked and rival != keep)
          and (score is None or joint.probability(score)), "변경 점수 적용 조건 오류")
    supported = trace["search_corroborated"]
    # Failed primary/reviewer rows are excluded by the benchmark contract.
    eligible = bool(row["first"] and not locked)
    approve = eligible and score is not None and score >= THRESHOLD[mode]
    if mode == "motion" and rival == "search":
        approve = approve and supported
    check(trace["gate_override"] == approve, "점수와 변경 승인 기록 불일치")
    after = rival if approve else keep
    check(trace["surface_after_gate"] == after, "후보 선택 결과 오류")
    if mode == "motion":
        # Here the event promotes a rival *before* scoring it. A motion-only
        # override cannot bypass the gate or independent search corroboration.
        opened = approve and after == "search" and event in ("open", "stay")
    else:
        # The earlier policy has a distinct post-gate search promotion.
        opened = (eligible and after != "search" and trace["change_ratio"] > 0
                  and trace["open_score"] >= .84 and supported)
    check(trace["opened_by_change"] == opened, "화면 변화에 따른 검색창 판정 오류")
    return keep, rival, after, opened


def _verify_row(row, info, mode, trace, stats, *, decision=_decision):
    check(all(type(trace[k]) is bool for k in FLAGS), "변경 플래그 형식 오류")
    check(trace["change_status"] == "paired"
          and trace["before_transition"] == row["before_transition"], "조작 전 화면 또는 기존 답 오류")
    check(all(joint.probability(trace[k]) for k in ("change_ratio", "open_score")), "변화 관측값 오류")
    elapsed = trace["change_ms"]
    check(type(elapsed) in (int, float) and math.isfinite(elapsed)
          and 0 <= elapsed <= row["ms"], "화면 비교 시간 오류")
    check(not trace["image_identical"] or trace["change_ratio"] == 0, "동일 화면의 변화량 오류")

    condition = info["condition"]
    event = None if mode == "transition" else _event(trace)
    keep, rival, after, opened = decision(row, trace, mode, event)
    truth = prior.surface(info["truth"], row["banner_reference"])
    current = info[mode]["state"]
    final = prior.surface(current, row["is_banner"])
    check(final == ("search" if opened else after), "최종 전면 상태 오류")
    check((current == "search") == (row["search_state"] == "active")
          and row["modal_active"] == (current in ("search", "modal")), "활성 창 표시 불일치")
    check(trace["transition_state_changed"] == (trace["prior_state"] != current)
          and trace["transition_banner_changed"] == (trace["prior_banner"] != row["is_banner"]),
          "상태 변경 이력 오류")
    if keep == final or {keep, final} == {"banner", "page"}:
        check(trace["prior_state"] == current, "본문과 배너를 구분할 때 입력란 상태가 변경됨")
    before = row["before_transition"]
    if row["predicted"] != before:
        check(row["retry_status"] != "changed" and (row["reviewed"] or opened)
              and trace["transition_state_changed"], "근거 없는 유형 변경")

    scored = trace["gate_score"] is not None
    approved = trace["gate_override"]
    stats["gate_scored"] += scored
    stats["gate_conflicts"] += rival != keep
    stats["gate_retained"] += scored and not approved
    stats["gate_overrides"] += approved
    stats["gate_corrected"] += keep != truth == after
    stats["gate_harmed"] += keep == truth != after
    stats["initial_surface_correct"] += truth == keep
    stats["after_gate_correct"] += truth == after
    stats["foreground_correct"] += truth == final
    stats["transition_fixes"] += before != row["label"] == row["predicted"]
    stats["transition_losses"] += before == row["label"] != row["predicted"]
    stats["opened_by_change"] += opened
    stats["change_open_tp"] += opened and truth == "search"
    stats["change_open_fp"] += opened and truth != "search"
    if final == "search" and truth != "search":
        stats["passive_static_fp" if trace["image_identical"] else "passive_changed_fp"] += 1
    stats["paired_frames"] += 1
    stats["transition_ms"] += elapsed
    stats["change_ms_max"] = max(stats["change_ms_max"], elapsed)
    stats[condition + "_n"] += 1
    stats[condition + "_correct"] += bench.ok(row)
    stats[condition + "_search"] += final == "search"
    stats[condition + "_banner"] += final == "banner"
    if event:
        stats["motion_event_correct"] += event == condition
        stats["motion_" + event + "_count"] += 1


def recompute(rows, decisions):
    try:
        metrics = joint.recompute(rows, decisions, modes=MODES)
        for mode, arm in metrics.items():
            arm.update(dict.fromkeys(COUNTERS, 0))
            # Keep binary banner accuracy separate from task accuracy within
            # the 'banner' condition, which also uses the suffix '_correct'.
            arm["banner_state_correct"] = arm["banner_correct"]
            for kind in EVENTS:
                for suffix in ("n", "correct", "search", "banner"):
                    arm[kind + "_" + suffix] = 0
            if mode == "motion":
                arm["motion_event_correct"] = 0
                arm.update({"motion_" + key + "_count": 0 for key in (*EVENTS, "unknown")})
        for a, b, info in zip(rows[:50], rows[50:], decisions, strict=True):
            condition = info["condition"]
            check(condition in EVENTS, "잘못된 조작 조건")
            check((info["truth"] == "search") == (condition in ("open", "stay")),
                  "검색창 기준과 조작 조건 불일치")
            check(condition != "banner" or a["banner_reference"], "배너 조작 조건의 기준 누락")
            left, right = info["baseline_revision"], info["revision"]
            check(all(left[k] == right[k] for k in ("open_score", "change_ratio", "image_identical")),
                  "두 방식의 전후 이미지 관측값 불일치")
            for mode, row, trace in zip(MODES, (a, b), (left, right), strict=True):
                _verify_row(row, info, mode, trace, metrics[mode])
        check(sum(r["banner_reference"] for r in rows[:50]) == 20, "배너 양성 20장 필요")
        for arm in metrics.values():
            check(all(arm[k + "_n"] == 10 for k in EVENTS), "조작 조건별로 10장 필요")
            arm["change_ms_mean"] = arm["transition_ms"] / arm["paired_frames"]
            arm["condition_banner_correct"] = arm["banner_correct"]
        metrics["motion"]["motion_deferred"] = metrics["motion"]["gate_retained"]
        return metrics
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("비교 기록에 필요한 항목이 없거나 형식이 잘못되었습니다.") from exc


def summarize(rows, decisions):
    report = bench.summarize(rows)
    for mode, values in recompute(rows, decisions).items():
        report[mode].update(values)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="변화 기반 판정 유지와 기존 전환 판정 검산")
    parser.add_argument("--rows", type=Path, default=ARCHIVE)
    parser.add_argument("--decisions", type=Path, default=DECISIONS)
    args = parser.parse_args()
    result = summarize(bench.read(args.rows), json.loads(args.decisions.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))

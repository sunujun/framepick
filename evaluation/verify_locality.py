"""Audit whole-screen versus local temporal evidence from de-identified exports.

This does not invoke models or load screenshots. Check the two exported gate
decisions independently, the local pixel accounting and the fusion of the
reported stay scores. The other four local probabilities are not part of this export.
"""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_motion as motion, verify_layers as geometry
except ImportError:
    import verify_motion as motion
    import verify_layers as geometry

bench, joint, check = motion.bench, motion.joint, motion.check
MODES = bench.LOCALITY_MODES
EVENTS = motion.EVENTS
ARCHIVE = bench.ARCHIVE.with_name("locality.csv")
DECISIONS = ARCHIVE.with_name("locality_decisions.json")
# Frozen from the grouped fit before collection of this benchmark.
LOCAL_WEIGHT = 0.31808218046745246


def _candidate(scores, keep, event, locked):
    # Only locality allows a persistent search to nominate a rival as well.
    if event == "stay" and keep != "search" and not locked:
        return "search"
    return motion._candidate(scores, keep, event, locked)


def _decision(row, trace, mode, event):
    # Both arms apply the same 0.666667 cutoff and corroboration checks.
    # Their trained scores and event nominations are evaluated separately.
    candidate = _candidate if mode == "locality" else motion._candidate
    return motion._decision(row, trace, "motion", event, candidate=candidate)


def _pixels(ratio, count):
    """Recover the changed pixel count after rounding fractions to seven places."""
    check(joint.probability(ratio) and round(ratio, 7) == ratio, "화면 변화 비율 형식 오류")
    pixels = round(count * ratio)
    check(count > 0 and round(pixels / count, 7) == ratio, "화면 변화와 픽셀 수 불일치")
    return pixels


def _region(trace, local_weight=LOCAL_WEIGHT, field_weight=None):
    """Replay the fixed 320×200 comparison grid, including the no-region path."""
    box = trace["vicinity_box"]
    local, scene = trace["local_stay"], trace["scene_stay"]
    inner, outer = trace["vicinity_change"], trace["outside_change"]
    event = trace["scene_kind"]
    if trace["change_status"] in ("missing", "mismatch"):
        check(event == "unknown" and all(v is None for v in (box, inner, outer, local, scene)),
              "이전 화면 없이 영역 점수 기록")
        return
    check(trace["change_status"] == "paired" and event in EVENTS, "전체 화면 변화 유형 오류")
    check(joint.probability(scene) and round(scene, 7) == scene, "전체 화면 유지 점수 오류")
    check(joint.probability(outer), "검색 영역 밖 변화 점수 오류")
    # Only the winning class and stay probability are exported for this branch.
    check((event == "stay" and scene >= .2) or (event != "stay" and scene <= .5),
          "전체 화면 변화 유형과 유지 점수 불일치")
    total = _pixels(trace["change_ratio"], 64000)
    if box is None:
        check(local is None and inner is None and outer == trace["change_ratio"]
              and event == trace["motion_kind"] and scene == trace["motion_stay"],
              "검색 영역이 없을 때 전체 화면 관측값이 달라짐")
        return
    geometry.check_box(box)
    scaled = [v * size for v, size in zip(box, (320, 200, 320, 200), strict=True)]
    check(all(math.isclose(v, round(v), abs_tol=1e-7) for v in scaled)
          and min(scaled[2:]) >= 3, "검색 영역과 픽셀 격자 불일치")
    area = round(scaled[2]) * round(scaled[3])
    check(_pixels(inner, area) + _pixels(outer, 64000 - area) == total, "영역 안팎의 변화량 합계 오류")
    check(joint.probability(local) and round(local, 7) == local, "검색 영역 유지 점수 오류")
    expected = scene + local_weight * (local - scene)
    if field_weight is not None and trace["field_stay"] is not None:
        expected += field_weight * (trace["field_stay"] - expected)
    # Each branch and the fused result are rounded independently at export.
    check(abs(expected - trace["motion_stay"]) <= 1.000001e-7, "검색창 유지 점수 결합 오류")


def _initialize(arm):
    arm.update(dict.fromkeys(motion.COUNTERS, 0))
    arm["banner_state_correct"] = arm["banner_correct"]
    for kind in EVENTS:
        for suffix in ("n", "correct", "search", "banner"):
            arm[kind + "_" + suffix] = 0
    arm["motion_event_correct"] = 0
    arm.update({"motion_" + key + "_count": 0 for key in (*EVENTS, "unknown")})


def recompute(rows, decisions):
    try:
        metrics = joint.recompute(rows, decisions, modes=MODES)
        for arm in metrics.values():
            _initialize(arm)
        merged = metrics["locality"]
        merged.update(vicinity_count=0, scene_revisions=0, scene_event_correct=0,
                      scene_fixes=0, scene_losses=0, stay_vicinity_count=0)
        for a, b, info in zip(rows[:50], rows[50:], decisions, strict=True):
            condition = info["condition"]
            check(condition in EVENTS, "잘못된 조작 조건")
            check((info["truth"] == "search") == (condition in ("open", "stay")),
                  "검색창 기준과 조작 조건 불일치")
            check(condition != "banner" or a["banner_reference"], "배너 조작 조건의 기준 누락")
            left, right = info["baseline_revision"], info["revision"]
            check(all(left[k] == right[k] for k in ("change_ratio", "open_score", "image_identical")),
                  "두 방식의 전후 이미지 관측값 불일치")
            for mode, row, trace in zip(MODES, (a, b), (left, right), strict=True):
                motion._verify_row(row, info, mode, trace, metrics[mode], decision=_decision)
            _region(right)
            covered = right["vicinity_box"] is not None
            scene, fused = right["scene_kind"], right["motion_kind"]
            merged["vicinity_count"] += covered
            merged["stay_vicinity_count"] += covered and condition == "stay"
            merged["scene_revisions"] += scene != fused
            merged["scene_event_correct"] += scene == condition
            merged["scene_fixes"] += scene != condition == fused
            merged["scene_losses"] += scene == condition != fused
        for arm in metrics.values():
            check(all(arm[k + "_n"] == 10 for k in EVENTS), "조작 조건별로 10장 필요")
            arm["change_ms_mean"] = arm["transition_ms"] / arm["paired_frames"]
            arm["condition_banner_correct"] = arm["banner_correct"]
            arm["motion_deferred"] = arm["gate_retained"]
        return metrics
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("비교 기록에 필요한 항목이 없거나 형식이 잘못되었습니다.") from exc


def summarize(rows, decisions):
    report = bench.summarize(rows)
    for mode, values in recompute(rows, decisions).items():
        report[mode].update(values)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="검색 영역과 전체 화면 변화의 결합 결과 검산")
    parser.add_argument("--rows", type=Path, default=ARCHIVE)
    parser.add_argument("--decisions", type=Path, default=DECISIONS)
    args = parser.parse_args()
    result = summarize(bench.read(args.rows), json.loads(args.decisions.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))

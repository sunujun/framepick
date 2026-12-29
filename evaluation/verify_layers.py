"""Recompute layer and localization metrics without model weights or screenshots."""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_focus as bench
except ImportError:
    import verify_focus as bench

ARCHIVE = bench.ARCHIVE.with_name("layers.csv")
DECISIONS = ARCHIVE.with_name("layers_decisions.json")
CLASSES = ("search", "modal", "inline", "other")


def state(search, modal):
    if search == "active":
        return "search"
    if modal:
        return "modal"
    return "inline" if search == "inline" else "other"


def check_box(box):
    bench.check(isinstance(box, list) and len(box) == 4, "잘못된 영역 형식")
    bench.check(all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
                and min(box[2:]) > 0 and max(box[0]+box[2], box[1]+box[3]) <= 1.000001,
                "잘못된 영역 좌표")


def iou(a, b):
    x, y, w, h = a
    u, v, p, q = b
    area = max(0, min(x+w, u+p)-max(x,u)) * max(0, min(y+h, v+q)-max(y,v))
    return area / (w*h + p*q - area)


def overlap(box, targets):
    return max((iou(box, t) for t in targets), default=0.) if box else 0.


def recompute(rows, decisions, *, modes=bench.LAYER_MODES):
    bench.validate(rows)
    current = modes[1]
    bench.check(rows[0]["model"] == modes[0] and len(decisions) == 50, "비교 방식 또는 개수 오류")
    out = {mode: dict(layer_correct=0, localized_n=0, reported_boxes=0, positive_boxes=0)
           for mode in modes}
    out[current].update(strip_kept_tp=0, strip_kept_fp=0, strip_kept_loc=0, strip_raw_loc=0,
                         strip_raw_tp=0, strip_raw_fp=0, strip_detected_ms=0.)
    for a, b, det in zip(rows[:50], rows[50:], decisions):
        bench.check(det["sample"] == a["sample"], "화면 순서 오류")
        targets = det["targets"]
        bench.check(isinstance(targets, list) and bool(targets) == a["banner_reference"], "배너 기준 불일치")
        for box in targets:
            check_box(box)
        truth = state(a["search_reference"], a["modal_reference"])
        bench.check(truth == det["truth"], "상태 기준 불일치")
        for row, mode in zip((a,b), modes):
            side = det[mode]
            name = state(row["search_state"], row["modal_active"])
            bench.check(name == side["state"], "최종 상태 불일치")
            box = side["box"]
            if box is not None:
                check_box(box)
                bench.check(row["is_banner"], "미탐지 영역")
            score = overlap(box, targets)
            bench.check(math.isclose(side["iou"], score, abs_tol=1e-7), "겹침 비율 불일치")
            out[mode]["layer_correct"] += name == truth
            out[mode]["localized_n"] += score >= .5
            out[mode]["reported_boxes"] += box is not None
            out[mode]["positive_boxes"] += bool(box and targets)
        scores = det["probabilities"]
        bench.check(set(scores) == set(CLASSES) and all(0 <= x <= 1 for x in scores.values())
                    and math.isclose(sum(scores.values()), 1, abs_tol=1e-5), "상태 점수 오류")
        box, confidence, used = det["proposal"], det["score"], det["selected"]
        if box is not None:
            check_box(box)
        bench.check(type(used) is bool and 0 <= confidence <= 1 and
                    math.isfinite(det["ms"]) and det["ms"] >= 0, "배너 점수 오류")
        bench.check(not used or (box and box == det[current]["box"] and confidence >= .79
                                and not b["modal_active"]), "잘못된 배너 채택")
        out[current]["strip_detected_ms"] += det["ms"]
        for prefix, enabled in [("strip_kept", used), ("strip_raw", box and confidence >= .79)]:
            if enabled:
                out[current][prefix + ("_tp" if targets else "_fp")] += 1
                out[current][prefix + "_loc"] += overlap(box, targets) >= .5
    for stats in out.values():
        stats["layer_accuracy"] = 2 * stats["layer_correct"]
        stats["localized_pct"] = 100 * stats["localized_n"] / sum(x["banner_reference"] for x in rows[:50])
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="화면 유형, 활성 상태와 배너 탐지 검산")
    p.add_argument("--rows", type=Path, default=ARCHIVE)
    p.add_argument("--decisions", type=Path, default=DECISIONS)
    args = p.parse_args()
    rows = bench.read(args.rows)
    values = bench.summarize(rows)
    for mode, stats in recompute(rows, json.loads(args.decisions.read_text(encoding="utf-8"))).items():
        values[mode].update(stats)
    print(json.dumps(values, ensure_ascii=False, indent=2))

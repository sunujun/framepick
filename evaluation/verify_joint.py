"""Recompute paired outcomes and layer decisions with only the Python standard library."""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_focus as bench, verify_layers as geom
except ImportError:
    import verify_focus as bench
    import verify_layers as geom

ARCHIVE = bench.ARCHIVE.with_name("joint.csv")
DECISIONS = ARCHIVE.with_name("joint_decisions.json")
MODES = bench.JOINT_MODES
check = bench.check


def probability(x):
    return type(x) in (int, float) and 0 <= x <= 1


def verify_transition(row, det, stats):
    d = det["transition"]
    initial = d["initial_state"]
    current = det["joint"]["state"]
    check(initial in geom.CLASSES, "이전 상태 누락")
    for k in ("initial_banner", "joint_state_changed", "relation_changed", "vote_changed"):
        check(type(d[k]) is bool, "판정 플래그 오류")
    check(not (d["initial_banner"] and initial in ("modal","search")), "이전 활성 상태 오류")
    check(d["joint_state_changed"] == (initial != current), "활성 상태 변경 기록 오류")
    check(d["relation_changed"] == (d["initial_banner"] != row["is_banner"]), "배너 변경 기록 오류")
    scores = [d[k] for k in ("joint_search","joint_modal","joint_banner")]
    check(all(map(probability,scores)) and sum(scores)<=1.0000001, "상태 점수 오류")
    first, middle, end = d["before_joint"], d["before_vote"], row["predicted"]
    check(first and middle and (first==middle or d["joint_state_changed"]), "상태와 판정 불일치")
    if d["vote_score"] is None:
        check(d["vote_candidate"] is None and not d["vote_changed"], "근거가 없는 변경")
    else:
        check(bool(d["vote_candidate"]) and probability(d["vote_score"]) and row["reviewed"]
              and current!="search", "작업 후보 오류")
    check(d["vote_changed"] == (middle!=end) and (end==middle or end==d["vote_candidate"]), "최종 후보 불일치")
    check(row["retry_status"]!="changed" or first==middle==end, "추가 질문 판정 덮어쓰기")
    label = row["label"]
    for name, before, after in (("joint",first,end),("reassessment",first,middle),("vote",middle,end)):
        stats[name+"_fixes"] += before!=label==after
        stats[name+"_losses"] += before==label!=after
    stats["joint_state_changes"] += initial!=current
    stats["relation_changes"] += d["relation_changed"]
    stats["vote_changes"] += d["vote_changed"]
    stats["vote_scored"] += d["vote_score"] is not None
    stats["initial_correct"] += first==label
    stats["initial_layer_correct"] += initial==det["truth"]
    stats["initial_banner_correct"] += d["initial_banner"]==row["banner_reference"]


def recompute(rows, decisions, *, modes=MODES):
    bench.validate(rows)
    check(modes in (MODES, bench.TRANSITION_MODES, bench.MOTION_MODES, bench.LOCALITY_MODES, bench.CONTEST_MODES, bench.VETO_MODES, bench.STABLE_MODES, bench.RESULTS_MODES) and rows[0]["model"] == modes[0]
          and len(decisions)==50, "비교 데이터 확인 필요")
    counters = """layer_correct localized_n reported_boxes dialog_n dialog_detected dialog_fp
        dialog_localized raw_dialog_hits discarded_dialog_hits dialog_iou_total
        coexist_n coexist_detected coexist_banner_fp coexist_correct inline_false_open
        input_banner_n input_banner_detected banner_correct""".split()
    out = {m: dict.fromkeys(counters,0) for m in modes}
    if modes == MODES:
        out["joint"].update(dict.fromkeys("""joint_state_changes relation_changes vote_changes
            vote_scored joint_fixes joint_losses reassessment_fixes reassessment_losses
            vote_fixes vote_losses initial_correct initial_layer_correct initial_banner_correct""".split(),0))
    for a,b,det in zip(rows[:50], rows[50:], decisions, strict=True):
        truth = geom.state(a["search_reference"],a["modal_reference"])
        check(det["sample"]==a["sample"] and det["truth"]==truth,"화면 대응 오류")
        for k in ("targets","dialogs","coexist"):
            check(isinstance(det[k],list),"영역 형식 오류")
            for box in det[k]:
                geom.check_box(box)
        check(bool(det["targets"])==a["banner_reference"],"배너 기준 오류")
        check(bool(det["dialogs"])==(truth=="modal"),"활성 창 기준 오류")
        check(not det["coexist"] or truth=="search","배경 배너 기준 오류")
        for row, mode in zip((a,b),modes,strict=True):
            side, arm = det[mode], out[mode]
            state = geom.state(row["search_state"],row["modal_active"])
            check(side["state"]==state and state in geom.CLASSES, "활성 상태 오류")
            check(not (row["is_banner"] and row["modal_active"]), "배너 중복 판정")
            check(row["is_banner"] or side["box"] is None, "선택하지 않은 배너 좌표")
            check(side["dialog_box"]==(side["raw_box"] if state=="modal" else None), "채택한 창 위치 오류")
            for k,target,score in (("box","targets","iou"),("raw_box","dialogs","raw_iou"),
                                   ("dialog_box","dialogs","dialog_iou")):
                if side[k] is not None:
                    geom.check_box(side[k])
                check(math.isclose(geom.overlap(side[k],det[target]),side[score],abs_tol=1e-7), "위치 점수 오류")
            arm["layer_correct"] += truth==state
            arm["localized_n"] += side["iou"]>=.5
            arm["reported_boxes"] += side["box"] is not None
            arm["dialog_n"] += truth=="modal"
            arm["dialog_detected"] += truth==state=="modal"
            arm["dialog_fp"] += truth!="modal" and state=="modal"
            arm["dialog_localized"] += side["dialog_iou"]>=.5
            arm["dialog_iou_total"] += side["dialog_iou"]
            arm["raw_dialog_hits"] += side["raw_iou"]>=.5
            arm["discarded_dialog_hits"] += side["raw_iou"]>=.5>side["dialog_iou"]
            arm["inline_false_open"] += truth=="inline" and state=="search"
            arm["banner_correct"] += row["is_banner"]==row["banner_reference"]
            if truth=="inline" and row["banner_reference"]:
                arm["input_banner_n"] += 1
                arm["input_banner_detected"] += row["is_banner"]
            if det["coexist"]:
                arm["coexist_n"] += 1
                arm["coexist_detected"] += state=="search"
                arm["coexist_banner_fp"] += row["is_banner"]
                arm["coexist_correct"] += bench.ok(row)
        if modes == MODES:
            verify_transition(b,det,out["joint"])
    for values in out.values():
        values["layer_accuracy"] = 2*values["layer_correct"]
        values["dialog_iou_mean"] = values["dialog_iou_total"]/max(1,values["dialog_n"])
    return out


def summarize(rows, decisions):
    metrics = bench.summarize(rows)
    for mode, group in recompute(rows,decisions).items():
        metrics[mode].update(group)
    return metrics


if __name__=="__main__":
    parser = argparse.ArgumentParser(description="검색·배너 관계와 영역별 작업 판정 검산")
    parser.add_argument("--rows",type=Path,default=ARCHIVE)
    parser.add_argument("--decisions",type=Path,default=DECISIONS)
    args = parser.parse_args()
    result = summarize(bench.read(args.rows),json.loads(args.decisions.read_text()))
    print(json.dumps(result,ensure_ascii=False,indent=2))

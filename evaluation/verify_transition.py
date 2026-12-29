"""Verify before/after state corrections from de-identified rows without a model server."""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_focus as bench, verify_joint as joint
except ImportError:
    import verify_focus as bench
    import verify_joint as joint

ARCHIVE = bench.ARCHIVE.with_name("transition.csv")
DECISIONS = ARCHIVE.with_name("transition_decisions.json")
MODES = bench.TRANSITION_MODES
check = bench.check
SURFACES = ("search","modal","banner","page")


def surface(state,banner):
    check(state in ("search","modal","inline","other") and type(banner) is bool, "활성 상태 기록 오류")
    if state in ("search","modal"):
        check(not banner,"활성 창과 전면 배너 중복")
        return state
    return "banner" if banner else "page"


def recompute(rows,decisions):
    metrics=joint.recompute(rows,decisions,modes=MODES)
    counters="""gate_scored gate_overrides gate_corrected gate_harmed transition_fixes transition_losses
        paired_frames opened_by_change change_open_tp change_open_fp transition_ms change_ms_max
        raw_open_tp raw_open_fp unchanged_negatives changed_negatives gate_conflicts
        gate_retained initial_surface_correct after_gate_correct""".split()
    stats=metrics["transition"]
    stats.update(dict.fromkeys(counters,0))
    for mode in MODES:
        metrics[mode].update(foreground_correct=0,passive_changed_fp=0,passive_static_fp=0)
    for a,b,info in zip(rows[:50],rows[50:],decisions,strict=True):
        trace=info["revision"]
        check(trace["change_status"]=="paired" and trace["before_transition"]==b["before_transition"],
              "대응하는 이전 화면이나 기존 답이 없습니다.")
        check(a["predicted"]==a["before_transition"],"기존 판정 불일치")
        for k in ("gate_override","opened_by_change","transition_state_changed","transition_banner_changed",
                  "image_identical","search_corroborated"):
            check(type(trace[k]) is bool,"변경 기록 오류")
        check(all(joint.probability(trace[k]) for k in ("open_score","change_ratio")), "변화 점수 오류")
        check(type(trace["change_ms"]) in (int,float) and math.isfinite(trace["change_ms"])
              and 0<=trace["change_ms"]<=b["ms"],"측정 시간 오류")
        stats["paired_frames"]+=1
        stats["transition_ms"]+=trace["change_ms"]
        stats["change_ms_max"]=max(stats["change_ms_max"],trace["change_ms"])
        if trace["image_identical"]:
            check(trace["change_ratio"]==0 and not trace["opened_by_change"],"동일 화면에서 열림 처리")
        prior=surface(trace["prior_state"],trace["prior_banner"])
        proposed=trace["gate_candidate"]
        masses=trace["proposal_scores"]
        check(set(masses)==set(SURFACES) and all(map(joint.probability,masses.values()))
              and math.isclose(math.fsum(masses.values()),1,abs_tol=1e-7)
              and proposed==max(SURFACES,key=masses.get), "새 후보 점수 불일치")
        truth=surface(info["truth"],a["banner_reference"])
        gate=trace["gate_score"]
        check((gate is not None)==(prior!=proposed and b["retry_status"]!="changed"),"판정 모델 적용 조건 불일치")
        check(gate is None or joint.probability(gate),"판정 변경 점수 오류")
        apply=gate is not None and gate>=.55
        check(apply==trace["gate_override"],"판정 유지 결정 오류")
        after=proposed if apply else prior
        check(after==trace["surface_after_gate"],"전환 상태 오류")
        stats["gate_conflicts"]+=prior!=proposed
        stats["gate_retained"]+=gate is not None and not apply
        stats["gate_scored"]+=gate is not None
        stats["gate_overrides"]+=apply
        stats["gate_corrected"]+=prior!=truth==after
        stats["gate_harmed"]+=prior==truth!=after
        stats["initial_surface_correct"]+=truth==prior
        stats["after_gate_correct"]+=truth==after
        positive=truth=="search"
        strong=trace["open_score"]>=.84 and trace["change_ratio"]>0
        stats["raw_open_tp"]+=strong and positive
        stats["raw_open_fp"]+=strong and not positive
        if not positive:
            stats["unchanged_negatives" if trace["image_identical"] else "changed_negatives"]+=1
        opened=strong and trace["search_corroborated"] and after!="search" and b["retry_status"]!="changed"
        check(opened==trace["opened_by_change"],"검색창 변화 정정 근거 오류")
        stats["opened_by_change"]+=opened
        stats["change_open_tp"]+=opened and positive
        stats["change_open_fp"]+=opened and not positive
        expected="search" if opened else after
        check(surface(info["transition"]["state"],b["is_banner"])==expected,"최종 전면 상태 오류")
        check(trace["transition_state_changed"]==(trace["prior_state"]!=info["transition"]["state"])
              and trace["transition_banner_changed"]==(trace["prior_banner"]!=b["is_banner"]),"상태 변경 이력 오류")
        if b["before_transition"]!=b["predicted"]:
            check(b["retry_status"]!="changed" and (b["reviewed"] or opened)
                  and trace["transition_state_changed"],"근거 없는 작업 변경")
        stats["transition_fixes"]+=b["before_transition"]!=b["label"]==b["predicted"]
        stats["transition_losses"]+=b["before_transition"]==b["label"]!=b["predicted"]
        for mode,row in zip(MODES,(a,b),strict=True):
            arm=metrics[mode]
            current=surface(info[mode]["state"],row["is_banner"])
            arm["foreground_correct"]+=current==truth
            if not positive and current=="search":
                arm["passive_static_fp" if trace["image_identical"] else "passive_changed_fp"]+=1
    stats["change_ms_mean"]=stats["transition_ms"]/stats["paired_frames"]
    return metrics


def summarize(rows,decisions):
    results=bench.summarize(rows)
    for mode,arm in recompute(rows,decisions).items():
        results[mode].update(arm)
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description="판정 유지와 검색창 전후 비교 검산")
    p.add_argument("--rows",type=Path,default=ARCHIVE)
    p.add_argument("--decisions",type=Path,default=DECISIONS)
    args=p.parse_args()
    report=summarize(bench.read(args.rows),json.loads(args.decisions.read_text()))
    print(json.dumps(report,ensure_ascii=False,indent=2))

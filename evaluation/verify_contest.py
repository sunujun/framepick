"""Recompute ranking and closure decisions from anonymous screen observations."""
import argparse
import json
import math

try:
    from . import verify_locality as previous
except ImportError:
    import verify_locality as previous

motion,geometry=previous.motion,previous.geometry
bench,joint,check=previous.bench,previous.joint,previous.check
MODES=bench.CONTEST_MODES
EVENTS=motion.EVENTS
STATES=("search","modal","banner","page")
ARCHIVE=bench.ARCHIVE.with_name("contest.csv")
DECISIONS=ARCHIVE.with_name("contest_decisions.json")
ALPHA,BETA=0.32512350279070323,0.06208403859527276  # frozen calibration


def _input(trace):
    box=trace["input_box"]
    if box is None:
        check(trace["field_change"] is None and trace["field_stay"] is None,"입력란 없이 변화 점수 기록")
    else:
        geometry.check_box(box)
        coords=[a*b for a,b in zip(box,(640,400,640,400),strict=True)]
        check(trace["vicinity_box"] is not None and all(abs(x-round(x))<1e-7 for x in coords)
              and coords[2]>=10 and coords[3]>=6,"입력 영역 격자 불일치")
        count=previous._pixels(trace["field_change"],round(coords[2])*round(coords[3]))
        check(not trace["image_identical"] or not count,"같은 화면에 입력 변화 기록")
        check(joint.probability(trace["field_stay"]) and round(trace["field_stay"],7)==trace["field_stay"],
              "입력란 유지 점수 오류")
    previous._region(trace,ALPHA,BETA)


def _decision(row,trace,mode,event):
    if mode=="locality":
        return previous._decision(row,trace,mode,event)
    keep=motion.prior.surface(trace["prior_state"],trace["prior_banner"])
    for key in ("candidate_scores","proposal_scores"):
        dist=trace[key]
        check(isinstance(dist,dict) and set(dist)==set(STATES)
              and all(joint.probability(v) for v in dist.values()) and abs(math.fsum(dist.values())-1.)<1e-7,
              "네 후보의 점수 합계 오류")
    scores=trace["candidate_scores"]
    locked=row["retry_status"]=="changed"
    guarded=not locked and event=="close" and trace["motion_close"]>=.5
    check(trace["close_guard"] is guarded,"닫힌 검색창 처리 오류")
    eligible=[k for k in STATES if k!="search" or (not guarded and
              (keep=="search" or trace["search_corroborated"]))]
    candidate=keep if locked else max(eligible,key=scores.get)
    check(candidate==trace["gate_candidate"],"후보 순위 불일치")
    score=None
    if keep!=candidate:
        incumbent=0 if guarded and keep=="search" else scores[keep]
        check(scores[candidate]>0,"변경 후보 점수가 없습니다")
        score=round(scores[candidate]/(scores[candidate]+incumbent),6)
    check(score==trace["gate_score"] and (score is None or joint.probability(trace["gate_score"])),
          "후보 변경 점수 불일치")
    approved=bool(row["first"] and score is not None and score>=.666667)
    final=candidate if approved else keep
    opened=approved and final=="search" and event in ("open","stay")
    check(trace["gate_override"] is approved and trace["surface_after_gate"]==final and
          trace["opened_by_change"] is opened,"최종 상태와 기록 불일치")
    return keep,candidate,final,opened


def recompute(rows,decisions):
    try:
        metrics=joint.recompute(rows,decisions,modes=MODES)
        for arm in metrics.values():
            previous._initialize(arm)
            arm.update(vicinity_count=0,scene_revisions=0,scene_event_correct=0,
                       scene_fixes=0,scene_losses=0,stay_vicinity_count=0)
        new=metrics["contest"]
        new.update(input_count=0,close_guard_count=0,ranked_count=0,inner_changed=0,
                   closed_search_removed=0,closed_search_prevented=0,closure_false_positives=0)
        for a,b,info in zip(rows[:50],rows[50:],decisions,strict=True):
            condition=info["condition"]
            check(condition in EVENTS and (info["truth"]=="search")== (condition in ("open","stay")),
                  "검색 상태 정답 오류")
            check(condition!="banner" or a["banner_reference"],"배너 기준 누락")
            left,right=info["baseline_revision"],info["revision"]
            check(all(left[k]==right[k] for k in ("change_ratio","open_score","image_identical",
                      "vicinity_box","vicinity_change","outside_change")),"입력 이미지 변화 측정 불일치")
            previous._region(left)
            _input(right)
            for mode,row,trace in zip(MODES,(a,b),(left,right),strict=True):
                arm=metrics[mode]
                motion._verify_row(row,info,mode,trace,arm,decision=_decision)
                scene,fused=trace["scene_kind"],trace["motion_kind"]
                found=trace["vicinity_box"] is not None
                arm["vicinity_count"]+=found
                arm["stay_vicinity_count"]+=found and condition=="stay"
                arm["scene_revisions"]+=scene!=fused
                arm["scene_event_correct"]+=scene==condition
                arm["scene_fixes"]+=scene!=condition==fused
                arm["scene_losses"]+=scene==condition!=fused
            new["input_count"]+=right["input_box"] is not None
            new["inner_changed"]+=bool(right["field_change"])
            new["ranked_count"]+=right["candidate_scores"] is not None
            if right["close_guard"]:
                new["close_guard_count"]+=1
                new["closed_search_removed"]+=right["prior_state"]=="search"
                new["closed_search_prevented"]+=(right["prior_state"]!="search" and
                       max(STATES,key=right["candidate_scores"].get)=="search")
                new["closure_false_positives"]+=condition in ("stay","open")
        for arm in metrics.values():
            check(all(arm[k+"_n"]==10 for k in EVENTS),"조작 조건별로 10장 필요")
            arm["change_ms_mean"]=arm["transition_ms"]/arm["paired_frames"]
            arm["condition_banner_correct"]=arm["banner_correct"]
            arm["motion_deferred"]=arm["gate_retained"]
        return metrics
    except (KeyError,IndexError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("후보 비교 기록의 필드 또는 형식 오류") from exc


def summarize(rows,decisions):
    report=bench.summarize(rows)
    for mode,values in recompute(rows,decisions).items():
        report[mode].update(values)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="입력란 변화와 다중 후보 선택 검산")
    parser.add_argument("--rows",type=type(ARCHIVE),default=ARCHIVE)
    parser.add_argument("--decisions",type=type(ARCHIVE),default=DECISIONS)
    args=parser.parse_args()
    print(json.dumps(summarize(bench.read(args.rows),json.loads(args.decisions.read_bytes())),
                     ensure_ascii=False,indent=2,allow_nan=False))

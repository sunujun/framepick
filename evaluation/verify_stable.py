"""Audit per-screen candidate removal without running vision models."""
import argparse
import json
import math

try:
    from . import verify_veto as parent
except ImportError:
    import verify_veto as parent

prior=parent.prior
previous,motion=prior.previous,prior.motion
bench,joint,check=prior.bench,prior.joint,prior.check
MODES=bench.STABLE_MODES
EVENTS,STATES=prior.EVENTS,prior.STATES
ARCHIVE=bench.ARCHIVE.with_name("stable.csv")
DECISIONS=ARCHIVE.with_name("stable_decisions.json")
CUTS=parent.CUTS
PAIR={"search","banner"}
RIVAL_MARGIN=.55  # learned from prior domain folds


def _decision(row,trace,mode,event):
    if mode=="veto":
        return parent._decision(row,trace,mode,event)
    keep=motion.prior.surface(trace["prior_state"],trace["prior_banner"])
    for key in ("candidate_scores","proposal_scores"):
        dist=trace[key]
        check(isinstance(dist,dict) and set(dist)==set(STATES)
              and all(joint.probability(v) for v in dist.values()) and abs(math.fsum(dist.values())-1.)<1e-7,
              "네 후보의 점수 합계 오류")
    scores=trace["candidate_scores"]
    locked=row["retry_status"]=="changed" or not row["first"]
    check(joint.probability(trace["result_score"]), "목록 점수 오류")
    risks=trace["exclusion_scores"]
    check(isinstance(risks,dict) and set(risks)==set(STATES)
          and all(map(joint.probability,risks.values())), "후보별 제외 점수 오류")
    removed=[k for k in STATES if risks[k]>=CUTS[k]]
    if locked or len(removed)==len(STATES):
        removed=[]
    check(removed==trace["excluded"],"제외한 후보가 점수와 일치하지 않습니다.")
    guarded=event=="close" and "search" in removed
    check(trace["close_guard"] is guarded,"닫힌 검색창 처리 오류")
    eligible=[k for k in STATES if k not in removed]
    candidate=keep if locked else max(eligible,key=scores.get)
    check(candidate==trace["gate_candidate"],"후보 순위 불일치")
    score=None
    if keep!=candidate:
        incumbent=0 if keep in removed else scores[keep]
        check(scores[candidate]>0,"변경 후보 점수가 없습니다")
        score=round(scores[candidate]/(scores[candidate]+incumbent),6)
    check(score==trace["gate_score"] and (score is None or joint.probability(trace["gate_score"])),
          "후보 변경 점수 불일치")
    rival=trace["rivalry_score"]
    raw=trace["original_ranking"]
    check(isinstance(raw,dict) and set(raw)==set(STATES) and all(map(joint.probability,raw.values()))
          and math.isclose(sum(raw.values()),1.,abs_tol=1e-7), "재판정 전 후보 점수 오류")
    winner=keep if locked else max(eligible,key=raw.get)
    required=not locked and winner in PAIR and PAIR.issubset(eligible)
    check((rival is not None)==required,"검색과 배너 경합 조건 오류")
    if required:
        check(joint.probability(rival),"검색과 배너 경합 점수 오류")
        mass=raw["search"]+raw["banner"]
        expected=dict(raw,search=mass*rival,banner=mass*(1-rival))
        check(all(math.isclose(expected[k],scores[k],abs_tol=1e-9) for k in STATES),"경합 재판정 오류")
    else:
        check(scores==raw,"경합이 없는 화면의 후보 점수 변경")
    bound=RIVAL_MARGIN if required and {keep,candidate}==PAIR else .666667
    approved=bool(row["first"] and score is not None and score>=bound)
    final=candidate if approved else keep
    baseline=keep
    if winner!=keep and (keep in removed or round(raw[winner]/(raw[winner]+raw[keep]),6)>=.666667):
        baseline=winner
    check(trace["rivalry_applied"] is (baseline!=final),"경합 적용 여부 오류")
    pre=trace["task_before_guard"]
    s=trace["task_keep_score"]
    check(bool(pre) and (s is not None)==(pre!=row["before_transition"]),"대표 유형 보호 대상 오류")
    check(s is None or joint.probability(s),"대표 유형 유지 점수 오류")
    protected=s is not None and s>=.5
    check(trace["task_protected"] is protected and row["predicted"]==(row["before_transition"] if protected else pre),
          "대표 유형 보호 결과 오류")
    tries=trace["ocr_attempts"]
    check(type(tries) is int and 0<=tries<=2 and
          trace["ocr_recovered"] is (tries==2 and row["banner_signal"]!="unavailable"),"OCR 시도 기록 오류")
    opened=approved and final=="search" and event in ("open","stay")
    check(trace["gate_override"] is approved and trace["surface_after_gate"]==final and
          trace["opened_by_change"] is opened,"최종 상태와 기록 불일치")
    return keep,candidate,final,opened


def recompute(rows,decisions,*,modes=MODES):
    try:
        metrics=joint.recompute(rows,decisions,modes=modes)
        for arm in metrics.values():
            previous._initialize(arm)
            arm.update(result_reference_n=0,result_as_modal=0,modal_as_search=0,results_search_hits=0,results_with_task=0,
                       vicinity_count=0,scene_revisions=0,scene_event_correct=0,
                       scene_fixes=0,scene_losses=0,stay_vicinity_count=0)
        new=metrics[modes[1]]
        new.update(true_candidate_excluded=0,all_excluded_candidates=0,active_pair_ties=0,exclusion_count=0,
                   **{'excluded_'+k+'_count':0 for k in STATES},input_count=0,close_guard_count=0,ranked_count=0,inner_changed=0,
                   closed_search_removed=0,closed_search_prevented=0,closure_false_positives=0)
        for a,b,info in zip(rows[:50],rows[50:],decisions,strict=True):
            condition=info["condition"]
            check(condition in EVENTS and (info["truth"]=="search")== (condition in ("open","stay")),
                  "검색 상태 정답 오류")
            check(condition!="banner" or a["banner_reference"],"배너 기준 누락")
            left,right=info["baseline_revision"],info["revision"]
            check(all(left[k]==right[k] for k in ("change_ratio","open_score","image_identical",
                      "vicinity_box","vicinity_change","outside_change")),"입력 이미지 변화 측정 불일치")
            prior._input(left)
            prior._input(right)
            for mode,row,trace in zip(modes,(a,b),(left,right),strict=True):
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
            check(all(left[k]==right[k] for k in ("field_stay","field_change","input_box","motion_kind",
                  "motion_open","motion_stay","motion_close","motion_banner","motion_control")),
                  "고정된 전후 화면 분석 결과 불일치")
            for name,value in {
                "rivalry_count":right["rivalry_score"] is not None,
                "rivalry_applied_count":right["rivalry_applied"],
                "task_protected_count":right["task_protected"],
                "task_guard_considered":right["task_keep_score"] is not None,
                "task_guard_fixed":right["task_protected"] and b["predicted"]==b["label"],
                "task_guard_lost":right["task_protected"] and right["task_before_guard"]==b["label"],
                "ocr_retry_count":right["ocr_attempts"]==2,
                "ocr_recovered_count":right["ocr_recovered"],
            }.items():
                new[name]=new.get(name,0)+int(value)
            for key,row in zip(modes,(a,b),strict=True):
                arm=metrics[key]
                arm["ocr_missing_count"]=arm.get("ocr_missing_count",0)+int(row["banner_signal"]=="unavailable")
            rejected=right["excluded"]
            truth=motion.prior.surface(info["truth"],b["banner_reference"])
            new["true_candidate_excluded"]+=truth in rejected
            new["all_excluded_candidates"]+=len(rejected)
            new["active_pair_ties"]+=rejected==["banner","page"]
            new["exclusion_count"]+=bool(rejected)
            for key in STATES:
                new["excluded_"+key+"_count"]+=key in rejected
            for key,arm,row in zip(modes,(left,right),(a,b),strict=True):
                m=metrics[key]
                predicted=arm["surface_after_gate"]
                positive=truth=="search" and row["label"]=="목록"
                m["result_reference_n"]+=positive
                m["result_as_modal"]+=positive and predicted=="modal"
                m["modal_as_search"]+=truth=="modal" and predicted=="search"
                m["results_search_hits"]+=positive and predicted=="search"
                m["results_with_task"]+=positive and predicted=="search" and row["predicted"]=="목록"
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
    parser=argparse.ArgumentParser(description="문자 인식과 검색·배너 경합 및 대표 유형 보호 검산")
    parser.add_argument("--rows",type=type(ARCHIVE),default=ARCHIVE)
    parser.add_argument("--decisions",type=type(ARCHIVE),default=DECISIONS)
    args=parser.parse_args()
    print(json.dumps(summarize(bench.read(args.rows),json.loads(args.decisions.read_bytes())),
                     ensure_ascii=False,indent=2,allow_nan=False))

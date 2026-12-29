"""Condition candidate removal on the screen, with a visual list-vs-dialog cue."""
import hashlib
import math
from pathlib import Path
import time

import review_contest as prior
import contest_state
import review_transition as transition
import retention_gate
import review_joint as base
import veto_gate

primary,price,review=base.primary,base.price,base.review
cache_key,supported=prior.cache_key,prior.supported
OBSERVED=prior.OBSERVED+("result_score",)
FIELDS=prior.FIELDS+("result_score","exclusion_scores","excluded")


def settings():
    return {**prior.settings(),"policy":"qwen-veto-v1",
            "trigger":"Learn per-surface exclusions and discriminate results from dialogs",
            "veto_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "veto_gate_sha256":veto_gate.signature()}


def observe(raw,previous):
    start=time.perf_counter()
    obs=contest_state.detect(previous(),raw)
    score=None
    if obs["change_status"]=="paired":
        score=veto_gate.visual(veto_gate.layout(raw,obs["input_box"]),veto_gate.load()[0]["forest"])
    return dict(obs,result_score=score,change_ms=round((time.perf_counter()-start)*1000,3))


def adjust(row,observation):
    candidate,score,accepted,scores,closed,risks,excluded=veto_gate.decide(row,observation)
    current=retention_gate.incumbent(row)
    paired=observation["change_status"]=="paired"
    apply=bool(accepted and row["first"] and not row.get("error") and not row.get("review_error")
               and row["retry_status"]!="changed")
    state=candidate if apply else current
    saved={k:row[k] for k in transition.SAVED}
    opened=apply and state=="search" and paired and observation["motion_kind"] in ("open","stay")
    row.update(observation,before_transition=row["predicted"],prior_surface=saved,
               candidate_scores=scores,close_guard=closed,gate_candidate=candidate,gate_score=score,
               gate_override=apply,opened_by_change=opened,surface_after_gate=state,
               exclusion_scores=risks,excluded=excluded)
    if current!=state:
        if state=="search" and excluded==["banner","page"]:
            panel=veto_gate.active(veto_gate.features(row,observation),veto_gate.load()[0])
        else:
            panel=None
        transition._apply(row,state)
        if panel and panel["results"]>panel["query"]:
            row.update(search_task="results",foreground="목록",
                       decision="입력란 아래의 반복 항목과 화면 변화를 함께 보고 검색 결과로 판단했습니다.")
            if row["reviewer"] or opened:
                row["predicted"]="목록"
    row.update(transition_state_changed=saved["state_choice"]!=row["state_choice"],
               transition_banner_changed=saved["is_banner"]!=row["is_banner"])
    return row


def finish(first,review):
    obs=({k:first[k] for k in OBSERVED} if "change_status" in first
         else dict(contest_state.detect(None,b""),change_ms=0.,result_score=None))
    return adjust(base.finish(first,review),obs)


def validate(row,classes):
    err=ValueError("후보 제외와 검색 결과 판정 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS):
        raise err
    paired=row["change_status"]=="paired"
    def valid(v):
        return type(v) in (int,float) and math.isfinite(v) and 0<=v<=1
    if any(type(row[k]) is not bool for k in ("gate_override","opened_by_change","transition_state_changed",
           "transition_banner_changed","modal_active","is_banner","close_guard")):
        raise err
    if paired:
        scores=row["exclusion_scores"]
        if (not valid(row["result_score"]) or not isinstance(scores,dict) or set(scores)!=set(veto_gate.STATES)
            or not all(valid(v) for v in scores.values()) or not isinstance(row["candidate_scores"],dict)
            or not all(valid(v) for v in row["candidate_scores"].values())):
            raise err
    elif row["result_score"] is not None or row["exclusion_scores"] is not None:
        raise err
    saved=row["prior_surface"]
    if (not isinstance(saved,dict) or set(saved)!=set(transition.SAVED)
        or row["gate_score"] is not None and not valid(row["gate_score"])):
        raise err
    original={k:v for k,v in row.items() if k not in FIELDS}
    original.update(saved,predicted=row["before_transition"])
    # Reuse the frozen baseline's full geometry, fusion and model-response
    # validator. Check this policy's own final decision independently.
    baseline=prior.adjust(original.copy(),{k:row[k] for k in prior.OBSERVED})
    reviewed=prior.validate(baseline,classes)
    if adjust(original,{k:row[k] for k in OBSERVED})!=row:
        raise err
    return reviewed

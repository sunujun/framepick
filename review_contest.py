"""Preserve locality-v1 as a baseline, feed temporal evidence into the new gate."""
import hashlib
import math
from pathlib import Path
import time

import review_locality
import review_motion
import contest_state
import contest_gate
import motion_state
import retention_gate
import review_joint as base
import review_transition as prior

primary, price, review = base.primary, base.price, base.review
cache_key = prior.cache_key
EXTRA = motion_state.SCORES + ("motion_kind",)
OBSERVED = review_locality.OBSERVED + contest_state.EXTRA
FIELDS = review_locality.FIELDS + contest_state.EXTRA + ("candidate_scores","close_guard")


def settings():
    return {**review_locality.settings(), "policy":"qwen-contest-v1",
            "trigger":"Learn input edits and rank four surfaces under closure evidence",
            "contest_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "contest_gate_sha256":contest_gate.signature(), "contest_state_sha256":contest_state.signature()}


def observe(raw, previous):
    start = time.perf_counter()
    result = contest_state.detect(previous(), raw)
    return {**result, "change_ms":round((time.perf_counter()-start)*1000, 3)}


supported = review_motion.supported


def adjust(row, observation):
    candidate, score, accepted, scores, closed = contest_gate.decide(row, observation)
    current = retention_gate.incumbent(row)
    eligible = bool(row["first"] and not row.get("error") and not row.get("review_error")
                    and row["retry_status"] != "changed")
    paired = observation["change_status"] == "paired"
    allow = candidate != "search" or not paired or supported(row)
    apply = eligible and accepted and allow
    state = candidate if apply else current
    saved = {k:row[k] for k in prior.SAVED}
    # A skipped review can change its task only with paired corroboration.
    opened = (apply and state == "search" and paired and observation["motion_kind"] in ("open","stay"))
    row.update(observation, before_transition=row["predicted"], prior_surface=saved,
               candidate_scores=scores, close_guard=closed, gate_candidate=candidate, gate_score=score, gate_override=apply,
               opened_by_change=opened, surface_after_gate=state)
    if current != state:
        prior._apply(row,state)
    row.update(transition_state_changed=saved["state_choice"] != row["state_choice"],
               transition_banner_changed=saved["is_banner"] != row["is_banner"])
    return row


def finish(first, review):
    observation = ({k:first[k] for k in OBSERVED} if "change_status" in first
                   else dict(contest_state.detect(None,b""), change_ms=0.))
    return adjust(base.finish(first, review),observation)


def validate(row, classes):
    err = ValueError("화면 변화와 판정 유지 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS) or any(type(row.get(k)) is not bool for k in (
            "gate_override","opened_by_change","transition_state_changed","transition_banner_changed",
            "modal_active","is_banner","close_guard")):
        raise err
    status = row["change_status"]
    if (status not in ("missing","mismatch","paired") or type(row["change_ms"]) not in (int,float)
            or not math.isfinite(row["change_ms"]) or row["change_ms"] < 0):
        raise err
    for k in ("change_ratio","open_score","gate_score",*motion_state.SCORES):
        v = row[k]
        if k != "gate_score" and (status == "paired") != (v is not None):
            raise err
        if v is not None and (type(v) not in (float,int) or not 0 <= v <= 1):
            raise err
    values = [row[k] for k in motion_state.SCORES] if status == "paired" else None
    if (values and abs(math.fsum(values)-1) > 1e-6) or motion_state.describe(values) != {k:row[k] for k in EXTRA}:
        raise err
    box = row["vicinity_box"]
    if row["scene_kind"] not in (motion_state.KINDS if values else ("unknown",)):
        raise err
    if box is not None and (not values or not isinstance(box,list) or len(box)!=4 or
            not all(type(x) in (float,int) and 0<=x<=1 for x in box) or
            min(box[2:])<=0 or box[0]+box[2]>1.000001 or box[1]+box[3]>1.000001):
        raise err
    for k in ("scene_stay","local_stay","outside_change","vicinity_change"):
        needed = box is not None if k in ("local_stay","vicinity_change") else values is not None
        v = row[k]
        if (needed != (v is not None)) or (needed and (type(v) not in (float,int) or not 0<=v<=1)):
            raise err
    inner = row["input_box"]
    if inner is not None and (not box or not isinstance(inner,list) or len(inner)!=4 or
            not all(type(x) in (float,int) and 0<=x<=1 for x in inner) or min(inner[2:])<=0 or
            inner[0]+inner[2]>1.000001 or inner[1]+inner[3]>1.000001):
        raise err
    for key in ("field_stay","field_change"):
        v=row[key]
        if (v is None)!=(inner is None) or (v is not None and
                (type(v) not in (float,int) or not 0<=v<=1)):
            raise err
    scores=row["candidate_scores"]
    if scores is not None and (not isinstance(scores,dict) or set(scores)!=set(contest_gate.STATES)
            or any(type(v) not in (float,int) or not 0<=v<=1 for v in scores.values())
            or abs(math.fsum(scores.values())-1)>1e-6):
        raise err
    if box is None:
        if (row["outside_change"],row["scene_kind"],row["scene_stay"]) != (
                row["change_ratio"],row["motion_kind"],row["motion_stay"]):
            raise err
    else:
        alpha = contest_state.load()[0]["alpha"]
        fused = row["scene_stay"]*(1-alpha)+row["local_stay"]*alpha
        if inner is not None:
            beta=contest_state.load()[0]["beta"]
            fused=fused*(1-beta)+beta*row["field_stay"]
        if abs(fused-row["motion_stay"])>1.1e-7:
            raise err
        frac = box[2]*box[3]
        if abs(frac*row["vicinity_change"]+(1-frac)*row["outside_change"]-row["change_ratio"])>1e-6:
            raise err
    saved = row["prior_surface"]
    if not isinstance(saved,dict) or set(saved) != set(prior.SAVED):
        raise err
    original = {k:v for k,v in row.items() if k not in FIELDS}
    original.update(saved,predicted=row["before_transition"])
    reviewed = base.validate(original,classes)
    if adjust(original,{k:row[k] for k in OBSERVED}) != row:
        raise err
    return reviewed

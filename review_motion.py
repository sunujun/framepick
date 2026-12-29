"""Preserve transition-v1 as a baseline, feed temporal evidence into the new gate."""
import hashlib
import math
from pathlib import Path
import time

import motion_gate
import motion_state
import retention_gate
import review_joint as base
import review_transition as prior

primary, price, review = base.primary, base.price, base.review
cache_key = prior.cache_key
EXTRA = motion_state.SCORES + ("motion_kind",)
OBSERVED = prior.OBSERVED + EXTRA
FIELDS = prior.FIELDS + EXTRA


def settings():
    return {**prior.settings(), "policy":"qwen-motion-v1",
            "trigger":"Learn retention from state contrasts and ordered visual transitions",
            "motion_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "motion_gate_sha256":motion_gate.signature(), "motion_state_sha256":motion_state.signature()}


def observe(raw, previous):
    start = time.perf_counter()
    result = motion_state.detect(previous(), raw)
    return {**result, "change_ms":round((time.perf_counter()-start)*1000, 3)}


def supported(row):
    # Reuse the existing independent query check, without requiring the old
    # binary threshold. The conditional gate now weighs visual evidence.
    return prior.supports_open(dict(row, change_status="paired", open_score=1., change_ratio=1.))


def adjust(row, observation):
    candidate, score, accepted = motion_gate.decide(row, observation)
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
               gate_candidate=candidate, gate_score=score, gate_override=apply,
               opened_by_change=opened, surface_after_gate=state)
    if current != state:
        prior._apply(row,state)
    row.update(transition_state_changed=saved["state_choice"] != row["state_choice"],
               transition_banner_changed=saved["is_banner"] != row["is_banner"])
    return row


def finish(first, review):
    observation = ({k:first[k] for k in OBSERVED} if "change_status" in first
                   else dict(motion_state.detect(None,b""), change_ms=0.))
    return adjust(base.finish(first, review),observation)


def validate(row, classes):
    err = ValueError("화면 변화와 판정 유지 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS) or any(type(row.get(k)) is not bool for k in (
            "gate_override","opened_by_change","transition_state_changed","transition_banner_changed",
            "modal_active","is_banner")):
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
    saved = row["prior_surface"]
    if not isinstance(saved,dict) or set(saved) != set(prior.SAVED):
        raise err
    original = {k:v for k,v in row.items() if k not in FIELDS}
    original.update(saved,predicted=row["before_transition"])
    reviewed = base.validate(original,classes)
    if adjust(original,{k:row[k] for k in OBSERVED}) != row:
        raise err
    return reviewed

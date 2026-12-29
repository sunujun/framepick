"""Resilient local recognition, a competing-strip classifier and a separate task guard."""
import hashlib
from pathlib import Path

import review_veto as prior
import review_transition as transition
import review_joint as base
import retention_gate
import veto_gate
import stable_ocr
import stable_gate

price,review,cache_key,supported=prior.price,prior.review,prior.cache_key,prior.supported
observe,OBSERVED=prior.observe,prior.OBSERVED
OCR=("ocr_attempts","ocr_recovered")
FIELDS=prior.FIELDS+("rivalry_score","rivalry_applied","task_before_guard","task_keep_score","task_protected")+OCR


def settings():
    return {**prior.settings(),"policy":"qwen-stable-v1",
            "trigger":"Bounded OCR recovery, search versus banner competition and independent task protection",
            "stable_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "stable_gate_sha256":stable_gate.signature(),"stable_ocr_sha256":stable_ocr.signature(),
            "ocr_timeout_ms":int(stable_ocr.TIMEOUT*1000)}


def primary(raw,query,observe=lambda pid:None,*,ocr=True):
    reader=stable_ocr.Reader()
    first=prior.primary(raw,query,observe,ocr=reader if ocr else False)
    return dict(first,ocr_attempts=reader.attempts,ocr_recovered=reader.recovered)


def adjust(row,observation,*,ocr_attempts=0,ocr_recovered=False):
    orig=row.copy()
    # Reuse the previously verified panel resolver. Ranking may change only
    # when both the search and the banner survived the independent exclusions.
    prior.adjust(row,observation)
    old=tuple(row[k] for k in ("gate_candidate","gate_score","gate_override","candidate_scores",
                               "close_guard","exclusion_scores","excluded"))
    decision,competition,changed=stable_gate.choose(orig,observation,old)
    if competition is not None:
        candidate,score,apply,scores=decision[:4]
        current=retention_gate.incumbent(orig)
        state=candidate if apply else current
        row.update(candidate_scores=scores,gate_candidate=candidate,gate_score=score,gate_override=apply,
                   surface_after_gate=state,opened_by_change=apply and state=="search"
                   and observation["motion_kind"] in ("open","stay"))
        if changed:
            row.update(row["prior_surface"],predicted=row["before_transition"])
            if state!=current:
                transition._apply(row,state)
                if state=="search":
                    task=veto_gate.active(veto_gate.features(orig,observation),veto_gate.load()[0])
                    if task["results"]>task["query"]:
                        row.update(search_task="results",foreground="목록")
                        if row["reviewer"] or row["opened_by_change"]:
                            row["predicted"]="목록"
            row.update(transition_state_changed=orig["state_choice"]!=row["state_choice"],
                       transition_banner_changed=orig["is_banner"]!=row["is_banner"])
            row["decision"]="입력란과 안내 띠의 변화, 화면에서 차지하는 위치를 함께 비교했습니다."
    proposed=row["predicted"]
    keep,protect=stable_gate.protect(orig,observation,proposed,competition if changed else None)
    if protect:
        row.update(predicted=orig["predicted"],decision=row["decision"]+" 대표 유형은 기존 판정을 유지했습니다.")
        if row["state_choice"]=="search" and row["predicted"] in ("목록","기타"):
            row.update(foreground=row["predicted"],search_task="results" if row["predicted"]=="목록" else "query")
    return dict(row,rivalry_score=competition,rivalry_applied=changed,task_before_guard=proposed,
                task_keep_score=keep,task_protected=protect,ocr_attempts=ocr_attempts,ocr_recovered=ocr_recovered)


def finish(first,review):
    obs=({k:first[k] for k in OBSERVED} if "change_status" in first else
         dict(prior.contest_state.detect(None,b""),change_ms=0.,result_score=None))
    return adjust(base.finish(first,review),obs,ocr_attempts=first.get("ocr_attempts",0),
                  ocr_recovered=first.get("ocr_recovered",False))


def validate(row,classes):
    err=ValueError("문자 인식·후보 비교·대표 유형 보호 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS) or any(type(row.get(k)) is not bool for k in (
            "ocr_recovered","rivalry_applied","task_protected","gate_override","opened_by_change",
            "transition_state_changed","transition_banner_changed","modal_active","is_banner","close_guard")):
        raise err
    attempts=row["ocr_attempts"]
    if (type(attempts) is not int or not 0<=attempts<=2 or
        row["ocr_recovered"]!=(attempts==2 and row["banner_signal"]!="unavailable")):
        raise err
    def valid(v):
        return type(v) in (int,float) and 0<=v<=1
    for k in ("gate_score","rivalry_score","task_keep_score"):
        if row[k] is not None and not valid(row[k]):
            raise err
    for k in ("candidate_scores","exclusion_scores"):
        m=row[k]
        if m is not None and (not isinstance(m,dict) or set(m)!=set(veto_gate.STATES)
                              or not all(valid(v) for v in m.values())):
            raise err
    saved=row["prior_surface"]
    if not isinstance(saved,dict) or set(saved)!=set(transition.SAVED):
        raise err
    orig={k:v for k,v in row.items() if k not in FIELDS}
    orig.update(saved,predicted=row["before_transition"])
    obs={k:row[k] for k in OBSERVED}
    baseline=prior.adjust(orig.copy(),obs)
    reviewed=prior.validate(baseline,classes)
    if adjust(orig,obs,ocr_attempts=attempts,ocr_recovered=row["ocr_recovered"])!=row:
        raise err
    return reviewed

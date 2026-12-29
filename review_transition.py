"""Learn when to retain the incumbent and recognize a newly opened search surface."""
import hashlib
import math
from pathlib import Path
import time

import joint_vote
import retention_gate
import review_joint as base
import review_layers
import search_transition

price,primary,review=base.price,base.primary,base.review
OBSERVED=("change_status","change_ratio","open_score","change_ms")
FIELDS=OBSERVED+("before_transition","prior_surface","gate_candidate","gate_score","gate_override",
                 "opened_by_change","surface_after_gate","transition_state_changed","transition_banner_changed")
SAVED=("search_state","search_task","is_banner","modal_active","foreground","background","state_choice","decision")


def settings():
    return {**base.settings(),"policy":"qwen-transition-v1",
            "trigger":"Learned retention under disagreement with optional visual change evidence",
            "transition_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "retention_gate_sha256":retention_gate.signature(),
            "search_transition_sha256":search_transition.signature()}


def cache_key(after,before):
    if not before:
        return after
    return hashlib.sha256(f"pair:{before}:{after}".encode()).hexdigest()


def observe(raw,previous):
    """Only scores travel in the review queue, never the before image."""
    start=time.perf_counter()
    status,fraction,score=search_transition.detect(previous(),raw)
    return dict(change_status=status,change_ratio=fraction,open_score=score,
                change_ms=round((time.perf_counter()-start)*1000,3))


def supports_open(row):
    if row["change_status"]!="paired" or row["change_ratio"]<=0:
        return False
    if row["open_score"] < search_transition.load()[0]["minimum"]:
        return False
    # A moving ad alone is insufficient. Require independent evidence in
    # the after image, and preserve explicit actions on an isolated dialog.
    if row.get("interior_box") and review_layers._modal_task(row):
        return False
    return (row["region_kind"]=="search" or row["element_role"] in ("inline","query","results")
            or row["search_signal"] in ("field","dismiss","drawer","suggestions")
            or "empty_search" in (row["overlay4"],row["overlay8"]))


def _apply(r,state):
    was=r["state_choice"]
    if state in ("banner","page") and was in ("inline","other"):
        r["is_banner"]=state=="banner"
        r["decision"]=("영역 간 관계를 비교해 본문과 별도의 안내 띠로 판단했습니다." if r["is_banner"]
                       else "안내 띠 후보를 본문의 일부로 판단했습니다.")
        return
    body=review_layers._body_task(r)
    votes=joint_vote.votes(r)
    if votes.get("page8") and votes["page8"]==r["reviewer"]:
        body=votes["page8"]
    elif r.get("review_view")=="interior":
        body=r["first"] or body
    if state=="search":
        results=r["task_signal"]=="items" or r["overlay8"]=="peers"
        task="목록" if results else "기타"
        r.update(state_choice="search",modal_active=True,search_state="active",is_banner=False,
                 search_task="results" if results else "query",foreground=task,background=body,
                 decision=("조작 전후의 변화와 검색 단서를 함께 확인했습니다." if r["opened_by_change"]
                           else "판정 유지 모델이 열린 검색창의 근거를 선택했습니다."))
    elif state=="modal":
        task=review_layers._modal_task(r) or votes.get("overlay8") or r["reviewer"] or r["first"]
        r.update(state_choice="modal",modal_active=True,search_state="unknown",search_task="unknown",
                 is_banner=False,foreground=task,background=body,
                 decision="창 안의 작업 근거가 더 강해 모달로 판정했습니다.")
    else:
        task=body
        field=bool(r["field_box"] or r["search_signal"]=="field" or r["element_role"]=="inline")
        r.update(state_choice="inline" if field else "other",modal_active=False,
                 search_state="inline" if field else "unknown",search_task="unknown",
                 is_banner=state=="banner",foreground=None,background=None,
                 decision="활성 창의 근거가 약해 본문 작업을 우선했습니다.")
    if task and r["first"] and (r["reviewer"] or r["opened_by_change"]):
        r["predicted"]=task


def adjust(row,observation):
    candidate,score,override=retention_gate.decide(row)
    current=retention_gate.incumbent(row)
    eligible=bool(row["first"] and not row.get("error") and not row.get("review_error")
                  and row["retry_status"]!="changed")
    override=bool(eligible and override)
    after_gate=candidate if override else current
    prior={k:row[k] for k in SAVED}
    row.update(observation,before_transition=row["predicted"],prior_surface=prior,
               gate_candidate=candidate,gate_score=score,gate_override=override,
               surface_after_gate=after_gate)
    promote=eligible and after_gate!="search" and supports_open(row)
    row["opened_by_change"]=promote
    final="search" if promote else after_gate
    if current!=final:
        _apply(row,final)
    row.update(transition_state_changed=prior["state_choice"]!=row["state_choice"],
               transition_banner_changed=prior["is_banner"]!=row["is_banner"])
    return row


def finish(first,review):
    observation={k:first[k] for k in OBSERVED} if "change_status" in first else dict(
        change_status="missing",change_ratio=None,open_score=None,change_ms=0.)
    return adjust(base.finish(first,review),observation)


def validate(row,classes):
    err=ValueError("이전 화면 비교와 판정 유지 근거가 일치하지 않습니다.")
    if any(k not in row for k in FIELDS) or any(type(row.get(k)) is not bool for k in (
            "gate_override","opened_by_change","transition_state_changed","transition_banner_changed",
            "modal_active","is_banner")):
        raise err
    status=row["change_status"]
    if (status not in ("missing","mismatch","paired") or type(row["change_ms"]) not in (int,float)
            or not math.isfinite(row["change_ms"]) or row["change_ms"]<0):
        raise err
    for k in ("change_ratio","open_score","gate_score"):
        v=row[k]
        if k!="gate_score" and (status=="paired")!=(v is not None):
            raise err
        if v is not None and (type(v) not in (float,int) or not 0<=v<=1):
            raise err
    prev=row["prior_surface"]
    if not isinstance(prev,dict) or set(prev)!=set(SAVED):
        raise err
    original={k:v for k,v in row.items() if k not in FIELDS}
    original.update(prev,predicted=row["before_transition"])
    reviewed=base.validate(original,classes)
    if adjust(original,{k:row[k] for k in OBSERVED})!=row:
        raise err
    return reviewed

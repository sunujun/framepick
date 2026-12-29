"""Reassess foreground ownership, then rank only the corresponding tasks.

The scheduler, crop and prompts deliberately stay identical to structure-v1.
No extra model call or screen capture is needed for a second opinion.
"""
import hashlib
from pathlib import Path

import joint_state
import joint_vote
import review_focus
import review_layers
import review_structure as base

primary, price, review = base.primary, base.price, base.review
FIELDS = ("before_joint", "initial_state", "initial_banner", "joint_search", "joint_modal",
          "joint_banner", "joint_state_changed", "relation_changed", "before_vote",
          "vote_candidate", "vote_score", "vote_changed")


def settings():
    return {**base.settings(), "policy": "qwen-joint-v1",
            "trigger": "Reassess active surfaces with search and strip relations, then rank visible task evidence",
            "joint_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "joint_state_sha256": joint_state.signature(), "joint_vote_sha256": joint_vote.signature()}


def resolve(r, p):
    state = r["state_choice"]
    if r.get("retry_status")=="changed":
        return state, r["is_banner"]
    paired = r["layer4"] == r["layer8"] == "modal"
    isolated = bool(r["interior_box"] or r["panel_box"])
    field = bool(r["field_box"] or r["search_signal"] == "field" or r["element_role"]=="inline")
    # Preserve explicit search queries and unambiguous isolated form controls.
    if p["search"] >= .83 and (r["region_kind"]=="search" or r["overlay8"]=="empty_search"
                              or r["search_signal"] in ("dismiss","drawer","suggestions")):
        state = "search"
    elif (isolated and paired and p["modal"] >= .48 and r["overlay8"]!="empty_search"
          or p["modal"] >= .78 and (isolated or paired or r["layer4"]=="modal")):
        state = "modal"
    elif state=="search" and p["search"] < .45 and r["layer8"]=="page" and not isolated:
        state = "inline" if field else "other"
    elif state=="modal" and not isolated and not paired and max(p["page"],p["banner"]) >= .86:
        state = "inline" if field else "other"
    banner = False
    if state not in ("modal","search"):
        banner = p["banner"] >= .58 or (r["is_banner"] and p["banner"] >= .2)
    return state, banner


def adjust(r):
    p = joint_state.predict(r)
    state, banner = resolve(r,p)
    changed = state!=r["state_choice"]
    r.update(before_joint=r["predicted"],initial_state=r["state_choice"],initial_banner=r["is_banner"],
             joint_search=p["search"],joint_modal=p["modal"],joint_banner=p["banner"],
             joint_state_changed=changed,relation_changed=banner!=r["is_banner"],
             state_choice=state,modal_active=state in ("modal","search"),is_banner=banner)
    if changed:
        body = review_layers._body_task(r)
        votes = joint_vote.votes(r)
        if votes.get("page8") and votes["page8"]==r["reviewer"]:
            body = votes["page8"]
        task, query = None, "unknown"
        if state=="modal":
            task = review_layers._modal_task(r) or votes.get("overlay8") or r["reviewer"] or r["first"]
            reason = "창 경계와 전면 작업 단서를 다시 확인해 모달로 판단했습니다."
        elif state=="search":
            items = r["task_signal"]=="items" or r["overlay8"]=="peers"
            task,query = ("목록","results") if items else ("기타","query")
            reason = "입력란과 안내 영역의 위치를 비교해 열린 검색창으로 판단했습니다."
        else:
            reason = "입력란과 안내 영역을 분리해 본문 작업을 선택했습니다."
        r.update(search_state={"search":"active","inline":"inline"}.get(state,"unknown"),
                 foreground=task,background=body if r["modal_active"] else None,
                 search_task=query,decision=reason)
        if r["first"] and r["reviewer"]:
            r["predicted"] = task or body
    if r["relation_changed"] and not r["modal_active"]:
        r["decision"] = ("본문을 가리지 않는 안내 영역을 구분했습니다." if banner
                         else "가장자리 후보를 별도 안내 배너에서 제외했습니다.")
    label, score, apply = joint_vote.decide(r)
    r.update(before_vote=r["predicted"],vote_candidate=label,vote_score=score,vote_changed=apply)
    if apply:
        if state=="modal":
            r["foreground"] = label
        r.update(predicted=label,decision=f"활성 영역을 구분하고 작업별 근거를 비교해 ‘{label}’으로 판단했습니다.")
    return r


def finish(first,review):
    return adjust(base.finish(first,review))


def validate(row,classes):
    """Rebuild the baseline, validate its inputs and check the entire new decision trace."""
    if (any(k not in row for k in (*FIELDS,*base.FIELDS)) or
            any(type(row.get(k)) is not bool for k in ("initial_banner","joint_state_changed",
                "relation_changed","vote_changed","is_banner","modal_active")) or
            any(type(row[k]) not in (float,int) or not 0<=row[k]<=1
                for k in ("joint_search","joint_modal","joint_banner","vote_score")
                if k!="vote_score" or row[k] is not None)):
        raise ValueError("상태 재판정 기록을 확인하세요.")
    # Replaying a decision overwrites intermediate observations. Check the
    # original types first: Python otherwise treats 1 and True as equal.
    if (not isinstance(row.get("pre_guard_layer"),dict)
            or set(row["pre_guard_layer"]) != set(review_focus.LAYER)
            or any(type(row.get(k)) is not bool for k in (
                "structure_promoted","final_changed","state_promoted","action_applied",
                "state_changed","strip_selected","state_before_modal","state_before_banner",
                "protect_veto"))):
        raise ValueError("재판정 전 관측 기록을 확인하세요.")
    try:
        return _replay(row,classes)
    except (KeyError,TypeError,IndexError) as exc:
        raise ValueError("재판정 단서가 빠졌거나 형식이 잘못됐습니다.") from exc


def _replay(row,classes):
    original = {k:v for k,v in row.items() if k not in FIELDS}
    original.update(row["pre_guard_layer"],predicted=row["pre_guard"])
    before = base.complete(review_focus.guard(original),row["retry_evidence"],row["retry_ms"])
    reviewed = base.validate(before,classes)
    if adjust(before)!=row:
        raise ValueError("활성 상태 또는 최종 판정 재현 실패")
    return reviewed

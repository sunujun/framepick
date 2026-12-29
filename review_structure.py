"""Keep the previous 4B and 8B prompts. Add geometric and learned evidence.

Carry first-pass observations separately so that a final verdict or a reviewer
can never leak into selection. Every decision can be replayed from a row.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
from pathlib import Path
import time

import final_evidence
import panel_contours
import repeat_structure
import review_focus
import review_purpose as prior
import review_spatial

OBSERVED = ("panel_box", "panel_score", "repeat_score", "structure_ms")
ROUTE = ("structure_reason", "structure_promoted")
FINAL = ("prior_verdict", "final_candidate", "final_score", "final_changed")
FIELDS = OBSERVED + ROUTE + FINAL


def settings():
    return {**prior.settings(), "policy": "qwen-structure-v1",
            "trigger": "Raised card contours, repeated item proposals and reviewer action reliability",
            "structure_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "panel_sha256": panel_contours.signature(),
            "repeat_sha256": repeat_structure.signature(),
            "final_evidence_sha256": final_evidence.load()[1]}


def observe_structure(raw):
    start = time.perf_counter()
    box, quality = panel_contours.detect(raw)
    repeat = repeat_structure.score(raw)
    return dict(panel_box=box, panel_score=quality, repeat_score=repeat,
                structure_ms=round(1000*(time.perf_counter()-start), 3))


def price(row):
    route = prior.price(row)
    reason = "none"
    first = row.get("category", row.get("first"))
    if not route["reviewed"] and first:
        if row["panel_box"]:
            reason = "panel"
        elif repeat_structure.request(first, row["repeat_score"]):
            reason = "repeat"
    if reason != "none":
        route.update(reviewed=True, route_kind="protect" if reason=="panel" else "promote")
    return dict(route, structure_promoted=reason!="none", structure_reason=reason)


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(observe_structure, raw)
        first = prior.primary(raw, query, observe, ocr=ocr)
        first.update(future.result())
    # Keep the first pass's interiors and real search drawers intact. A newly
    # discovered contour informs arbitration but does not crop away the scene.
    if first["interior_box"] or first["search_state"]=="active" or first.get("layer")!="modal":
        first.update(panel_box=None, panel_score=0.)
    first.update(price(first))
    if first["structure_promoted"]:
        first["reason"] = review_focus.reason(first)
        first["focus_reason"] = review_spatial.focus(
            True, first["modal_box"], first["search_state"]=="active",
            first["task_signal"], first["relation_score"])
    return first


review = prior.review


def complete(row, cue, ms):
    result = prior.complete(row, cue, ms)
    strong = repeat_structure.request(row["first"], row["repeat_score"])
    label, score, change = final_evidence.decide(result, strong)
    result.update(prior_verdict=result["predicted"], final_candidate=label,
                  final_score=score, final_changed=change)
    if change:
        if result["state_choice"]=="modal":
            result.update(foreground=label, decision=f"창 안의 작업과 8B의 근거를 함께 확인해 ‘{label}’으로 판단했습니다.")
        else:
            result.update(decision="반복되는 화면 구조와 8B의 항목 탐색 단서가 일치해 목록으로 판단했습니다.")
        result["predicted"]=label
    return result


def finish(first, review):
    answer = review() if first["reviewed"] else None
    row = prior.candidate(first, answer)
    row.update({k:first[k] for k in OBSERVED+ROUTE})
    return complete(row, (answer or {}).get("retry_evidence"), (answer or {}).get("retry_ms", 0.))


def validate(row, classes):
    err=ValueError("구조 탐지 또는 최종 판정 기록이 일치하지 않습니다.")
    if any(k not in row for k in (*FIELDS,*prior.FIELDS,*prior.layers.FIELDS,*prior.review_origin.FIELDS)):
        raise err
    for k in ("structure_promoted","final_changed","state_promoted","action_applied","state_changed",
              "strip_selected","state_before_modal","state_before_banner","protect_veto"):
        if type(row[k]) is not bool:
            raise err
    for k in ("structure_ms","strip_ms","repeat_score","panel_score","final_score",*prior.PIXELS,
              "route_search","route_modal","action_score","strip_score","owner_score","protect_score",
              *("state_"+k for k in prior.layers.STATES)):
        v=row[k]
        if v is None and k in ("action_score","owner_score","protect_score","final_score"):
            continue
        if type(v) not in (int,float) or not math.isfinite(v) or v<0 or (not k.endswith("_ms") and v>1):
            raise err
    if (any(row[k] is not None and not review_spatial.valid_box(row[k]) for k in ("panel_box","strip_box"))
            or (row["panel_box"] is None)!=(row["panel_score"]==0)
            or row["panel_box"] and (row["interior_box"] or row["layer4"]!="modal"
                                     or row["pre_guard_layer"]["search_state"]=="active")
            or row["modal_active"] and row["is_banner"]
            or any(row[k] is not None and row[k] not in classes
                   for k in ("prior_verdict","final_candidate","action_candidate"))):
        raise err
    return review_focus.validate(row, classes, replay_vote=complete, price=price)

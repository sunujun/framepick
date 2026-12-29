"""Use only first-pass signals to schedule a review, then classify the panel action.

The route and the action have different feature sets. A reviewer observation
must never influence the score that scheduled it. Recompute both on export.
"""
import hashlib
import math
from pathlib import Path
import time

import modal_action
import probe_value
import review_focus
import review_layers as layers
import review_origin
import review_spatial
import review_utility
import state_route

PIXELS = ("route_pixel_search", "route_pixel_modal")
ROUTE = ("route_search", "route_modal", "route_before_state", "state_promoted")
ACTION = ("before_action", "action_candidate", "action_score", "action_applied")
FIELDS = PIXELS + ROUTE + ACTION


def settings():
    return {
        **layers.settings(),
        "policy": "qwen-purpose-v1",
        "trigger": "Pre-review active state scores and corroborated in-dialog action classification",
        "purpose_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "state_route_sha256": state_route.signature(),
        "modal_action_sha256": modal_action.signature(),
    }


def price(row):
    route = review_origin.price(row)
    state = state_route.predict(row)
    promote = not route["reviewed"] and state["request"]
    route.update(route_search=state["search"], route_modal=state["modal"],
                 route_before_state=route["route_kind"], state_promoted=promote)
    if promote:
        # Preserve existing reviews and use the normal foreground review budget.
        route.update(reviewed=True, route_kind="protect")
    return route


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    first = layers.primary(raw, query, observe, ocr=ocr)
    first.update(state_route.pixels(raw))
    first.update(price(first))
    if first["state_promoted"]:
        first["reason"] = review_focus.reason(first)
        first["focus_reason"] = review_spatial.focus(
            True, first["modal_box"], first["search_state"] == "active",
            first["task_signal"], first["relation_score"])
    return first


def candidate(first, answer):
    row = layers._candidate(first, answer)
    row.update({k:first[k] for k in PIXELS + ROUTE})
    return row


def adjust(row):
    layers.adjust(row)
    row.update(before_action=row["predicted"], action_candidate=None,
               action_score=None, action_applied=False)
    if row["state_choice"] != "modal" or not row.get("reviewer"):
        return row
    result = modal_action.predict(row)
    label = result["category"]
    row.update(action_candidate=label, action_score=result["score"])
    if result["apply"] and label and label != row["predicted"]:
        row.update(predicted=label, foreground=label, action_applied=True,
                   decision=f"창 내부의 선택지와 조작 단서를 함께 확인해 ‘{label}’으로 판단했습니다.")
    return row


def review(slot, body, first):
    if first["interior_box"]:
        return review_focus.interior(slot, body, first["interior_box"])
    answer = review_focus.prior.review(slot, body, first)
    if not answer or not answer.get("category"):
        return answer
    projection = review_origin.decide(adjust(candidate(first, answer)))
    if probe_value.quote(projection)[2] == "none":
        return answer
    start = time.perf_counter()
    try:
        cue = review_utility.retry(slot, body)
    except review_focus.ERRORS:
        cue = None
    ms = max(.01, round(1000*(time.perf_counter()-start), 2))
    return dict(answer, retry_evidence=cue, retry_ms=ms, ms=round(answer["ms"]+ms, 2))


def complete(row, cue, ms):
    return review_origin.complete(adjust(row), cue, ms)


def finish(first, review):
    answer = review() if first["reviewed"] else None
    return complete(candidate(first, answer), (answer or {}).get("retry_evidence"),
                    (answer or {}).get("retry_ms", 0.))


def validate(row, classes):
    err = ValueError("재검토 전 활성 점수 또는 창 내부 작업 판정 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS + layers.FIELDS + review_origin.FIELDS):
        raise err
    for k in ("state_promoted", "action_applied", "state_changed", "strip_selected",
              "state_before_modal", "state_before_banner", "protect_veto"):
        if type(row[k]) is not bool:
            raise err
    for k in (*PIXELS, "route_search", "route_modal", "action_score", "strip_score", "strip_ms",
              *("state_"+s for s in layers.STATES), "owner_score", "protect_score"):
        v = row[k]
        if k in ("action_score", "owner_score", "protect_score") and v is None:
            continue
        if type(v) not in (int, float) or not math.isfinite(v) or v < 0 or (k != "strip_ms" and v > 1):
            raise err
    if (row["strip_box"] is not None and not review_spatial.valid_box(row["strip_box"])
            or row["is_banner"] and row["modal_active"]
            or row["action_candidate"] is not None and row["action_candidate"] not in classes):
        raise err
    return review_focus.validate(row, classes, replay_vote=complete, price=price)

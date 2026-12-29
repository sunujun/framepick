"""Estimate the active UI separately from the presence of an edge notice.

Run the strip detector on the full input in parallel with the ordinary first
pass. Fuse the resulting proposal only after the original observation phase.
The 4B queue, 8B prompt, first-vote protection and question policy are shared.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
from pathlib import Path
import time

import active_state
import banner_objects
import probe_value
import review_focus
import review_fused as fused
import review_origin
import review_spatial
import review_utility

DETECTION = ("strip_box", "strip_score", "strip_ms")
FIELDS = DETECTION + (
    "state_before_label", "state_before_search", "state_before_modal", "state_before_banner",
    "state_choice", "state_search", "state_modal", "state_inline", "state_other",
    "state_changed", "strip_selected", "state_reason",
)
STATES = ("search", "modal", "inline", "other")


def settings():
    return {
        **review_origin.settings(),
        "policy": "qwen-layers-v1",
        "trigger": "Active state probabilities and a separate hard-negative-trained banner detector",
        "layers_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "state_sha256": active_state.signature(),
        "banner_objects_sha256": banner_objects.signature(),
    }


def _locate(raw):
    start = time.perf_counter()
    result = banner_objects.detect(raw)
    return dict(strip_box=result["box"], strip_score=result["score"],
                strip_ms=round((time.perf_counter()-start)*1000, 3))


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    with ThreadPoolExecutor(max_workers=1) as pool:
        strip = pool.submit(_locate, raw)
        first = review_origin.primary(raw, query, observe, ocr=ocr)
        first.update(strip.result())
    return first


def _body_task(row):
    # Prefer independently corroborated cues from the page when a putative
    # overlay turns out to have been an ordinary header or a small notice.
    page4, page8 = (fused.CUES.get(row.get(k), (None,))[0] for k in ("page4", "page8"))
    if page4 and page4 == page8:
        return page4
    if row["first"] in (page4, page8) and row["first"]:
        return row["first"]
    if page4 and page4 == row.get("reviewer"):
        return page4
    return row["first"] or row["predicted"]


def _modal_task(row):
    for key in ("overlay8", "overlay4"):
        if row.get("layer"+key[-1]) != "modal":
            continue
        if row.get(key) in ("preferences", "credentials", "transaction", "subscription"):
            return fused.CUES[row[key]][0]
    return None


def _choose(row, p):
    """Require evidence for a reversal. Keep uncertain existing observations."""
    opened = row["search_state"] == "active"
    block = row["modal_active"]
    # A crop with an explicit action already isolates the dialog from the page.
    if row.get("interior_box") and row["overlay8"] in ("preferences", "credentials", "transaction", "subscription"):
        return "modal"
    best = max(STATES, key=p.get)
    if p[best] >= .80 and (not row.get("interior_box") or best in ("modal", "search")):
        return best
    if opened:
        return "search"
    if block:
        return "modal"
    return "inline" if row["search_state"] == "inline" else "other"


def adjust(row):
    # Read the same observation schema as the historical training batches.
    inputs = dict(row, **row["pre_guard_layer"], predicted=row["pre_guard"])
    p = active_state.predict(inputs)
    state = _choose(row, p)
    row.update(state_before_label=row["predicted"], state_before_search=row["search_state"],
               state_before_modal=row["modal_active"], state_before_banner=row["is_banner"],
               state_choice=state, **{"state_"+k:p[k] for k in STATES})
    previous = row["search_state"] == "active"
    confirmed = state in ("search", "modal")
    bounds = banner_objects.load()
    # A strong detection on its own is useful when text recognition is
    # unavailable. A weaker detection requires an independent page cue.
    page = (p["inline"]+p["other"] >= .8 or row["banner_signal"] not in ("none","unavailable")
            or "banner" in (row["layer4"], row["layer8"]))
    selected = bool(not confirmed and row["strip_box"] and
                    row["strip_score"] >= bounds["threshold" if page else "strict"])
    row["strip_selected"] = selected
    row["is_banner"] = not confirmed and (selected or row["is_banner"])
    row["modal_active"] = confirmed
    row["search_state"] = ("active" if state == "search" else
                           "inline" if state == "inline" else "unknown")
    can_change = bool(row.get("reviewer") and row.get("first"))
    if state == "search":
        if not previous:
            items = row["task_signal"] == "items" or row.get("overlay8") == "peers"
            row.update(search_task="results" if items else "query",
                       background=_body_task(row), foreground="목록" if items else "기타")
            if can_change:
                row["predicted"] = row["foreground"]
    elif state == "modal":
        row["search_task"] = "unknown"
        task = _modal_task(row)
        if can_change and task and (previous or not row["state_before_modal"]):
            row.update(predicted=task, foreground=task, background=_body_task(row))
        elif previous:
            row.update(foreground=None, background=_body_task(row))
    else:
        row.update(search_task="unknown", foreground=None, background=None)
        if can_change and (previous or row["state_before_modal"]):
            row["predicted"] = _body_task(row)
    changed = (previous != (state == "search") or row["state_before_modal"] != confirmed
               or row["state_before_banner"] != row["is_banner"]
               or row["state_before_search"] != row["search_state"])
    row["state_changed"] = changed
    reason = {"search":"검색창이 열려 있어 창 내부의 작업을 확인했습니다.",
              "modal":"화면을 가리는 창을 검색창과 구분했습니다.",
              "inline":"일반 입력란과 열린 검색창을 구분해 본문을 우선했습니다.",
              "other":"열린 창의 근거가 약해 본문을 우선했습니다."}[state]
    if selected:
        reason += " 화면을 가리지 않는 별도 안내 영역을 찾았습니다."
    row["state_reason"] = reason
    if changed:
        row["decision"] = reason
    return row


def _candidate(first, answer):
    row = review_focus.candidate(first, answer)
    row.update({k:first[k] for k in DETECTION})
    return row


def review(slot, body, first):
    if first["interior_box"]:
        return review_focus.interior(slot, body, first["interior_box"])
    answer = review_focus.prior.review(slot, body, first)
    if not answer or not answer.get("category"):
        return answer
    projected = review_origin.decide(adjust(_candidate(first, answer)))
    if probe_value.quote(projected)[2] == "none":
        return answer
    start = time.perf_counter()
    try:
        cue = review_utility.retry(slot, body)
    except review_focus.ERRORS:
        cue = None
    ms = max(.01, round((time.perf_counter()-start)*1000, 2))
    return dict(answer, retry_evidence=cue, retry_ms=ms, ms=round(answer["ms"]+ms, 2))


def complete(row, cue, ms):
    return review_origin.complete(adjust(row), cue, ms)


def finish(first, review):
    answer = review() if first["reviewed"] else None
    return complete(_candidate(first, answer), (answer or {}).get("retry_evidence"),
                    (answer or {}).get("retry_ms", 0.))


def validate(row, classes):
    error = ValueError("활성 상태 또는 배너 탐지 기록을 확인하세요.")
    if any(k not in row for k in (*FIELDS, *review_origin.FIELDS)):
        raise error
    for k in ("state_changed", "strip_selected", "state_before_modal", "state_before_banner", "protect_veto"):
        if type(row[k]) is not bool:
            raise error
    for k in ("strip_ms", "strip_score", *("state_"+s for s in STATES), "owner_score","protect_score"):
        v = row[k]
        if k in ("owner_score", "protect_score") and v is None:
            continue
        if type(v) not in (int,float) or not math.isfinite(v) or v < 0 or (k != "strip_ms" and v > 1):
            raise error
    if (row["strip_box"] is not None and not review_spatial.valid_box(row["strip_box"])
            or row["state_choice"] not in STATES or row["is_banner"] and row["modal_active"]
            or not math.isclose(sum(row["state_"+s] for s in STATES), 1, abs_tol=.00001)):
        raise error
    return review_focus.validate(row, classes, replay_vote=complete, price=review_origin.price)

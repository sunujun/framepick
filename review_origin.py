"""Learned ownership of search results, protection of the first vote and retry value."""
import hashlib
import math
import time
from pathlib import Path

import candidate_gap
import focus_cost
import owner_model
import probe_value
import protect_model
import review_focus as base
import review_utility

FIELDS = (
    "owner_score", "owner_action", "before_owner", "protect_score", "protect_veto",
    "before_protect", "probe_bucket",
)


def settings():
    return {
        **base.settings(),
        "policy": "qwen-origin-v1",
        "trigger": "Search result ownership, first-vote protection and observed retry value",
        "origin_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "owner_sha256": owner_model.signature(),
        "protection_sha256": protect_model.signature(),
        "probe_value_sha256": probe_value.load()[1],
        "retry_cost_seconds": probe_value.load()[0]["seconds"],
    }


def price(row):
    # Keep the v2 primary queue fixed. Replace the optional-question forecast
    # separately so differences in 8B arbitration can be measured on matched rows.
    route = focus_cost.route(row)
    forecast = probe_value.forecast(row)
    for key in ("expected_seconds", "expected_gain"):
        route[key] = forecast[key]
    return route


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    first = base.primary(raw, query, observe, ocr=ocr)
    first.update(price(first))
    return first


def decide(row):
    """Apply both learned models before choosing whether to spend a second call."""
    row.update(before_owner=row["predicted"], owner_action="none", owner_score=None)
    if (row.get("reviewer") and row["search_state"] == "active"
            and row["predicted"] in ("목록", "기타") and not row.get("interior_box")):
        p = owner_model.predict(row)
        row["owner_score"] = p
        if p >= .80 and row["predicted"] != "목록":
            row.update(predicted="목록", owner_action="results",
                       decision="검색창 내부에 선택할 수 있는 결과 항목이 있다고 판단했습니다.")
        elif p < .20 and row["predicted"] == "목록" and row["overlay8"] != "peers":
            row.update(predicted="기타", owner_action="query",
                       decision="목록이 열린 검색창에 속한다는 근거가 약해 검색어 입력으로 판단했습니다.")
    candidate = row["predicted"]
    # No estimate is available if the two labels agree or there was no 4B score.
    score = None
    if (row.get("first") and row.get("reviewer") and candidate
            and row["first"] != candidate and row.get("confidence") is not None):
        score = protect_model.predict(row, candidate)
    keep = score is not None and score >= protect_model.load()[0]["threshold"]
    row.update(before_protect=candidate, protect_score=score, protect_veto=keep)
    if keep:
        row.update(predicted=row["first"], decision="첫 답을 바꾸면 오답이 될 위험이 높아 4B 판정을 유지했습니다.")
    if (row["search_state"] == "active" and row["predicted"] in ("목록","기타")
            and (keep or row["owner_action"] != "none")):
        row.update(search_task="results" if row["predicted"] == "목록" else "query",
                   foreground=row["predicted"])
    return row


def review(slot, body, first):
    if first["interior_box"]:
        return base.interior(slot, body, first["interior_box"])
    answer = base.prior.review(slot, body, first)
    if not answer or not answer.get("category"):
        return answer
    proposal = decide(base.candidate(first, answer))
    if probe_value.quote(proposal)[2] == "none":
        return answer
    start = time.perf_counter()
    try:
        cue = review_utility.retry(slot, body)
    except base.ERRORS:
        cue = None
    ms = max(.01, round(1000*(time.perf_counter()-start), 2))
    return dict(answer, retry_evidence=cue, retry_ms=ms, ms=round(answer["ms"]+ms, 2))


def complete(row, cue, ms):
    forecast = probe_value.forecast(dict(row, **row["pre_guard_layer"]))
    decide(row)
    bucket, candidate, why, gain, seconds = probe_value.quote(row)
    label, status, action, vote = base.final_vote(row, why, cue)
    row.update(pre_retry=row["predicted"], gap_score=candidate_gap.risk(row),
               retry_evidence=cue, retry_reason=why, retry_status=status,
               retry_action=action, retry_label=vote, retry_ms=ms,
               decision=row["decision"] + review_utility.suffix(status), predicted=label,
               question_candidate=candidate, question_gain=gain, question_seconds=seconds,
               probe_bucket=bucket, **forecast)
    return row


def finish(first, review):
    answer = review() if first["reviewed"] else None
    return complete(base.candidate(first, answer), (answer or {}).get("retry_evidence"),
                    (answer or {}).get("retry_ms", 0.))


def validate(row, classes):
    if any(k not in row for k in FIELDS) or type(row.get("protect_veto")) is not bool:
        raise ValueError("첫 판정 보호 기록이 없습니다.")
    for k in ("protect_score", "owner_score"):
        p = row[k]
        if p is not None and (type(p) not in (int,float) or not math.isfinite(p) or not 0 <= p <= 1):
            raise ValueError("소속 또는 보호 점수 오류")
    return base.validate(row, classes, replay_vote=complete, price=price)

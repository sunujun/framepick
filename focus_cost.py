"""Replay the estimated cost and benefit of one optional question to resident 8B.

Gain is a signed probability of gaining a correct answer. Times are seconds of
active service, not queue delay. Only aggregate estimates from earlier batches
are loaded. Ten previous questions are weak evidence, especially about harm:
never interpret their observed zero losses as a guarantee of zero risk.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import error_predictor
import utility_policy

WEIGHTS = Path(__file__).with_name("models") / "focus_cost.json"


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    model = json.loads(raw)
    probabilities = ("change_wrong", "change_right", "still_wrong", "fix", "loss")
    if (
        model["version"] != 1
        or not 0 < model["retry_seconds"] < 90
        or not all(0 < model[k] < 1 for k in probabilities)
        or model["risk_sha256"] != error_predictor.load()[1]
    ):
        raise ValueError("추가 질문 비용 추정 모델을 확인하세요.")
    for group in ("all", "active", "panel", "page"):
        probability, gain = model["profiles"][group]
        if not (0 <= probability <= 1 and 0 <= gain <= probability):
            raise ValueError("추가 질문 확률 또는 예상 개선 폭이 잘못되었습니다.")
    return model, hashlib.sha256(raw).hexdigest()


def group(row):
    """Use only features available before loading 8B."""
    if row.get("search_state") == "active":
        return "active"
    if row.get("visual_layer", row.get("visual")) == "panel":
        return "panel"
    return "page"


def estimate(row):
    """Conditional on requesting 8B, include the chance of an extra question.

    retry_gain and retry_seconds are already probability weighted. No second
    request is budgeted when the first 8B input already isolates the dialog.
    """
    model, _ = load()
    gain, seconds = error_predictor.benefit(row)
    probability, delta = (0.0, 0.0) if row.get("interior_box") else model[
        "profiles"
    ][group(row)]
    delta = round(delta, 6)
    extra = round(probability * model["retry_seconds"], 6)
    return dict(
        retry_probability=round(probability, 6),
        retry_gain=delta,
        retry_seconds=extra,
        expected_gain=round(gain + delta, 6),
        expected_seconds=round(seconds + extra, 6),
    )


def route(row):
    """Preserve safety gates. Reprice discretionary reviews before scheduling."""
    old = utility_policy.route(row)
    cost = estimate(row)
    policy = error_predictor.load()[0]
    worth = cost["expected_gain"] >= policy["min_gain_per_second"] * cost["expected_seconds"]
    if row.get("interior_box") or old["route_kind"] == "protect":
        kind = "protect"
    elif row["confidence"] < 0.998:
        kind = "keep" if worth else "save"
    else:
        kind = "promote" if worth and old["error_risk"] >= policy["threshold"] else "pass"
    return dict(
        error_risk=old["error_risk"],
        expected_gain=cost["expected_gain"],
        expected_seconds=cost["expected_seconds"],
        route_kind=kind,
        reviewed=kind in ("protect", "keep", "promote"),
    )


def residual(risk, changed, model):
    """Bayes update from 4B risk and observed change after the primary review."""
    wrong = model["change_wrong"]
    right = model["change_right"]
    if changed:
        # Replacing a correct first answer necessarily makes it wrong.
        a, b = risk * wrong, (1 - risk) * right
        return (a * model["still_wrong"] + b) / (a + b)
    a, b = risk * (1 - wrong), (1 - risk) * (1 - right)
    return a / (a + b)


def incremental(row, model=None):
    """Price another question after seeing the actual 8B proposal.

    The optional model parameter supports replay during fitting. The previous
    question and its measured time are deliberately unavailable as features.
    """
    if row.get("interior_box") or not row.get("reviewer") or not row.get("first"):
        return dict(retry_gain=0.0, retry_seconds=0.0, reason="none")
    if model is None:
        model = load()[0]
    proposal = row.get("pre_retry") or row["predicted"]
    before = dict(row, predicted=proposal)
    risk = residual(before["error_risk"], proposal != row["first"], model)
    delta = round(risk * model["fix"] - (1 - risk) * model["loss"], 6)
    seconds = model["retry_seconds"]
    price = error_predictor.load()[0]["min_gain_per_second"]
    # A high expected return is necessary, but not sufficient: require a
    # specific conflict or gap in the evidence to motivate the new question.
    reason = utility_policy.reason(before) if delta >= price * seconds else "none"
    return dict(retry_gain=delta, retry_seconds=seconds, reason=reason)


def retry_reason(row):
    return incremental(row)["reason"]

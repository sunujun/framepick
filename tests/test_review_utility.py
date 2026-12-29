"""Verify cost routing without starting a model or trusting evaluation labels."""

import json
from types import SimpleNamespace

import pytest
from test_review_pixel import screen, vote

import compare_inference
import compare_run
import model_metrics
import review_utility as policy
import semantic_cache
import utility_policy as rules


@pytest.mark.parametrize(
    "risk,gain,seconds,confidence,kind",
    [
        (0.85, 0.15, 4.0, 0.9999, "promote"),
        (0.85, 0.15, 10.0, 0.9999, "pass"),
        (0.05, -0.3, 4.0, 0.897, "save"),
        (0.77, 0.35, 4.0, 0.85, "keep"),
    ],
)
def test_expected_gain_per_second(monkeypatch, risk, gain, seconds, confidence, kind):
    monkeypatch.setattr(rules.error_predictor, "risk", lambda row: risk)
    monkeypatch.setattr(rules.error_predictor, "benefit", lambda row: (gain, seconds))
    monkeypatch.setattr(policy.base.prior.detector, "detect", lambda *a, **kw: {})
    raw = screen(lens=False, field=False, close=False)
    first = policy.primary(raw, lambda: {**vote(), "confidence": confidence}, ocr=False)
    assert first["route_kind"] == kind
    count = []

    def ask():
        count.append(1)
        return (
            {**vote(True), "edge": 576, "retry_evidence": "article", "retry_ms": 1.0}
            if rules.reason(policy.candidate(first, {**vote(True), "edge": 576}))
            != "none"
            else {**vote(True), "edge": 576}
        )

    row = policy.finish(first, ask)
    assert bool(count) == (kind in ("promote", "keep"))
    model_metrics.validate_route([row], 0.998, utility=True)
    for change in [
        {"route_kind": "unknown"},
        {"expected_gain": -1},
        {"expected_seconds": 0},
        {"error_risk": 0.37},
        {"retry_evidence": "fake"},
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, **change}], 0.998, utility=True)


def test_protected_foreground_without_scores(monkeypatch):
    raw = screen()
    first = policy.primary(raw, vote, ocr=False)
    assert first["reviewed"] and first["route_kind"] == "protect"
    assert rules.route({**first, "confidence": None, "visual": "unknown"})["reviewed"]


def test_cue_is_atomic_and_unknown_is_not_a_vote(monkeypatch):
    monkeypatch.setattr(rules, "reason", lambda row: "error_risk")
    row = {
        "predicted": "랜딩",
        "search_state": "absent",
        "element_role": "background",
        "visual_layer": "unknown",
    }
    assert rules.decision(row, "article") == (
        "상세",
        "error_risk",
        "changed",
        "read_one",
        "상세",
    )
    assert rules.decision(row, "uncertain")[2] == "kept"
    assert rules.decision(row, None)[2] == "failed"
    assert rules.decision(dict(row, search_state="active"), "article")[2] == "kept"
    assert rules.decision(dict(row, search_state="active"), "results")[0] == "목록"


@pytest.mark.parametrize(
    "reply",
    [{"cue": "options"}, {"cue": "wrong"}, {"cue": "product", "category": "settings"}],
)
def test_second_prompt_has_no_independent_category(monkeypatch, reply):
    def post(address, req, timeout):
        schema = req["response_format"]["json_schema"]["schema"]
        assert schema["required"] == list(schema["properties"]) == ["cue"]
        assert set(schema["properties"]["cue"]["enum"]) == set(rules.CUES)
        return {"choices": [{"message": {"content": json.dumps(reply)}}]}

    monkeypatch.setattr(policy, "_post", post)
    slot = SimpleNamespace(address="test")
    body = compare_inference.request_body(screen())
    if reply == {"cue": "options"}:
        assert policy.retry(slot, body) == "options"
    else:
        with pytest.raises(ValueError):
            policy.retry(slot, body)


def test_policies_have_separate_cache_but_same_4b_and_first_review():
    assert semantic_cache.identity() != semantic_cache.identity("utility")
    old, new = [compare_run.entry(k, 1)["params"] for k in ("semantic", "utility")]
    for key in (
        "first_prompt_sha256",
        "review_prompt_sha256",
        "weights_sha256",
        "review_weights_sha256",
    ):
        assert old[key] == new[key]
    assert old["retry_prompt_sha256"] != new["retry_prompt_sha256"]

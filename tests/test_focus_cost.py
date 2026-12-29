"""Exercise cost routing with replayable image observations and no model server."""

import json

import pytest

import error_predictor
import focus_cost as cost
import train_focus_cost as fit
import utility_policy


def first(**changes):
    row = {
        "category": "기타",
        "visual": "unknown",
        "layer": "page",
        "page": "intro",
        "overlay": "none",
        "confidence": 0.98,
        "search_state": "inline",
    }
    return {**row, **changes}


def reviewed(**changes):
    row = {
        "first": "기타",
        "reviewer": "기타",
        "predicted": "기타",
        "visual_layer": "banner",
        "confidence": 0.93,
        "error_risk": 0.96,
        "search_state": "unknown",
        "element_role": "settings",
        "element_score": 0.80,
    }
    return {**row, **changes}


def test_rebuild_on_disjoint_prior_batches():
    model, _ = cost.load()
    assert model == fit.train()
    assert set(model["sources"]) == {"semantic", "utility"}
    assert model["reviews"] == 72 and model["attempts"] == 10
    assert model["fixed"] == 1 and model["lost"] == 0
    # Sparse observations cannot support a claim of zero harm.
    assert model["loss"] > 0
    assert 2 < model["retry_seconds"] < 3


def test_forecast_timing_and_action_do_not_leak_from_the_future():
    row = first()
    a = cost.estimate(row)
    base_gain, base_seconds = error_predictor.benefit(row)
    assert 0 < a["retry_probability"] < 1
    assert a["retry_gain"] > 0
    assert a["retry_seconds"] == pytest.approx(
        a["retry_probability"] * cost.load()[0]["retry_seconds"], abs=2e-6
    )
    assert a["expected_gain"] == pytest.approx(base_gain + a["retry_gain"])
    assert a["expected_seconds"] == pytest.approx(base_seconds + a["retry_seconds"])
    poisoned = dict(
        row, reviewer="도구", label="목록", predicted="도구", retry_ms=1e6,
        retry_evidence="article", wait_ms=1e6, review_ms=0.01, review_view="focus",
    )
    assert cost.estimate(poisoned) == a
    assert cost.route(poisoned) == cost.route(row)
    assert cost.route(row).keys() == utility_policy.route(row).keys()


def test_same_price_can_change_decision_when_an_extra_question_is_expected(monkeypatch):
    model, h = cost.load()
    monkeypatch.setattr(error_predictor, "benefit", lambda _: (0.1, 4.0))

    def forecast(p, gain):
        profiles = dict(model["profiles"], page=[p, gain])
        monkeypatch.setattr(cost, "load", lambda: (dict(model, profiles=profiles), h))
        return cost.route(first())

    assert forecast(0, 0)["route_kind"] == "keep"
    assert forecast(0.9, 0)["route_kind"] == "save"
    assert forecast(0.9, 0.1)["route_kind"] == "keep"


def test_foreground_protection_and_no_second_look_at_same_crop(monkeypatch):
    box = [0.2, 0.1, 0.5, 0.6]
    monkeypatch.setattr(error_predictor, "benefit", lambda _: (-0.1, 4.0))
    row = first(interior_box=box)
    assert cost.route(row)["route_kind"] == "protect"
    assert cost.estimate(row)["retry_probability"] == 0
    assert cost.route(row)["expected_seconds"] == 4.0
    assert cost.retry_reason(reviewed(interior_box=box)) == "none"
    assert cost.route(first(visual="panel"))["route_kind"] == "protect"
    assert cost.route(first(confidence=None))["route_kind"] == "protect"


def test_post_review_uses_evidence_and_net_value_not_just_error_risk():
    assert cost.retry_reason(reviewed()) == "role_conflict"
    assert cost.retry_reason(reviewed(error_risk=0.35)) == "none"
    assert cost.incremental(reviewed(error_risk=0.02))["retry_gain"] < 0
    assert cost.retry_reason(reviewed(predicted="설정")) == "none"
    assert cost.retry_reason(reviewed(reviewer=None)) == "none"
    assert cost.retry_reason(reviewed(first=None)) == "none"
    assert cost.retry_reason(reviewed(element_role="background", reviewer=None)) == "none"


def test_post_review_replay_uses_the_proposal_before_retry():
    before = cost.incremental(reviewed())
    after = reviewed(
        label="랜딩", pre_retry="기타", predicted="랜딩",
        retry_evidence="hero", retry_ms=2744.0, retry_status="changed",
    )
    assert cost.incremental(after) == before
    expensive = {**cost.load()[0], "retry_seconds": 80.0}
    assert cost.incremental(after, expensive)["reason"] == "none"


@pytest.mark.parametrize("risk", [0, 0.25, 0.5, 0.75, 1])
def test_bayes_update_consistent_with_observed_review_rates(risk):
    model = cost.load()[0]
    changed = model["change_wrong"] * risk + model["change_right"] * (1 - risk)
    residual = changed * cost.residual(risk, True, model) + (
        1 - changed
    ) * cost.residual(risk, False, model)
    correction = model["change_wrong"] * (1 - model["still_wrong"])
    assert residual == pytest.approx(
        risk * (1 - correction) + (1 - risk) * model["change_right"]
    )


def test_invalid_retry_weights_fail_closed(tmp_path, monkeypatch):
    model = cost.load()[0]
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(dict(model, retry_seconds=-1)))
    monkeypatch.setattr(cost, "WEIGHTS", path)
    cost.load.cache_clear()
    with pytest.raises(ValueError):
        cost.load()
    cost.load.cache_clear()

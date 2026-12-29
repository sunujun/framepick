import copy
import hashlib

import pytest

import retention_gate as gate


def screen(**changes):
    return dict(dict(state_choice="modal", is_banner=False, retry_status="skip",
                     joint_search=.01, joint_modal=.03, joint_banner=.95,
                     strip_box=[0., .85, 1., .15], strip_score=.97,
                     interior_box=[0., .82, 1., .18], layer4="banner", layer8="modal",
                     region_kind="search", region_box=[.02, .02, .96, .09],
                     element_role="settings", banner_signal="consent"), **changes)


def test_high_confidence_edge_banner_can_release_a_crop():
    row = screen()
    original = copy.deepcopy(row)
    target, probability, apply = gate.decide(row)
    assert target == "banner" and .55 <= probability < 1 and apply
    assert row == original
    assert len(bytes.fromhex(gate.signature())) == hashlib.sha256().digest_size


@pytest.mark.parametrize("change", [dict(state_choice="inline", is_banner=True),
                                    dict(retry_status="changed"), dict(error="failed")])
def test_agreement_and_successful_retry_do_not_override(change):
    assert gate.decide(screen(**change)) == ("banner", None, False)


def test_scores_are_reused_and_inactive_input_is_a_page(monkeypatch):
    row = screen(state_choice="inline", joint_banner=.1)
    monkeypatch.setattr(gate.joint_state, "predict", lambda _: pytest.fail("duplicate prediction"))
    assert gate.decide(row) == ("page", None, False)
    assert gate.incumbent(screen(state_choice="other", is_banner=True)) == "banner"
    assert gate.incumbent(screen(state_choice="search")) == "search"


def test_features_ignore_labels_timings_and_final_task():
    row = screen()
    other = dict(row, label="목록", predicted="설정", vote_candidate="로그인", wait_ms=9123,
                 id="999", host="private.example", banner=True, active=True)
    p = dict(search=.01, modal=.03, banner=.95, page=.01)
    assert gate.features(row, p) == gate.features(other, p)
    assert gate.decide(row) == gate.decide(other)
    assert gate.features(row, p) != gate.features(dict(row, strip_box=[.1, .25, .8, .5]), p)


def test_lower_reliability_keeps_previous_state_even_against_raw_argmax():
    fixed = dict(weights={"margin": .1}, bias=-2., threshold=.55)
    p = dict(search=.45, modal=.42, banner=.12, page=.01)
    proposed, value, override = gate.evaluate(screen(), p, fixed)
    assert proposed == "search" and 0 < value < .55 and not override


@pytest.mark.parametrize("value", [float("nan"), -1, True, 1.2, .99])
def test_bad_stored_scores_are_rejected(value):
    with pytest.raises(ValueError):
        gate.decide(screen(joint_banner=value))

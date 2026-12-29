"""Runtime behavior of the action specialist with no training archives."""
import math

import pytest

import modal_action


def panel(**kwargs):
    row = dict(
        first="기타", reviewer="목록", layer4="modal", layer8="modal",
        overlay4="none", overlay8="peers", review_view="interior",
        interior_box=[.25, .23, .50, .46], element_role="settings", element_score=.57,
        task_signal="none", state_choice="modal", banner_signal="none", pixel_cue="none",
    )
    return dict(row, **kwargs)


def test_archive_labels_and_post_vote_decisions_cannot_affect_score():
    before = modal_action.predict(panel())
    assert len(modal_action.signature()) == 64
    assert 0 < before["score"] < 1
    assert before["apply"] and before["category"] == "설정"
    changed = panel(id="777", host="example.org", sample="003", label="목록",
                    note="가입", predicted="로그인", pre_guard="캘린더",
                    pre_retry="기타", guard_action="abstain", retry_evidence="search",
                    state_search=1., state_modal=0., ms=88888)
    assert modal_action.predict(changed) == before


@pytest.mark.parametrize("change", [
    {"state_choice": "search"}, {"state_choice": "inline"}, {"state_choice": "other"},
    {"layer8": "banner"}, {"reviewer": None}, {"first": None},
    {"overlay8": "credentials"}, {"overlay8": "transaction"},
    {"overlay8": "subscription"}, {"overlay8": "empty_search"},
    {"task_signal": "items"}, {"element_role": "query"},
])
def test_even_an_extreme_score_cannot_displace_another_action(change):
    result = modal_action.predict(panel(**change), dict(modal_action.load()[0], bias=40.))
    assert result["score"] > .999
    assert not result["apply"]
    assert result["category"] is None


def test_an_unlocated_preferences_claim_requires_stronger_evidence():
    model = dict(modal_action.load()[0], weights={}, bias=math.log(.70/.30))
    row = panel(reviewer="설정", overlay8="preferences")
    assert modal_action.predict(row, model)["apply"]
    assert not modal_action.predict(dict(row, interior_box=None), model)["apply"]


@pytest.mark.parametrize("changes", [
    {"element_score": float("nan")}, {"element_score": -1},
    {"interior_box": [0., .9, .8, .9]}, {"interior_box": [0., 0., .3, 0.]},
])
def test_malformed_observations_rejected(changes):
    with pytest.raises(ValueError):
        modal_action.predict(panel(**changes))

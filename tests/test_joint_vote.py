import hashlib

import pytest

import joint_vote as vote


def screen(**changes):
    values = dict(first="랜딩", reviewer="기타", predicted="랜딩", page4="intro", page8="intro",
                  overlay4="none", overlay8="preferences", layer4="modal", layer8="modal",
                  state_choice="modal", element_role="settings", retry_status="skip",
                  panel_box=[.15, .15, .7, .7])
    return {**values, **changes}


def test_competing_hypotheses_and_corresponding_layer():
    row = screen()
    assert vote.candidates(row) == ["기타", "랜딩", "설정"]
    label, value, apply = vote.decide(row)
    assert label == "설정" and .72 <= value <= 1 and apply
    assert vote.decide(screen(state_choice="inline"))[0] == "랜딩"
    assert vote.decide(screen(predicted="설정"))[2] is False
    assert len(bytes.fromhex(vote.signature())) == hashlib.sha256().digest_size


@pytest.mark.parametrize("change", [dict(state_choice="search"), dict(retry_status="changed"),
                                    dict(predicted="로그인"), dict(reviewer=None), dict(first=None)])
def test_protect_active_search_successful_retry_and_missing_evidence(change):
    assert vote.decide(screen(**change)) == (None, None, False)


def test_no_final_state_or_reference_leakage():
    row = screen()
    other = dict(row, label="설정", id="999", domain="ignored", predicted="기타", final_score=.97,
                 state_choice="other", foreground="랜딩", background="설정", joint_modal=.99)
    assert vote.candidates(row) == vote.candidates(other)
    for label in vote.candidates(row):
        assert vote.features(row, label) == vote.features(other, label)


def test_close_race_or_weak_support_abstains(monkeypatch):
    rows = screen()
    for other in (.88, .15):
        monkeypatch.setattr(vote, "score", lambda row, label, model: .97 if label == "설정" else other)
        assert vote.decide(rows) == ("설정", .97, other < .5)
    assert not vote.decide(screen(layer4="page", panel_box=None))[2]
    assert vote.decide(screen(layer4="page", panel_box=None, interior_box=[.25,.12,.5,.61]))[2]
    assert not vote.decide(screen(layer8="banner"))[2]


def test_reviewer_page_target_requires_additional_support():
    row = screen(first="상세", reviewer="목록", page4="one_item", page8="peers", layer8="page")
    assert not vote.backed(row, "목록", "page")
    assert vote.backed(dict(row, repeat_score=.95), "목록", "page")
    assert vote.backed(dict(row, page4="peers"), "목록", "page")

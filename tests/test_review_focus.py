"""Guard the boundary between a reliable crop, a bare field and an open task."""

import json
from types import SimpleNamespace

import pytest
from test_review_pixel import screen, vote

import compare_inference
import compare_run
import model_metrics
import review_focus as policy
import semantic_cache


@pytest.mark.parametrize("action,expected", [
    ("preferences", "설정"), ("credentials", "로그인"), ("unclear", "랜딩"),
    ("invalid", "랜딩"),
])
def test_single_foreground_call_replay(monkeypatch, action, expected):
    raw = screen(lens=False, field=False, close=False)
    box = [.25, .1, .5, .6]
    monkeypatch.setattr(policy.modal_focus, "detect", lambda *args: box)
    monkeypatch.setattr(policy.prior.detector, "detect", lambda *a, **kw: {})
    first = policy.primary(raw, vote, ocr=False)
    assert first["reviewed"] and first["route_kind"] == "protect"
    req = compare_inference.request_body(raw)
    sent = []

    def fake(address, data, timeout):
        sent.append(data)
        assert data["messages"][0]["content"][0] != req["messages"][0]["content"][0]
        assert data["response_format"]["json_schema"]["schema"]["required"] == ["action"]
        return {"choices": [{"message": {"content": json.dumps({"action": action})}}]}

    monkeypatch.setattr(policy, "_post", fake)
    row = policy.finish(first, lambda: policy.review(SimpleNamespace(address="x"), req, first))
    assert len(sent) == 1 and row["retry_status"] == "skip"
    assert row["review_view"] == "interior" and row["predicted"] == expected
    assert row["page8"] in ("unclear", None)
    assert (row["review_error"] is not None) == (action == "invalid")
    model_metrics.validate_route([row], .998, focus=True)
    for k, v in (("interior_box", [1,1,1,1]), ("guard_action","fake"),
                 ("marginal_seconds", 5), ("expected_gain", 99), ("review_edge", 800),
                 ("retry_probability", .1), ("retry_evidence", "hero"),
                 ("question_gain", 12), ("pre_guard_layer", {})):
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, k:v}], .998, focus=True)


def test_corroborated_inline_requires_negative_search_evidence():
    row = dict(modal_box=[.6,.01,.24,.08], search_state="active", element_role="inline",
               search_signal="drawer", pixel_cue="none", task_signal="empty", result_box=None,
               relation_score=.05, layer4="page", layer8="page", page4="intro", page8="intro",
               overlay4="none", overlay8="none", first="랜딩", predicted="기타",
               reviewer="랜딩", interior_box=None)
    assert policy.resolve(row)[1]["predicted"] == "랜딩"
    for change in (dict(element_role="query"),dict(task_signal="items"),dict(pixel_cue="dialog"),
                   dict(search_signal="dismiss"),dict(overlay8="peers"),dict(layer4="modal")):
        assert policy.resolve({**row,**change})[0] == "unchanged"


def test_background_cannot_overrule_blocking_window():
    row = dict(predicted="기타", first="기타", search_state="unknown", modal_active=False,
               layer4="modal",layer8="modal",is_banner=False,page4="notice")
    assert policy.final_vote(row,"role_conflict","hero")[0] == "기타"
    assert policy.final_vote(row,"role_conflict","options")[0] == "설정"


def test_separate_caches_and_stable_first_prompt():
    assert semantic_cache.identity("focus") != semantic_cache.identity("utility")
    a,b = (compare_run.entry(k,1)["params"] for k in ("focus","utility"))
    assert a["first_prompt_sha256"] == b["first_prompt_sha256"]
    assert "interior_prompt_sha256" in a and "interior_prompt_sha256" not in b


def test_high_risk_common_vote_does_not_silence_a_specific_probe():
    row = dict(focus_revision=2, predicted="랜딩", first="랜딩", reviewer="랜딩",
               search_state="inline", modal_active=False, is_banner=False,
               layer4="page", layer8="page", page4="intro", page8="intro",error_risk=.93)
    assert policy.final_vote(row,"low_support","article")[0] == "상세"
    assert policy.final_vote({**row,"error_risk":.1},"low_support","article")[0] == "랜딩"
    assert policy.final_vote(row,"low_support","uncertain")[0] == "랜딩"


def test_search_results_require_independent_support():
    row = dict(focus_revision=2, predicted="기타",first="기타", reviewer="기타",
               search_state="active", element_role="results", modal_box=None,
               interior_box=None,page8="peers",overlay8="empty_search")
    assert policy.resolve(row)[1]["predicted"] == "목록"
    assert policy.resolve({**row,"page8":"intro"})[0] == "unchanged"


def test_do_not_infer_a_preference_modal_from_one_overlay_vote():
    row = dict(focus_revision=2, predicted="설정", first="랜딩", reviewer="기타",
               modal_box=None, interior_box=None, layer4="page", layer8="modal",
               element_role="inline",visual_layer="unknown",search_state="unknown",
               page4="intro",page8="intro",overlay8="preferences",modal_active=True,
               foreground="설정")
    assert policy.resolve(row)[1]["predicted"] == "랜딩"
    assert policy.resolve({**row,"visual_layer":"panel"})[0] == "unchanged"

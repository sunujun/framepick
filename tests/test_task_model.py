"""Contracts for the model-led taxonomy. These are not image accuracy tests."""

import json

import pytest
from pydantic import ValidationError
from test_ai_review import response
from test_vl_engine import png

import server
import vision
import vl_engine as v


@pytest.mark.parametrize("mode", ["overview", "usability"])
def test_model_sees_same_open_taxonomy_in_evidence_first_order(mode):
    req = v._body(
        png(),
        mode,
        "",
        {"layout_hint": "secret category hint", "category": "user category"},
    )
    schema = req["response_format"]["json_schema"]["schema"]
    for keys in (schema["required"], list(schema["properties"])):
        assert keys[:4] == ["cue", "scope", "purpose", "category"]
    assert "도구" in vision.CATEGORIES
    assert list(vision.CATEGORIES) == server.KINDS
    assert set(schema["properties"]["category"]["enum"]) == set(server.KINDS)
    assert "판단 유보" in schema["properties"]["scope"]["enum"]
    assert "secret category hint" not in json.dumps(req)
    assert "user category" not in json.dumps(req)


def test_scope_is_an_observation_not_a_rule(monkeypatch):
    def forbidden(*args):
        pytest.fail("legacy classifier ran on a model decision")

    monkeypatch.setattr(v, "classify", forbidden)
    for cat in ("상세", "목록", "도구", "기타"):
        raw = response(cat)["result"]
        raw.update(cue="본문의 눈금과 조작 버튼", scope="조작 공간")
        review = v.Review.model_validate(raw)
        checked = v.ground(review, {})
        assert checked["category"] == cat and checked["scope"] == "조작 공간"
        assert not checked.get("model_category")
    with pytest.raises(ValidationError):
        v.Review.model_validate(dict(raw, scope="invented"))


def test_old_saved_review_without_scope_still_loads():
    raw = response("기타")["result"]
    assert v.CheckedReview.model_validate(raw).category == "기타"


def test_anchors_preserve_relative_dimensions_without_exposing_viewport_metadata():
    row = {
        "text": "작은 메뉴",
        "confidence": 1,
        "x": 0.3,
        "y": 0.1,
        "h": 0.02,
        "w": 0.1,
    }
    ctx = {"regions": [row, dict(row, text="제목", y=0.6, h=0.1, w=0.4)]}
    assert v.anchors(ctx) == [["제목", 50, 65, 40, 10], ["작은 메뉴", 35, 11, 10, 2]]
    req = v._body(png(), "overview", "", ctx)
    text = req["messages"][0]["content"][1]["text"]
    assert text.index("작은 메뉴") < text.index("제목")

"""Synthetic pixels and independent observations. No screenshots or inference required."""
import io
import json
from contextlib import contextmanager

import pytest
from PIL import Image

import compare_inference as inference
import compare_models
import compare_run
import modal_geometry
import model_metrics
import review_evidence as e

BOX = [0.25, 0.25, 0.5, 0.5]


def test_layers_use_only_visible_pixels():
    screen = Image.new("RGB", (80, 60), "white")
    screen.paste((121, 101, 7), (20, 15, 60, 45))
    crop, remaining = e.layers(screen, BOX)
    assert crop.size == (40, 30)
    assert crop.getpixel((0, 0)) == (121, 101, 7)
    assert remaining.getpixel((25, 20)) == (128, 128, 128)
    assert remaining.getpixel((0, 0)) == (255, 255, 255)
    assert screen.getpixel((25, 20)) == (121, 101, 7)


def test_observation_cannot_see_primary_answer_and_does_not_change_first_pass():
    out = io.BytesIO()
    Image.new("RGB", (864, 540)).save(out, "JPEG")
    source = inference.request_body(out.getvalue())
    frozen = json.dumps(source)
    for primary in (True, False):
        req = e.observation_body(source, BOX, primary)
        assert "logprobs" not in req and "confidence" not in json.dumps(req)
        assert len(req["messages"]) == 1
        assert ("three views" in req["messages"][0]["content"][1]["text"]) != primary
    assert json.dumps(source) == frozen


@pytest.mark.parametrize("bad", [
    {"page": "peers", "overlay": "none", "category": "login", "private": "x"},
    {"page": "peers", "overlay": "untrusted", "category": "login"},
    {"page": "peers", "overlay": "none", "category": "invented"},
])
def test_reject_non_enum_observations(bad):
    with pytest.raises(ValueError):
        e.parse({"choices": [{"message": {"content": json.dumps(bad)}}]}, inference.CLASSES)


@pytest.mark.parametrize("page4,page8,first,second,expected", [
    ("intro", "one_item", "랜딩", "상세", "랜딩"),
    ("intro", "credentials", "랜딩", "로그인", "로그인"),
    ("peers", "peers", "도구", "목록", "목록"),
    ("peers", "unclear", "목록", "랜딩", "목록"),
])
def test_disagreement_decided_by_visible_support(page4, page8, first, second, expected):
    result = e.resolve(first, second, None, "none", page4, "none", page8)
    assert result["disputed"] and result["predicted"] == expected


@pytest.mark.parametrize("box,fg4,fg8,expected", [
    (None, "none", "preferences", None),
    (None, "preferences", "preferences", "설정"),
    (BOX, "preferences", "none", None),
    (BOX, "none", "subscription", "기타"),
    (BOX, "credentials", "notice", "로그인"),
])
def test_a_card_or_a_single_ungrounded_overlay_is_not_enough(box, fg4, fg8, expected):
    result = e.resolve("랜딩", "랜딩", box, fg4, "intro", fg8, "intro")
    assert result["modal_active"] == bool(expected)
    assert result["foreground"] == expected
    assert result["background"] == ("랜딩" if expected else None)
    assert result["predicted"] == (expected or "랜딩")


def test_high_score_modal_recheck_and_validation(monkeypatch):
    monkeypatch.setattr(modal_geometry, "propose", lambda _: BOX)
    monkeypatch.setattr(e, "observe", lambda *_: (("credentials", "intro", "로그인"), 3))
    first = ("랜딩", None, 1.0, 10)
    detail = e.prepare(b"", {}, None, first, False, inference.CLASSES)
    row = e.finish(first, detail, lambda: (("credentials", "intro", "로그인"), 20), .999, .999995)
    assert row["modal_trigger"] and row["high_review"] and row["predicted"] == "로그인"
    model_metrics.validate_route([row], .999, evidence=True)
    for field, bad in (("modal_trigger",False), ("cue4","personal"), ("decision","other"),
                       ("modal_box",[.4,.2,.9,.3]), ("predicted","랜딩"), ("disputed",False)):
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, field: bad}], .999, evidence=True)
    failed = e.finish(first, detail, lambda: (None, 1), .999, .999995)
    assert failed["predicted"] == "랜딩" and failed["review_error"] and not failed["modal_active"]
    model_metrics.validate_route([failed], .999, evidence=True)


def test_one_screen_keeps_first_answer_if_reviewer_unavailable(monkeypatch):
    history = []
    @contextmanager
    def slot(key, **kw):
        history.append(key)
        yield None
        history.append("released")
    def verify(keys):
        if keys == ["qwen8"]:
            assert history[-1] == "released"
            raise ValueError("unavailable")
    monkeypatch.setattr(inference, "_slot", slot)
    monkeypatch.setattr(inference, "_query", lambda *_args, **_kw: ("목록", None, 0.4, 2))
    monkeypatch.setattr(modal_geometry, "propose", lambda _: None)
    monkeypatch.setattr(e, "observe", lambda *_: (("none", "peers", "목록"), 5))
    r = inference.on_demand(b"abc", verify, evidence=True)
    assert history == ["qwen4", "released"]
    assert r["predicted"] == "목록" and r["review_error"] and not r["error"]


def test_evidence_is_opt_in_and_uses_same_mode():
    assert "evidence" not in compare_run.parse_args(["manifest.json"]).models
    assert compare_models.dependencies(["evidence"]) == ["qwen4", "qwen8"]
    a, b = [compare_run.entry(k, 1)["params"] for k in ("calibrated", "evidence")]
    for key in a:
        if key not in {"policy", "trigger"}:
            assert a[key] == b[key]
    assert b["geometry_sha256"] and b["evidence_sha256"]

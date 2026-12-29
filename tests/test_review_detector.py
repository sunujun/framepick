"""Exercise the packaged numeric model, decision gate and actual 8B payload."""

import base64
import io
import json
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from test_review_pixel import screen, vote

import compare_inference
import compare_models
import compare_run
import model_metrics
import review_detector as policy
import ui_detector


def test_model_provenance_and_inputs():
    previous = compare_run.entry("pixel", 1)["params"]
    current = compare_run.entry("detector", 2)["params"]
    for key in (
        "pixel_geometry_sha256",
        "ocr_sha256",
        "first_prompt_sha256",
        "weights_sha256",
        "review_weights_sha256",
        "window_max_reviews",
    ):
        assert current[key] == previous[key]
    assert compare_models.dependencies(["pixel", "detector"]) == ["qwen4", "qwen8"]
    model, sha = ui_detector.load()
    assert current["region_weights_sha256"] == sha
    for label, head in model["heads"].items():
        assert 0 < head["threshold"] <= head["strict"] <= 1
        assert current["region_" + label + "_threshold"] == head["threshold"]
    with pytest.raises(ValueError):
        ui_detector.unpack(b'{"version":-1}')


def test_numeric_detector_without_any_text():
    gray, _, _ = policy.pixel.visual(screen())
    boxes, features = ui_detector.features(gray)
    model, _ = ui_detector.load()
    assert features.shape == (len(boxes), model["width"])
    assert np.isfinite(features).all()
    detected = ui_detector.detect(gray)
    for k, head in model["heads"].items():
        scores = ui_detector.evaluate(head, features)
        assert np.all((scores >= 0) & (scores <= 1))
        assert (k in detected) == bool(max(scores) >= head["threshold"])
        if k in detected:
            score, box = detected[k]
            assert score == pytest.approx(max(scores), abs=1e-6)
            assert ui_detector.iou(boxes, box).argmax() == scores.argmax()
    assert ui_detector.detect(np.zeros((15, 20), dtype=np.int16)) == {}


@pytest.mark.parametrize("use_ocr", [False, True])
def test_region_can_recover_an_open_field(monkeypatch, use_ocr):
    raw = screen(close=False)
    assert policy.pixel.visual(raw)[1].cue == "none"
    box = [0.08, 0.04, 0.84, 0.15]
    monkeypatch.setattr(ui_detector, "detect", lambda gray: {"search": (0.99, box)})
    monkeypatch.setattr(policy.banner, "scan", lambda *args, **kw: [])
    first = policy.primary(raw, vote, ocr=use_ocr)
    row = policy.finish(first, lambda: vote(True))
    assert row["region_used"] and row["region_box"] == row["modal_box"] == box
    assert row["search_state"] == "active" and row["review_view"] == "focus"
    assert (row["banner_signal"] == "unavailable") != use_ocr
    model_metrics.validate_route([row], 0.998, detector=True)
    for diff in (
        {"region_box": [0, 0, 1, 1]},
        {"region_box": [0.3, 0, 1, 1]},
        {"region_score": 0.1},
        {"region_score": float("nan")},
        {"region_ms": -1},
        {"region_used": 1},
        {"region_kind": "banner"},
        {"review_view": "compact"},
    ):
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, **diff}], 0.998, detector=True)


def test_rejected_region_preserves_the_ordinary_decision(monkeypatch):
    raw = screen(close=False)
    box = [0.08, 0.04, 0.84, 0.15]
    monkeypatch.setattr(ui_detector, "detect", lambda gray: {"search": (0.78, box)})
    first = policy.primary(raw, vote, ocr=False)
    row = policy.finish(first, lambda: pytest.fail("No extra Qwen request"))
    assert row["region_kind"] == "search" and not row["region_used"]
    assert row["search_state"] != "active" and not row["reviewed"]
    model_metrics.validate_route([row], 0.998, detector=True)


@pytest.mark.parametrize("reviewed", [False, True])
def test_notice_keeps_ocr_status_and_does_not_force_review(monkeypatch, reviewed):
    raw = screen(lens=False, close=False)
    box = [0, 0.85, 1, 0.15]
    monkeypatch.setattr(ui_detector, "detect", lambda gray: {"banner": (0.97, box)})
    monkeypatch.setattr(policy.banner, "_body_visible", lambda *a: True)
    first = policy.primary(
        raw, lambda: {**vote(), "confidence": 0.89 if reviewed else 1}, ocr=False
    )
    row = policy.finish(first, lambda: vote(True))
    assert row["region_used"] and row["is_banner"] and row["reviewed"] == reviewed
    assert row["review_view"] == ("focus" if reviewed else None)
    original = row.copy()
    model_metrics.validate_route([row], 0.998, detector=True)
    assert row == original and row["banner_signal"] == "unavailable"


@pytest.mark.parametrize("box", [[0.25, 0.1, 0.38, 0.75], [0, 0.75, 1, 0.25]])
def test_8b_receives_one_scene_and_crop_without_initial_vote(monkeypatch, box):
    im = Image.new("RGB", (800, 500), "white")
    x, y, w, h = box
    im.paste(
        "red",
        (round(x * 800), round(y * 500), round((x + w) * 800), round((y + h) * 500)),
    )
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    raw = buf.getvalue()
    body = compare_inference.request_body(raw)
    original = json.dumps(body)
    sent = []

    def post(address, request, timeout):
        sent.append(request)
        vote = {
            "layer": "page",
            "category": next(iter(compare_inference.CLASSES)),
            "page": "intro",
            "overlay": "none",
        }
        return {"choices": [{"message": {"content": json.dumps(vote)}}]}

    monkeypatch.setattr(policy.fused, "_post", post)
    result = policy.review(
        SimpleNamespace(address="offline"),
        body,
        {"region_used": True, "region_box": box, "category": "private vote"},
    )
    assert not result["error"] and result["edge"] == 768
    assert len(sent) == 1 and json.dumps(body) == original
    image, prompt = sent[0]["messages"][0]["content"]
    assert "private vote" not in prompt["text"] and policy.HINT in prompt["text"]
    pixels = base64.b64decode(image["image_url"]["url"].split(",")[1])
    assert pixels == policy.focus_image(raw, box)
    with Image.open(io.BytesIO(pixels)) as canvas:
        assert canvas.size == (768, 416)
        r, g, b = canvas.getpixel((585, 208) if w / h < 2.5 else (384, 330))
        assert r > 220 and max(g, b) < 35


def test_detector_is_opt_in_and_cannot_mix_gates():
    assert "detector" not in compare_run.parse_args(["dataset.json"]).models
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"", None, detector=True, pixel=True)


def test_on_demand_reviewer_unavailable_preserves_first_vote(monkeypatch):
    from contextlib import contextmanager

    events = []

    @contextmanager
    def single(key, **kw):
        events.append(key)
        try:
            yield SimpleNamespace(address=key)
        finally:
            events.append("closed")

    def fail(slot, body, first):
        assert first["region_used"] and slot.address == "qwen8"
        raise RuntimeError("8B unavailable")

    monkeypatch.setattr(compare_inference, "_slot", single)
    monkeypatch.setattr(policy, "review", fail)
    monkeypatch.setattr(policy.fused, "query", lambda *a, **kw: vote())
    monkeypatch.setattr(policy.banner, "scan", lambda *a, **kw: None)
    monkeypatch.setattr(
        ui_detector, "detect", lambda gray: {"search": (0.99, [0.08, 0.04, 0.84, 0.15])}
    )
    row = compare_inference.on_demand(screen(close=False), lambda _: None, detector=True)
    assert row["review_error"] and row["predicted"] == row["first"] == "랜딩"
    assert row["review_view"] is None
    assert events == ["qwen4", "closed", "qwen8", "closed"]

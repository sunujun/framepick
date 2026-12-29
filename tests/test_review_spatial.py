"""The same field can have nearby products but no selectable results."""

from types import SimpleNamespace

import numpy as np
import pytest
from test_review_pixel import screen, vote

import compare_inference
import compare_models
import compare_run
import model_metrics
import review_spatial as policy
import spatial_detector as spatial

PANEL = [0.04, 0.02, 0.9, 0.47]
FIELD = [0.14, 0.08, 0.64, 0.06]
RESULT = [0.16, 0.20, 0.6, 0.19]


def first(monkeypatch, *, panel=PANEL, result=RESULT, field=FIELD, relation=0.90):
    calls = []

    def predict(gray):
        calls.append(gray.ndim)
        return {
            "field": (0.97, field),
            "search": (0.985, panel),
            "result": (0.91, result),
            "relation": relation,
        }

    monkeypatch.setattr(spatial, "detect", predict)
    result = policy.primary(screen(close=False), vote, ocr=False)
    assert calls == [2]
    return result


def finish(observation):
    row = policy.finish(
        observation,
        lambda: {
            **vote(True),
            "edge": 768 if observation["focus_reason"] == "detail" else 576,
        },
    )
    model_metrics.validate_route([row], 0.998, spatial=True)
    return row


@pytest.mark.parametrize(
    "box,linked", [(RESULT, True), ([0.15, 0.6, 0.6, 0.19], False)]
)
def test_result_center_must_be_inside_open_panel(monkeypatch, box, linked):
    row = finish(first(monkeypatch, result=box))
    assert row["field_box"] == FIELD
    assert (row["result_box"] == box) == linked
    assert (row["search_task"] == "results") == linked
    assert row["banner_signal"] == "unavailable"
    assert row["focus_reason"] == "detail"


def test_weak_pair_is_not_a_list_even_if_it_is_inside(monkeypatch):
    row = finish(first(monkeypatch, relation=0.1))
    assert row["field_box"] and row["result_box"] is None
    assert row["predicted"] == "기타"


def test_reject_unrelated_field_and_mismatched_crops(monkeypatch):
    row = finish(first(monkeypatch, field=[0.1, 0.8, 0.5, 0.1]))
    assert not row["field_box"] and not row["result_box"]
    for change in [
        {"field_box": FIELD},
        {"region_ms": float("nan")},
        {"relation_score": 0.5},
        {"focus_reason": "context"},
        {"result_box": RESULT},
        {"region_box": [0.1, 0, 1, 1]},
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, **change}], 0.998, spatial=True)


def test_adopted_box_must_match_recorded_panel(monkeypatch):
    row = finish(first(monkeypatch))
    assert row["region_used"]
    with pytest.raises(ValueError):
        model_metrics.validate_route(
            [{**row, "region_box": [0, 0, 1, 1]}], 0.998, spatial=True
        )


def test_wide_panel_keeps_its_evidence_without_an_enlarged_request(monkeypatch):
    obs = first(monkeypatch, panel=[0, 0, 1, 0.75])
    assert obs["region_used"] and obs["focus_reason"] == "context"
    row = finish(obs)
    assert row["review_view"] == "compact" and row["result_box"] == RESULT
    calls = []

    def compact(slot, body, box, primary):
        calls.append((box, primary))

    monkeypatch.setattr(policy.fused, "query", compact)
    policy.review(SimpleNamespace(), {}, obs)
    assert calls == [(None, False)]


def test_detail_zoom_uses_the_confirmed_panel(monkeypatch):
    obs = first(monkeypatch)
    monkeypatch.setattr(policy.prior, "review", lambda slot, body, details: details)
    assert policy.review(None, None, obs) == {"region_used": True, "region_box": PANEL}


def test_no_review_does_not_create_view_or_blank_box(monkeypatch):
    monkeypatch.setattr(spatial, "detect", lambda _: {})
    raw = screen(lens=False, close=False)
    obs = policy.primary(raw, vote, ocr=False)
    row = finish(obs)
    assert row["focus_reason"] == "skip"
    assert row["review_view"] is row["result_box"] is row["field_box"] is None


def test_banners_use_whole_context_without_losing_scan_evidence(monkeypatch):
    monkeypatch.setattr(
        spatial, "detect", lambda _: {"banner": (0.99, [0, 0.9, 1, 0.1])}
    )
    monkeypatch.setattr(policy.banner, "_body_visible", lambda *a: True)
    obs = policy.primary(
        screen(lens=False, close=False),
        lambda: {**vote(), "confidence": 0.7},
        ocr=False,
    )
    row = finish(obs)
    assert row["is_banner"] and row["review_view"] == "compact"
    assert row["region_used"] and not row["banner_box"]
    assert row["banner_signal"] == "unavailable"


def test_packaged_heads_are_numeric_and_use_only_image_pixels():
    model, sha = spatial.load()
    assert set(model["heads"]) == {"search", "banner", "field", "result", "relation"}
    assert policy.settings()["region_weights_sha256"] == sha
    assert spatial.detect(np.zeros((1, 1), dtype=np.int16)) == {}
    gray = policy.pixel.visual(screen())[0]
    pred = spatial.detect(gray)
    assert 0 <= pred["relation"] <= 1
    for key in spatial.OBJECTS:
        score, box = pred[key]
        assert 0 <= score <= 1 and policy.valid_box(box)


def test_pairs_differentiate_relative_position():
    b = np.array([FIELD, RESULT, [0.16, 0.01, 0.6, 0.04]])
    v = spatial.relation_features(
        b, np.zeros((3, 100)), np.array([0, 0]), np.array([1, 2])
    )
    assert v.shape == (2, 56) and v[0, 0] > 0 and v[1, 0] < 0


def test_spatial_is_opt_in_and_does_not_change_first_model():
    assert "spatial" not in compare_run.parse_args(["dataset.json"]).models
    assert compare_models.dependencies(["detector", "spatial"]) == ["qwen4", "qwen8"]
    old = compare_run.entry("detector", 1)["params"]
    new = compare_run.entry("spatial", 2)["params"]
    for k in (
        "weights_sha256",
        "first_prompt_sha256",
        "review_weights_sha256",
        "window_max_reviews",
    ):
        assert old[k] == new[k]
    assert old["region_weights_sha256"] != new["region_weights_sha256"]
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"", None, detector=True, spatial=True)

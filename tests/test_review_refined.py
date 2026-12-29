"""Replay primary evidence and the independent candidate selector."""

import json
from pathlib import Path

import pytest
from test_review_pixel import screen, vote
from test_review_spatial import FIELD, PANEL, RESULT

import compare_inference
import compare_models
import compare_run
import conflict_ranker as ranker
import model_metrics
import review_refined as policy


def test_no_target_or_site_leakage_and_conservative_ties():
    r = {
        "first": "설정",
        "reviewer": "랜딩",
        "predicted": "기타",
        "confidence": 0.9,
        "foreground": "기타",
        "background": "목록",
    }
    trained = ranker.load()[0]
    assert ranker.choose(r) == ranker.choose(
        {
            **r,
            "label": "랜딩",
            "id": "secret",
            "correct": 1,
            "url": "example",
            "banner_reference": True,
        },
        trained,
    )
    model = {"bias": 0, "weights": {"background": 0.5}, "margin": 0.25}
    assert ranker.choose(r, model)[:2] == ("기타", "keep")
    assert ranker.choose(r, {**model, "margin": 0.01})[:2] == ("목록", "background")
    assert ranker.choose(dict(r, reviewer=None), model) == ("기타", "skip", None)
    assert ranker.choose(
        {"first": "목록", "reviewer": "목록", "predicted": "목록"}, model
    ) == ("목록", "agree", None)


def test_refined_is_optional_and_shares_model_inputs():
    assert "refined" not in compare_run.parse_args(["dataset.json"]).models
    assert compare_models.dependencies(["spatial", "refined"]) == ["qwen4", "qwen8"]
    p, q = [compare_run.entry(name, 1)["params"] for name in ("spatial", "refined")]
    for key in (
        "weights_sha256",
        "review_weights_sha256",
        "window_max_reviews",
        "first_prompt_sha256",
        "review_prompt_sha256",
    ):
        assert p[key] == q[key]
    assert p["region_weights_sha256"] != q["region_weights_sha256"]
    assert q["conflict_sha256"] == ranker.load()[1]
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"", None, refined=True, spatial=True)


def test_replay_rejects_changed_choice_or_invalid_regression(monkeypatch):
    def detect(gray, *, audit):
        audit["search"] = [0.06, 0.03, 0.8, 0.4]
        return {
            "search": (0.98, PANEL),
            "field": (0.97, FIELD),
            "result": (0.95, RESULT),
            "relation": 0.9,
        }

    monkeypatch.setattr(policy.detector, "detect", detect)
    monkeypatch.setattr(
        ranker,
        "load",
        lambda: ({"bias": 0, "weights": {"first": 4}, "margin": 0.01}, "test"),
    )
    first = policy.primary(screen(close=False), vote, ocr=False)
    row = policy.finish(first, lambda: vote(True))
    assert (
        row["box_adjusted"]
        and row["pre_conflict"] == "목록"
        and row["predicted"] == "랜딩"
    )
    model_metrics.validate_route([row], 0.998, refined=True)
    for edit in [
        {"conflict_score": -1},
        {"box_adjusted": False},
        {"pre_box": [0, 0, 2, 1]},
        {"pre_conflict": "설정"},
        {"predicted": "설정"},
        {"conflict_choice": "agree"},
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row, **edit)], 0.998, refined=True)


def test_ranker_weights_include_selected_margin():
    r = json.loads(
        (Path(__file__).parent.parent / "models" / "conflict_ranker.json").read_text()
    )
    assert r["margin"] > 0 and len(r["weights"]) > 10

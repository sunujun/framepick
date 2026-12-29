"""No images, runtime model process, OCR or training packages are required."""

import csv
from pathlib import Path

import pytest

import error_predictor as gate


@pytest.fixture(scope="module")
def observations():
    path = (
        Path(__file__).resolve().parents[1]
        / "evaluation"
        / "benchmarks"
        / "semantic.csv"
    )
    with path.open(encoding="utf-8-sig", newline="") as src:
        return [r for r in csv.DictReader(src) if r["model"] == "semantic"]


def test_live_and_csv_predictions_and_cost_match(observations):
    for r in observations:
        live = {
            "category": r["first"],
            "page": r["page4"],
            "layer": r["layer4"],
            "overlay": r["overlay4"],
            "visual": r["visual_layer"],
            "confidence": float(r["confidence"]),
            "search_state": r["search_state"],
            "task_signal": r["task_signal"],
            "banner_signal": r["banner_signal"],
        }
        assert gate.features(live) == gate.features(r)
        assert gate.risk(live) == gate.risk(r)
        assert gate.benefit(live) == gate.benefit(r)
        gain, cost = gate.benefit(live)
        assert -1 <= gain <= 1 and 0 < cost < 300


def test_no_label_site_or_second_pass_features(observations):
    r = observations[0]
    poisoned = {
        **r,
        "label": "목록",
        "predicted": "목록",
        "url": "private",
        "reviewer": "상세",
        "id": 99,
        "reviewed": "False",
        "review_ms": 99999,
        "page8": "peers",
        "search_reference": "active",
        "modal_reference": "False",
        "layer8": "banner",
        "retry_action": "discover",
        "first_ms": 0,
        "sample": "x",
        "model": "unknown",
    }
    assert gate.features(poisoned) == gate.features(r)
    assert gate.benefit(poisoned) == gate.benefit(r)


def test_uncertainty_and_values_outside_confidence_range():
    for score in (None, "", 0, 1):
        assert 0 <= gate.risk({"confidence": score}) <= 1
    for score in (-1, 1.1, float("nan")):
        with pytest.raises(ValueError):
            gate.risk({"confidence": score})


def test_signed_gain_is_not_a_token_score():
    m = {
        "weights": {},
        "bias": 0,
        "calibration": [1, 0],
        "profiles": {"all": [0.3, 0.5, 4.0]},
    }
    assert gate.risk({}, m) == 0.5
    assert gate.benefit({}, m) == (-0.1, 4.0)
    assert gate.benefit({}, dict(m, profiles={"all": [0.5, 0.1, 4.0]})) == (0.2, 4.0)

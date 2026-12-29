"""Check the prospective review gate independently of inference and the new labels."""
import pytest

import compare_inference as inference
import compare_run
import model_metrics
import review_calibration as calibration
from evaluation import fit_review


def test_rebuild_policy_from_historical_first_passes_only():
    assert fit_review.snapshot() == {
        "sha256": calibration.CALIBRATION_SHA,
        "samples": calibration.SAMPLES,
        "limits": dict(calibration.LIMITS),
    }
    history = fit_review.history()
    held_out = []
    for name in fit_review.SOURCES:
        limits = fit_review.fit([r for r in history if r[0] != name])
        held_out.append(fit_review.replay([r for r in history if r[0] == name], limits))
    assert tuple(map(sum, zip(*held_out))) == (190, 14, 10, 7)


@pytest.mark.parametrize("first,score,review,extra", [
    ("랜딩", None, True, False),
    ("랜딩", 0.99899, True, False),
    ("랜딩", 0.999, True, True),
    ("랜딩", 0.99999499, True, True),
    ("랜딩", 0.999995, False, False),
    ("랜딩", 1, False, False),
    ("도구", 0.9998, True, True),
    ("도구", 0.9999, False, False),
    ("목록", 0.999, False, False),
])
def test_new_review_boundary(first, score, review, extra):
    calls = []

    def ask():
        calls.append(True)
        return "로그인", None, None, 2

    row = inference._route((first, None, score, 1), ask, calibrated=True)
    assert bool(calls) == row["reviewed"] == review
    assert row["high_review"] is extra
    model_metrics.validate_route([row], 0.999, calibrated=True)
    for bad in [dict(row, high_review=not extra), dict(row, effective_threshold=1)]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([bad], 0.999, calibrated=True)


def test_metrics_report_harm_and_failed_review_separately():
    def example(label, second, error=None):
        row = inference._route(("랜딩", None, 0.9991, 0.2),
                               lambda: (second, error, None, 1), calibrated=True)
        return dict(row, label=label, ms=5)
    stats = model_metrics.routing_stats([
        example("목록", "목록"), example("랜딩", "로그인"),
        example("목록", None, "응답 형식 오류"),
    ])
    assert [stats[k] for k in ("high_reviewed", "high_errors", "high_fixed",
                               "high_regressed", "review_failed")] == [3, 2, 1, 1, 1]


def test_same_weights_prompt_and_queue():
    base = compare_run.entry("mapped", 1)["params"]
    candidate = compare_run.entry("calibrated", 1)["params"]
    for key, value in base.items():
        if key not in {"policy","trigger","calibration_sha256"}:
            assert value == candidate[key]
    assert candidate["calibration_sha256"] == calibration.CALIBRATION_SHA
    assert "calibrated" not in compare_run.parse_args(["dataset.json"]).models

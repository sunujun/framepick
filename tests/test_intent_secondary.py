"""Synthetic-only tests. No model or external site is required."""

import copy
import json

import numpy as np
import pytest

import intent_secondary as secondary


def _sample():
    rows = []
    features = []
    for i in range(12):
        for tool, detail in ((0, 0), (1, 0), (0, 1), (1, 1)):
            labels = ["목록"]
            if tool:
                labels.append("도구")
            if detail:
                labels.append("상세")
            features.append([tool, detail, 1])
            rows.append({"group": str(i), "labels": labels, "sha": str(len(rows))})
    return (
        np.asarray(features),
        rows,
        np.ones(len(rows)),
        np.repeat(np.arange(12) % 3, 4),
    )


def test_independent_thresholds_and_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(secondary, "REVIEW", tmp_path / "missing")
    x, rows, weights, folds = _sample()
    before = copy.deepcopy(rows)
    w, b, t, stats = secondary.fit(x, rows, weights, folds)
    assert rows == before
    assert w.shape == (3, secondary.K)
    assert b.shape == t.shape == (secondary.K,)
    assert set(stats) == {"도구", "상세"}
    assert json.loads(json.dumps(stats, allow_nan=False)) == stats
    assert t[secondary.OTHER] == 2
    actual = (x @ w + b) >= t
    for name, col in [("도구", 0), ("상세", 1)]:
        assert stats[name]["positive"] == 24
        assert stats[name]["oofF1"] == 1
        assert stats[name]["truePositive"] == 24
        assert stats[name]["falsePositive"] == 0
        j = secondary.base.LABELS.index(name)
        assert t[j] == stats[name]["threshold"]
        np.testing.assert_array_equal(actual[:, j], x[:, col])


def test_review_applies_only_to_matching_secondary(tmp_path, monkeypatch):
    x, rows, weights, folds = _sample()
    path = tmp_path / "review.json"
    changed = {
        "primary": "목록",
        "before": ["도구"],
        "after": ["설정"],
        "confidence": 0.35,
    }
    records = {
        "0": changed,
        "1": changed,
        "2": {**changed, "primary": "랜딩", "before": ["상세"]},
    }
    path.write_text(json.dumps({"records": records}))
    monkeypatch.setattr(secondary, "REVIEW", path)
    before = copy.deepcopy(rows)
    y, label, confidence, _ = secondary._targets(rows, folds, records)
    j = secondary.base.LABELS.index("설정")
    assert confidence[1, j] == 0.35
    assert confidence[1].sum() == pytest.approx(secondary.K - 0.65)
    assert y[1] == secondary.base.LABELS.index("목록")
    assert label[:, j].sum() == 1
    *_, stats = secondary.fit(x, rows, weights, folds)
    assert stats["도구"]["positive"] == 23
    assert stats["상세"]["positive"] == 24
    assert stats["설정"]["threshold"] == 0.5
    assert rows == before


@pytest.mark.parametrize("key", ["group", "sha"])
def test_no_leakage_across_folds(key, monkeypatch, tmp_path):
    monkeypatch.setattr(secondary, "REVIEW", tmp_path / "missing")
    x, rows, weights, folds = _sample()
    rows[4][key] = rows[0][key]
    with pytest.raises(ValueError, match="교차 검증"):
        secondary.fit(x, rows, weights, folds)


def test_duplicate_penalty_is_source_local():
    x = np.array([[1, 0], [1, 0], [1, 0], [0, 1]], float)
    d = secondary._density(x @ x.T, np.array([0, 0, 1, 0]))
    np.testing.assert_allclose(d, [2**-0.5, 2**-0.5, 1, 1])


def test_primary_and_other_are_ineligible(tmp_path, monkeypatch):
    monkeypatch.setattr(secondary, "REVIEW", tmp_path / "missing")
    x, rows, weights, folds = _sample()
    rows[1]["labels"] = ["기타", "도구"]
    rows[5]["labels"] = ["도구", "도구"]
    *_, stats = secondary.fit(x, rows, weights, folds)
    assert stats["도구"]["positive"] == 22
    assert "기타" not in stats
    weights[0] = np.nan
    with pytest.raises(ValueError):
        secondary.fit(x, rows, weights, folds)

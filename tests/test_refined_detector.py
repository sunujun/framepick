"""Hard negatives, site isolation, and bounded box regression."""

import hashlib
import json

import numpy as np
import pytest

import refined_detector as detector


@pytest.fixture
def training():
    pytest.importorskip("sklearn")
    import train_refined_detector

    return train_refined_detector


def test_hard_examples_are_per_image_and_exclude_missing_or_positive_regions(training):
    indices = [np.arange(7), np.arange(7, 11)]
    scores = np.array([0.9, 0.21, 0.96, 0.2, 1.0, 0.5, 0.0, 0.1, 0.09, 0.3, 0.01])
    allowed = np.ones(len(scores), dtype=bool)
    allowed[[2, 4]] = False
    hard = training.mine(scores, allowed, indices)
    assert np.flatnonzero(hard).tolist() == [0, 1, 5, 7, 9]


def test_grouped_mining_never_scores_training_sites_or_uses_outer_fold(
    training, monkeypatch
):
    groups = np.repeat(np.arange(6), 2)
    ids = np.repeat(np.arange(12), 2)
    indices = np.arange(len(ids)).reshape(-1, 2)
    y = np.tile([False, True], 12)
    usable = np.ones(len(ids), dtype=bool)
    usable[0] = False
    calls = []

    def fit(x, y, usable, mask):
        seen = set(x[mask, 0])
        assert 5 not in seen

        class Predictor:
            def predict_proba(self, rows):
                held = set(rows[:, 0])
                assert 5 not in held and held.isdisjoint(seen)
                calls.append(held)
                return np.tile([0.01, 0.99], (len(rows), 1))

        return Predictor()

    monkeypatch.setattr(training, "fit", fit)
    hard = training.cross_mine(
        groups[ids, None], y, usable, ids, groups, np.arange(10), indices
    )
    assert len(calls) == 2 and set.union(*calls) == set(range(5))
    assert np.flatnonzero(hard).tolist() == list(range(2, 20, 2))


def test_fit_only_upweights_verified_negatives(training, monkeypatch):
    y = np.array([True, False, False, False])
    eligible = np.array([True, True, True, False])
    mask = np.ones(len(y), bool)
    x = np.arange(len(y))[:, None]
    monkeypatch.setattr(training.trainer, "fit", lambda _, y, weights: weights.tolist())
    assert training.fit(x, y, eligible, mask, x[:, 0] == 1) == [1.0, 2.5, 1.0]
    for bad in (0, 3):
        with pytest.raises(ValueError):
            training.fit(x, y, eligible, mask, x[:, 0] == bad)


def test_partial_match_not_treated_as_background(training):
    box = [0.1, 0.1, 0.5, 0.5]
    rows = [{"search": box}, {"skip": ["search"]}]
    boxes = np.array([box, [0.1, 0.1, 0.5, 0.15], [0.1, 0.7, 0.5, 0.2], box])
    eligible, _, _, y, usable = training.labels(
        rows, "search", np.array([0, 0, 0, 1]), boxes, [np.arange(3), np.arange(3, 4)]
    )
    assert eligible.tolist() == [True, False]
    assert y.tolist() == [True, False, False, False]
    assert usable.tolist() == [True, False, True, False]


def test_box_roundtrip_and_extreme_corrections(training):
    boxes = np.array([[0.0, 0.02, 0.4, 0.2], [0.86, 0.92, 0.14, 0.08]])
    truth = np.array([[0.05, 0.03, 0.3, 0.3], [0.865, 0.94, 0.12, 0.06]])
    deltas = training.encode(boxes, truth)
    np.testing.assert_allclose(detector.decode(boxes, deltas, 1.0), truth)
    np.testing.assert_array_equal(detector.decode(boxes, deltas, 0.0), boxes)
    for scale in (-1e5, 1e5):
        out = detector.decode(boxes, np.full_like(boxes, scale), 1.0)
        assert np.all(out[:, :2] >= 0) and np.all(out[:, 2:] > 0)
        assert np.all(out[:, :2] + out[:, 2:] <= 1)


def test_numeric_forest_leaf_values_and_branch_boundaries():
    forest = [[[0, 0.2, 1, 2], [-1, 1, 2, 3, 4], [-1, 2, 3, 4, 5]], [[-1, 1, 2, 3, 4]]]
    assert detector.offset(forest, [0.2]).tolist() == [1, 2, 3, 4]
    assert detector.offset(forest, [0.21]).tolist() == [1.5, 2.5, 3.5, 4.5]


def test_no_box_for_tiny_inputs_and_unrecognized_version():
    audit = {"search": [0.1, 0, 0.2, 0.2]}
    assert detector.detect(np.zeros((5, 5), np.int16), audit=audit) == {}
    assert audit == dict.fromkeys(detector.OBJECTS)
    with pytest.raises(ValueError):
        detector.unpack(json.dumps({"version": -7}))


def test_packaged_model_preserves_raw_boxes_and_predictions():
    model, digest = detector.load()
    assert hashlib.sha256(detector.WEIGHTS.read_bytes()).hexdigest() == digest
    assert set(model["offsets"]) == set(detector.OBJECTS)
    screen = np.full((256, 384), 96, dtype=np.int16)
    screen[24:134, 70:302] = 240
    screen[45:74, 80:290] = 188
    raw = {}
    result = detector.detect(screen, audit=raw)
    assert result == detector.detect(screen)
    assert 0 <= result["relation"] <= 1
    for k in detector.OBJECTS:
        score, box = result[k]
        assert raw[k] != box and 0 <= score <= 1
        x, y, w, h = box
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1 and y + h <= 1

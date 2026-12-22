"""Check group-held-out mining and per-label models with synthetic vectors only."""

import numpy as np
import pytest

import focus_learning as learn
import screen_search as base

K = len(base.LABELS)
A, B, C, D, E = range(5)
OTHER = base.LABELS.index("기타")


def primal(x, y, wt, penalty=1.25):
    # Independent least-squares reference in feature space, not the Gram solver.
    X = np.column_stack([x, np.ones(len(y))])
    return np.linalg.solve(
        X.T @ (wt[:, None] * X) + np.diag([penalty] * x.shape[1] + [0.0]),
        X.T @ (wt[:, None] * y),
    )


def test_weighted_ridge_matches_unpenalized_primal_intercept():
    x = np.array([[1.0, 2.0], [1.0, 4.0], [0.0, 0.0], [0.0, 2.0]])
    target = np.array([[2, 1], [0, 1], [1, 1], [0, 1]])
    wt = np.array([0.1, 10.0, 1.0, 1.0])
    coef, bias = learn.solve(x @ x.T, target, wt, 1.25)
    np.testing.assert_allclose(
        np.vstack([x.T @ coef, bias]), primal(x, target, wt), atol=1e-10
    )
    np.testing.assert_allclose(bias[1], 1.0)


@pytest.fixture
def mining():
    # Two screens on each product. The anchor is almost identical to its
    # sibling, but positives and negatives must come from other products.
    x = np.array(
        [
            [1.0, 0.0],
            [0.999, 0.001],
            [0.93, 0.07],
            [0.94, 0.06],
            [0.4, 0.6],
            [0.1, 0.9],
            [0.45, 0.55],
            [0.55, 0.45],
            [0.2, 0.8],
            [0.08, 0.92],
        ]
    )
    y = np.array([A, A, A, A, B, B, C, C, C, B])
    groups = np.repeat(["one", "two", "three", "four", "five"], 2)
    folds = np.repeat(np.arange(5), 2)
    prior = np.full(len(y), -1)
    prior[0] = C
    return x, y, groups, np.linspace(0.5, 1.5, len(y)), prior, folds


def test_triplets_prioritize_observed_mistakes_and_nearest_cross_product_examples(
    mining,
):
    x, y, groups, wt, prior, folds = mining
    triples, oof = learn.mine(x @ x.T, y, groups, wt, prior, folds)
    assert triples[triples[:, 0] == 0].tolist() == [[0, 3, 7, 1], [0, 2, 6, 1]]
    assert 0 in triples[:, 3]  # Also exercise previously unseen errors.
    for a, p, n, observed in triples:
        assert groups[a] not in (groups[p], groups[n])
        assert y[a] == y[p] != y[n]
        assert y[n] == (prior[a] if observed else oof[a])
    for f in np.unique(folds):
        train = folds != f
        ref = primal(x[train], np.eye(K)[y[train]], wt[train])
        np.testing.assert_array_equal(
            oof[~train], (x[~train] @ ref[:-1] + ref[-1]).argmax(1)
        )


def test_mining_rejects_a_product_in_two_folds(mining):
    x, y, groups, wt, prior, folds = mining
    folds[0] = 1
    with pytest.raises(ValueError):
        learn.mine(x @ x.T, y, groups, wt, prior, folds)


@pytest.mark.parametrize("bad_prior", [[-1], [-2] * 10, [K] * 10])
def test_mining_rejects_invalid_history(mining, bad_prior):
    x, y, groups, wt, _, folds = mining
    with pytest.raises(ValueError):
        learn.mine(x @ x.T, y, groups, wt, bad_prior, folds)


def test_mining_skips_anchor_when_only_its_own_product_can_supply_positive(mining):
    x, y, groups, wt, prior, folds = mining
    y[:2] = D
    triples, _ = learn.mine(x @ x.T, y, groups, wt, prior, folds)
    assert not np.isin(triples[:, 0], [0, 1]).any()


def test_mining_does_not_create_errors_from_correct_predictions():
    # Every sample has the same target. No valid negative should be invented.
    y = np.zeros(6, dtype=int)
    with pytest.raises(ValueError):
        learn.mine(np.eye(6), y, np.arange(6), np.ones(6), y.copy(), np.arange(6) % 3)


def test_learned_projection_reduces_margins_and_replays_at_inference(mining):
    x, y, groups, wt, prior, folds = mining
    triples, _ = learn.mine(x @ x.T, y, groups, wt, prior, folds)
    v = np.random.default_rng(30).normal(size=(len(y), 12)).astype("f")
    center, w, h, loss = learn.triplet_fit(v, triples, epochs=20, margin=0.4)
    assert len(loss) == 21 and 0 <= loss[-1] < loss[0]
    assert w.shape == (12, learn.RANK)
    z = (v - center) @ w
    z /= np.linalg.norm(z, axis=1, keepdims=True)
    np.testing.assert_allclose(h, z, atol=1e-6)
    a, p, n, observed = triples.T
    violations = np.maximum(0, 0.4 + np.sum(z[a] * z[n], 1) - np.sum(z[a] * z[p], 1))
    assert loss[-1] == pytest.approx(
        np.average(violations, weights=np.where(observed, 3, 1)), abs=1e-6
    )


def test_contrastive_fit_rejects_degenerate_embeddings():
    with pytest.raises(ValueError):
        learn.triplet_fit(
            np.ones((3, 5), dtype="f"), np.array([[0, 1, 2, 1]]), epochs=3
        )


@pytest.fixture
def secondary():
    # Five products, each with two clear and independent secondary signals.
    x = np.tile(
        [[1.0, 0.0], [0.0, 1.0], [0.0, 0.0], [1.0, 1.0], [1.0, 1.0], [1.0, 1.0]], (5, 1)
    )
    y = np.tile([A, A, B, B, C, OTHER], 5)
    member = np.eye(K, dtype=int)[y]
    member[:, C] = x[:, 0]
    member[:, D] = x[:, 1]
    member[y == OTHER] = np.eye(K, dtype=int)[OTHER]
    folds = np.repeat(np.arange(5), 6)
    return x, y, member, np.ones(len(y)), folds


def test_secondary_targets_exclude_primary_and_other_and_never_emit_absent_types(
    secondary,
):
    x, y, member, wt, folds = secondary
    w, b, thresholds, stats = learn.secondary_fit(x, y, member, wt, folds)
    assert set(stats) == {base.LABELS[C], base.LABELS[D]}
    assert stats[base.LABELS[C]]["positive"] == 10
    assert stats[base.LABELS[D]]["positive"] == 15
    for k in (C, D):
        mask = (y != k) & (y != OTHER)
        assert stats[base.LABELS[k]]["oofF1"] == 1
        assert stats[base.LABELS[k]]["falsePositive"] == 0
        assert stats[base.LABELS[k]]["threshold"] == thresholds[k]
        np.testing.assert_array_equal(
            (x[mask] @ w[:, k] + b[k]) >= thresholds[k], member[mask, k]
        )
    for k in (A, B, E, OTHER):
        assert np.count_nonzero(w[:, k]) == b[k] == 0
        assert thresholds[k] > 1


def test_secondary_heads_are_independent_and_respect_weights(secondary):
    x, y, member, wt, folds = secondary
    w, b, t, stats = learn.secondary_fit(x, y, member, wt, folds)
    member[:, D] = 0
    member[y == C, C] = 0
    member[y == OTHER, C] = 1
    new_w, new_b, new_t, new_stats = learn.secondary_fit(x, y, member, wt, folds)
    np.testing.assert_allclose(new_w[:, C], w[:, C])
    assert new_b[C] == pytest.approx(b[C])
    assert new_t[C] == t[C]
    assert new_stats[base.LABELS[C]] == stats[base.LABELS[C]]
    assert base.LABELS[D] not in new_stats
    wt[0] = 10.0
    boosted, bias, _, _ = learn.secondary_fit(x, y, member, wt, folds)
    assert not np.allclose(boosted[:, C], w[:, C])
    eligible = (y != C) & (y != OTHER)
    ref = primal(x[eligible], member[eligible, C, None], wt[eligible])
    np.testing.assert_allclose(np.r_[boosted[:, C], bias[C]], ref[:, 0], atol=1e-6)


def test_secondary_thresholds_use_held_out_products_when_positives_are_concentrated(
    secondary,
):
    x, y, member, wt, folds = secondary
    # The only positive product is always held out when it is scored.
    member[:, C] = 0
    member[0, C] = 1
    _, _, limits, stats = learn.secondary_fit(x, y, member, wt, folds)
    info = stats[base.LABELS[C]]
    assert info["positive"] == 1
    assert info["truePositive"] == 0 and info["oofF1"] == 0
    assert limits[C] == 0.5

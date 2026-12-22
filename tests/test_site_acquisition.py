"""Check ranking and the local review queue using only synthetic scores and SQLite."""

import json
import sqlite3

import numpy as np
import pytest

import screen_search as base
import site_acquisition as acq

K = len(base.LABELS)
OTHER = base.LABELS.index("기타")


def signals():
    primary = np.zeros(K)
    primary[:2] = [0.51, 0.4]
    secondary = np.full(K, -0.5)
    cuts = np.full(K, 0.5)
    return primary, secondary, cuts


def test_uncertainty_tracks_top_gap_boundary_and_disagreement_separately():
    a, b, c = signals()
    clear = acq.uncertainty(a, b, c, 0)
    a[1] = a[0]
    tie = acq.uncertainty(a, b, c, 0)
    assert 0 < clear < tie
    b[2] = c[2]
    boundary = acq.uncertainty(a, b, c, 0)
    assert tie < boundary < 1
    assert acq.uncertainty(a, b, c, 1) == pytest.approx(1.0)
    # The primary margin ignores common offsets in the logits.
    assert acq.uncertainty(a + 11.5, b, c, 0) == pytest.approx(boundary)


def test_uncertainty_ignores_primary_and_other_as_secondary_candidates():
    a, b, c = signals()
    baseline = acq.uncertainty(a, b, c, 0)
    b[[0, OTHER]] = c[[0, OTHER]]
    saved = [t.copy() for t in (a, b, c)]
    assert acq.uncertainty(a, b, c, 0) == pytest.approx(baseline)
    for before, after in zip(saved, (a, b, c), strict=True):
        np.testing.assert_array_equal(before, after)


@pytest.mark.parametrize("slot", [0, 1, 2])
@pytest.mark.parametrize(
    "value", [np.zeros(K - 1), np.full(K, np.nan), np.full(K, np.inf)]
)
def test_uncertainty_rejects_wrong_shapes_and_nonfinite_signals(slot, value):
    args = list(signals())
    args[slot] = value
    with pytest.raises(ValueError):
        acq.uncertainty(*args, 0)


def test_selection_rewards_diversity_and_discards_new_near_duplicates():
    # Candidates 1,2 point in the same neighborhood as 0. Only 2 is close
    # enough to drop. Candidate 3 should outrank 1 after the first pick.
    vectors = np.array(
        [[1, 0, 0], [0.8, 0.6, 0], [0.99, 0, np.sqrt(1 - 0.99**2)], [0, 0, 1]]
    )
    values = np.array([1.0, 0.9, 0.95, 0.8])
    assert acq.select(values, vectors, 2) == [0, 3]
    assert acq.select(values, vectors, 99) == [0, 3, 1]
    assert acq.select(values, vectors, 99, used=[0]) == [3, 1]
    assert acq.select(values, vectors, 99, used=[0, 3, 1]) == []
    np.testing.assert_array_equal(values, [1.0, 0.9, 0.95, 0.8])


def test_selection_uses_all_prior_vectors_and_stably_breaks_ties():
    z = np.vstack([np.eye(4), np.eye(4)[:2]])
    previous = [0, 1]
    assert acq.select([0.8, 0.5, 0.7, 0.7, 0.99, 0.98], z, 3, used=previous) == [2, 3]
    assert previous == [0, 1]
    assert acq.select([0.9] * 6, z, 20, used=range(6)) == []
    assert acq.select([], np.empty((0, 4)), 1) == []


@pytest.mark.parametrize(
    "size,used", [(0, []), (-1, []), (1, [0, 0]), (1, [-1]), (1, [2])]
)
def test_selection_rejects_invalid_size_or_history(size, used):
    with pytest.raises(ValueError):
        acq.select([1.0, 0.5], np.eye(2), size, used)


@pytest.mark.parametrize(
    ("scores", "vectors"),
    [
        ([0.5], np.eye(2)),
        ([0.1, 0.2], np.zeros((2, 2))),
        ([0.2, 0.4], np.ones(2)),
        ([0.2, 0.3], [[np.nan, 0], [1, 0]]),
        ([np.inf, 0.2], np.eye(2)),
        ([np.nan, 0.2], np.eye(2)),
    ],
)
def test_selection_rejects_non_unit_vectors_and_invalid_scores(scores, vectors):
    with pytest.raises(ValueError):
        acq.select(scores, vectors, 1)


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE web_runs(id INTEGER PRIMARY KEY, status TEXT, regions INTEGER,
            result TEXT, url TEXT, image BLOB, confirmed INTEGER DEFAULT 0);
        CREATE TABLE web_feedback(run_id INTEGER PRIMARY KEY, applied INTEGER);
    """)
    try:
        yield connection
    finally:
        connection.close()


def put(db, score, *, status="done", regions=1, review=True):
    result = {
        "learning": {
            "regions": {"uncertainty": score, "review": review, "raw": "PRIVATE"}
        }
    }
    return db.execute(
        "INSERT INTO web_runs(status,regions,result,url,image) VALUES (?,?,?,'PRIVATE',x'1234')",
        (status, regions, json.dumps(result)),
    ).lastrowid


def test_queue_requires_done_opt_in_and_review_flag_before_limit(db):
    pending = put(db, 0.2)
    for status in ("queued", "running", "failed", "cancelled"):
        put(db, 0.99, status=status)
    put(db, 0.98, regions=0)
    put(db, 0.97, review=False)
    put(db, 0.96, review=None)
    put(db, 0.95, review="true")
    db.executemany(
        "INSERT INTO web_runs(status,regions,result) VALUES ('done',1,?)",
        [
            (None,),
            ("{}",),
            ("malformed",),
            ('{"learning":{"regions":{"uncertainty":1}}}',),
        ],
    )
    assert acq.queue(db, limit=1) == [{"id": pending, "uncertainty": 0.2}]


@pytest.mark.parametrize("applied", [0, 1])
def test_reviewed_screens_leave_queue_immediately_until_correction_removed(db, applied):
    top = put(db, 0.8)
    lower = put(db, 0.5)
    db.execute("INSERT INTO web_feedback(run_id,applied) VALUES (?,?)", (top, applied))
    assert acq.queue(db) == [{"id": lower, "uncertainty": 0.5}]
    db.execute("DELETE FROM web_feedback WHERE run_id=?", (top,))
    assert acq.queue(db, limit=1) == [{"id": top, "uncertainty": 0.8}]


def test_queue_rejects_non_numeric_and_out_of_range_scores(db):
    for score in (None, True, False, "0.85", {}, [], 1.0001, -0.0001):
        put(db, score)
    first = put(db, 0)
    last = put(db, 1)
    assert acq.queue(db) == [
        {"id": last, "uncertainty": 1},
        {"id": first, "uncertainty": 0},
    ]


def test_queue_is_read_only_limited_and_returns_no_raw_metadata(db):
    assert acq.queue(db) == []
    ids = [put(db, 0.75) for _ in range(15)]
    highest = put(db, 0.9)
    put(db, 0.1)
    changes = db.total_changes
    expected = [{"id": highest, "uncertainty": 0.9}] + [
        {"id": i, "uncertainty": 0.75} for i in reversed(ids)
    ]
    assert acq.queue(db) == expected[:12]
    assert acq.queue(db, 3) == expected[:3]
    assert db.total_changes == changes


def test_integer_inputs_match_float_ranking_without_truncation():
    a = np.zeros(K, dtype=int)
    a[0] = 1
    b = np.zeros(K, dtype=int)
    limits = np.ones(K, dtype=int)
    actual = acq.uncertainty(a, b, limits, 0)
    expected = acq.uncertainty(
        a.astype(float), b.astype(float), limits.astype(float), 0
    )
    assert actual == pytest.approx(expected)
    assert acq.select([1, 0, 1], [[1, 0], [0, 1], [1, 0]], 2) == [0, 1]

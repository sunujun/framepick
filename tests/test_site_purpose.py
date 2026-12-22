import numpy as np
import pytest

import site_fields as fields
import site_purpose as p
import site_siglip


def raw():
    return {
        "version": 1,
        "items": [],
        "hints": {"collapsed": 3},
        "effect": {
            "kind": "collapsed",
            "panel": True,
            "rows": 4,
            "controls": 2,
            "marker": True,
            "selected": False,
            "removed": False,
            "options": 0,
            "links": 0,
            "results": 0,
            "expanded": True,
            "secret": "private",
            "ms": 134,
        },
    }


def sample():
    return {
        "purpose_vectors": np.zeros((2, p.DIM), dtype="f"),
        "purpose_weights": np.zeros((2, len(p.NAMES)), dtype="f"),
        "purpose_params": np.array([0.35, 0.5, 0.28, 0.285]),
        "purpose_classes": p.NAMES,
    }


def test_runtime_uses_observed_changes_but_ignores_raw_strings_and_times():
    r = raw()
    allowed = p.effect(r)
    assert set(allowed) == {"kind", *p.DELTAS, *p.STATES}
    image = np.zeros(site_siglip.DIM, dtype="f")
    f = lambda: p.feature_vector({}, r, fields.sanitize(r), image)
    a = f()
    r["effect"].update(ms=500, secret="unobserved")
    assert np.array_equal(a, f())
    r.pop("effect")
    assert not np.array_equal(a, f())


@pytest.mark.parametrize(
    "field,value",
    [
        ("controls", 200),
        ("links", -300),
        ("rows", True),
        ("selected", 1),
        ("kind", "form"),
        ("results", float("nan")),
    ],
)
def test_invalid_effect_is_ignored(field, value):
    r = raw()
    r["effect"][field] = value
    assert p.effect(r) is None


def test_check_observation_corresponds_to_a_group():
    r = raw()
    r["hints"] = {"pointer": 4}
    assert p.effect(r) is None


def test_reject_invalid_bundle():
    data = sample()
    assert p.load(data)["weights"].shape[0] == 2
    for k, bad in [
        ("purpose_vectors", np.zeros((2, p.DIM - 1))),
        ("purpose_weights", np.full((2, len(p.NAMES)), np.nan)),
        ("purpose_params", np.array([1, -1, 0, 0])),
        ("purpose_classes", tuple(reversed(p.NAMES))),
    ]:
        with pytest.raises(ValueError):
            p.load(data | {k: bad})


def test_decisions_respect_ambiguous_and_multi_filter_search():
    cfg = p.load(sample())
    assert (
        p.calibrate(cfg, np.array([0.65, 0.1, 0.02, 0.08, 0.1, 0.05, 0]), 0.15) > 0.285
    )
    assert p.calibrate(cfg, np.array([0, 0.12, 0.71, 0.1, 0.07, 0, 0]), 0.64) < 0.285
    menu = np.array([0, 0.1, 0, 0.4, 0.1, 0.2, 0.2])
    assert p.calibrate(cfg, menu, 0.32) < 0.285
    assert p.calibrate(cfg, menu, 0.8) == 0.8
    assert p.calibrate(cfg, np.full(7, 1 / 7), 0.22) == 0.22
    assert p.predict(cfg, np.zeros(p.DIM)) is None

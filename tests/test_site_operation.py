import numpy as np
import pytest

import site_operation as op


def fixture():
    return {
        "operation_weights": np.zeros((2, op.DIM), dtype="f"),
        "operation_offsets": np.array([[6.0, 0.90], [-5.0, 0.95]]),
    }


def test_no_url_or_typed_value_used():
    ev = {"heading": ["Loan calculator"], "actions": ["Estimate"]}
    x = op.features(ev, [])
    assert np.array_equal(
        x, op.features(dict(ev, url="https://example.org", value="john"), [])
    )
    assert not np.array_equal(x, op.features(dict(ev, heading=["Filter results"]), []))
    assert x.shape == (op.DIM,)


@pytest.mark.parametrize(
    "effect", [{"options": 1}, {"panel": True}, {"selected": True}, {"rows": 3}]
)
def test_direct_evidence_wins(effect):
    info = {"observation": effect}
    assert op.refine(op.load(fixture()), {}, [], 0.4, 0.285, info) == 0.4
    assert "operation" not in info


def test_only_high_margin_can_veto():
    info = {}
    model = op.load(fixture())
    assert op.refine(model, {}, [], 0.18, 0.285, info) == 0.18
    assert not info
    info["role"] = "filter"
    assert op.refine(model, {}, [], 0.4, 0.285, info) < 0.285
    assert info["role"] == "calculator" and info["initialRole"] == "filter"
    assert info["operation"] == "calculator" and info["beforeOperation"] == 0.4
    model[1][:, 0] = 0
    assert op.refine(model, {}, [], 0.4, 0.285, {}) == 0.4


@pytest.mark.parametrize(
    "bad",
    [
        np.zeros((1, 2)),
        np.ones((2, 2), dtype=int),
        np.array([[0, 0.5], [0, 1.0]]),
        np.full((2, 2), np.nan),
    ],
)
def test_bad_weights_rejected(bad):
    with pytest.raises(ValueError):
        op.load(dict(fixture(), operation_offsets=bad))

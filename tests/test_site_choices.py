"""Choice grouping, calibrated suggestions, and in-memory bundle compatibility."""

import io
import json

import numpy as np
import pytest

import site_choices as choices
import site_fields as fields
import site_interactions as interactions
import site_purpose as purpose


def control(kind="toggle", **extra):
    return {
        "kind": kind,
        "tags": [],
        "box": [120, 300, 100, 35],
        "edge": False,
        "panel": False,
        "hint": False,
        "shadow": False,
    } | extra


def page(*ids):
    return {
        "version": 1,
        "items": [control(choiceGroup=i) for i in ids],
        "hints": {"collapsed": 2},
    }


def describe(raw, ev=None):
    items = fields.sanitize(raw)
    assert items is not None
    return choices.features(ev or {}, raw, items)


def params():
    # Opposite intercepts let tests distinguish the two scoring branches.
    return {
        "choice_coef": np.zeros((2, choices.DIM), dtype="f"),
        "choice_policy": np.array(
            [[8, 0.2, 0.8, 0.25, 0.25], [-8, 0.2, 0.8, 0.25, 0.25]]
        ),
    }


def test_group_ids_are_local_and_names_values_and_urls_are_not_features():
    ev = {"actions": ["Search"], "fields": ["Language"]}
    x, info = describe(page(1, 1, 2, 2, 2), ev)
    raw = page(96, 96, 13, 13, 13)
    for item in raw["items"]:
        item.update(name="same", value="private", selected=True)
    y, renamed = describe(raw, ev | {"url": "https://example.org", "value": "filter"})
    np.testing.assert_array_equal(x, y)
    assert renamed == info and "private" not in json.dumps(info)
    assert info["groups"] == 2 and info["options"] == 5
    assert info["adjustable"] == 2 and info["otherControls"] == 0


def test_only_confirmed_members_count_and_one_set_is_one_condition():
    raw = page(1, 1, 1, 2)
    raw["items"] += [
        control(edge=True, choiceGroup=2),
        control("input", choiceGroup=2),
        control("select"),
        control("disclosure"),
        control("caption"),
        control("button"),
    ]
    _, info = describe(raw)
    assert (info["groups"], info["options"]) == (1, 3)
    # One radio set, one unmatched toggle, one select and one disclosure.
    assert (info["adjustable"], info["otherControls"]) == (4, 3)
    assert fields.inspection(raw)["choices"] == {"groups": 1, "options": 3}


@pytest.mark.parametrize("group", [None, True, False, 0, -1, 97, 1.0, "1", [1], {}])
def test_invalid_group_is_never_inferred_from_shared_name_or_position(group):
    raw = page(group, group)
    missing = page()
    missing["items"] = [control(name="repeated"), control(name="repeated")]
    x, info = describe(raw)
    y, absent = describe(missing)
    np.testing.assert_array_equal(x, y)
    assert info == absent
    assert info["groups"] == info["options"] == 0
    assert info["adjustable"] == 2


def test_no_controls_or_partial_context_stays_finite():
    x, info = describe(
        page(),
        {
            "actions": None,
            "heading": [False],
            "regions": {"items": [{}, None, {"kind": []}]},
        },
    )
    assert x.shape == (choices.DIM,) and np.isfinite(x).all()
    assert not info["adjustable"] and not info["observed"]


@pytest.mark.parametrize(
    "key,shape", [("choice_coef", (2, choices.DIM)), ("choice_policy", (2, 5))]
)
def test_reject_bad_shape_dtype_and_nonfinite_or_out_of_bounds_values(key, shape):
    for bad in (np.zeros((1, shape[1])), np.zeros(shape, dtype=int)):
        with pytest.raises(ValueError):
            choices.load(params() | {key: bad})
    for value in [np.nan, np.inf, -101.0, 101.0]:
        data = params()
        data[key][1, 0] = value
        with pytest.raises(ValueError):
            choices.load(data)


@pytest.mark.parametrize(
    "index,value",
    [(1, 0), (1, 0.8), (2, 0.2), (2, 1), (3, -0.01), (3, 1.01), (4, -0.1), (4, 1.1)],
)
def test_reject_invalid_probability_cutoffs_and_margins(index, value):
    data = params()
    data["choice_policy"][0, index] = value
    with pytest.raises(ValueError):
        choices.load(data)


@pytest.mark.parametrize(
    "grouped,old,action", [(True, 0.6, "remove"), (False, 0.4, "add")]
)
def test_correct_branch_clips_extreme_logits_and_records_old_score(
    grouped, old, action
):
    raw = page(*([2] * 96 if grouped else [1]))
    data = params()
    data["choice_coef"][:] = np.array([[100.0], [-100.0]])
    task = {}
    with np.errstate(over="raise", invalid="raise"):
        score, info = choices.refine(
            choices.load(data), {}, raw, fields.sanitize(raw), old, 0.5, task
        )
    assert info["action"] == action
    assert 0 <= score <= 1 and (score < 0.5) == grouped
    assert ("groupContribution" in info) == grouped
    assert task == {"beforeChoice": old}
    json.dumps(info, allow_nan=False)


@pytest.mark.parametrize(
    "effect", [{"selected": True}, {"panel": True}, {"rows": 1}, {"options": 2}]
)
def test_direct_observation_protects_a_setting_but_invalid_effects_do_not(effect):
    raw = page(3, 3)
    raw["effect"] = {
        "kind": "collapsed",
        **dict.fromkeys(purpose.DELTAS, 0),
        **dict.fromkeys(purpose.STATES, False),
        **effect,
    }
    model = choices.load(params())
    task = {}
    score, info = choices.refine(model, {}, raw, fields.sanitize(raw), 0.6, 0.5, task)
    assert score == 0.6 and info["observed"] and info["action"] == "keep" and not task
    raw["effect"]["rows"] = True  # A boolean is not a valid count.
    score, info = choices.refine(model, {}, raw, fields.sanitize(raw), 0.6, 0.5, task)
    assert score < 0.5 and not info["observed"] and info["action"] == "remove"


def test_decision_boundaries_only_change_nearby_candidates():
    p = params()["choice_policy"][0]
    assert choices.decide(p, 0.2, 0.5, 0.5, False) < 0.5 - 0.085
    assert choices.decide(p, 0.8, 0.25, 0.5, False) > 0.5
    for prob, old in [
        (0, 0.751),
        (1, 0.249),
        (0.21, 0.5),
        (0.79, 0.49),
        (1, 0.5),
        (0, 0.49),
    ]:
        assert choices.decide(p, prob, old, 0.5, False) == old


def bundle(version, enabled=False):
    """Synthetic one-leaf forests. No trained assets, files, or encoders needed."""
    m = interactions
    k = m.K
    arrays = {
        "version": version,
        "parent": "parent",
        "encoder": m.vision.signature(),
        "labels": m.LABELS,
        "goals": m.GOALS,
        "count": 1,
        "screens": 1,
        "enabled": enabled,
        "weight": np.zeros((m.DIM, k), "f"),
        "bias": np.zeros(k),
        "threshold": np.ones(k),
        "temp": np.ones(3),
        "cuts": np.ones(3),
        "blend": 0.0,
        "control_weight": np.zeros((m.CONTROL, m.OUTPUT), "f"),
        "control_bias": np.zeros(m.OUTPUT),
        "weights": np.zeros(3),
        "offset": np.zeros((3, k)),
        "spread": np.ones((3, k)),
        "role_examples": np.zeros((1, m.roles.SIZE)),
        "role_weights": np.zeros((1, k)),
        "role_mean": np.full(k, 0.6),
        "role_cut": np.full(k, 0.5),
        "role_mix": np.ones(k),
        "policy": np.ones(3),
        "compact": 0,
        "field_coef": np.zeros(fields.DIM),
        "field_calibration": np.array([0.0, 0.0, 0.5, 0.5]),
        "field_pair": np.array([0.0, 1.0]),
        "purpose_vectors": np.zeros((1, purpose.DIM)),
        "purpose_weights": np.array([[float(v == "other") for v in purpose.NAMES]]),
        "purpose_classes": purpose.NAMES,
        "purpose_params": np.array([0.3, 0.5, 0.3, 0.5]),
        "operation_weights": np.zeros((2, m.operation.DIM)),
        "operation_offsets": np.array([[0.0, 0.9], [0.0, 0.9]]),
    }
    for prefix, n, classes in [("", 112, k), ("workflow_", 128, 2 * k)]:
        for key, value in {
            "feature": [-2],
            "left": [-1],
            "right": [-1],
            "roots": np.zeros(n, dtype=int),
            "split": [0.0],
            "values": np.zeros((1, classes)),
        }.items():
            arrays[prefix + key] = value
    if version == 8:
        arrays.update(params())
    buf = io.BytesIO()
    np.savez(buf, **arrays)
    return m.load(buf.getvalue(), "parent")


def test_v8_is_advisory_and_v7_stays_compatible(monkeypatch):
    import site_demonstrations

    m = interactions
    monkeypatch.setattr(site_demonstrations, "suggest", lambda *_: (0, []))
    monkeypatch.setattr(
        m.vision,
        "encode_batch",
        lambda images: np.zeros((len(images), m.vision.DIM), "f"),
    )
    with pytest.raises(ValueError, match="검토 전용"):
        bundle(8, enabled=True)
    old, new = bundle(7), bundle(8)
    assert "choices" not in old.params and "choices" in new.params

    def evaluate(model, raw, modal=False):
        result, labels = model.evaluate(
            b"",
            {},
            None,
            {"mode": "offline-observe", "items": [], "ms": 0},
            "목록",
            ["목록"],
            modal,
            None,
            field_groups=raw,
        )
        assert not labels and not result["enabled"] and not result["applied"]
        return result

    raw = page(1, 1, 1)
    before, after = evaluate(old, raw), evaluate(new, raw)
    assert "choiceAnalysis" not in before["fieldGroups"]
    assert before["settings"]["candidate"]
    assert after["fieldGroups"]["choiceAnalysis"]["action"] == "remove"
    assert not after["settings"]["candidate"]
    assert "설정" not in after["reviewCandidates"]
    for missing in (
        None,
        {},
        {"version": 1, "items": [{}]},
        dict(raw, items=[control()] * 97),
        {"version": 1, "items": raw["items"]},
    ):
        assert "choiceAnalysis" not in evaluate(new, missing).get("fieldGroups", {})
    assert "choiceAnalysis" not in evaluate(new, raw, modal=True).get("fieldGroups", {})

"""Relation features keep local geometry distinct from measured effects."""

import copy
import json

import numpy as np
import pytest

import site_relations as rel


def field(kind="select", x=100, y=100, **extra):
    return {"kind": kind, "box": [x, y, 100, 40], "tags": [3]} | extra


def node(role="card", x=0.1, y=0.25):
    return {"role": role, "box": [x, y, 0.1, 0.04]}


def evidence(fields=(), objects=(), events=(), regions=()):
    return {
        "fieldGroups": {"items": list(fields)},
        "objects": {"items": list(objects)},
        "interactions": {"items": list(events)},
        "regions": {"items": list(regions)},
    }


def vector(ev):
    values, counts = rel.features(ev)
    assert values.shape == (rel.SIZE,) == (144,)
    assert values.dtype == np.float32
    assert np.isfinite(values).all() and (values >= 0).all()
    assert all(type(n) is int and n >= 0 for n in counts.values())
    assert json.loads(json.dumps(counts)) == counts
    return values


@pytest.mark.parametrize(
    "ev",
    [
        None,
        [],
        {},
        {"objects": {"items": "invalid"}, "regions": None, "fieldGroups": []},
        {"interactions": {"items": [False, None, {}, 1]}, "fields": [{}]},
        {"objects": {"items": [{"box": [float("nan"), 0, 1, 1], "role": "link"}]}},
    ],
)
def test_absent_and_unusable_observations_have_zero_vector(ev):
    assert not vector(ev).any()


def test_private_strings_and_arbitrary_identifiers_never_become_features():
    source = evidence(
        [field("toggle", choiceGroup=1), field("toggle", x=300, choiceGroup=1)]
    )
    copy_ev = copy.deepcopy(source)
    copy_ev.update(title="unique-id", url="opaque-value")
    for i in copy_ev["fieldGroups"]["items"]:
        i.update(choiceGroup=12, name="private-name", value="private-option")
    snapshot = copy.deepcopy(copy_ev)
    np.testing.assert_array_equal(vector(source), vector(copy_ev))
    assert rel.features(source)[1] == rel.features(copy_ev)[1]
    assert copy_ev == snapshot


def test_only_explicit_mutual_exclusion_merges_options():
    def counts(g):
        items = [field("toggle", x=x, choiceGroup=g) for x in (10, 200, 400)]
        items.extend(
            [field("input"), field("disclosure"), field("caption"), field(edge=True)]
        )
        return rel.features(evidence(items))[1]

    assert counts(9)["adjustableControls"] == 2
    assert counts(9)["choiceGroups"] == 1
    assert counts(9)["inputControls"] == 1
    for unknown in (None, False, 0, 97, "1"):
        assert counts(unknown)["adjustableControls"] == 4
        assert counts(unknown)["choiceGroups"] == 0


def test_spatial_alignment_not_equated_with_observed_effects():
    pages = [
        evidence([field()], [node(x=x, y=y)])
        for x, y in ((0.1, 0.25), (0.23, 0.10), (0.11, 0.10), (0.81, 0.8))
    ]
    assert [rel.features(page)[1]["nearResults"] for page in pages] == [1, 1, 1, 0]
    assert not any(rel.features(page)[1]["resultChanges"] for page in pages)
    assert len({vector(page).tobytes() for page in pages}) == 4


def test_fallback_object_controls_and_repeated_actions():
    buttons = [node("button", x, y) for x in (0.1, 0.25, 0.4) for y in (0.1, 0.22)]
    fallback = evidence(objects=buttons + [node("list", 0.10, 0.3)])
    assert rel.features(fallback)[1]["repeatedRows"] == 2
    assert rel.features(fallback)[1]["nearResults"] > 0
    assert rel.features(fallback)[1]["unmatchedControls"] == 6
    with_one_field = evidence([field("button")], buttons)
    assert rel.features(with_one_field)[1]["unmatchedControls"] == 5


def test_editing_environment_and_output_regions_supply_distinct_information():
    box = [0, 0, 1, 1]
    pages = [
        evidence(
            [field()],
            regions=[{"kind": "frame", "box": box, "dom": {"elements": [role]}}],
        )
        for role in ("textarea", "canvas", "select-one")
    ]
    assert len({vector(page).tobytes() for page in pages}) == 3
    assert not np.array_equal(
        vector(evidence([field("input")])), vector(evidence([field("select")]))
    )


def test_focus_style_and_replica_changes_are_separate_from_page_deltas():
    event = node("input", y=0.1) | {"origin": "page", "event": "focus"}
    observed = event | {
        "before": {"counts": {"list": 1}},
        "after": {"counts": {"list": 2}},
    }
    restored = observed | {
        "delta": {"counts": {"list": 3}},
        "after": {"counts": {"list": 1}},
    }
    events = [
        event | {"delta": {"style": True, "changed": True}},
        observed | {"event": "details", "origin": "replica"},
        restored,
        observed,
    ]
    ev = evidence([field("input")], [node()], events)
    assert rel.features(ev)[1]["responseEvents"] == 4
    assert rel.features(ev)[1]["resultChanges"] == 1
    far = copy.deepcopy(ev)
    far["interactions"]["items"][-1]["box"] = [0.8, 0.85, 0.06, 0.04]
    assert not np.array_equal(vector(far), vector(ev))


def test_positionless_effect_keeps_signed_changes_without_inferred_neighbours():
    def effect(change):
        return {"fieldGroups": {"effect": {"selected": True, "results": change}}}

    assert rel.features(effect(-2))[1]["resultChanges"] == 1
    assert rel.features(effect(0))[1]["resultChanges"] == 0
    assert rel.features(effect(2))[1]["nearResults"] == 0
    assert not np.array_equal(vector(effect(2)), vector(effect(-2)))

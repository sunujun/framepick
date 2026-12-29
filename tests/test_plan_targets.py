"""Cross-target failure cases. These controls are intentionally synthetic."""

import functional
import plan_review as reader

fields = [
    dict(i=1, name="Green", kind="click", id="", context="", options=[]),
    dict(
        i=2, name="Finish", kind="select", id="", context="", options=["Blue", "Green"]
    ),
    dict(i=3, name="Apply", kind="click", id="", context="", options=[]),
]


def test_do_not_force_homonymous_button_over_native_option():
    goal = "Select Green for Finish. Then click Apply. Two cards should remain."
    spec = reader.constraints(goal, fields)
    assert [c["name"] for c in spec if c["kind"] == "click"] == ["Apply"]
    plan = functional.validate(
        dict(do=["select|2|Finish|Green", "click|3|Apply"], expect=["count|cards|2"]),
        goal,
        fields,
    )
    assert not reader.inspect(plan, spec, fields, goal)[0]
    assert reader.constraints("Click Green.", fields)[0]["name"] == "Green"


def test_heterogeneous_counts_bind_to_noun_not_position():
    goal = "Click Green. All four filter buttons should remain visible. Only seven cards should appear."
    spec = reader.constraints(goal, fields)
    assert {c["target"]: c["value"] for c in spec if c["kind"] == "count"} == {
        "buttons": "4",
        "cards": "7",
    }
    for order in (
        ["count|cards|4", "count|filter buttons|7"],
        ["count|filter buttons|7", "count|cards|4"],
    ):
        plan = functional.validate(
            dict(do=["click|1|Green"], expect=order), goal, fields
        )
        tags, new = reader.inspect(plan, spec, fields, goal)
        assert tags == ["expectation"]
        assert {c["target"]: c["value"] for c in new["checks"]} == {
            "filter buttons": "4",
            "cards": "7",
        }
        assert not reader.inspect(new, spec, fields, goal)[0]


def test_count_for_posts_cannot_rewrite_an_unrelated_action():
    goal = "Click Green. A maximum of four is allowed. Three posts should remain."
    spec = reader.constraints(goal, fields)
    plan = functional.validate(
        dict(do=["click|1|Green"], expect=["count|buttons|4"]), goal, fields
    )
    _, new = reader.inspect(plan, spec, fields, goal)
    assert new["checks"][0]["value"] == "4"
    assert new["checks"][1] == {"kind": "count", "target": "posts", "value": "3"}


def test_no_guess_between_similarly_named_lists():
    goal = "Click Green. There should be two products and four products."
    spec = reader.constraints(goal, fields)
    plan = functional.validate(
        dict(do=["click|1|Green"], expect=["count|products|2"]), goal, fields
    )
    tags, new = reader.inspect(plan, spec, fields, goal)
    assert (
        "expectation" in tags
        and "expectation" in reader.inspect(new, spec, fields, goal)[0]
    )


def test_label_value_must_be_anchored():
    goal = "Click Green. Destination should show Montreal."
    pair = {"kind": "text", "target": "Destination", "value": "Montreal"}
    assert reader.anchored(pair, goal)
    assert not reader.anchored({**pair, "value": "Green"}, goal)
    assert not reader.anchored({**pair, "value": "Chicago"}, goal)

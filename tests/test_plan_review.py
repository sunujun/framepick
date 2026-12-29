import json
import pytest
from plan_review import constraints, inspect
import functional
import verified


def control(i, name, kind="click"):
    return dict(i=i, name=name, kind=kind, id="c" + str(i), context="", options=[])


UI = [
    control(1, "All"),
    control(2, "News"),
    control(3, "Videos"),
    control(4, "Search", "edit"),
    control(5, "전체"),
    control(6, "영화"),
]


def compare(goal, do, checks):
    plan = functional.validate(dict(do=do, expect=checks), goal, UI)
    rules = constraints(goal, UI)
    return inspect(plan, rules, UI, goal)


def test_inverted_negative_caption():
    goal = 'Click Videos. No results should remain in the table and the message "No records yet" should appear.'
    tags, fix = compare(goal, ["click|3|Videos"], ["absent|No records yet"])
    assert "polarity" in tags and "expectation" in tags
    assert [(c["kind"], c["value"]) for c in fix["checks"]] == [
        ("text", ""),
        ("count", "0"),
    ]
    assert not inspect(fix, constraints(goal, UI), UI, goal)[0]


def test_literal_hidden_not_assumed_visible():
    goal = 'Click Videos. The message "Refresh now" should disappear.'
    tags, fix = compare(goal, ["click|3|Videos"], ["text|Refresh now"])
    assert "polarity" in tags
    assert fix["checks"][0]["kind"] == "absent"


@pytest.mark.parametrize(
    "goal,id_",
    [
        ("Click News. Only two cards should remain.", 2),
        ("Select Videos in the filter. Only two cards should remain.", 3),
        ("영화를 클릭하면 결과 2개만 보여야 합니다.", 6),
    ],
)
def test_target_without_id_bias(goal, id_):
    tags, fix = compare(goal, ["click|1|All"], ["count|cards|2"])
    assert tags == ["target"]
    assert fix["actions"][0]["i"] == id_


def test_input_value_and_count_separation():
    goal = 'Type "Red" in Search. Only two cards should remain, no more than 5.'
    tags, fix = compare(goal, ["fill|4|Search|Search"], ["count|cards|5"])
    assert set(tags) == {"input", "expectation"}
    assert fix["actions"][0]["value"] == "Red"
    assert fix["checks"][0]["value"] == "2"


def test_unsupported_and_duplicate():
    dup = [*UI, control(7, "News")]
    assert not constraints("Click News.", dup)
    assert not constraints("Click photos. At least four cards should appear.", [])
    tags, _ = compare(
        "Click Videos. Two cards should appear.",
        ["click|3|Videos", "click|1|All"],
        ["count|cards|2"],
    )
    assert "sequence" in tags


def test_no_recovery_after_safety_stop():
    assert verified.recover_browser({}, dict(failure="unsafe"), "click") == (None, None)


@pytest.mark.parametrize(
    "reason,mode",
    [("loading", "settle"), ("binding", "rebind"), ("observation", "keep")],
)
def test_recovery_depending_on_failure(reason, mode):
    plan = {"actions": [{"op": "click", "name": "Videos", "i": 0}]}
    action, change = verified.recover_browser(
        plan, dict(failure=reason, failedOp=0, candidates=UI), "Click Videos."
    )
    assert action == mode and change != plan


def test_rejected_plan_never_executed(monkeypatch, tmp_path):
    from contextlib import contextmanager

    ran = []

    @contextmanager
    def fake(*args, **kwargs):
        def send(op, **kw):
            if op == "run":
                ran.append(kw)
            return dict(
                steps=[],
                controls=UI,
                actions=[],
                results=[],
                reason="unsafe",
                defect=None,
            )

        yield send

    monkeypatch.setattr(verified.journey_browser, "browser", fake)
    monkeypatch.setattr(
        verified,
        "proposal",
        lambda *_: dict(
            actions=[
                dict(op="click", i=3, name="Videos"),
                dict(op="click", i=1, name="All"),
            ],
            checks=[dict(kind="count", target="cards", value="2")],
        ),
    )
    r = verified.run_agent(
        None,
        tmp_path,
        "042",
        dict(
            url="http://127.0.0.1:4100/",
            width=990,
            height=677,
            goal="Click Videos. Two cards should remain.",
        ),
        lambda: None,
        lambda *_: None,
    )
    assert not ran and r["defect"] is None and len(r["retries"]) == 1
    assert not r["validation"][-1]["accepted"] and r["plan"] is None


def test_wrong_action_order_has_no_automatic_reorder():
    issues, _ = compare(
        'Type "News" in Search then click Videos. Only two cards should remain.',
        ["click|3|Videos", "fill|4|Search|News"],
        ["count|cards|2"],
    )
    assert "sequence" in issues


def test_missing_clear_before_disabled():
    tags, fix = compare(
        "Enter Test in Search then clear Search. The Publish button should be disabled.",
        ["fill|4|Search|Test"],
        ["unchecked|Publish"],
    )
    assert "input" in tags and "state" in tags
    assert fix["checks"][0]["kind"] == "disabled" and fix["actions"][-1]["value"] == ""
    assert (
        inspect(
            fix,
            constraints(
                "Enter Test in Search then clear Search. The Publish button should be disabled.",
                UI,
            ),
            UI,
            "Enter Test in Search then clear Search. The Publish button should be disabled.",
        )[0]
        == []
    )


def test_planner_cannot_change_goal_in_place():
    goal = 'Click News. Only three articles should remain. The text "Results updated" should be visible.'
    plan = functional.validate(
        dict(do=["click|1|All"], expect=["absent|Results updated"]), goal, UI
    )
    before = json.dumps(plan)
    spec = constraints(goal, UI)
    assert set(inspect(plan, spec, UI, goal)[0]) == {
        "polarity",
        "target",
        "expectation",
    }
    assert before == json.dumps(plan)

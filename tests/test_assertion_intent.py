"""Acceptance criteria must come from the instruction, independent of the page."""
import json

import pytest

from assertion_intent import First, compile_goal, match_opener


@pytest.mark.parametrize("goal, keys, name, role, region, visible", [
    ("Tab을 두 번 누르면 헤더의 가격 링크에 포커스가 가야 해요.",
     ["Tab", "Tab"], "가격", "link", "header", False),
    ("Tab을 누르면 본문 검색 입력란으로 포커스가 이동해야 합니다.",
     ["Tab"], "검색", "input", "main", False),
    ("Press Shift+Tab twice. Focus should reach the visible Billing link in the header.",
     ["Shift+Tab", "Shift+Tab"], "Billing", "link", "header", True),
    ("Press Tab. Focus should move to the Priority radio button.",
     ["Tab"], "Priority", "radio button", "", False),
    ("Press Tab. Focus should move to the Tracking checkbox.",
     ["Tab"], "Tracking", "checkbox", "", False),
])
def test_keyboard_target(goal, keys, name, role, region, visible):
    contract = compile_goal(goal)
    assert contract["opener"] is None
    assert contract["keys"] == keys
    target = contract["expect"]
    assert target["test"] == "focus"
    assert (target["name"], target["role"], target["region"]) == (name, role, region)
    assert target["visible"] is visible


def test_click_and_expected_control_have_distinct_roles_and_regions():
    contract = compile_goal("Click Help button in the footer. A dialog with an Email input should appear.")
    opener, target = contract["opener"], contract["expect"]
    assert (opener["name"], opener["role"], opener["region"]) == ("Help", "button", "footer")
    assert (target["test"], target["name"], target["role"], target["region"]) == (
        "reveal", "Email", "input", "dialog")
    assert contract["keys"] == []


def test_tab_as_a_role_is_not_a_keystroke():
    contract = compile_goal("Click Profile in the footer. The General tab in the dialog should receive focus.")
    assert contract["keys"] == []
    assert contract["opener"]["name"] == "Profile"
    target = contract["expect"]
    assert (target["name"], target["role"], target["region"]) == ("General", "tab", "dialog")


@pytest.mark.parametrize("goal, name, test, keys", [
    ("프로필 버튼을 클릭하면 모달이 표시되어야 합니다.", "프로필", "reveal", []),
    ("메뉴를 열고 Escape를 눌러 닫아야 합니다.", "메뉴", "close", ["Escape"]),
    ("Open the menu. Press Tab twice, then Escape. It should close and return focus to its button.",
     "menu", "return", ["Tab", "Tab", "Escape"]),
])
def test_disclosure_expectations(goal, name, test, keys):
    contract = compile_goal(goal)
    assert contract["opener"]["name"] == name
    assert contract["expect"]["test"] == test
    assert contract["keys"] == keys


@pytest.mark.parametrize("goal", [
    "Press Tab. Focus should move to the next button.",
    "Press Tab. Focus should go to the Help link or the Contact link.",
    "Press Tab. Focus should not move to the Billing button.",
    "Press Tab 90 times. Focus should move to the Billing button.",
    "Open the menu. Press Escape, then Tab to close the menu.",
    "Click Reports then click Filters. A dialog should appear.",
    "Tab을 누르면 정렬 또는 필터 버튼에 포커스가 가야 해요.",
    "메뉴를 열고 Escape를 눌러도 닫히지 않아야 합니다.",
])
def test_unclear_or_unsupported_goal_is_not_simplified(goal):
    assert compile_goal(goal) is None


def test_only_one_available_opener_in_the_requested_region_and_role():
    goal = "Click Help button in the footer. A dialog should appear."
    request = compile_goal(goal)["opener"]

    def button(region, **overrides):
        control = dict(name="Help", role="button", binding="bound", onScreen=True,
                       scope=dict(tree=[[region, ""]], owner="", ambiguous=False))
        return {**control, **overrides}

    target = button("footer")
    others = [button("header"), button("footer", role="link"), button("footer", inner=True),
              button("footer", binding=None), button("footer", onScreen=False)]
    assert match_opener(request, others) is None
    assert match_opener(request, [*others, target]) is target
    assert match_opener(request, [target, button("footer")]) is None
    target["scope"]["ambiguous"] = True
    assert match_opener(request, [target]) is None


def test_trace_must_retain_the_original_predicate_and_exact_key_order():
    strategy = First("Press Shift+Tab twice. Focus should reach the visible Billing link in the header.", set())
    rule = strategy.plan(None)
    assert json.loads(rule["target"])["expect"]["name"] == "Billing"
    route = []
    assert strategy.traverse(None, [{"boundary": {"busy": False}}], route.append, rule)
    assert route == ["key:Shift+Tab", "key:Shift+Tab"]
    frames = [{}, {}, {}]
    assert strategy.verify(None, route, frames, rule["kind"], rule["target"]) == "aligned"
    assert strategy.verify(None, ["key:Tab", route[1]], frames, rule["kind"], rule["target"]) == "operation"
    assert strategy.verify(None, route, frames, rule["kind"], "{}") == "target"


@pytest.mark.parametrize("text, expected", [
    ("Opening the mobile menu should reveal its Pricing link.", "Pricing"),
    ("The Library link inside the menu should be visible when I open the menu.", "Library"),
    ("Press Tab once. Focus should reach the Reading list card itself, before its Details link.", "Reading list"),
    ("Press Tab once. Focus should move to the first answer or Help.", None),
    ("Open Preferences, then click Billing. Press Escape to close the dialog.", None),
    ("Open Settings. Press Tab 99 times. Escape should close the dialog.", None),
])
def test_action_and_destination_clauses_are_separate(text,expected):
    condition=compile_goal(text)
    assert (condition["expect"]["name"] if condition else None)==expected


def test_precondition_is_not_a_new_key():
    condition=compile_goal("Open the menu and press Tab once. With the Home link focused, "
                           "Escape should close the menu and return focus to its button.")
    assert condition["keys"]==["Tab","Escape"]
    assert condition["expect"]["checkpoint"]=="Home"


def test_named_modal_retains_title():
    condition=compile_goal("Click Manage. A Billing dialog with an email input should appear.")
    assert condition["expect"]["title"]=="Billing"
    assert condition["expect"]["name"]=="email"

import pytest

from journey_intent import instructions, clauses


@pytest.mark.parametrize('task,actions', [
 ('Open the third card. Press ArrowRight twice. Focus should be on Next.',
  ['the third card','ArrowRight','ArrowRight']),
 ('Click Account, then open Preferences and press Escape. The panel should close.',
  ['Account','Preferences','Escape']),
 ('Open Alerts and click Dismiss. Keyboard focus should return to Alerts.',
  ['Alerts','Dismiss']),
 ('Choose the "Send and receive" section, then hit Tab. Help should be visible.',
  ['the "Send and receive" section','Tab']),
 ('Click the "!" notice button. Press Escape once. The tip should disappear.',
  ['the "!" notice button','Escape']),
 ('Click Open, click Change. Click Back. The first tab must be visible.',
  ['Open','Change','Back']),
 ('Open offers and press Shift+Tab. Focus should be on Back.',
  ['offers','Shift+Tab']),
 ('고급 설정을 클릭하고 Esc를 눌러 주세요. 메뉴가 닫혀야 합니다.', None),
 ('Click other users and fill in the form. There should be 3 rows.', None)
])
def test_intent_and_effect_are_separate(task,actions):
    actions_text, expected=clauses(task)
    assert expected and 'should' not in actions_text
    assert instructions(actions_text)==actions


def test_reject_misleading_order_or_long_goals():
    assert instructions('Press Enter') is None
    with pytest.raises(ValueError):
        instructions('Press Tab 7 times')


def test_no_executable_text_from_expected_conditions():
    text,result = clauses('Open Features. Press Tab twice. The "Delete" action should stay disabled.')
    assert 'Delete' not in text and 'Delete' in result
    assert instructions(text)==['Features','Tab','Tab']


def test_structured_plan_cannot_click_the_expected_target():
    import json
    import journeys as j
    goal = 'Open Profile. Press Tab. The Logout button should be focused.'
    schema = j.plan_query(goal)['response_format']['json_schema']['schema']
    assert 'actions' not in schema['properties']
    reply = {'choices':[{'message':{'content':json.dumps(dict(kind='focus', target='Logout'))}}]}
    assert j.parse_plan(reply,goal)['actions']==['Profile','Tab']
    reply['choices'][0]['message']['content']=json.dumps(dict(kind='focus',target='Logout',actions=['Logout']))
    with pytest.raises(ValueError):
        j.parse_plan(reply,goal)


def test_free_form_goals_still_use_model_planning():
    from journeys import plan_query
    assert 'actions' in plan_query('설정 화면에서 키보드로 돌아오고 싶어')['response_format']['json_schema']['schema']['required']


def test_korean_quoted_controls_and_repeat():
    assert instructions('“설정” 버튼을 누르고 “계정”을 클릭한 뒤 Tab 키를 두 번 누르세요.')==['설정','계정','Tab','Tab']
    assert instructions('"Open menu"를 클릭하고 Escape 키를 누르세요.')==['Open menu','Escape']


def test_grounding_preserves_requested_region_without_leaking_assertion():
    import json
    import journeys as j
    task = "In the finance tab, click Details. The payment dialog should open."
    q = j.action_prompt(task, "Details", [], dict(controls=[dict(role="button", name="Details")]))
    assert "finance" in json.dumps(q)
    assert "payment" not in json.dumps(q)


def test_no_focus_rule_if_only_dismissal_requested():
    import journeys as j
    goal="Open Editor and press Escape. The panel should close."
    kinds=j.plan_query(goal)["response_format"]["json_schema"]["schema"]["properties"]["kind"]["enum"]
    assert "focus-return" not in kinds and "focus" not in kinds
    assert "collapsed" in kinds and "dialog-closed" in kinds

import json
import pytest
import discovery as d


def test_response_is_always_one_admissible_action():
    frame=dict(controls=[dict(role="button",name="Menu",onScreen=True,order=1,total=1,
                index=9,selector="DO_NOT_SHOW")],focus="",secret="DO_NOT_SHOW",dialogs=0)
    q,opts=d.pick("look for tools",frame,[],[],set())
    s=json.dumps(q)
    assert "Menu" in s and "DO_NOT_SHOW" not in s
    assert not any("key:" in f for f in opts)
    assert "none" in opts and len(opts)==2


def test_keyboard_and_semantic_tests():
    assert d.intent("The sidebar should be dismissible with Escape.")["keys"]==["Escape"]
    assert d.intent("Focus should return to the launcher after keyboard dismissal of preferences.")["kind"]=="focus-return"
    assert d.intent("설정 창이 Escape 키로 닫혀야 합니다.")["kind"]=="collapsed"
    assert d.intent("첫 화면의 도움말이 표시돼야 합니다.")["keys"]==[]
    assert d.intent("The preferences panel should close using its close button.")["keys"]==[]


def test_plans_have_no_model_output_as_source(tmp_path):
    raw=json.dumps(["button",'bad";process.exit(0);//',1])
    spec=dict(width=390,height=844,goal="private",url="http://localhost:3777/token")
    result=dict(route=[raw,"key:Escape"],kind="collapsed",target="",defect=True,reached=True)
    code=d.generate(tmp_path,"001",spec,result)
    text=(tmp_path/code["file"]).read_text()
    assert 'process.exit' not in text and 'localhost' not in text and "private" not in text
    assert "node:test" in text and "FRAMEPICK_QA_URL" in text
    for route in ([],["key:Enter"],["key:Escape"]*7,["a"]):
        with pytest.raises(ValueError):
            d.generate(tmp_path,"002",spec,{**result,"route":route})
    assert d.generate(tmp_path,"003",spec,{**result,"defect":None}) is None


def test_deciding_when_to_stop_is_separate_from_picking_a_click():
    frame=dict(controls=[dict(role="button",name="Jump",order=1,total=1)],focus="Menu",dialogs=1)
    q=d.gate_query("The menu should dismiss with Escape.",frame,["Menu"],[])
    assert not any("selector" in s for s in q)
    assert q["response_format"]["json_schema"]["schema"]["properties"]["state"]["enum"]==["ready","deeper","back"]


def test_distinguish_dismissal_mechanisms_without_inventing_escape():
    assert d.intent("The drawer should close when navigating to the upcoming events section.")["finish"]=="link"
    assert d.intent("The toolbar can be dismissed by its own toggle.")["finish"]=="toggle"
    assert d.intent("Declining the offer should return focus to the trigger.")["finish"]=="decline"
    assert d.intent("Escape should leave the activity window visible and release focus on the search field.")["kind"]=="blur"
    assert d.intent("Shift+Tab from the first control should wrap to the last action.")["kind"]=="wrap"
    assert d.intent("The next Tab stop should be the cancel action.")["kind"]=="cancel-focus"

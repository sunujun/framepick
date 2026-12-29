"""General input grammar and retry invariants. No holdout names or routes."""
import json

import pytest

import discovery
import journey_api
import resilient
from pydantic import ValidationError


@pytest.mark.parametrize("goal,keys",[
    ("The third Shift+Tab from the end of the page should focus the About link.",["Shift+Tab"]*3),
    ("Shift+Tab from the second tab stop",["Tab","Tab","Shift+Tab"]),
    ("Press Tab twice then Shift+Tab to focus the previous tab.",["Tab","Tab","Shift+Tab"]),
    ("Press ArrowRight. Focus should move to the next tab.",["ArrowRight"]),
    ("Press End to reach the last tab.",["End"]),
    ("Press Tab 15 times",[]),
    ("Press Tab 0 times",[]),
    ("첫 번째 Tab을 누르면 본문 바로가기에 포커스가 가야 합니다.",["Tab"]),
])
def test_keys(goal,keys):
    assert resilient.key_sequence(goal)==keys


def item(name,position,**kw):
    return dict(name=name,role="link",area="MAIN",position=position,hidden=False,blocked=False,**kw)


def test_focus_prediction_does_not_seek_past_failed_first_key():
    s=resilient.Strategy("Press Tab. Focus should move to the Prices link.",set())
    condition=s.plan(None)
    frames=[dict(paint=dict(stops=[item("Prices",2)]),boundary={})]
    log=[]
    assert s.traverse(None,frames,log.append,condition)
    assert log==["key:Tab"] and json.loads(condition["target"])["name"]=="Prices"
    assert s.verify(None,log,[{},{}],condition["kind"],condition["target"])=="aligned"
    assert s.verify(None,log*2,[{},{},{}],condition["kind"],condition["target"])=="operation"


def test_seek_anchor_then_take_exactly_one_reverse_step():
    goal="From the Help link, Shift+Tab should focus the Prices link."
    s=resilient.Strategy(goal,set())
    a,b=item("Prices",0),item("Help",1)
    def state(n,active):
        return dict(paint=dict(stops=[a,b],focused=active),boundary=dict(token=n))
    frames=[state(0,None)]
    actions=[]
    def step(key):
        actions.append(key)
        frames.append(state(len(frames),[a,b,None][len(actions)-1]))
    condition=s.plan(None)
    assert s.traverse(None,frames,step,condition)
    assert actions==["key:Tab","key:Tab","key:Shift+Tab"]
    assert json.loads(condition["target"])["source"]["name"]=="Help"


@pytest.mark.parametrize("first,second,same,expected",[
    (False,True,True,False),(True,False,True,True),(None,True,True,True),(None,False,False,None)
])
def test_retry_only_uncertain_and_preserve_path(monkeypatch,first,second,same,expected):
    calls=[]
    def runner(_addr,_folder,_sid,spec,*_):
        calls.append(spec["_patience"])
        route=["key:Tab"] if same or len(calls)==1 else ["key:Shift+Tab"]
        return dict(route=route,steps=[{},{"label":"Tab"}],kind="focus-order",target="@main",
                    defect=first if len(calls)==1 else second,reached=True)
    def review(self,addr,raw):
        return dict(raw,review=dict(ms=0,reason="test",status="aligned",original_alert=raw["defect"] is True))
    monkeypatch.setattr(discovery,"run_agent",runner)
    monkeypatch.setattr(resilient.Strategy,"review",review)
    result=resilient.run_agent(None,None,"001",dict(goal="first Tab"),lambda:None,None)
    assert calls==([False,True] if first is None else [False])
    assert result["defect"] is expected


def test_settings_are_boolean():
    with pytest.raises(ValidationError):
        journey_api.Target(url="http://127.0.0.1:3000",resilient="false")


def test_role_label_after_key_cannot_trigger_a_click():
    strategy=resilient.Strategy("The first Tab should focus the Open menu button in the header.",set())
    assert strategy.keyboard and strategy.sequence==["Tab"] and strategy.open_name is None
    assert not resilient.Strategy("Open the menu, then press Tab once. Focus should reach the Support link.",set()).keyboard


def test_opening_a_selector_then_pressing_tab_is_a_two_step_request():
    goal="Open Select color, then press Tab once. Focus should move to the Bold Red option in the menu."
    strategy=resilient.Strategy(goal,set())
    rule=strategy.plan(None)
    assert not strategy.keyboard and strategy.open_name=="Select color"
    assert rule["kind"]=="focus" and rule["keys"]==["Tab"] and not rule["button"]
    assert resilient.requested_label(goal)==("bold red","option")


def test_unique_title_across_label_changes():
    goal="The second Shift+Tab should focus the Modern History book card."
    a=dict(name="1 · Modern History / 3 chapters",role="button")
    b=dict(name="Read Modern History",role="button")
    for item in [a,b]:
        assert resilient.label_candidate(goal,[item])==(item,"modern history")
    assert resilient.label_candidate(goal,[a,b])==(None,None)


@pytest.mark.parametrize("goal",["Then move to the next tab.","The current tab should stay selected.",
                                  "The first Tab should land on a visible button."])
def test_relative_description_does_not_match_a_label(goal):
    assert resilient.requested_label(goal) is None


def test_explicit_first_visit_prompt_never_selects_a_response():
    s=resilient.Strategy("On first visit, press Tab twice in the prompt. Escape should dismiss the prompt.",set())
    rule=s.plan(None)
    assert rule["keys"]==["Tab","Tab","Escape"] and not s.keyboard
    frame=dict(boundary={},modal=dict(count=0),controls=[dict(name="Accept")])
    assert s.initial([frame],rule)
    assert not s.prepare(None,[frame],pytest.fail,{},rule)
    frame["modal"]["count"]=1
    assert s.prepare(None,[frame],pytest.fail,{},rule)
    assert s.verify(None,['["button","Accept",1]',*s.expected],[],"collapsed","")=="operation"

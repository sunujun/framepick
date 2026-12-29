"""Exercise the split without model weights or any project-specific inputs."""
import json

import pytest
from pydantic import ValidationError

import discovery
import evidence
import journey_api
import vl_engine


def stop(name, position=0, role="link", area="MAIN"):
    return dict(name=name, position=position, role=role, area=area,
                front=True, hidden=False, blocked=False)


def exercise(goal, items):
    strategy = evidence.Strategy(goal, set())
    condition = strategy.plan(None)
    frames = [dict(paint=dict(stops=items))]
    def step(sig):
        frames.append(dict(paint=dict(focused=None),boundary=dict(token=len(frames)),sig=sig))
    ok = strategy.traverse(None, frames, step, condition)
    return strategy, condition, ok, [i["sig"] for i in frames[1:]]


@pytest.mark.parametrize("goal,expected", [
    ("The second Tab from page load should focus the Plans link.", ["key:Tab"] * 2),
    ("The third Shift+Tab from the end of the page should reach the Plans link.",
     ["key:Shift+Tab"] * 3),
])
def test_exact_count_is_independent_of_focus_result(goal,expected,monkeypatch):
    monkeypatch.setattr(vl_engine,"_post",lambda *_a,**_kw:pytest.fail("unneeded inference"))
    s,rule,ok,route = exercise(goal,[stop("Plans")])
    assert ok and route == expected
    steps = [{} for _ in range(len(route)+1)]
    assert s.verify(None,route,steps,rule["kind"],rule["target"])=="aligned"
    assert s.verify(None,route[1:],steps[1:],rule["kind"],rule["target"])=="operation"
    assert s.verify(None,route,steps,rule["kind"],"changed")=="target"


def test_directional_shift_from_ordinal_and_activation_are_not_interchangeable():
    assert evidence.key_plan("Shift+Tab from the second tab stop") == ["Tab","Tab","Shift+Tab"]
    strategy = evidence.Strategy("With the keyboard, focus Calendar and press ArrowRight",set())
    assert not strategy.keyboard


def test_role_and_area_remain_part_of_binding():
    items=[stop("Plans",1),stop("Plans",2,area="FOOTER")]
    _, rule, ok, _ = exercise("On page load, the second Tab should focus the Plans link in the footer.",items)
    assert ok and rule["kind"]=="focus-bound"
    binding=json.loads(rule["target"])
    assert binding["area"]=="FOOTER" and binding["role"]=="link"


def test_no_forced_match_when_the_requested_area_is_absent():
    _, _, ok, route = exercise("On page load, the second Tab should focus the Plans link in the footer.",[stop("Plans")])
    assert not ok and not route


def test_subject_audit_has_no_result_or_final_frame(monkeypatch):
    seen=[]
    def post(_addr, query,**_):
        seen.append(json.dumps(query))
        return {"choices":[{"message":{"content":'{"match":"target"}'}}]}
    monkeypatch.setattr(vl_engine,"_post",post)
    s=evidence.Strategy("Open the profile menu, then press Escape.",set())
    s.plan(None)
    s.opened=True
    assert not evidence.plain_menu(s.goal)
    s.expected=['["button","Menu",1]',"key:Escape"]
    for alert in (True,False):
        raw=dict(route=s.expected,steps=[{},{"focus":"Menu"},{"focus":"result-secret"}],
                 defect=alert,kind="collapsed",target="",reached=True)
        result=s.review(None,raw)
        assert result["defect"] is None and not result["reached"]
        assert result["review"]["original_alert"] is alert
    assert len(seen)==2 and seen[0]==seen[1] and "result-secret" not in seen[0]


def test_no_opened_surface_no_verified_escape(monkeypatch):
    s=evidence.Strategy("Open the menu, then press Escape.",set())
    s.plan(None)
    s.expected=['["button","Menu",1]',"key:Escape"]
    assert s.verify(None,s.expected,[{},{},{}],"collapsed","")=="uncertain"


def test_generated_test_uses_same_browser_observer(tmp_path):
    r=dict(kind="arrival",target="",recovery=True,proof={"mode":"hybrid"},reached=True,
           defect=True,route=['["button","Browse",1]','["link","Support",1]'])
    meta=discovery.generate(tmp_path,"001",dict(width=390,height=844),r)
    assert "'audit/evidence.mjs'" in (tmp_path/meta["file"]).read_text()


def test_counting_context_does_not_leak_and_lazy_endpoint_is_cached(monkeypatch):
    calls=[]
    endpoint=vl_engine.DeferredAddress(lambda:calls.append(1) or "address")
    assert not calls
    def fail(address,timeout):
        assert address=="address"
        raise OSError
    monkeypatch.setattr(vl_engine,"_Connection",fail)
    with vl_engine.count_requests() as outer:
        with vl_engine.count_requests() as nested:
            for _ in range(2):
                with pytest.raises(OSError):
                    vl_engine._post(endpoint,{})
        assert nested["calls"]==outer["calls"]==2
    assert calls==[1]
    with vl_engine.count_requests() as new:
        assert new["calls"]==0


def test_flag_is_strict():
    url="http://127.0.0.1:3400/"
    assert journey_api.Target(url=url).separate is True
    with pytest.raises(ValidationError):
        journey_api.Target(url=url,separate="false")


def test_positional_hint_before_named_link_is_not_a_label_shortcut():
    nav = dict(stop("Reports",0,area="NAV"),front=True,region=True,box=[5,12,120,40])
    hero = dict(stop("Reports for teams",1,area="HEADER Reports"),front=True,region=False,box=[5,160,200,210])
    deep = dict(stop("Reports",2),front=False,region=False,box=None)
    goal = "The second Tab should reach the Reports link directly below the navigation bar."
    candidates = evidence.narrow(goal,[nav,hero,deep])
    assert candidates == [hero]
    assert evidence.explicit_stop(goal,candidates) is hero
    assert evidence.explicit_stop("Focus the Reports link",[nav,hero]) is None


def test_duplicate_close_buttons_outside_the_viewport_must_not_win():
    strategy=evidence.Strategy("The close button should dismiss the dialog.",set())
    controls=[dict(name="×",role="button",order=i,total=3,onScreen=i==3) for i in range(1,4)]
    button=dict(finish="button")
    assert strategy.dismiss(dict(controls=controls),button,set()) == discovery.signature(controls[-1])
    controls[0]["onScreen"]=True
    assert strategy.dismiss(dict(controls=controls),button,set()) is None


def test_visible_but_unfocusable_is_not_an_authorized_click():
    strategy=evidence.Strategy("On page load the first Tab should focus the Profile link in the sidebar.",set())
    passive=dict(stop("Profile",-1,area="ASIDE"),passive=True,side=True)
    condition=strategy.plan(None)
    log=[]
    assert strategy.traverse(None,[dict(paint=dict(stops=[]),controls=[],passive=[passive])],log.append,condition)
    assert log==["key:Tab"] and json.loads(condition["target"])["passive"] is True


def test_a_guest_transition_does_not_count_as_opening_a_dialog():
    strategy=evidence.Strategy("As a guest, Escape should dismiss the preferences dialog.",set())
    before=dict(modal=dict(count=1),dialogs=0,expanded=0,layers=0,popovers=0,controls=[])
    button=dict(role="button",name="Preferences",order=1,total=1,onScreen=True,inner=False)
    after=dict(before,modal=dict(count=0),controls=[button])
    assert strategy.advance([before,after],set())==discovery.signature(button)
    assert strategy.advance([before,after],{discovery.signature(button)}) is None
    assert strategy.can_probe([before,after],{"keys":["Escape"]}) is False

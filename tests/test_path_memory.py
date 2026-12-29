"""Holdout-independent tests for recovery, first-attempt storage, and paired scoring."""
import hashlib
from io import BytesIO
from types import SimpleNamespace

from PIL import Image
import pytest

import discovery
import path_memory as m
from evaluation import trace_benchmark as bench, verify_split as audit


def item(name,role="button",**attrs):
    return dict(name=name,role=role,area="HEADER",onScreen=True,total=1,order=1,**attrs)


def frame(*controls):
    return dict(controls=list(controls),boundary={"busy":False},paint={"stops":list(controls)})


def decide(goal, status, controls, clicks=(), verdict=None, keyboard=False):
    state=SimpleNamespace(keyboard=keyboard,initial_panel=False,retryable=False,sequence=["Tab"])
    first=dict(defect=verdict,review=dict(status=status))
    events=[dict(action=discovery.signature(c),opened=opened,delta=delta,busy=False,appeared=0,
                 moved=False) for c,opened,delta in clicks]
    return m.diagnose(goal,state,first,[frame(*controls)],events)


@pytest.mark.parametrize("verdict",[True,False])
def test_never_overturn_completed_result(verdict):
    assert decide("Press Escape","aligned",[],verdict=verdict) is None


def test_load_is_different_from_misidentification():
    assert decide("Press Escape","incomplete",[]).mode=="loading"
    a,b=item("Reports"),item("Activity")
    plan=decide("Open Reports, then press Escape.","target",[a,b],[(b,False,0)])
    assert plan.mode=="rebind" and plan.opener==discovery.signature(a)
    assert m.named_launcher("Open Reports then click Activity",[a,b])==a
    strategy=m.RecoveryStrategy("Open Reports, then press Escape.",plan,"target")
    assert strategy.openers(None,[b],set())==[]
    assert strategy.direct([],set())=="none"


def test_preserve_opener_when_only_final_action_failed():
    a=item("Reports")
    request="Open Reports and close the dialog with its close button."
    retry=decide(request,"operation",[a],[(a,True,21)])
    assert retry.mode=="dismiss" and not retry.avoid
    strategy=m.RecoveryStrategy(request,retry,"operation")
    strategy.new=[item("Close"),item("Dismiss")]
    assert strategy.dismiss({},{"finish":"button"},set()) is None
    strategy.new.pop()
    assert strategy.dismiss({},{"finish":"button"},set())==discovery.signature(item("Close"))


def test_only_unresponsive_branches_are_excluded():
    a,b=item("Actions"),item("Archive")
    plan=decide("Open preferences","incomplete",[a,b],[(a,False,.4)])
    assert plan.mode=="branch" and plan.avoid==(discovery.signature(a),)
    assert decide("Open preferences","incomplete",[a,b],[(a,False,23)]) is None
    assert decide("Open settings or account","target",[a,b]) is None


def test_keyboard_destination_is_bound_before_any_movement():
    goal="Press Tab. Focus should move to the Reports button."
    a,b=item("Reports"),item("Reports","link")
    assert m.stop_choice(goal,frame(b)) is None
    assert m.stop_choice(goal,frame(a,b))==a
    assert m.stop_choice(goal,frame(a,a)) is None
    plan=decide(goal,"uncertain",[a,b],keyboard=True)
    s=m.RecoveryStrategy(goal,plan,"uncertain")
    actions=[]
    rule={}
    assert not s.traverse(None,[frame(b)],actions.append,rule)
    assert not actions
    assert s.traverse(None,[frame(a,b)],actions.append,rule)
    assert actions==["key:Tab"] and rule["kind"]=="focus-bound"


def test_settle_does_not_accept_a_different_route(tmp_path,monkeypatch):
    calls=[]
    def fake(addr,path,sid,spec,*args):
        calls.append(spec["_patience"])
        capture=tmp_path/"001-0.jpg"
        capture.write_bytes(b"b" if len(calls)==2 else b"a")
        if spec.get("_observe"):
            spec["_observe"](frame(item("Archive")),capture.read_bytes())
        return dict(route=["key:Tab"] if len(calls)==1 else ["key:Shift+Tab"],
            steps=[dict(label="Start",image=capture.name,sha256=hashlib.sha256(capture.read_bytes()).hexdigest())],
            kind="focus",ms=1,target="Archive",defect=None if len(calls)==1 else True,reached=True)
    monkeypatch.setattr(discovery,"run_agent",fake)
    monkeypatch.setattr(m.resilient.Strategy,"review",lambda self,addr,d:
                        dict(d,review=dict(reason="check",status="aligned",ms=0)))
    result=m.run_agent(None,tmp_path,"001",{"goal":"Focus Archive"},lambda:None,None)
    assert calls==[False,True] and result["defect"] is None and not result["reached"]
    assert (tmp_path/"001-first-0.jpg").read_bytes()==b"a"


def test_frame_delta_is_independent_of_final_verdict():
    def grid(color):
        data=BytesIO()
        Image.new("RGB",(130,130),color).save(data,"JPEG")
        return m.thumbnail(data.getvalue())
    a,b=grid("black"),grid("white")
    assert m.changed_percent(a,b)==100 and m.changed_percent(a,a)==0


def test_success_needs_both_the_correct_route_and_the_right_label():
    def case(retry,verdict,reached):
        return {"truth":False,"agent":dict(retries=[{}] if retry else [],defect=verdict,reached=reached)}
    rows=[case(True,None,False),case(True,False,True),case(False,False,True),
          case(True,True,True),case(False,None,False),case(True,None,False)]
    counts=bench.recovery_counts(rows,"agent")
    assert counts==dict(recovery_successes=1,recovery_wrong=1,first_unresolved=5,
                        recovery_rate=25,recovery_yield=20,retry_coverage=80)
    assert bench.recovery_counts([case(False,None,False)],"agent")["recovery_rate"] is None
    assert bench.FILES==audit.TRACE_FILES


def test_attempt_audit_catches_modified_frame(tmp_path):
    name="001-first-0.jpg"
    path=tmp_path/name
    path.write_bytes(b"first")
    attempt=dict(mode="focus",initial_ms=30,labels=[],transitions=[],
                 steps=[dict(image=name,sha256=hashlib.sha256(b"first").hexdigest())])
    row=dict(id="001",agent=dict(memory=True,ms=50,retries=[attempt]))
    audit.check_history(tmp_path,row)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError,match="capture"):
        audit.check_history(tmp_path,row)


@pytest.mark.parametrize("phrase,n",[
    ("Tab four times",4),("Press Tab five times and stop",5),("press Tab six times",6),
    ("Tab 키를 네 번",4),("Tab을 다섯 번",5),("Tab 4 times",4),
])
def test_quantity_expansion(phrase,n):
    goal=m.normalize_counts(phrase)
    assert m.resilient.key_sequence(goal)==["Tab"]*n


def test_written_count_never_rewrites_a_label_or_truncates_to_six():
    assert m.normalize_counts("Open Six Times")== "Open Six Times"
    assert m.resilient.key_sequence(m.normalize_counts("Press Tab seven times"))==[]


def test_name_extraction_is_independent_of_the_observation():
    assert m.requested_focus("Press Tab. The Library link should have focus.")["name"]=="Library"
    assert m.requested_focus("Press Tab. Focus should move to the Saved Items button.")["role"]=="button"
    assert m.requested_focus("The first Tab should reveal the visible skip link Hauptinhalt.")["visible"]
    assert m.requested_focus("Press Tab. Focus should reach the next link.") is None
    assert m.requested_focus("Press Tab. Focus should move to the Books or Games button.") is None
    assert m.requested_focus("From the Help button, Shift+Tab should land on the Books link.") is None


def test_missing_destination_guard():
    contract=dict(role="button",name="Today",visible=True)
    target=item("Today",front=True)
    assert not m.can_recheck(contract,frame())
    assert not m.can_recheck(contract,frame(target,target))
    assert not m.can_recheck(contract,frame(item("Today details",front=True)))
    assert m.can_recheck(contract,frame(item("News",front=True)))


def test_escape_on_visit_never_authorizes_a_consent_click():
    goal="On arrival, Escape should dismiss the consent notice."
    strategy=m.FirstPass(goal,set())
    assert strategy.banner
    start=frame(item("Accept",front=True))
    start["modal"]={"count":0}
    assert strategy.initial([start],{})
    assert not strategy.prepare(None,[start],None,{}, {})
    plan=m.diagnose(goal,strategy,dict(defect=None,review=dict(status="incomplete")),[start],[])
    s=m.RecoveryStrategy(goal,plan,"incomplete")
    rule=s.plan(None)
    assert rule["keys"]==["Escape"] and not rule["button"]
    assert not s.prepare(None,[start],None,{},rule)

import pytest
import recovery
import discovery

@pytest.mark.parametrize("text,pure",[
    ("Tab from the close button in the enlarged photo should reach the next image.",False),
    ("Escape should restore keyboard focus to the menu button.",False),
    ("From the start of the page, tab to the first menu link.",True),
    ("When tabbing forward past the menu opener, focus should skip the hidden panel.",True),
    ("키보드만 사용해서 첫 번째 버튼으로 이동합니다.",True),
])
def test_keyboard_mode(text,pure):
    assert recovery.keyboard_only(text) is pure

def test_retry_does_not_consider_pass_or_fail(monkeypatch,tmp_path):
    seen=[]
    def run(addr,folder,sid,spec,*rest):
        strategy=spec['_strategy']
        seen.append(strategy.excluded)
        sig='["button","Wrong",1]' if len(seen)==1 else '["button","Right",1]'
        return dict(route=[sig,'key:Escape'],stable=[None,None],reached=True,defect=len(seen)==1,
                    steps=[dict(label=l) for l in ('start','Menu','Escape')],ms=1,reason='test')
    monkeypatch.setattr(discovery,"run_agent",run)
    monkeypatch.setattr(recovery.route_review,"decide",lambda *a:("target","대상") if len(seen)==1 else ("aligned","확인"))
    r=recovery.run_agent('mock',tmp_path,'001',dict(goal='Escape closes menu'),lambda:None,lambda *_:None)
    assert len(seen)==2 and seen[1]=={('["button","Wrong",1]',)}
    assert r['defect'] is False and r['reached'] and len(r['retries'])==1
    assert r['review']['status']=='aligned'

def test_keyboard_control_is_not_click_instruction():
    s=recovery.Strategy("Tab from the close button in the modal should wrap to the first item.",set())
    rule=s.plan(None)
    assert rule['keys']==['Tab'] and not rule['button'] and rule['kind']=='wrap-forward'

def test_keyboard_first_key_never_seeks_past_the_failure(monkeypatch):
    destination=dict(name='Docs',role='link',position=1)
    monkeypatch.setattr(recovery,'pick_stop',lambda *_:destination)
    strategy=recovery.Strategy("First Tab from page load should focus Docs",set())
    frames=[dict(paint=dict(stops=[destination]))]
    def step(key):
        frames.append(dict(key=key,paint=dict(focused=dict(name='Wrong',role='link',position=0))))
    condition={}
    assert strategy.traverse('mock',frames,step,condition)
    assert len(frames)==2 and frames[-1]['key']=='key:Tab'
    assert condition==dict(kind='focus',target='Docs')


def test_keyboard_gate_hides_actual_last_focus_and_rejects_click(monkeypatch):
    strategy=recovery.Strategy("Tabbing from the top of the page should reach the primary link.",set())
    strategy.stop=dict(role='link',name='Primary',position=1)
    raw=dict(reached=True,route=['key:Tab'],steps=[dict(focus=''),dict(focus='DO-NOT-SHARE')],
             defect=True,reason='DO-NOT-SHARE',ms=5)
    calls=[]
    def post(addr,q,timeout):
        calls.append(q)
        assert 'DO-NOT-SHARE' not in str(q)
        return {'choices':[{'message':{'content':'{"match":"aligned"}'}}]}
    monkeypatch.setattr(recovery.vl_engine,'_post',post)
    assert strategy.audit_keys('mock',raw)['defect']
    assert strategy.audit_keys('mock',dict(raw,route=['["link","Primary",1]']))['defect'] is None
    assert len(calls)==1


def test_cannot_replace_destination_with_toggle():
    strategy=recovery.Strategy('Follow a link to the fees section',set())
    menu=dict(role='button',name='Menu',order=1,onScreen=True)
    assert strategy.destination(None,dict(controls=[menu]),set())=='none'


def test_keyboard_replay_and_typing_constraints(tmp_path):
    from journey_api import Target
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        Target(url='http://localhost:3100/',recovery='false')
    assert Target(url='http://localhost:3100/').recovery is True
    raw=dict(recovery=True,kind='focus-path',route=['key:Tab'],target='Main',reached=True,defect=True)
    meta=discovery.generate(tmp_path,'001',dict(width=390,height=844),raw)
    assert "'audit/recovery.mjs'" in (tmp_path/meta['file']).read_text()
    with pytest.raises(ValueError):
        discovery.generate(tmp_path,'001',dict(width=390,height=844),dict(raw,route=['key:Enter']))

@pytest.mark.parametrize('goal,n',[
    ("2nd Tab should land in the navigation",2),("The first keyboard focus is a shortcut",1),
    ("Press Tab twice",2),("첫 번째 탭은 본문 바로가기",1),("Tab 키를 세 번 누르면",3),
    ("The first paragraph on the page",None),("Seventh Tab",None),
])
def test_positions_are_bounded(goal,n):
    assert recovery.ordinal(goal)==n


def test_ordinal_shortcut_probe_does_not_seek_a_success():
    s=recovery.Strategy("From the top of the page the first Tab should reveal a shortcut to the main content.",set())
    actions=[]
    condition={}
    assert s.traverse('mock',[dict(paint={'stops':[]})],actions.append,condition)
    assert actions==['key:Tab'] and condition==dict(kind="focus-order",target="@main")
    raw=dict(condition,reached=True,route=['key:Tab','key:Tab'],steps=[{}, {}, {}],defect=False)
    result=s.audit_keys("mock",raw)
    assert result['defect'] is None and result['review']['status']=='operation'

def test_forward_setup_and_reverse_key_are_distinct():
    goal="Shift+Tab from the third tab stop should focus the preceding link."
    assert recovery.directional_keys(goal,recovery.ordinal(goal))==["Tab"]*3+["Shift+Tab"]
    assert recovery.directional_keys("Tabbing backwards from the bottom of the page",None)==["Shift+Tab"]


def test_ambiguous_named_stop_does_not_force_a_target():
    duplicate=[dict(name="Pricing",role="link",position=i) for i in range(2)]
    assert recovery.named_stop('Focus Pricing',duplicate) is None

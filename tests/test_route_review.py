import json
import pytest
import discovery
import vl_engine
import journey_api


def observation(last='key:Escape', defect=True):
    return dict(reached=True,defect=defect,ms=15,kind='collapsed',target='',
                route=['["button","Menu",1]',last],reason='SECRET',
                steps=[dict(focus='',dialogs=0,image='SECRET'),
                       dict(focus='Menu',dialogs=0,expanded=1,scope='Navigation',image='002.jpg'),
                       dict(focus='SECRET',dialogs=1,image='003.jpg',label='SECRET')])


def install(monkeypatch, vote):
    queries=[]
    monkeypatch.setattr(discovery,'run_agent',lambda *_:observation())
    def post(addr,query,timeout):
        queries.append(query)
        return dict(choices=[dict(message=dict(content=json.dumps({'match':vote})))])
    monkeypatch.setattr(vl_engine,'_post',post)
    return queries


def test_no_regression_if_navigation_replaced_with_keyboard(monkeypatch,tmp_path):
    install(monkeypatch,'aligned')
    spec=dict(goal='The menu should close when a visitor chooses the section about clothing.',width=390,height=844)
    run=dict(id='20261228-042857-faed2123',discovery=True,title='Goal',total=6)
    (tmp_path/'journeys'/'20261228-042857-faed2123').mkdir(parents=True)
    from contextlib import contextmanager
    @contextmanager
    def session(*_):
        yield 'mock',1,lambda:None
    monkeypatch.setattr(journey_api.qa_review,'session',session)
    monkeypatch.setattr(discovery,'replay',lambda *_:dict(status='red',ms=1))
    journey_api._run(tmp_path,{**spec,'url':'http://localhost:3000/'},run)
    assert run['status']=='complete'
    row=run['cases'][0]
    assert row['regression'] is None and row['agent']['defect'] is None
    assert not list(tmp_path.rglob('*regression.mjs'))


@pytest.mark.parametrize('goal,last',[
 ('홈 링크를 선택하면 메뉴가 닫혀야 합니다.','key:Escape'),
 ('Choosing a destination should dismiss the drawer.','key:Escape'),
 ('The dismiss button should close the window.','key:Escape'),
 ('Escape should close the drawer.', '["button","Close",1]'),
 ('Shift+Tab should wrap to the last field.', 'key:Tab'),
 ('첫 항목에서 Shift+Tab을 누르면 마지막 버튼으로 포커스가 이동해야 합니다.', 'key:Tab'),
])
def test_wrong_operation_vetoes_even_an_affirmative_model(monkeypatch,goal,last):
    import route_review
    install(monkeypatch,'aligned')
    r=route_review.review('mock',goal,observation(last))
    assert r['review']['status']=='operation' and r['defect'] is None and not r['reached']


def test_blind_review_has_identical_input_for_success_and_failure(monkeypatch):
    import route_review
    queries=install(monkeypatch,'aligned')
    for defect in (True,False):
        r=route_review.review('mock','Escape should close the menu.',observation(defect=defect))
        assert r['defect'] is defect and r['review']['status']=='aligned'
    assert len(queries)==2 and queries[0]==queries[1]
    assert 'SECRET' not in json.dumps(queries)
    assert 'Menu' in json.dumps(queries) and len(queries[0]['messages'])==1


@pytest.mark.parametrize('vote',['target','uncertain','malformed'])
def test_wrong_feature_and_bad_response_abstain(monkeypatch,vote,tmp_path):
    import route_review
    install(monkeypatch,vote)
    row=route_review.review('mock','Escape closes the search box',observation())
    assert row['defect'] is None and row['reached'] is False
    assert discovery.generate(tmp_path,'001',{},row) is None


def test_malformed_trace_fails_closed(monkeypatch):
    import route_review
    queries=install(monkeypatch,'aligned')
    row=route_review.review('mock','Escape closes menu',{**observation(),'steps':[]})
    assert row['review']['status']=='uncertain' and not queries


def test_editor_must_be_focused_before_the_event(monkeypatch):
    import route_review
    install(monkeypatch,"aligned")
    source=observation("key:Tab")
    source["steps"][-2]["editing"]=False
    goal="From the document editor, Tab should move to the next control"
    result=route_review.review("mock",goal,source)
    assert result["review"]["status"]=="target" and result["review"]["original_alert"]
    source["steps"][-2]["editing"]=True
    assert route_review.review("mock",goal,source)["defect"] is True


def test_held_alert_and_wrong_replay_remain_in_denominators():
    from evaluation.route_benchmark import summarize
    test=dict(verified=False,before=dict(status="red",ms=9),after=dict(status="green",ms=5),
              source=dict(status="red"))
    before=dict(raw=True,reached=False,defect=None,ms=20)
    after=dict(raw=None,reached=False,defect=None,ms=30,
               review=dict(status="target",reason="held",ms=10,original_alert=True))
    rows=[dict(truth=truth,previous=before,agent=after,previous_regression=test,previous_generation_ms=1)
          for truth in (True,False)]
    a=summarize(rows,"previous",10)
    b=summarize(rows,"agent",10)
    assert a["fpr"]==100 and a["recall"]==0 and a["reproduction_rate"]==0
    assert a["end_to_end_ms"]==80 and b["end_to_end_ms"]==70
    assert b["reproduction_rate"] is None and b["suppressed"]==2 and b["rejected"]==2
    assert b["fn"]==1 and b["review_ms"]==20 and b["fpr"]==0


def test_implicit_navigation_is_extracted_without_seeing_agent_choice(monkeypatch):
    import route_review
    seen=[]
    def vote(addr,query,timeout):
        seen.append(query)
        key=query['response_format']['json_schema']['schema']['required'][0]
        choice="destination" if key=="requirement" else "aligned"
        return {"choices":[{"message":{"content":json.dumps({key:choice})}}]}
    monkeypatch.setattr(vl_engine,"_post",vote)
    goal="After arriving at the delivery information page the drawer should be gone."
    denied=route_review.review("mock",goal,observation())
    assert not denied["reached"] and denied["review"]["status"]=="operation"
    assert "Menu" not in json.dumps(seen[0]) and "events" not in json.dumps(seen[0])
    allowed=route_review.review("mock",goal,observation('["link","Shipping",1]'))
    assert allowed['review']['status']=='aligned'
    assert seen[0]==seen[1] and len(seen)==3


def test_distinguish_alternative_tabs_without_telling_model_the_chosen_one(monkeypatch):
    import route_review
    prompts=[]
    def respond(addr,query,timeout):
        key=query["response_format"]["json_schema"]["schema"]["required"][0]
        if key=="candidate":
            prompts.append(query)
        return {"choices":[{"message":{"content":json.dumps({key:dict(
            candidate="2",requirement="other",match="aligned")[key]})}}]}
    monkeypatch.setattr(vl_engine,"_post",respond)
    row=observation('["tab","Design",1]')
    row["steps"][-2]["peers"]=["Design","Storage","Volume"]
    judged=route_review.review("mock","The disk usage category should list the available drives.",row)
    assert judged["review"]["status"]=="target"
    row["route"][-1]='["tab","Storage",1]'
    assert route_review.review("mock","The disk usage category should list the available drives.",row)["reached"]
    assert prompts[0]==prompts[1]

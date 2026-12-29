import json
import pytest
import journeys as j

def test_no_label_in_prompt():
    r=j.action_prompt('Go to settings','Open menu',[],dict(controls=[dict(name='Show more',role='button',selector='secret')],truth='secret',version='secret',url='secret',focus='button'))
    assert 'Show more' in json.dumps(r)
    assert 'secret' not in json.dumps(r)

def test_unreached_does_not_become_tn_and_an_alert_still_costs():
    rows=[dict(truth=y,agent=dict(reached=r,defect=p,ms=10)) for y,r,p in [
        (True,True,True),(False,False,None),(True,False,True),(False,True,False),(False,True,True)]]
    res=j.summarize(rows,'agent',load_ms=5)
    assert res['tp']==1 and res['fn']==1 and res['recall']==50
    assert res['tn']==1 and res['fp']==1 and res['unresolved']==2
    assert res['fpr']==33.33 and res['evaluated_fpr']==50 and res['total_ms']==55

def test_path_order_is_strict():
    assert j.match(['click:menu:0','key:Escape'],['click:menu:0','key:Escape'])
    assert not j.match(['click:menu:0','key:Escape'],['click:menu:0'])
    assert not j.match([],[])

def test_route_uses_strict_enum():
    for content in ('{"control":"JS"}','{"control":"1","code":"evil"}'):
        with pytest.raises(ValueError):
            j.choose({"choices":[{"message":{"content":content}}]},["1","none"])

import pytest
from evaluation.discovery_benchmark import summarize, scored

def test_discovery_does_not_turn_misses_into_passes():
    cases=[]
    for y, path, alert in [(True,1,True),(True,0,True),(False,0,True),(False,0,False),
                           (False,1,False),(False,1,None),(False,1,True)]:
        raw=dict(route=['x' if path else 'y'],reached=True,ms=100,defect=alert,reason='reason')
        cases.append(dict(truth=y,agent=scored(raw,['x'])))
    m=summarize(cases,'agent',500)
    assert (m['tp'],m['fn'],m['fp'],m['off_route_fp'])==(1,1,2,1)
    assert m['evaluated_fpr']==50 and m['recall']==50 and m['fpr']==40
    assert m['total_ms']==1200 and m['unresolved']==4 and m['coverage']==57.14


def test_identical_partial_route_does_not_mean_finished():
    m=scored(dict(route=['first'],reached=False,ms=10,defect=None,reason='missing'),['first'])
    assert not m['reached'] and m['defect'] is None

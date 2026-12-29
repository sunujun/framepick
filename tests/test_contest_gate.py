"""Multi-way ranking and field edits, independent of the benchmark."""
from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pytest

import contest_state as state
import contest_gate as gate
import review_contest as policy
import review_locality
import model_metrics
from test_motion_gate import example, recorded
from test_review_pixel import screen, vote
from test_review_locality import tile


def observation(kind):
    r=recorded(kind)
    r.update(scene_kind=kind,scene_stay=r["motion_stay"],vicinity_box=None,
             outside_change=r["change_ratio"],vicinity_change=None,local_stay=None,
             input_box=None,field_change=None,field_stay=None)
    return r


def test_close_compares_other_three_when_search_used_to_win(monkeypatch):
    dist=dict(search=.71,modal=.02,banner=.24,page=.03)
    monkeypatch.setattr(gate,"predict",lambda *_:dist)
    row=example(state_choice="search",search_state="active",modal_active=True)
    closed=policy.adjust(deepcopy(row),observation("close"))
    assert closed["candidate_scores"]==dist and closed["close_guard"]
    assert closed["gate_override"] and closed["gate_candidate"]=="banner" and closed["is_banner"]
    assert closed["search_state"]!="active"
    assert gate.decide(example(),observation("close"))[0]=="banner"
    assert gate.decide(example(),observation("open"))[0]=="search"
    for update in (dict(retry_status="changed"),dict(review_error="bad"),dict(error="bad")):
        fixed=policy.adjust(dict(row,**update),observation("close"))
        assert not fixed["gate_override"] and not fixed["close_guard"]


def test_unsupported_search_does_not_displace_viable_banner(monkeypatch):
    row=example(search_signal="none",region_kind="banner",element_role="background")
    dist=dict(search=.51,modal=.01,banner=.40,page=.08)
    monkeypatch.setattr(gate,"predict",lambda *_:dist)
    r=policy.adjust(row,observation("stay"))
    assert r["gate_candidate"]=="banner" and r["is_banner"]


def test_input_excludes_surrounding_motion_and_panels():
    field=dict(field=(.8,[.25,.05,.5,.13]),search=(.95,[0.,0.,1.,.45]))
    empty=dict(field=(.1,None),search=(.96,[0.,0.,1.,.45]))
    assert state.bounds([empty,empty]) is None
    props=(empty,field)
    assert state.bounds(props)==state.bounds(props[::-1])
    x,_=state.input_features(tile(),tile(),props)
    y,outer=state.input_features(tile(),tile(182),props)
    z,inner=state.input_features(tile(),tile(20),props)
    assert np.array_equal(x,y) and not np.array_equal(x,z)
    assert outer["field_change"]==0 and inner["field_change"]>0


@pytest.mark.parametrize("before",[None,screen(size=(739,416))])
def test_no_previous_or_mismatch_skips_ranking(before,monkeypatch):
    detector=Mock(side_effect=AssertionError)
    monkeypatch.setattr(state.prior,"locate",detector)
    im=screen()
    obs=policy.observe(im,lambda:before)
    assert set(obs)==set(policy.OBSERVED)
    assert obs["change_status"]==("missing" if before is None else "mismatch")
    row=example()
    result=policy.adjust(deepcopy(row),obs)
    baseline=review_locality.adjust(row,{k:obs[k] for k in review_locality.OBSERVED})
    assert all(result[k]==v for k,v in baseline.items())
    assert not result["close_guard"] and result["candidate_scores"] is None
    detector.assert_not_called()


def test_report_recomputes_rank_and_rejects_fabricated_score():
    im=screen()
    first=policy.primary(im,vote,ocr=False)
    first.update(policy.observe(im,lambda:im))
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    policy.validate(row,model_metrics.CATEGORIES)
    assert set(row["candidate_scores"])==set(gate.STATES)
    assert sum(row["candidate_scores"].values())==pytest.approx(1)
    for bad in (dict(candidate_scores=dict.fromkeys(gate.STATES,.25)),dict(field_change=True),
                dict(close_guard=not row["close_guard"]),dict(input_box=[.7,0,.4,.1]),
                dict(field_stay=float("nan"))):
        with pytest.raises(ValueError):
            policy.validate(dict(row,**bad),model_metrics.CATEGORIES)

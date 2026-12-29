"""Candidate pruning must preserve a fallback, successful retries and missing-pair behavior."""
from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pytest

import contest_gate
import review_contest
import review_veto as policy
import veto_gate as gate
import model_metrics
from test_motion_gate import example
from test_contest_gate import observation
from test_review_pixel import screen, vote


def obs(kind="stay",result=.9):
    return dict(observation(kind),result_score=result)


def probabilities(monkeypatch,blocked):
    heads=gate.load()[0]["heads"]
    forced={id(v):float(k in blocked) for k,v in heads.items()}
    monkeypatch.setattr(gate,"probability",lambda x,head:forced[id(head)])


def test_screen_conditioned_veto_and_all_excluded_abstention(monkeypatch):
    row=example(state_choice="search",search_state="active",modal_active=True)
    monkeypatch.setattr(contest_gate,"predict",lambda *_:dict(search=.8,modal=.01,banner=.08,page=.11))
    probabilities(monkeypatch,{"search","banner"})
    r=policy.adjust(deepcopy(row),obs("close"))
    assert r["close_guard"] and r["surface_after_gate"]=="page" and r["gate_override"]
    probabilities(monkeypatch,set(gate.STATES))
    r=policy.adjust(deepcopy(row),obs("close"))
    assert not r["excluded"] and r["surface_after_gate"]=="search"
    assert not r["close_guard"]


def test_active_only_tie_uses_panel_task(monkeypatch):
    probabilities(monkeypatch,{"banner","page"})
    monkeypatch.setattr(gate,"active",lambda x,m:dict(modal=.01,results=.96,query=.03))
    row=example(state_choice="modal",modal_active=True)
    r=policy.adjust(row,obs())
    assert r["surface_after_gate"]=="search" and r["search_task"]=="results"
    assert r["predicted"]=="목록"
    assert sum(r["candidate_scores"].values())==pytest.approx(1)


@pytest.mark.parametrize("update",[dict(retry_status="changed"),dict(review_error="bad"),dict(error="bad")])
def test_lock(monkeypatch,update):
    probabilities(monkeypatch,{"search","modal"})
    r=policy.adjust(example(**update),obs())
    assert not r["gate_override"] and not r["excluded"]


@pytest.mark.parametrize("before",[None,screen(size=(739,416))])
def test_invalid_pairs_use_original_fallback(before,monkeypatch):
    detector=Mock(side_effect=AssertionError)
    monkeypatch.setattr(gate,"layout",detector)
    ob=policy.observe(screen(),lambda:before)
    r=example()
    out=policy.adjust(deepcopy(r),ob)
    old=review_contest.adjust(r,{k:ob[k] for k in review_contest.OBSERVED})
    assert all(out[k]==v for k,v in old.items())
    assert out["result_score"] is None and out["exclusion_scores"] is None and out["excluded"]==[]
    detector.assert_not_called()


def test_layout_handles_off_center_boxes():
    for box in [None,[0.,0.,.05,.05],[.85,.92,.15,.06]]:
        values=gate.layout(screen(),box)
        assert len(values)==gate.load()[0]["forest"]["size"] and np.isfinite(values).all()


def test_exclusions_are_reproducible_and_checked():
    im=screen()
    first=policy.primary(im,vote,ocr=False)
    first.update(policy.observe(im,lambda:im))
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    policy.validate(row,model_metrics.CATEGORIES)
    for bad in (dict(exclusion_scores=dict.fromkeys(gate.STATES,.25)),dict(excluded=["unknown"]),
                dict(result_score=float("nan")),dict(result_score=True),dict(close_guard=not row["close_guard"])):
        with pytest.raises(ValueError):
            policy.validate(dict(row,**bad),model_metrics.CATEGORIES)

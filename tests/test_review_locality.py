"""Check the boundary between full-frame, regional and final search decisions."""
from copy import deepcopy
from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image, ImageDraw

import locality_gate as gate
import locality_state as state
import model_metrics
import motion_gate
import review_locality as policy
import review_motion
from test_motion_gate import example, recorded
from test_review_pixel import screen, vote


def test_stay_nominates_search_against_a_stronger_page_but_needs_support(monkeypatch):
    obs = recorded("stay") | dict(scene_kind="stay", scene_stay=1.,
          vicinity_box=None, vicinity_change=None, outside_change=.24, local_stay=None)
    row = example()
    assert motion_gate.decide(row,obs)[0]=="page"
    assert gate.decide(row,obs)[0]=="search"
    assert gate.decide(dict(row,retry_status="changed"),obs)==("page",None,False)
    monkeypatch.setattr(gate,"score",lambda *_:.99)
    changed=policy.adjust(deepcopy(row),obs)
    assert changed["gate_override"] and changed["opened_by_change"]
    for updates in (dict(review_error="failed"),dict(retry_status="changed"),
                    dict(region_kind="banner",element_role="background",search_signal="none")):
        final=policy.adjust(dict(row,**updates),obs)
        assert not final["gate_override"] and final["search_state"]!="active"


def tile(y=None):
    image=Image.new("RGB",(320,200),"white")
    if y is not None:
        ImageDraw.Draw(image).rectangle((91,y,220,y+9),fill="black")
    f=BytesIO()
    image.save(f,format="PNG")
    return f.getvalue()


def test_pixels_outside_region_do_not_affect_local_features():
    p=dict(field=(.81,[.2,.10,.6,.06]),search=(0.,None))
    q=dict(field=(0.,None),search=(0.,None))
    assert state.region(p,q)==state.region(q,p)
    before=tile()
    _,x0,z0,_=state.features(before,before,(p,q))
    _,x,z,out=state.features(before,tile(180),(p,q))
    _,_,inside,info=state.features(before,tile(20),(p,q))
    assert np.array_equal(z0,z) and not np.array_equal(x0,x)
    assert out["outside_change"]>0 and out["vicinity_change"]==0
    assert info["outside_change"]==0 and info["vicinity_change"]>0
    assert not np.array_equal(z0,inside)


@pytest.mark.parametrize("prior,status",[(None,"missing"),(screen(size=(733,512)),"mismatch")])
def test_missing_and_different_viewports_retain_old_behavior(prior,status,monkeypatch):
    detector=Mock(side_effect=AssertionError)
    monkeypatch.setattr(state,"locate",detector)
    obs=policy.observe(screen(),lambda:prior)
    assert obs["change_status"]==status and obs["scene_kind"]=="unknown"
    assert all(obs[k] is None for k in state.EXTRA if k!="scene_kind")
    row=example()
    current=policy.adjust(deepcopy(row),obs)
    prior=review_motion.adjust(row,{k:obs[k] for k in review_motion.OBSERVED})
    assert {k:v for k,v in current.items() if k not in state.EXTRA}==prior
    detector.assert_not_called()


@pytest.mark.parametrize("region",[None,(10,10,270,40)])
def test_score_accounting_replay_uses_the_same_projection(monkeypatch,region):
    monkeypatch.setattr(state,"region",lambda *_:region)
    im=screen()
    earlier=screen(lens=False,close=False)
    obs=policy.observe(im,lambda:earlier)
    assert set(obs)==set(policy.OBSERVED)
    assert (obs["vicinity_box"] is not None)==bool(region)
    if not region:
        assert obs["scene_kind"]==obs["motion_kind"] and obs["scene_stay"]==obs["motion_stay"]
    first=policy.primary(im,vote,ocr=False)
    first.update(obs)
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    policy.validate(row,model_metrics.CATEGORIES)
    for change in (dict(scene_stay=1.),dict(local_stay=-.01),dict(vicinity_box=[.1,.3,.95,.05]),
                   dict(outside_change=float('nan')),dict(scene_kind="bad"),dict(vicinity_change=True)):
        with pytest.raises(ValueError):
            policy.validate(dict(row,**change),model_metrics.CATEGORIES)

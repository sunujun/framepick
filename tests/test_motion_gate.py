"""Policy invariants for paired evidence, including cases not chosen for review."""
from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pytest

import motion_state as event
import motion_gate as gate
import review_motion as policy
import review_transition as original
from test_review_transition import initial
from test_review_pixel import screen


def recorded(kind):
    p = [float(name == kind) for name in event.KINDS]
    return dict(event.describe(p), change_status="paired", change_ratio=.24, open_score=.32, change_ms=5.)


def example(**kw):
    args = dict(overlay4="none", overlay8="none", joint_search=.42, joint_modal=.02, joint_banner=.04)
    return initial(**(args | kw))


def test_motion_features_have_order_and_preserve_old_measurements():
    a = screen(lens=False,field=False,close=False)
    b = screen(shade=True)
    _, direct = event.features(a,b)
    _, reverse = event.features(b,a)
    assert np.isfinite(direct).all() and not np.array_equal(direct,reverse)
    prev = Mock(return_value=a)
    obs = policy.observe(b,prev)
    prev.assert_called_once_with()
    first = original.observe(b,lambda:a)
    for k in ("change_ratio","open_score","change_status"):
        assert obs[k] == first[k]
    assert set(obs)==set(policy.OBSERVED)
    assert abs(sum(obs[k] for k in event.SCORES)-1)<1e-6
    assert obs["motion_kind"] in event.KINDS
    assert set(policy.FIELDS).issuperset(original.FIELDS)


@pytest.mark.parametrize("earlier,status", [(None,"missing"),(screen(size=(733,512)),"mismatch")])
def test_unpaired_fallback_retains_single_frame_behavior(earlier,status):
    source = example()
    obs = policy.observe(screen(), lambda:earlier)
    assert obs["change_status"]==status and obs["motion_kind"]=="unknown"
    assert not any(obs[k] is not None for k in event.SCORES)
    final = policy.adjust(deepcopy(source),obs)
    prior = original.adjust(deepcopy(source), {k:obs[k] for k in original.OBSERVED})
    assert {k:v for k,v in final.items() if k not in policy.EXTRA}==prior


def test_same_pixels_dont_force_a_search_close():
    source = example(state_choice="search", search_state="active", modal_active=True, joint_search=.91)
    obs = recorded("stay") | dict(change_ratio=0.)
    assert policy.adjust(source,obs)["search_state"]=="active"


def test_scores_change_a_conflict_without_reading_labels():
    source = example(joint_search=.54)
    a = gate.decide(source,recorded("open"))
    b = gate.decide(source,recorded("close"))
    assert a[0] == b[0] == "search"
    assert a[1] > b[1] and a[2] and not b[2]
    source.update(label="로그인",sample="003",host="test.invalid",predicted="상세",id="111",url="...")
    assert gate.decide(source,recorded("open"))==a
    assert gate.decide(source,recorded("close"))==b


def test_visual_candidates_need_independent_support_and_unlocked_review(monkeypatch):
    monkeypatch.setattr(gate, "decide",lambda *a:("search",.99,True))
    base=example()
    for row in (dict(base,retry_status="changed"),dict(base,review_error="failed"),
                dict(base,search_signal="none",region_kind="banner",element_role="background")):
        result=policy.adjust(row,recorded("open"))
        assert not result["gate_override"] and result["search_state"]!="active"
    changed=policy.adjust(base,recorded("open"))
    assert changed["gate_override"] and changed["opened_by_change"]
    assert changed["predicted"]=="기타" and not changed["is_banner"]


def test_motion_replay_rejects_broken_distributions(monkeypatch):
    from test_review_pixel import vote
    import model_metrics
    im=screen()
    first=policy.primary(im,vote,ocr=False)
    first.update(policy.observe(im,lambda:im))
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    assert row["change_ratio"]==0
    policy.validate(row,model_metrics.CATEGORIES)
    wrong="control" if row["motion_kind"]!="control" else "open"
    for overrides in (dict(motion_kind=wrong),dict(motion_stay=-.01),dict(motion_control=True),
                      dict(motion_open=None),dict(gate_override=not row["gate_override"]),
                      dict.fromkeys(event.SCORES, .02)):
        with pytest.raises(ValueError):
            policy.validate(dict(row,**overrides),model_metrics.CATEGORIES)

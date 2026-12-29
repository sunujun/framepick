"""Offline policy and evidence checks. No external model server is required."""
import math

import pytest

import compare_inference
import compare_run
import joint_state
import joint_vote
import model_metrics
import review_joint as strategy
import semantic_cache
from test_review_pixel import screen, vote


def context(**kw):
    r = dict(state_choice="search",layer4="page",layer8="page",is_banner=False,modal_active=True,
             search_signal="drawer",region_kind="search",element_role="background",overlay8="none",
             first="랜딩",reviewer="랜딩",predicted="기타",page8="intro",page4="intro",task_signal="none",
             panel_box=None,interior_box=None,field_box=[.1,.15,.4,.08],search_state="active",
             search_task="query",foreground="기타",background="랜딩",retry_status="skip")
    return dict(r,**kw)


def test_positional_evidence_and_metadata_isolation():
    field, strip = [.1,.15,.4,.08], [0.,.1,1.,.15]
    rel = joint_state.relations(field,strip)
    assert rel["cover"]==pytest.approx(1.)
    assert rel["reverse"]==pytest.approx(.4*.08/.15)
    row = context(strip_box=strip,strip_score=.91)
    a = joint_state.features(row)
    b = joint_state.features(dict(row,strip_box=[0.,.85,1.,.15]))
    assert a["field_strip_cover"]>b["field_strip_cover"]
    assert a["field_strip_above"]<b["field_strip_above"]
    assert a==joint_state.features(dict(row,id="xxx",label="목록",host="domain",predicted="목록",
                                        retry_label="기타",state_choice="other",wait_ms=1234))
    p = joint_state.predict(row)
    assert math.fsum(p.values())==pytest.approx(1.)
    assert set(p)==set(joint_state.CLASSES)
    assert any(k.startswith("field_strip_") and any(v) for k,v in joint_state.load()[0]["weights"].items())


def test_inline_search_can_coexist_with_a_banner(monkeypatch):
    monkeypatch.setattr(joint_state,"predict",lambda r:dict(search=.09,modal=.01,banner=.86,page=.04))
    row = strategy.adjust(context())
    assert row["state_choice"]=="inline" and row["is_banner"] and not row["modal_active"]
    assert row["search_state"]=="inline" and row["search_task"]=="unknown"
    assert row["predicted"]=="랜딩" and not row["foreground"] and not row["background"]
    assert row["relation_changed"] and row["joint_state_changed"]


def test_blocking_controls_take_precedence_over_strips(monkeypatch):
    monkeypatch.setattr(joint_state,"predict",lambda r:dict(search=.01,modal=.68,banner=.30,page=.01))
    r = context(state_choice="other",modal_active=False,layer4="modal",layer8="modal",
                panel_box=[.1,.2,.8,.5],is_banner=True,overlay8="preferences",search_state="unknown")
    row = strategy.adjust(r)
    assert row["modal_active"] and row["state_choice"]=="modal" and not row["is_banner"]
    assert row["initial_banner"] and row["foreground"]==row["predicted"]=="설정"
    assert row["background"]=="랜딩"


def test_active_search_protected_and_successful_retry_not_overwritten(monkeypatch):
    monkeypatch.setattr(joint_state,"predict",lambda r:dict(search=.92,modal=.01,banner=.06,page=.01))
    r=context(state_choice="inline",is_banner=True,modal_active=False,task_signal="items")
    x=strategy.adjust(dict(r))
    assert x["state_choice"]=="search" and not x["is_banner"]
    assert x["search_task"]=="results" and x["predicted"]=="목록"
    y=strategy.adjust(dict(r,retry_status="changed"))
    assert not y["joint_state_changed"] and not y["relation_changed"] and not y["vote_changed"]


def test_same_queue_and_full_trace_replay(monkeypatch):
    monkeypatch.setattr(strategy.base.repeat_structure,"score",lambda raw:1.)
    first=strategy.primary(screen(lens=False,field=False,close=False),vote,ocr=False)
    assert first["reviewed"]
    assert strategy.price(first)==strategy.base.price(first)
    row=strategy.finish(first,lambda:dict(vote(second=True),edge=576))
    model_metrics.validate_route([row],.998,joint=True)
    for k,v in dict(initial_state="bad",initial_banner=1,joint_search=float("nan"),
                    joint_modal=-1,joint_banner=2,relation_changed=not row["relation_changed"],
                    joint_state_changed=not row["joint_state_changed"],vote_changed=not row["vote_changed"],
                    vote_score=float("inf"),before_joint="bad",before_vote="bad",
                    final_changed=int(row["final_changed"]),pre_guard_layer=None,
                    strip_selected=int(row["strip_selected"]),final_score=float("nan"),decision="overwritten").items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row,**{k:v})],.998,joint=True)


def test_independent_cache_and_consistent_model_inputs():
    a,b=[compare_run.entry(k,1)["params"] for k in ("structure","joint")]
    assert all(a[k]==b[k] for k in ("first_prompt_sha256","review_prompt_sha256","interior_prompt_sha256"))
    assert model_metrics._settings(b,model_metrics._WEIGHTS)["trigger"]==b["trigger"]
    assert b["joint_state_sha256"]==joint_state.signature()
    assert b["joint_vote_sha256"]==joint_vote.signature()
    assert semantic_cache.identity("joint")!=semantic_cache.identity("structure")
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"",lambda:None,structure=True,joint=True)

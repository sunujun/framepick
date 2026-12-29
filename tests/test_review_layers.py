"""Keep state classification and banner localization replayable and mutually consistent."""
from types import SimpleNamespace

import pytest
from test_review_pixel import screen, vote

import compare_inference
import compare_run
import model_metrics
import review_layers as policy
import semantic_cache


def confidence(target):
    return {state:(.97 if state==target else .01) for state in policy.STATES}


def guess(**changes):
    row = dict(first="랜딩",reviewer="기타",layer4="banner",layer8="page",page4="intro",
               page8="intro",overlay4="none",overlay8="none",predicted="기타",pre_guard="기타",
               search_state="active",modal_active=True,is_banner=False,task_signal="empty",
               banner_signal="none",interior_box=None,strip_score=.86,strip_box=[0,0,1,.08])
    row.update(changes)
    row["pre_guard_layer"]={k:row.get(k) for k in policy.review_focus.LAYER}
    return row


@pytest.mark.parametrize("state", ["inline","other","search","modal"])
def test_competing_states(monkeypatch,state):
    monkeypatch.setattr(policy.active_state,"predict",lambda row:confidence(state))
    monkeypatch.setattr(policy.banner_objects,"load",lambda:dict(threshold=.6,strict=.8))
    row=policy.adjust(guess(layer8="modal",overlay8="preferences" if state=="modal" else "none"))
    assert row["modal_active"] == (state in ["search","modal"])
    assert row["is_banner"]==row["strip_selected"]== (state in ["inline","other"])
    assert row["search_state"]==dict(search="active",modal="unknown",inline="inline",other="unknown")[state]
    assert row["predicted"]==dict(search="기타",modal="설정",inline="랜딩",other="랜딩")[state]


def test_low_margin_and_strong_interior():
    row=guess()
    assert policy._choose(row,dict(search=.19,modal=.01,inline=.74,other=.06))=="search"
    assert policy._choose(guess(interior_box=[.2,.2,.4,.4],overlay8="credentials"),confidence("inline"))=="modal"


def test_strip_supplement_does_not_change_direct_category(monkeypatch):
    monkeypatch.setattr(policy.active_state,"predict",lambda row:confidence("other"))
    monkeypatch.setattr(policy.banner_objects,"load",lambda:dict(threshold=.6,strict=.8))
    row=policy.adjust(guess(reviewer=None,predicted="랜딩",search_state="unknown",modal_active=False))
    assert row["strip_selected"] and row["predicted"]=="랜딩"
    row=policy.adjust(guess(reviewer=None,strip_score=.5,strip_box=None,search_state="unknown",modal_active=False))
    assert not row["is_banner"]


def test_inference_replay_and_trace_integrity(monkeypatch):
    raw=screen(lens=False,field=False,close=False)
    base=policy.review_focus
    monkeypatch.setattr(base.modal_focus,"detect",lambda *a:[.2,.1,.6,.7])
    monkeypatch.setattr(base.prior.detector,"detect",lambda *a,**kw:{})
    first=policy.primary(raw,vote,ocr=False)
    monkeypatch.setattr(base,"_post",lambda *a,**kw:{"choices":[{"message":{"content":'{"action":"preferences"}'}}]})
    row=policy.finish(first,lambda:policy.review(SimpleNamespace(address="x"),compare_inference.request_body(raw),first))
    assert row["retry_status"]=="skip" and row["state_choice"]=="modal"
    model_metrics.validate_route([row],.998,layers=True)
    for k,v in dict(state_choice="other",state_search=-1,state_modal=float("nan"),
                    strip_box=[1,0,1,1],strip_score=1.1,strip_ms=-1,strip_selected=True,
                    state_before_label="bad",is_banner=True).items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row,**{k:v})],.998,layers=True)


def test_layers_identity_and_prompt():
    a,b=[compare_run.entry(mode,1)["params"] for mode in ("origin","layers")]
    assert a["first_prompt_sha256"]==b["first_prompt_sha256"]
    assert all(b[k] for k in ("layers_sha256","state_sha256","banner_objects_sha256"))
    assert semantic_cache.identity("layers") != semantic_cache.identity("origin")
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"",lambda:None,origin=True,layers=True)


def test_banner_cannot_supply_a_modal_action():
    row=guess(overlay4="preferences", layer4="banner", overlay8="notice", layer8="modal")
    assert policy._modal_task(row) is None
    assert policy._modal_task(dict(row, overlay8="credentials"))=="로그인"

from types import SimpleNamespace
import pytest

from test_review_pixel import screen, vote
from test_review_layers import confidence
import compare_inference
import compare_run
import model_metrics
import review_purpose as policy
import semantic_cache


def test_pending_state_review_and_replay(monkeypatch):
    monkeypatch.setattr(policy.review_focus.prior.detector,"detect",lambda *a, **kw:{})
    raw=screen(lens=False,field=False,close=False)
    monkeypatch.setattr(policy.state_route,"predict",lambda x:dict(search=.76,modal=.12,request=True))
    first=policy.primary(raw, vote, ocr=False)
    assert first["state_promoted"] and first["reviewed"] and first["focus_reason"]!="skip"
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    assert row["route_search"]==.76 and row["action_score"] is None
    model_metrics.validate_route([row],.998,purpose=True)
    for k,v in dict(state_promoted=False,route_search=0.,route_pixel_modal=-1,
                    route_before_state="protect",action_applied=True,action_score=.3,
                    before_action="bad",strip_score=2.,state_choice="invalid").items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row, **{k:v})],.998,purpose=True)


def test_real_score_replay_without_promotion():
    first=policy.primary(screen(lens=False,field=False,close=False),vote,ocr=False)
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    model_metrics.validate_route([row],.998,purpose=True)
    assert row["reviewed"] == (row["state_promoted"] or row["route_before_state"] in ("protect","promote","keep"))


def test_modal_action_preserves_interior_route_and_is_replayed(monkeypatch):
    raw=screen(lens=False,field=False,close=False)
    base=policy.review_focus
    monkeypatch.setattr(base.modal_focus,"detect",lambda *a:[.2,.1,.6,.7])
    monkeypatch.setattr(base.prior.detector,"detect",lambda *a,**kw:{})
    monkeypatch.setattr(policy.layers.active_state, "predict", lambda *args:confidence("modal"))
    monkeypatch.setattr(policy.modal_action, "predict", lambda r:dict(category="설정", score=.98, apply=True))
    first=policy.primary(raw,vote,ocr=False)
    assert first["reviewed"] and not first["state_promoted"]
    monkeypatch.setattr(base,"_post",lambda *a,**kw:{"choices":[{"message":{"content":'{"action":"notice"}'}}]})
    row=policy.finish(first,lambda:policy.review(SimpleNamespace(address="x"),compare_inference.request_body(raw),first))
    assert row["action_applied"] and row["before_action"]!="설정" and row["before_owner"]=="설정"
    assert row["retry_status"]=="skip"
    model_metrics.validate_route([row],.998,purpose=True)
    with pytest.raises(ValueError):
        model_metrics.validate_route([dict(row,action_score=.9)],.998,purpose=True)


def test_cache_identity_and_mode_guards():
    a,b=[compare_run.entry(key,1)["params"] for key in ("layers","purpose")]
    assert a["first_prompt_sha256"]==b["first_prompt_sha256"]
    assert all(b[k] for k in ("purpose_sha256","state_route_sha256","modal_action_sha256"))
    assert semantic_cache.identity("layers")!=semantic_cache.identity("purpose")
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"",lambda:None,layers=True,purpose=True)

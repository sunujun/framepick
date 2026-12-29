"""Check real orchestration paths without visiting the web or starting a model."""
from types import SimpleNamespace

import pytest
from test_review_pixel import screen, vote

import compare_inference
import compare_run
import model_metrics
import probe_value
import review_origin as policy
import semantic_cache
import train_probe_value


def test_training_archive_reproduces_all_questions():
    result = train_probe_value.train()
    assert result == probe_value.load()[0]
    assert result["skipped"] == 87 and result["n"] == 96
    assert [sum(x) for x in zip(*result["counts"].values())] == [96, 7, 7]
    assert result["gain"]["search"] < 0 < result["gain"]["missing_results"]


@pytest.mark.parametrize("p,label,action", [(.95,"목록","results"),(.05,"기타","query"),(.49,"기타","none")])
def test_owner_uses_only_open_search(monkeypatch,p,label,action):
    row = dict(first="기타",predicted="기타" if p>.1 else "목록", reviewer="기타", confidence=.99,
               search_state="active", overlay8="empty_search")
    monkeypatch.setattr(policy.owner_model, "predict", lambda x:p)
    monkeypatch.setattr(policy.protect_model,"predict",lambda x,y:.05)
    d=policy.decide(row.copy())
    assert (d["predicted"],d["owner_action"])==(label,action)
    assert policy.decide(dict(row,search_state="inline"))["owner_score"] is None


def test_protection_or_abstention(monkeypatch):
    row = dict(first="상세", predicted="랜딩", reviewer="랜딩", confidence=.98, search_state="unknown")
    monkeypatch.setattr(policy.protect_model,"predict",lambda x,y:.93)
    d=policy.decide(row.copy())
    assert d["protect_veto"] and d["predicted"]=="상세"
    assert policy.decide(dict(row, confidence=None))["protect_score"] is None


def test_isolated_crop_replay(monkeypatch):
    raw=screen(lens=False,field=False,close=False)
    base=policy.base
    monkeypatch.setattr(base.modal_focus,"detect",lambda *a:[.2,.1,.6,.7])
    monkeypatch.setattr(base.prior.detector, "detect",lambda *a,**kw:{})
    first=policy.primary(raw,vote,ocr=False)
    monkeypatch.setattr(base,"_post",lambda *a,**kw:{"choices":[{"message":{"content":'{"action":"preferences"}'}}]})
    row=policy.finish(first,lambda:policy.review(SimpleNamespace(address="x"),compare_inference.request_body(raw),first))
    assert row["retry_status"]=="skip" and row["probe_bucket"]=="isolated"
    model_metrics.validate_route([row],.998,origin=True)
    for k,v in dict(owner_score=.7,protect_score=.4,protect_veto="false",before_protect="x",question_gain=12,probe_bucket="x",retry_evidence="query",expected_seconds=15).items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row,**{k:v})],.998,origin=True)


def test_marginal_cost_and_signatures():
    a,b=[compare_run.entry(mode,1)["params"] for mode in ("focus","origin")]
    assert a["first_prompt_sha256"]==b["first_prompt_sha256"]
    assert b["owner_sha256"] and b["protection_sha256"] and b["probe_value_sha256"]
    assert semantic_cache.identity("focus")!=semantic_cache.identity("origin")
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"",lambda:None,origin=True,focus=True)

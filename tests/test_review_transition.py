"""Offline frame-pair tests. No model-server or user-library access."""
from contextlib import nullcontext
from hashlib import sha256
import json
import numpy as np
import pytest

import classify_screen
import compare_run
import compare_store
import model_metrics
import retention_gate
import review_transition as policy
import search_transition as change
import semantic_cache
from test_review_pixel import screen,vote
from test_review_joint import context
from test_semantic_cache import result


def test_delta_is_directional_and_has_explicit_abstentions():
    left,right=screen(lens=False,field=False,close=False),screen(shade=True)
    x=change.features(left,right)
    reverse=change.features(right,left)
    assert len(x)==change.load()[0]["size"]
    assert not np.array_equal(x,reverse)
    assert 0<=change.score(x)<=1
    assert change.detect(None,right)==("missing",None,None)
    assert change.detect(left,screen(size=(700,500)))==("mismatch",None,None)
    assert change.detect(right,right)[1]==0
    with pytest.raises(ValueError):
        change.score(np.full_like(x,np.nan))


def test_metadata_and_label_do_not_affect_pair_score_or_policy():
    a=screen()
    b=screen(lens=False,field=False)
    first=policy.observe(a,lambda:b)
    assert "previous" not in first and set(first)==set(policy.OBSERVED)
    second=policy.observe(a,lambda:b)
    for k in policy.OBSERVED[:-1]:
        assert first[k]==second[k]
    meta=compare_run.entry("transition",1)["params"]
    for k in ("transition_sha256","search_transition_sha256","retention_gate_sha256","trigger"):
        assert model_metrics._settings(meta,model_metrics._WEIGHTS)[k]==meta[k]


def test_input_pair_digest_changes_replay_and_rejects_external_paths(tmp_path):
    path=tmp_path/'dataset.json'
    (tmp_path/'after.jpg').write_bytes(screen())
    (tmp_path/'before.jpg').write_bytes(screen(field=False))
    row=dict(label="랜딩",image="after.jpg",before="before.jpg")
    path.write_text(json.dumps(dict(items=[row])))
    samples,digest=compare_store.freeze(path,tmp_path/'images')
    assert digest!=compare_store.dataset_digest([dict(sha256=samples[0]["sha256"],label="랜딩")])
    prior=compare_store.previous_image(tmp_path,samples[0])
    assert sha256(prior).hexdigest()==samples[0]['before_sha256']
    (tmp_path/'images'/'001.before.jpg').write_bytes(b'changed')
    with pytest.raises(ValueError):
        compare_store.previous_image(tmp_path,samples[0])
    path.write_text(json.dumps(dict(items=[dict(row,before="../outside.png")])))
    with pytest.raises(ValueError):
        compare_store.freeze(path,tmp_path/"second")


def test_previous_frame_is_part_of_cache_identity(tmp_path,monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine,"reserve_for_comparison",lambda data:nullcontext())
    calls=[]
    def observe(raw,*args,**kwargs):
        calls.append(kwargs.get("previous"))
        return result(change_status="paired" if kwargs.get("previous") else "missing")
    monkeypatch.setattr(classify_screen.compare_inference,"on_demand",observe)
    def run(prior):
        return classify_screen.classify(tmp_path,lambda:b"current",previous=prior,transition=True)
    assert not run(None)["cache_hit"]
    assert not run(b'one')["cache_hit"]
    assert run(b'one')["cache_hit"]
    assert not run(b'two')["cache_hit"]
    assert run(None)["change_status"]=="missing"
    assert calls==[None,b'one',b'two']
    assert semantic_cache.identity('joint')!=semantic_cache.identity('transition')


def initial(**kw):
    return context(**dict(dict(overlay4="none",state_choice="inline",search_state="inline",modal_active=False,
                               search_task="unknown",foreground=None,background=None,
                               reviewer=None,first="랜딩",predicted="랜딩",decision="unchanged"),**kw))


def evidence(**kw):
    return dict(dict(change_status="paired",change_ratio=.3,open_score=.98,change_ms=5.),**kw)


def test_recover_skipped_search_only_with_current_evidence(monkeypatch):
    monkeypatch.setattr(retention_gate,"decide",lambda r:("page",None,False))
    row=policy.adjust(initial(),evidence())
    assert row["opened_by_change"] and row["predicted"]=="기타" and row["modal_active"]
    for source,features in [
        (initial(),evidence(change_ratio=0.)),
        (initial(),evidence(open_score=.02)),
        (initial(search_signal="none",region_kind="banner",element_role="background"),evidence()),
        (initial(retry_status="changed"),evidence()),
        (initial(review_error="failed"),evidence()),
        (initial(),policy.observe(b'',lambda:None))
    ]:
        out=policy.adjust(source,features)
        assert not out["opened_by_change"] and out["predicted"]=="랜딩"


def test_gate_relabels_modal_without_directly_promoting_background_votes(monkeypatch):
    monkeypatch.setattr(retention_gate,"decide",lambda r:("banner",.91,True))
    source=initial(state_choice="modal",modal_active=True,first="랜딩",reviewer="설정",
                   predicted="설정",page8="unclear",layer8="modal",overlay8="preferences",
                   review_view="interior",interior_box=[0,.78,1,.22])
    row=policy.adjust(source,evidence(open_score=.01))
    assert row["gate_override"] and row["predicted"]=="랜딩" and row["is_banner"]
    assert row["before_transition"]=="설정" and not row["modal_active"]


def test_full_transition_replay_rejects_tampering(monkeypatch):
    monkeypatch.setattr(policy.base.base.repeat_structure,"score",lambda raw:1.)
    image=screen()
    first=policy.primary(image,vote,ocr=False)
    first.update(policy.observe(image,lambda:screen(field=False)))
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    model_metrics.validate_route([row],.998,transition=True)
    for k,v in dict(prior_surface={},gate_score=float('nan'),gate_override=1,
                    before_transition="bad",change_ratio=-.1,change_ms=float('inf'),
                    change_status="missing",open_score=2.,surface_after_gate="bad",
                    gate_candidate="bad",opened_by_change=not row["opened_by_change"]).items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row,**{k:v})],.998,transition=True)

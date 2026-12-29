import io
import pytest
from PIL import Image, ImageDraw

import compare_inference
import compare_run
import final_evidence
import model_metrics
import panel_contours
import review_structure as strategy
import semantic_cache
from test_review_pixel import screen, vote


@pytest.mark.parametrize("dark",[False,True])
def test_skewed_modal_recovers_without_true_background(dark):
    img=Image.new("L",(600,400),90)
    g=ImageDraw.Draw(img)
    for i in range(10,600,80):
        g.rectangle((i,30,i+60,360),fill=140)
    g.polygon([(150,110),(450,98),(450,295),(150,280)],fill=250)
    g.rectangle((175,200,425,236),fill=35)
    if dark:
        img=img.point(lambda v:255-v)
    output=io.BytesIO()
    img.save(output,format="JPEG")
    box,p=panel_contours.detect(output.getvalue())
    assert p>.85
    assert box==pytest.approx([.25,.245,.50,.4925],abs=.02)


def test_no_card_in_plain_header_or_invalid_image():
    for raw in [b"broken",screen()]:
        assert panel_contours.detect(raw)==(None,0.)


def test_repeat_routes_only_once_and_can_be_replayed(monkeypatch):
    monkeypatch.setattr(strategy.prior.review_focus.prior.detector,"detect",lambda *a,**kw:{})
    monkeypatch.setattr(strategy.prior.state_route,"predict",lambda row:dict(search=.01,modal=.01,request=False))
    monkeypatch.setattr(strategy.repeat_structure,"score",lambda raw:1.)
    first=strategy.primary(screen(lens=False,field=False,close=False),vote,ocr=False)
    assert first["structure_promoted"] and first["structure_reason"]=="repeat"
    assert first["reviewed"] and not first["state_promoted"]
    row=strategy.finish(first,lambda:dict(vote(second=True),edge=576))
    model_metrics.validate_route([row],.998,structure=True)
    for k,v in dict(structure_reason="none",structure_promoted=False,final_changed=True,
                    prior_verdict="bad",repeat_score=0.,panel_score=1.,structure_ms=-1,
                    final_score=float("nan"),panel_box=[0.,.25,.2,.9]).items():
        with pytest.raises(ValueError):
            model_metrics.validate_route([dict(row,**{k:v})],.998,structure=True)


def test_final_verdict_requires_support_and_preserves_search_login_and_retry(monkeypatch):
    r=dict(first="랜딩",reviewer="기타",layer8="modal",overlay8="preferences",
           state_choice="modal",layer4="page",panel_box=[.1,.3,.6,.5],
           predicted="랜딩",retry_status="skip")
    monkeypatch.setattr(final_evidence,"score",lambda *a:.97)
    assert final_evidence.decide(r,False)==("설정",.97,True)
    for change in (dict(panel_box=None),dict(predicted="로그인"),dict(state_choice="search"),
                   dict(retry_status="changed"),dict(reviewer=None)):
        assert not final_evidence.decide(dict(r,**change),False)[2]
    assert final_evidence.decide(dict(r,id="123",label="기타",host="local"),False)==final_evidence.decide(r,False)
    r.update(layer8="page",page8="peers",state_choice="other")
    assert not final_evidence.decide(r,False)[2]
    assert final_evidence.decide(r,True)[2]


def test_identity_and_flags_are_independent():
    a,b=[compare_run.entry(k,1)["params"] for k in ("purpose","structure")]
    assert all(a[k]==b[k] for k in ("first_prompt_sha256","review_prompt_sha256","interior_prompt_sha256"))
    assert all(b[k] for k in ("panel_sha256","structure_sha256","final_evidence_sha256","repeat_sha256"))
    assert semantic_cache.identity("purpose")!=semantic_cache.identity("structure")
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"",lambda:None,purpose=True,structure=True)

"""Check OCR isolation, retry bounds and independent surface/task decisions."""
import io
from unittest.mock import Mock
from PIL import Image
import pytest

import model_metrics
import stable_gate as gate
import stable_ocr
import review_stable as policy
from test_review_pixel import screen,vote
from test_motion_gate import example
from test_veto_gate import obs


@pytest.mark.parametrize("answers,expected", [([[]],(1,False)),([None,[]],(2,True)),([None,None],(2,False))])
def test_one_bounded_retry(monkeypatch,answers,expected):
    monkeypatch.setattr(stable_ocr.sys,"platform","darwin")
    monkeypatch.delenv("FRAMEPICK_VISION",raising=False)
    scan=Mock(side_effect=answers)
    monkeypatch.setattr(stable_ocr.review_banner,"scan",scan)
    reader=stable_ocr.Reader()
    image=screen(size=(1440,900))
    assert reader(image,lambda _:None)==answers[-1]
    assert (reader.attempts,reader.recovered)==expected
    assert scan.call_count==expected[0]
    assert scan.call_args_list[0].kwargs["timeout"]==4.25
    if len(answers)>1:
        with Image.open(io.BytesIO(scan.call_args.args[0])) as retry:
            assert retry.size==(896,560)
        assert scan.call_args.kwargs["timeout"]==2


def test_explicit_opt_out(monkeypatch):
    monkeypatch.setenv("FRAMEPICK_VISION","off")
    scan=Mock(side_effect=AssertionError)
    monkeypatch.setattr(stable_ocr.review_banner,"scan",scan)
    reader=stable_ocr.Reader()
    assert reader(screen(),lambda _:None) is None and reader.attempts==0
    scan.assert_not_called()


def test_search_gain_only_in_competing_pair(monkeypatch):
    row=example(state_choice="other",is_banner=True)
    dist=dict(search=.36,banner=.53,modal=.05,page=.06)
    original=("banner",None,False,dist,False,{},["page","modal"])
    monkeypatch.setattr(gate.veto_gate,"probability",lambda *a:.9)
    decision,score,changed=gate.choose(row,obs(),original)
    assert decision[0]=="search" and decision[2] and changed and score==.9
    assert sum(decision[3].values())==pytest.approx(1)
    assert decision[3]["modal"]==dist["modal"]
    assert gate.choose(row,obs(),(*original[:-1],["search"]))[1] is None
    assert gate.choose(dict(row,retry_status="changed"),obs(),original)[1] is None


def test_protection_does_not_undo_surface(monkeypatch):
    monkeypatch.setattr(gate,"protect",lambda *args:(.9,True))
    row=example(state_choice="other",predicted="랜딩",is_banner=True)
    def choose(row,obs,decision):
        return ("search",1.,True,decision[3],False,decision[5],["modal","page"]),.9,True
    monkeypatch.setattr(gate,"choose",choose)
    r=policy.adjust(row,obs("open"))
    assert r["predicted"]=="랜딩" and r["task_protected"]
    assert r["surface_after_gate"]=="search" and r["search_state"]=="active"


def test_validation_of_new_evidence():
    raw=screen()
    first=policy.primary(raw,vote,ocr=False)
    first.update(policy.observe(raw,lambda:raw))
    row=policy.finish(first,lambda:dict(vote(second=True),edge=576))
    policy.validate(row,model_metrics.CATEGORIES)
    for update in (dict(rivalry_score=float("nan")),dict(ocr_attempts=3),dict(ocr_recovered=True),
                   dict(task_protected=not row["task_protected"]),dict(task_keep_score=True)):
        with pytest.raises(ValueError):
            policy.validate(dict(row,**update),model_metrics.CATEGORIES)

import json
import pytest
import qa_review as review
import qa_api


def test_exploration_cannot_read_label_or_propose_code():
    import qa_explore as ex
    q=ex.prompt(dict(goal="Type",steps=["focus","type"],truth="secret",checks=["secret"],version="secret",scenario="secret"))
    assert "secret" not in json.dumps(q)
    assert "Type" in str(q)
    for bad in ["eval","no",True,0]:
        with pytest.raises(ValueError):
            ex.choice({"choices":[{"message":{"content":json.dumps({"kind":bad})}}]},"kind",ex.KINDS)
    assert ex.choice({"choices":[{"message":{"content":'{"kind":"scroll"}'}}]},"kind",ex.KINDS)=="scroll"


def test_dom_disproves_false_alarm_and_recovers_miss_without_losing_explicit_failure():
    rows=[]
    for expected,dom,old,full in [(False,False,True,False),(True,True,False,True),(True,None,True,False),(False,False,False,True)]:
        row=dict(truth=expected,browser_ms=20,assert_ms=5,
                 checks=[dict(source="common",passed=True),dict(source="scenario",passed=not full)],
                 probe=dict(defect=dom,ms=10,plan_ms=30),ai=dict(defect=old,ms=100))
        review.score(row)
        rows.append(row)
    r=review.summarize(rows,load_ms=50,browser_ms=10,elapsed_ms=900)
    assert r['explored']['recall']==100 and r['explored']['fpr']==0
    assert r['verified']['fp']==1
    assert r['explored']['total_ms']==400
    assert r['verified']['total_ms']==420
    assert r['assisted']['total_ms']==540


def test_auto_mode_must_have_no_handwritten_steps():
    spec=dict(mode='custom',url='http://localhost:3010/',auto=True,goal='Open the search dialog')
    assert qa_api.Custom(**spec).auto
    with pytest.raises(ValueError):
        qa_api.Custom(**spec,steps=[dict(action="click",selector="button")])


def test_unique_regressions_derived_from_alarms_not_truth():
    import qa_explore as ex
    a=dict(scenario="click",probe=dict(kind="input-stable",defect=True))
    ok=dict(scenario="pass",probe=dict(kind="unknown",defect=None))
    assert ex.regressions([a,ok,dict(a,truth=False)])==[dict(scenario='click',kind='input-stable')]


def test_standalone_uses_visual_model_only_on_inconclusive_dom():
    from evaluation.time_fold_qa import needs_review, counts
    rows=[dict(truth=True,probe={"defect":True},generic={"defect":False}),
          dict(truth=False,probe={"defect":False},generic={"defect":False}),
          dict(truth=False,probe={"defect":None},generic={"defect":False},ai={"defect":True})]
    assert needs_review(rows,"explored")==rows[2:]
    assert needs_review(rows,"assisted")==rows
    assert counts(rows,"explored")==dict(tp=1,fp=1,tn=1,fn=0,recall=100,fpr=50)


def test_standalone_run_accepts_visual_progress_and_direct_evidence(tmp_path,monkeypatch):
    from contextlib import contextmanager
    from evaluation import time_fold_qa as clock
    (tmp_path/"qa").mkdir()
    @contextmanager
    def lease(folder,stop):
        yield None,25,lambda:None
    def capture(config,folder,progress):
        progress(2,2)
        return [dict(scenario="focus",version=str(i),truth=i==0,checks=[],
                    probe=dict(defect=(i==0))) for i in range(2)], {"engines":{}}
    def visual(folder,rows,progress,address,check):
        for i,row in enumerate(rows):
            row["ai"]={"defect":i==0}
            progress(i+1)
    monkeypatch.setattr(clock.qa_review,"session",lease)
    monkeypatch.setattr(clock.qa_review,"judge",visual)
    monkeypatch.setattr(clock.qa_jobs,"capture",capture)
    monkeypatch.setattr(clock.qa_jobs,"fixtures",lambda verify:dict(boardSha256="x"))
    monkeypatch.setattr(clock.qa_explore,"plan",lambda *args:[])
    monkeypatch.setattr(clock.qa_explore,"generate",lambda *args:dict(generated=0,results=[],ms=1))
    ref=dict(protocol=dict(board_sha256="x",engines={}),cases=[
        dict(scenario="focus",version=str(i),truth=i==0,assisted=dict(defect=i==0),
             explored=dict(defect=i==0)) for i in range(2)])
    for mode,n in [("assisted",2),("explored",0)]:
        result=clock.run_arm(tmp_path,mode,ref)
        assert result["visual_calls"]==n and result["decision_changes"]==0

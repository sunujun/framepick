import json
import pytest
from fastapi.testclient import TestClient
import server


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server,"DATA",tmp_path)
    with TestClient(server.app,headers={"x-framepick":"local"}) as client:
        yield client


def test_qa_has_isolated_history(api):
    response=api.get("/api/qa")
    assert response.status_code==200
    assert response.json()["runs"]==[]
    assert api.get("/api/qa/unknown").status_code==404


@pytest.mark.parametrize("url",["https://example.net", "http://localhost:4699",
                                "http://127.0.0.1:4807", "http://localhost:3000@bad.example"])
def test_custom_rejects_invalid_targets(api,url):
    result=api.post("/api/qa",json={"mode":"custom","goal":"Demo","url":url,"viewport":"mobile"})
    assert result.status_code in (400,422)


def test_compare_ai_can_add_detection_and_false_alarm():
    from qa_review import score, summarize
    rows=[]
    for expected,common,scoped,ai in [(True,True,True,True),(True,False,True,None),
                                     (False,True,True,True),(False,True,True,False)]:
        row={"truth":expected, "checks":[{"passed":common,"source":"common"},
              {"passed":scoped,"source":"scenario"}],"browser_ms":30,"assert_ms":5,
              "ai":{"defect":ai,"ms":100}}
        score(row)
        rows.append(row)
    s=summarize(rows,load_ms=500,browser_ms=20,elapsed_ms=1150)
    assert s["playwright"]["recall"]==50
    assert s["hybrid"]["recall"]==100
    assert s["hybrid"]["fpr"]==50
    assert s["hybrid"]["total_ms"]==1060
    assert s["playwright"]["total_ms"]==160
    assert s["generic"]["total_ms"]==140
    assert s["ai"]["abstained"]==1
    assert rows[1]["hybrid"]["defect"]


def test_no_accuracy_on_unlabelled_user_capture():
    from qa_review import score, summarize
    r={"truth":None,"checks":[],"browser_ms":11,"assert_ms":0,"ai":{"ms":123,"defect":None}}
    score(r)
    s=summarize([r],load_ms=30,browser_ms=100,elapsed_ms=300)
    assert s['hybrid']['recall'] is None and s['hybrid']['fpr'] is None
    assert s['hybrid']['tn']==0


def test_prompt_cannot_access_oracle_or_playwright_results():
    from qa_review import request
    r=dict(goal="Keep draft",steps=["Open"],observations={"before":{},"after":{}},
           version="private-version",truth=True,evidence="secret-oracle",checks=["secret-assertion"])
    q=request(r,b'abc',b'def')
    body=json.dumps(q)
    assert "Keep draft" in body
    for key in ("private-version","secret-oracle","secret-assertion"):
        assert key not in body
    assert sum(v["type"]=="image_url" for v in q["messages"][0]["content"])==2

@pytest.mark.parametrize("extra",[
    {"steps":[{"action":"eval","selector":"button"}]},
    {"steps":[{"action":"press","selector":"input","value":"Meta+q"}]},
    {"steps":[{"action":"scroll","value":"6000"}]},
    {"checks":[{"kind":"visible","selector":""}]},
    {"steps":[{"action":"click","selector":"button"}]*9},
])
def test_qa_custom_restricts_browser_actions(api,extra):
    res=api.post("/api/qa",json=dict(mode="custom",url="http://127.0.0.1:3000",goal="test",**extra))
    assert res.status_code in (400,422)


def test_qa_can_inspect_and_remove_completed_local_history(api):
    key="20261228-000000-abcdef10"
    p=server.DATA/"qa"/key
    p.mkdir(parents=True)
    (p/"report.json").write_text(json.dumps(dict(id=key,created="2026-12-28",status="complete",
        mode="custom",title="Demo",cases=[dict(id="001")],error=None)))
    (p/"001-after.jpg").write_bytes(b"example-image")
    assert api.get("/api/qa").json()["runs"][0]["id"]==key
    assert api.get("/api/qa/"+key+"/images/001-after.jpg").content==b"example-image"
    assert api.get("/api/qa/"+key+"/images/report.json").status_code==404
    assert api.delete("/api/qa/"+key).status_code==200
    assert not p.exists()


def test_truncated_explanation_requires_a_fresh_valid_verdict():
    import qa_review
    truncated={"choices":[{"message":{"content":'{"verdict":"defect","reason":"half'},"finish_reason":"length"}]}
    with pytest.raises(ValueError):
        qa_review.parse(truncated)
    reply={"choices":[{"message":{"content":'{"verdict":"unsure"}'},"finish_reason":"stop"}]}
    result=qa_review.parse(reply,short=True)
    assert result['defect'] is None
    assert result['reason']
    with pytest.raises(ValueError):
        qa_review.parse(truncated,short=True)


def test_only_attach_matched_independent_clock_and_download_checked_source(api):
    import hashlib
    key="20261228-000000-abcdef10"
    p=server.DATA/"qa"/key
    p.mkdir(parents=True)
    report=dict(id=key,status="complete",mode="fold",tracking=dict(parent_id="a"*32,experiment_id="3"),
        regression=dict(generated=1,sha256=hashlib.sha256(b"test").hexdigest()))
    (p/"report.json").write_text(json.dumps(report))
    (p/"regression.mjs").write_bytes(b"test")
    url="/api/qa/"+key
    assert api.get(url+"/regression.mjs").content==b"test"
    (p/"regression.mjs").write_bytes(b"tampered")
    assert api.get(url+"/regression.mjs").status_code==409
    for parent in ("b"*32,"a"*32):
        (p/"wall.json").write_text(json.dumps(dict(parent_id=parent,run_id="c"*32,
                metrics={"explored.wall_ms":123.5,"assisted.wall_ms":345.6,"explored.with_replay_ms":157.6})))
        data=api.get(url).json()
        if parent=="b"*32:
            assert "wall" not in data
        else:
            assert data["wall"]["metrics"]["explored.wall_ms"]==123.5
            assert data["wall"]["url"].endswith("/runs/"+"c"*32)

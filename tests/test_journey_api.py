import hashlib
import json
import time
from contextlib import contextmanager
import pytest
from fastapi.testclient import TestClient
import server
import journeys
import qa_review


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server,"DATA",tmp_path)
    with TestClient(server.app,headers={"x-framepick":"local"}) as c:
        yield c


BASE = "/api/journeys"
START = dict(url="http://127.0.0.1:3900/",goal="Open menu, then press Escape.",viewport="mobile")


@pytest.mark.parametrize("fields",[
    {"url":"https://outside.example"}, {"url":"http://localhost:4807/"},
    {"url":"http://localhost:3000/?secret=abc"}, {"goal":" "}, {"mode":"benchmark"},
    {"steps":[{"action":"click","selector":"body"}]}, {"viewport":"other"}])
def test_reject(client, fields):
    assert client.post(BASE,json={**START,**fields}).status_code==422


def test_real_route_in_mock_mode(client, monkeypatch):
    @contextmanager
    def dummy(*_):
        yield "mock",10,lambda:None

    def run(addr, folder, sid, spec, check, progress):
        assert (spec["width"],spec["height"])==(390,844)
        progress(1,1)
        (folder/"001-0.jpg").write_bytes(b"frame")
        return dict(defect=None,reason="판단 보류",reached=True,ms=42,steps=[
            dict(image="001-0.jpg",sha256=hashlib.sha256(b"frame").hexdigest())])

    monkeypatch.setattr(qa_review,"ready",lambda:True)
    monkeypatch.setattr(qa_review,"session",dummy)
    monkeypatch.setattr(journeys,"run_agent",run)
    assert client.get(BASE).json()["runs"]==[]
    assert client.post(BASE,json=START,headers={"origin":"https://example.org"}).status_code==403
    r=client.post(BASE,json=START)
    assert r.status_code==202
    key=r.json()["id"]
    url=BASE+"/"+key
    for _ in range(60):
        report=client.get(url).json()
        if report["status"]!="running":
            break
        time.sleep(.02)
    assert report["status"]=="complete"
    assert report["cases"][0]["truth"] is None and report["summary"] is None
    assert report["mlflow"] is None and START["url"] not in json.dumps(report)
    img=report["cases"][0]["agent"]["steps"][0]["image"]
    assert client.get(img).content==b"frame"
    path=server.DATA/"journeys"/key
    (path/"001-0.jpg").write_bytes(b"corrupted")
    assert client.get(img).status_code==409
    (path/"001-1.jpg").write_bytes(b"private")
    assert client.get(url+"/images/001-1.jpg").status_code==404
    assert client.delete(url).status_code==200
    assert client.get(url).status_code==404


def test_no_links_or_orphaned_jobs(client):
    root=server.DATA/"journeys"
    f=root/"20261227-115930-abcabcab"
    f.mkdir(parents=True)
    (f/"report.json").write_text(json.dumps(dict(id=f.name,mode="custom",status="running")))
    (root/"20261227-115930-00000000").symlink_to(f)
    assert client.get(BASE).json()["active"] is None
    assert len(client.get(BASE).json()["runs"])==1
    assert client.get(BASE+"/"+f.name).json()["status"]=="failed"
    assert client.get(BASE+"/20261227-115930-00000000").status_code==404


def test_discovery_is_typed_and_download_is_bound_to_a_completed_alert(client,monkeypatch):
    import discovery
    @contextmanager
    def dummy(*_):
        yield "mock",1,lambda:None
    def run(*args):
        return dict(reached=True,defect=True,kind="collapsed",target="",steps=[dict(image=f"001-{i}.jpg") for i in range(3)],
                    route=['["button","Open",1]',"key:Escape"],reason="열림",ms=4)
    monkeypatch.setattr(qa_review,"ready",lambda:True)
    monkeypatch.setattr(qa_review,"session",dummy)
    monkeypatch.setattr(discovery,"run_agent",run)
    monkeypatch.setattr(discovery.vl_engine, "_post", lambda *a,**kw:
                        {"choices":[{"message":{"content":'{"match":"aligned"}'}}]})
    monkeypatch.setattr(discovery,"replay",lambda *_:dict(status="red",ms=30))
    assert client.post(BASE,json={**START,"discover":"yes"}).status_code==422
    # Give the recording stub the same pre-probe state that the live runner supplies.
    capture=discovery.run_agent
    def observed(*args):
        strategy=args[3]["_strategy"]
        strategy.rule=dict(keys=["Escape"],button=False)
        strategy.opened=True
        result=capture(*args)
        strategy.expected=result["route"]
        return result
    monkeypatch.setattr(discovery,"run_agent",observed)
    r=client.post(BASE,json={**START,"discover":True,"goal":""})
    assert r.status_code==202
    url=BASE+'/'+r.json()['id']
    for _ in range(100):
        report=client.get(url).json()
        if report['status']!='running':break
        time.sleep(.01)
    assert report['discovery'] and report['status']=='complete' and report['summary'] is None
    test=report['cases'][0]['regression']
    assert test['source']['status']=='red' and test.get('verified')!=True
    file=url+'/tests/001-regression.mjs'
    assert client.get(file).headers['content-disposition'].startswith('attachment;')
    assert client.get(url+'/tests/002-regression.mjs').status_code==404
    local=server.DATA/'journeys'/report['id']/test['file']
    local.write_text('changed')
    assert client.get(file).status_code==409


def test_discovery_default_and_explicit_comparison_mode(client,monkeypatch):
    import discovery

    @contextmanager
    def session(*_):
        yield "mock",1,lambda:None
    monkeypatch.setattr(qa_review,"session",session)
    monkeypatch.setattr(qa_review,"ready",lambda:True)
    monkeypatch.setattr(discovery,"run_agent",lambda *_:dict(reached=True,defect=False,kind="collapsed",target="",
        steps=[dict(image=f"001-{i}.jpg") for i in range(3)],route=['["button","Menu",1]',"key:Escape"],
        reason="nothing changed",ms=5))
    monkeypatch.setattr(discovery.vl_engine,"_post",lambda *a,**kw:{"choices":[{"message":{"content":'{"match":"target"}'}}]})
    request={**START,"discover":True}
    for flag in [False,None]:
        accepted=client.post(BASE,json=request if flag is None else {**request,"verify_goal":flag})
        assert accepted.status_code==202
        for _ in range(100):
            result=client.get(BASE+'/'+accepted.json()['id']).json()
            if result['status']!='running':break
            time.sleep(.02)
        row=result['cases'][0]['agent']
        if flag is False:
            assert 'review' not in row and row["defect"] is False
        else:
            assert row['review']['status']=="target" and row["defect"] is None
    assert client.post(BASE,json={**request,"verify_goal":"false"}).status_code==422


def test_local_browser_only_run_never_opens_model_and_old_strategy_remains_available(client,monkeypatch):
    import evidence
    import resilient
    import path_memory
    import scoped
    import assertion_intent
    import recovery
    import vl_engine
    loads=[]
    @contextmanager
    def session(*args):
        loads.append(True)
        yield "endpoint",123,lambda:None
    def result():
        return dict(defect=False,reason="메뉴 닫힘",reached=True,ms=25,steps=[],route=[])
    def split(endpoint,*args):
        assert isinstance(endpoint,vl_engine.DeferredAddress)
        return dict(result(),model_calls=0,proof=dict(mode="browser",reason="확인"))
    def baseline(endpoint,*args):
        assert endpoint=="endpoint"
        return result()
    monkeypatch.setattr(qa_review,"session",session)
    monkeypatch.setattr(qa_review,"ready",lambda:True)
    monkeypatch.setattr(resilient,"run_agent",split)
    monkeypatch.setattr(path_memory,"run_agent",split)
    monkeypatch.setattr(scoped,"run_agent",split)
    monkeypatch.setattr(assertion_intent,"run_agent",split)
    monkeypatch.setattr(evidence,"run_agent",split)
    monkeypatch.setattr(recovery,"run_agent",baseline)
    for fields in ({},{"compiled":False},{"scoped":False},{"memory":False},{"resilient":False},{"separate":False}):
        accepted=client.post(BASE,json={**START,"discover":True,**fields})
        assert accepted.status_code==202
        for _ in range(100):
            record=client.get(BASE+'/'+accepted.json()['id']).json()
            if record["status"]!="running":break
            time.sleep(.01)
        assert record["status"]=="complete"
        assert record["separate"] is ("separate" not in fields)
        assert record["resilient"] is ("resilient" not in fields and "separate" not in fields)
        assert record["memory"] is (not fields or "scoped" in fields or "compiled" in fields)
        assert record["scoped"] is (not fields or "compiled" in fields)
        assert record["compiled"] is (not fields)
        assert record["load_ms"]==(123 if "separate" in fields else 0)
        assert len(loads)==int("separate" in fields)


def test_first_attempt_image_checked_against_its_own_hash(client):
    key = "20261228-080000-acacacac"
    root = server.DATA/"journeys"/key
    root.mkdir(parents=True)
    filename = "001-first-0.jpg"
    step = dict(image=filename,sha256=hashlib.sha256(b"start").hexdigest())
    row = dict(id="001",agent=dict(steps=[],retries=[dict(steps=[step])]))
    (root/"report.json").write_text(json.dumps(dict(id=key,status="complete",cases=[row])))
    path = root/filename
    path.write_bytes(b"start")
    url = BASE+"/"+key+"/images/"
    assert client.get(url+filename).content==b"start"
    assert client.get(url+"001-0.jpg").status_code==404
    path.write_bytes(b"diff")
    assert client.get(url+filename).status_code==409


def test_scoped_previous_artifacts_are_isolated(client):
    key="20261228-080000-acacacac"
    root=server.DATA/"journeys"/key
    old=root/"previous"
    old.mkdir(parents=True)
    filename="001-first-0.jpg"
    test="001-regression.mjs"
    digest=lambda b:hashlib.sha256(b).hexdigest()
    step=dict(image=filename,sha256=digest(b"before"))
    meta=dict(file=test,sha256=digest(b"test"))
    case=dict(id="001",previous={"retries":[{"steps":[step]}]},previous_regression=meta)
    saved=dict(id=key,status="complete",mode="benchmark",discovery=True,scoped=True,cases=[case])
    (root/"report.json").write_text(json.dumps(saved))
    (old/filename).write_bytes(b"before")
    (old/test).write_bytes(b"test")
    (root/filename).write_bytes(b"wrong")
    prefix=BASE+"/"+key+"/"
    assert client.get(prefix+"images/"+filename).status_code==404
    assert client.get(prefix+"tests/"+test).status_code==404
    assert client.get(prefix+"previous/images/"+filename).content==b"before"
    r=client.get(prefix+"previous/tests/"+test)
    assert r.content==b"test" and "previous-001-regression.mjs" in r.headers["content-disposition"]
    (old/filename).write_bytes(b"changed")
    assert client.get(prefix+"previous/images/"+filename).status_code==409
    (old/test).write_bytes(b"changed")
    assert client.get(prefix+"previous/tests/"+test).status_code==409
    saved['mode']='custom'
    (root/"report.json").write_text(json.dumps(saved))
    assert client.get(prefix+"previous/images/"+filename).status_code==404
    assert client.get(prefix+"previous/tests/"+test).status_code==404


def test_contract_preview_is_stateless_and_does_not_launch_a_model(client,monkeypatch):
    def forbidden(*args):
        raise AssertionError("Preview cannot run an experiment")
    monkeypatch.setattr(qa_review, "session", forbidden)
    goal="메뉴를 열고 Tab을 한 번 누르면 설정 링크에 포커스가 이동해야 합니다."
    preview=BASE+"/preview"
    response=client.post(preview,json={"goal":goal})
    assert response.status_code==200
    condition=response.json()["condition"]
    assert condition["keys"]==["Tab"] and condition["opener"]["menu"]
    assert condition["expect"]["name"]=="설정"
    assert client.post(preview,json={"goal":"Open a dialog or a menu"}).json()=={"condition":None}
    assert client.post(preview,json={"goal":"A"*401}).status_code==422
    assert client.post(preview,json={"goal":goal,"url":START["url"]}).status_code==422
    assert client.post(preview,json={"goal":goal}, headers={"origin":"https://example.org"}).status_code==403
    assert not client.get(BASE).json()["runs"]


@pytest.mark.parametrize("checked", [False, True, None])
def test_functional_requires_goal_and_dispatches_only_typed_runner(client, monkeypatch, checked):
    import verified
    import functional
    import discovery
    import vl_engine

    request = dict(**START, discover=True, functional=True)
    assert client.post(BASE, json={**START, "checked":True}).status_code == 422
    assert client.post(BASE, json={**request, "checked":"false"}).status_code == 422
    if checked is not None:
        request["checked"] = checked
    for changes in ({"goal": ""}, {"discover": False}, {"functional": "true"}, {"verify_goal": False}):
        assert client.post(BASE, json={**request, **changes}).status_code == 422

    @contextmanager
    def session(*_):
        yield "test-endpoint", 7, lambda: None

    def probe(address, folder, sid, spec, check, progress):
        assert isinstance(address, vl_engine.DeferredAddress)
        assert address.get() == "test-endpoint"
        assert set(spec) == {"goal", "url", "width", "height"}
        progress(1, 6)
        return dict(functional=True, defect=True, reached=True, steps=[], reason="재현", validation=[{"accepted":True}],
                    plan=dict(actions=[{"op": "press", "value": "Escape"}],
                              checks=[{"kind": "absent", "target": "menu"}]),
                    route=[{"op": "press", "value": "Escape"}], ms=123)

    monkeypatch.setattr(qa_review, "ready", lambda: True)
    monkeypatch.setattr(qa_review, "session", session)
    monkeypatch.setattr(functional if checked is False else verified, "run_agent", probe)
    monkeypatch.setattr(discovery, "replay", lambda *_: dict(status="red", ms=18))
    created = client.post(BASE, json=request)
    assert created.status_code == 202
    path = BASE + "/" + created.json()["id"]
    for _ in range(100):
        report = client.get(path).json()
        if report["status"] != "running":
            break
        time.sleep(.02)
    assert report["status"] == "complete" and report["functional"]
    assert report["load_ms"] == 7 and report["summary"] is None
    regression = report["cases"][0]["regression"]
    assert regression["source"]["status"] == "red" and regression["verified"] is None
    test = client.get(path + "/tests/" + regression["file"])
    assert report["checked"] is (checked is not False)
    expected = b"audit/functional.mjs" if checked is False else b"audit/checked.mjs"
    assert test.status_code == 200 and expected in test.content

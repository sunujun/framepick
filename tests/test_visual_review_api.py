"""Local review routes using a private SQLite library and a deterministic reviewer."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_visual_api import BOX, TARGET, URL, raster, run, upload

import server
import visual_api
import visual_review

READY = {"ready": True, "model": "local-test", "message": "준비됨"}
OFFLINE = {**READY, "ready": False, "message": "로컬 모델이 꺼져 있어요."}
REV = {"revision": 1}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setenv("FRAMEPICK_DATA", str(tmp_path))
    monkeypatch.setattr(
        visual_api, "capture", lambda *_: pytest.fail("unexpected capture")
    )
    monkeypatch.setattr(visual_review, "status", lambda: READY)
    monkeypatch.setattr(
        visual_review, "analyze", lambda *_: pytest.fail("unexpected inference")
    )
    monkeypatch.setattr(server.ai_review, "cancel_screen", lambda _: None)
    server.init()
    with server.db() as con:
        con.execute("INSERT INTO screens(id,title) VALUES(1,'기준')")
        con.execute("INSERT INTO media(id,image) VALUES(1,?)", (raster(),))
        con.execute("INSERT INTO screen_index(screen) VALUES(1)")
    api = TestClient(server.app, headers={"x-framepick": "local"})
    try:
        yield api
    finally:
        api.close()


@pytest.fixture
def model(monkeypatch):
    calls = []

    def analyze(ref, actual, report, details, settings):
        calls.append((ref, actual, report, details, settings))
        return {
            "model": READY["model"],
            "elapsedMs": len(calls),
            "items": [{"region": 1, "category": "data"}]
            if report["changedPixels"]
            else [],
        }

    monkeypatch.setattr(visual_review, "analyze", analyze)
    return calls


def add(client):
    key = upload(client, raster(changed=True)).json()["id"]
    return f"{URL}/{key}"


def saved_count():
    with server.db() as con:
        return con.execute("SELECT COUNT(*) FROM visual_reviews").fetchone()[0]


def test_review_uses_stored_pair_survives_restart_and_offline_mode(
    client, model, monkeypatch
):
    details = {"elements": [{"tag": "button", "w": 20, "h": 44}], "blocked": 0}
    live = raster(changed=True)
    monkeypatch.setattr(visual_api, "capture", lambda _: (live, details))
    path = f"{URL}/{run(client)}"
    # Simulate a database from before reviews were added.
    with server.db() as con:
        con.execute("DROP TABLE visual_reviews")
    server.init()
    monkeypatch.setattr(
        visual_api, "capture", lambda _: pytest.fail("must not revisit URL")
    )
    initial = client.get(path).json()
    assert initial["ai"] == READY and initial["review"] is None
    assert initial["url"] == TARGET["url"] and not model
    output = client.post(path + "/review", json=REV).json()
    assert output["items"][0]["category"] == "data"
    assert model == [(raster(), live, initial["report"], details, initial["settings"])]
    assert saved_count() == 1

    server.init()
    monkeypatch.setattr(visual_review, "status", lambda: OFFLINE)
    restored = client.get(path).json()
    assert restored == {**initial, "ai": OFFLINE, "review": output}
    assert client.post(path + "/review", json=REV).json() == output
    assert len(model) == 1

    monkeypatch.setattr(visual_review, "status", lambda: READY)
    monkeypatch.setattr(visual_review, "VERSION", visual_review.VERSION + ".new")
    assert client.get(path).json()["review"] is None
    second = client.post(path + "/review", json=REV).json()
    assert len(model) == 2 and second != output
    assert saved_count() == 1 and client.get(path).json()["review"] == second


def test_masks_invalidate_review_and_cascade_deletes(client, model):
    path = add(client)
    assert client.post(path + "/review", json=REV).is_success
    assert saved_count() == 1
    assert client.post(path + "/settings", json={**REV, "masks": [BOX]}).is_success
    assert client.get(path).json()["review"] is None and saved_count() == 0
    assert client.post(path + "/review", json=REV).status_code == 409
    assert len(model) == 1
    empty = client.post(path + "/review", json={"revision": 2}).json()
    assert empty["items"] == [] and model[1][4]["masks"] == [BOX]
    assert model[1][2]["changedPixels"] == 0
    assert saved_count() == 1
    assert client.post("/api/screens/1/delete", json=REV).is_success
    assert saved_count() == 0 and client.get(path).status_code == 404


def test_revision_and_local_write_guards(client):
    path = add(client) + "/review"
    assert client.post(path, json=REV, headers={"x-framepick": ""}).status_code == 403
    assert (
        client.post(
            path, json=REV, headers={"origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    assert client.post(path, json={"revision": True}).status_code == 422
    assert client.post(path, json={**REV, "url": TARGET["url"]}).status_code == 422
    assert client.post(path, json={"revision": 2}).status_code == 409
    assert client.post(f"{URL}/99/review", json=REV).status_code == 404


@pytest.mark.parametrize(
    ("state", "error", "code"),
    [
        (OFFLINE, RuntimeError, 503),
        (READY, RuntimeError, 503),
        (READY, TimeoutError, 429),
    ],
)
def test_busy_or_failed_model_never_poison_cache(
    client, monkeypatch, state, error, code
):
    path = add(client)

    def fail(*args):
        raise error("private model output")

    monkeypatch.setattr(visual_review, "status", lambda: state)
    monkeypatch.setattr(visual_review, "analyze", fail)
    result = client.post(path + "/review", json=REV)
    assert result.status_code == code and "private" not in result.text
    if state == OFFLINE:
        assert result.json()["detail"] == state["message"]
    assert client.get(path).json()["review"] is None and saved_count() == 0
    monkeypatch.setattr(visual_review, "status", lambda: READY)
    monkeypatch.setattr(visual_review, "analyze", lambda *_: {"items": []})
    assert client.post(path + "/review", json=REV).is_success


@pytest.mark.parametrize(("action", "expected"), [("settings", 409), ("delete", 404)])
def test_exclusive_inference_does_not_hold_sqlite_and_discards_stale_results(
    client, model, monkeypatch, action, expected
):
    done = add(client)
    first = client.post(done + "/review", json=REV).json()
    path = add(client)
    started, finish = Event(), Event()

    def hold(*args):
        started.set()
        assert finish.wait(5)
        return {"items": []}

    monkeypatch.setattr(visual_review, "analyze", hold)
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(client.post, path + "/review", json=REV)
        try:
            assert started.wait(5)
            assert client.post(path + "/review", json=REV).status_code == 429
            assert client.post(done + "/review", json=REV).json() == first
            assert client.post(path + "/" + action, json=REV).is_success
        finally:
            finish.set()
        assert pending.result(timeout=5).status_code == expected
    assert saved_count() == 1
    assert client.post(done + "/delete", json=REV).is_success
    assert saved_count() == 0

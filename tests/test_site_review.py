"""Exercise the app boundary, redaction and worker lifecycle with an isolated database."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

import server
import site_original as default_classifier
import site_review


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path / "library")
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    monkeypatch.setenv("FRAMEPICK_AI", "off")
    with TestClient(server.app, headers={"x-framepick": "local"}) as local:
        yield local


def wait(client, i, timeout=18):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.get(f"/api/sites/{i}").json()
        if r["status"] not in ("running", "queued"):
            return r
        time.sleep(0.08)
    pytest.fail(f"timeout waiting for job {i}")


def test_sites_request_validation(client):
    path = "/api/sites"
    for url in (
        "file:///etc/hosts",
        "mailto:name@example.org",
        "https://me:password@example.com",
        "http://localhost:4699/",
        "http://[::1]:9222",
        "http://10.0.0.1",
        "http://192.168.10.1",
        "https://example.com/#/?token=secret",
        "https://example.com/?X-Amz-Signature=secret",
        "https://example.com:1234/",
        "https://[bad",
        "https:\\example.com",
    ):
        assert (
            client.post(path, json={"url": url, "allowLocal": True}).status_code == 400
        )
    assert client.post(path, json={"url": "http://localhost:3000"}).status_code == 400
    assert (
        client.post(
            path, json={"url": "https://example.com", "full": "false"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            path,
            json={"url": "https://example.com"},
            headers={"origin": "https://other.example"},
        ).status_code
        == 403
    )
    assert client.get(path).json()["runs"] == []
    assert client.get(path + "/888").status_code == 404


def test_sites_cancel_and_erase(client, monkeypatch):
    launched = threading.Event()

    def fake(_data, stop, stage):
        stage("running")
        launched.set()
        stop.wait(4)
        raise site_review.CheckFailed("canceled")

    monkeypatch.setattr(site_review, "analyze", fake)
    monkeypatch.setattr(site_review, "runtime", lambda: "node")
    path = "/api/sites"

    def enqueue():
        return client.post(
            path, json={"url": "https://example.com/?secret_id=123#demo"}
        ).json()

    a = enqueue()
    assert launched.wait(2)
    b = enqueue()
    assert a["url"] == "https://example.com/" and a["hasParams"]
    assert client.post(path + f"/{a['id']}/delete").status_code == 409
    assert b["status"] == "queued"
    for task in (b, a):
        url = path + "/" + str(task["id"])
        assert client.post(url + "/cancel").json()["status"] == "canceled"
        assert client.post(url + "/delete").is_success
        assert client.get(url + "/image").status_code == 404
    assert client.get(path).json()["runs"] == []


def test_sites_failure_private_and_recoverable(client, monkeypatch):
    def broken(*_):
        raise ValueError("secret_id")

    monkeypatch.setattr(site_review, "analyze", broken)
    monkeypatch.setattr(site_review, "runtime", lambda: "node")
    r = client.post("/api/sites", json={"url": "https://example.com/#secret_id"}).json()
    task = wait(client, r["id"])
    assert "secret_id" not in json.dumps(task)
    assert task["status"] == "failed" and task["error"] and task["result"] is None
    assert client.get("/api/sites").json()["runs"][0]["status"] == "failed"


def test_optional_classifier_failure_keeps_browser_result(monkeypatch):
    def fail(*_):
        raise RuntimeError("model missing")

    def page(*_):
        return {
            "evidence": {"heading": ["private"]},
            "warning": "",
            "timings": {},
        }, b"image"

    monkeypatch.setattr(site_review, "browser", page)
    monkeypatch.setattr(default_classifier, "available", lambda: True)
    monkeypatch.setattr(default_classifier, "classify", fail)
    result, png = site_review.analyze(
        site_review.Target(url="https://example.org"), threading.Event(), lambda _: None
    )
    assert "private" not in json.dumps(result)
    assert "AI" in result["warning"] and png == b"image"
    result, _ = site_review.analyze(
        site_review.Target(url="https://example.org", useAI=False),
        threading.Event(),
        lambda _: None,
    )
    assert result["warning"] == "" and "ai" not in result["timings"]


def test_sites_recover_after_server_restart(client):
    with server.db() as c:
        c.execute("""INSERT INTO web_runs (url,device,full,hasParams,expectText,created,status,stage)
           VALUES('https://example.org','mobile',0,0,'','2026-01-01','running','start')""")
    site_review.shutdown()
    site_review.init()
    assert client.get("/api/sites").json()["runs"][0]["status"] == "canceled"


@pytest.mark.skipif(
    not site_review.runtime(),
    reason="Optional Playwright and Chromium are not installed",
)
def test_sites_capture_import_and_history(client):
    class Demo(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            raw = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>검사</title>
            <main><h1>반갑습니다</h1><img src="data:,"><button>다음</button>
            <a href="/other">private-evidence</a></main></html>""".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(raw)

    with ThreadingHTTPServer(("127.0.0.1", 0), Demo) as local:
        thread = threading.Thread(target=local.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:" + str(local.server_port) + "/"
        try:
            run = client.post(
                "/api/sites",
                json={
                    "url": base + "?q=hidden#view",
                    "device": "mobile",
                    "allowLocal": True,
                    "full": False,
                    "expectText": "반갑습니다",
                },
            ).json()
            assert run["hasParams"] and run["url"] == base
            task = wait(client, run["id"])
        finally:
            local.shutdown()
            thread.join(2)
    assert task["status"] == "done", task
    result = task["result"]
    assert result["finalUrl"] == base and "evidence" not in result
    assert result["dom"]["missingAlt"] == 1 and result["assertion"]["passed"]
    assert result["lighthouse"] is None and result["category"] is None
    path = "/api/sites/" + str(task["id"])
    assert client.get(path + "/image").content.startswith(b"\x89PNG")
    assert not client.get("/api/library").json()["items"]
    saved = client.post(path + "/import").json()
    assert not saved["duplicate"]
    assert client.post(path + "/import").json() == {
        "id": saved["id"],
        "duplicate": True,
    }
    assert client.post(path + "/delete").is_success
    assert client.get(path).status_code == 404
    assert len(client.get("/api/library").json()["items"]) == 1


@pytest.mark.parametrize(
    ("second", "status"),
    [("목록", "agree"), ("상세", "disagree"), (None, "unavailable")],
)
def test_optional_second_opinion_keeps_first_result(
    client, monkeypatch, second, status
):
    def browser(*_):
        return {
            "evidence": {"layout": ["item"], "heading": ["private"]},
            "title": "Example",
            "warning": "",
            "timings": {},
        }, b"png"

    def opinion(raw, evidence, stop):
        assert raw == b"png" and "category" not in evidence
        if second is None:
            raise RuntimeError("second opinion unavailable")
        return second, {}

    monkeypatch.setattr(site_review, "runtime", lambda: True)
    monkeypatch.setattr(site_review, "browser", browser)
    monkeypatch.setattr(default_classifier, "available", lambda: True)
    monkeypatch.setattr(default_classifier, "classify", lambda *_: ("목록", {}))
    monkeypatch.setattr(site_review.viewport_classifier, "classify", opinion)
    r = client.post(
        "/api/sites", json={"url": "https://example.org", "verifyAI": True}
    ).json()
    assert r["verifyAI"] is True
    run = wait(client, r["id"])
    assert run["status"] == "done" and run["verifyAI"]
    result = run["result"]
    assert result["category"] == "목록"
    assert result["crossCheck"] == {"status": status, "category": second}
    assert "ai" in result["timings"] and "private" not in json.dumps(result)


@pytest.mark.parametrize(
    ("use", "verify"), [(False, False), (False, True), (True, False)]
)
def test_no_extra_inference_without_opt_in(client, monkeypatch, use, verify):
    monkeypatch.setattr(site_review, "runtime", lambda: True)
    monkeypatch.setattr(
        site_review, "browser", lambda *_: ({"timings": {}, "title": "Example"}, b"png")
    )
    monkeypatch.setattr(default_classifier, "available", lambda: True)
    monkeypatch.setattr(default_classifier, "classify", lambda *_: ("목록", {}))
    monkeypatch.setattr(
        site_review.viewport_classifier,
        "classify",
        lambda *_: pytest.fail("unrequested second pass"),
    )
    r = client.post(
        "/api/sites",
        json={"url": "https://example.org", "verifyAI": verify, "useAI": use},
    ).json()
    run = wait(client, r["id"])
    assert run["status"] == "done" and not run["verifyAI"]
    assert "crossCheck" not in run["result"]
    assert bool(run["result"].get("category")) == use


@pytest.mark.parametrize("port", [4806, 4807, 4809, 4811, 4813, 4815, 4817, 4819, 4821, 14807])
def test_tracking_server_ports_are_protected(client, monkeypatch, port):
    monkeypatch.setenv("FRAMEPICK_TRACKING_PORT", "14807")
    r = client.post(
        "/api/sites", json={"url": f"http://localhost:{port}/", "allowLocal": True}
    )
    assert r.status_code == 400

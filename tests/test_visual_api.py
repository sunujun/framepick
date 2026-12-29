"""Visual comparison endpoints with isolated SQLite storage and no browser/network."""

import base64
import io
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import server
import visual_api

URL = "/api/visual"
TARGET = {"screen": 1, "url": "http://127.0.0.1:4327/", "width": 320, "height": 400}
BOX = {"x": 20, "y": 10, "w": 32, "h": 20}
ORIGINAL_CAPTURE = visual_api.capture


def raster(size=(320, 400), changed=False, fmt="PNG"):
    image = Image.new("RGB", size, "white")
    if changed:
        image.paste("#bfbfbf", (20, 10, 52, 30))
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setenv("FRAMEPICK_DATA", str(tmp_path))
    monkeypatch.setenv("FRAMEPICK_PORT", "5749")
    monkeypatch.setenv("FRAMEPICK_TRACKING_PORT", "5750")
    monkeypatch.setattr(server.ai_review, "cancel_screen", lambda _: None)
    monkeypatch.setattr(
        visual_api, "capture", lambda *_: pytest.fail("Unexpected capture")
    )
    # Initialize only the library, without starting unrelated AI/QA services.
    server.init()
    with server.db() as con:
        for key in (1, 2):
            con.execute(
                "INSERT INTO screens(id,title) VALUES(?,?)", (key, f"화면 {key}")
            )
            con.execute("INSERT INTO media(id,image) VALUES(?,?)", (key, raster()))
    local = TestClient(server.app, headers={"x-framepick": "local"})
    try:
        yield local
    finally:
        local.close()


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def capture(spec):
        calls.append(spec.url)
        return raster((spec.width, spec.height), True), {
            "overflowX": 16,
            "overflow": [],
            "elements": [],
            "unstable": [BOX],
            "blocked": 1,
        }

    monkeypatch.setattr(visual_api, "capture", capture)
    return calls


def run(client, **overrides):
    response = client.post(URL, json={**TARGET, **overrides})
    assert response.status_code == 200, response.text
    return response.json()["id"]


def upload(client, raw):
    return client.post(
        URL + "/upload",
        data={"screen": "1", "threshold": "26"},
        files={"file": ("screen", raw, "application/octet-stream")},
    )


def test_local_only_guard_and_missing_ids(client):
    def post(**kwargs):
        return client.post(URL, json=TARGET, **kwargs)

    assert post(headers={"origin": "https://other.invalid"}).status_code == 403
    assert post(headers={"x-framepick": ""}).status_code == 403
    assert client.post(URL, json=dict(TARGET, screen=99)).status_code == 404
    for suffix in ("", "/image", "/overlay"):
        assert client.get(f"{URL}/99{suffix}").status_code == 404
    assert client.get(URL + "/99/other").status_code == 422
    for suffix in ("settings", "delete"):
        assert (
            client.post(f"{URL}/99/{suffix}", json={"revision": 1}).status_code == 404
        )
    assert client.get(URL).json() == []


def test_invalid_targets_do_not_reach_browser(client):
    for url in (
        "file:///tmp/ui",
        "https://example.org/",
        "http://192.168.1.5:4000/",
        "http://localhost.evil.invalid:4327/",
        "http://localhost:4327@other.invalid/",
        "http://user:password@localhost:4327/",
        "http://127.0.0.1:4327/\\evil",
        "http://localhost:4327/?access_token=x",
        "http://localhost:4327/?api%5Fkey=x",
        "http://localhost:4327/#/home?PASSWORD=x",
        "http://localhost:4327/?auth=x",
        *(
            f"http://localhost:{port}/"
            for port in (80, 1023, 4699, 5054, 5749, 5750, 9222, 65536)
        ),
    ):
        assert client.post(URL, json=dict(TARGET, url=url)).status_code == 422, url
    for patch in (
        {"width": 319},
        {"height": 3001},
        {"width": "320"},
        {"screen": True},
        {"threshold": 121},
        {"masks": [BOX] * 41},
        {"masks": [{**BOX, "w": 0}]},
        {"masks": [{**BOX, "y": -1}]},
        {"unknown": 1},
    ):
        assert client.post(URL, json={**TARGET, **patch}).status_code == 422


def test_busy_and_capture_error_leave_no_history(client, monkeypatch):
    with visual_api.capacity(), visual_api.capacity():
        assert client.post(URL, json=TARGET).status_code == 429
        assert upload(client, raster()).status_code == 429

    # Use the real decoder for the Node response, but never spawn a browser.
    def fake_process(*args, **kwargs):
        class Fake:
            def communicate(self, data, timeout):
                assert set(json.loads(data)) == {"url", "width", "height"}
                result = {
                    "png": base64.b64encode(raster((321, 400))).decode(),
                    "overflowX": 0,
                    "overflow": [],
                    "elements": [],
                    "unstable": [],
                    "blocked": 0,
                }
                return json.dumps(result).encode(), b""

        return Fake()

    monkeypatch.setattr(visual_api.subprocess, "Popen", fake_process)
    monkeypatch.setattr(visual_api, "capture", ORIGINAL_CAPTURE)
    assert client.post(URL, json=TARGET).status_code == 502
    assert client.get(URL).json() == []


def test_manual_normalization_and_errors(client):
    assert upload(client, b"invalid").status_code == 422
    assert upload(client, raster((2561, 96))).status_code == 422
    assert upload(client, raster((96, 3001))).status_code == 422
    assert client.get(URL).json() == []
    for _ in range(2):
        rid = upload(client, raster(fmt="JPEG")).json()["id"]
        row = client.get(f"{URL}/{rid}").json()
        assert row["url"] == "" and "prior" not in row
        assert row["details"]["overflowX"] is None
        assert row["report"]["changePercent"] == 0
        img = client.get(f"{URL}/{rid}/image")
        assert img.headers["content-type"] == "image/png"
        assert "no-store" in img.headers["cache-control"]
        with Image.open(io.BytesIO(img.content)) as decoded:
            assert decoded.format == "PNG" and decoded.size == (320, 400)


def test_settings_rescore_stored_capture_and_optimistic_revision(client, captured):
    key = run(client)
    path = f"{URL}/{key}"
    row = client.get(path).json()
    assert row["revision"] == 1 and row["report"]["changedPixels"] == 640
    assert row["details"]["overflowX"] == 16 and row["details"]["unstable"] == [BOX]
    first = client.get(path + "/overlay?v=1").content
    assert Image.open(io.BytesIO(first)).getpixel((20, 10))[3] > 0
    body = {"revision": 1, "masks": [BOX]}
    assert client.post(path + "/settings", json=body).is_success
    row = client.get(path).json()
    assert row["revision"] == 2 and row["settings"] == {"threshold": 26, "masks": [BOX]}
    assert row["report"]["maskedPixels"] == 640 and row["report"]["changePercent"] == 0
    assert client.get(path + "/overlay?v=1").status_code == 409
    second = client.get(path + "/overlay?v=2").content
    assert Image.open(io.BytesIO(second)).getpixel((20, 10))[3] == 0
    assert client.post(path + "/settings", json=body).status_code == 409
    assert client.post(path + "/delete", json={"revision": 1}).status_code == 409
    full = {"revision": 2, "masks": [{"x": 0, "y": 0, "w": 320, "h": 400}]}
    assert client.post(path + "/settings", json=full).status_code == 422
    assert client.get(path).json() == row
    assert client.post(
        path + "/settings", json={"revision": 2, "threshold": 80}
    ).is_success
    report = client.get(path).json()["report"]
    assert report["maskedPixels"] == report["changedPixels"] == 0
    assert captured == [TARGET["url"]]
    assert client.post(path + "/delete", json={"revision": 3}).is_success
    assert client.get(path + "/image").status_code == 404
    assert client.get(URL).json() == []


def test_prior_matches_all_conditions_and_screen_cascades(client, captured):
    first = run(client)
    for changes in (
        {"threshold": 50},
        {"url": "http://localhost:4327/?view=board"},
        {"width": 360},
        {"height": 440},
        {"masks": [BOX]},
    ):
        assert "prior" not in client.get(f"{URL}/{run(client, **changes)}").json()
    other = run(client, screen=2)
    assert "prior" not in client.get(f"{URL}/{other}").json()
    current = run(client)
    assert client.get(f"{URL}/{current}").json()["prior"] == {
        "id": first,
        "changePercent": 0.5,
    }
    latest = run(client)
    assert client.get(f"{URL}/{latest}").json()["prior"]["id"] == current
    assert client.get(URL).json()[0]["id"] == latest
    assert client.post("/api/screens/1/delete", json={"revision": 1}).is_success
    assert [r["id"] for r in client.get(URL).json()] == [other]
    assert client.get(f"{URL}/{current}/overlay").status_code == 404


def test_race_during_scoring_allows_exactly_one_write(client, captured, monkeypatch):
    path = f"{URL}/{run(client)}"
    barrier = Barrier(2, timeout=5)
    compare = visual_api.compare

    def synchronized(*args, **kwargs):
        barrier.wait()
        return compare(*args, **kwargs)

    def adjust(threshold):
        return client.post(
            path + "/settings", json={"revision": 1, "threshold": threshold}
        ).status_code

    monkeypatch.setattr(visual_api, "compare", synchronized)
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(adjust, [10, 100]))
    assert sorted(codes) == [200, 409]
    row = client.get(path).json()
    assert row["revision"] == 2
    assert row["settings"]["threshold"] == [10, 100][codes.index(200)]
    assert captured == [TARGET["url"]]


def test_reference_deleted_during_capture_is_not_saved(client, monkeypatch):
    def remove_reference(spec):
        with server.db() as con:
            con.execute("DELETE FROM screens WHERE id=?", (spec.screen,))
        return raster(), {}

    monkeypatch.setattr(visual_api, "capture", remove_reference)
    assert client.post(URL, json=TARGET).status_code == 404
    assert client.get(URL).json() == []

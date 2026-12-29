"""Integration boundaries for private model comparisons. No GPU or downloads."""

import csv
import io
import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import compare_inference as inference
import compare_jobs
import compare_run as run
import compare_store as store
import server
from vision import CATEGORIES

HEADERS = {"X-Framepick": "local"}
URL = "/api/comparisons"
KEYS = ["qwen4", "gemma4"]


@pytest.fixture
def manifest(tmp_path):
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    rows = []
    for i, (color, label) in enumerate([("red", "목록"), ("green", "설정")], 1):
        img = Image.new("RGB", (1240, 850), color)
        img.save(fixture / f"img{i}.png")
        rows.append(
            {
                "id": f"private-{i}",
                "label": label,
                "image": f"img{i}.png",
                "url": f"https://sample{i}.invalid/private?query=secret#fragment",
                "note": f"private note {i}",
            }
        )
    src = fixture / "dataset.json"
    src.write_text(json.dumps({"items": rows}))
    return src


@pytest.fixture
def fake(tmp_path, monkeypatch):
    data = tmp_path / "local"
    history = []

    @contextmanager
    def model(key, cancel=None):
        def predict(raw):
            history.append((key, raw))
            return {"predicted": "목록", "ms": 12.5, "peak_mib": 125.5, "error": None}

        yield 2345, predict

    monkeypatch.setattr(server, "DATA", data)
    monkeypatch.setattr(run, "DATA", data)
    monkeypatch.setattr(
        run, "_system", lambda key: "34359738368" if key == "hw.memsize" else "Mac"
    )
    monkeypatch.setattr(run, "verify", lambda keys, checkpoint=None: None)
    monkeypatch.setattr(inference, "model_server", model)
    monkeypatch.setattr(
        compare_jobs,
        "installed",
        lambda: [{"id": k, "name": k, "ready": True} for k in KEYS],
    )
    monkeypatch.setattr(
        run.model_metrics,
        "track",
        lambda *a: {
            "experiment_id": "1",
            "parent_id": "a" * 32,
            "children": {k: "b" * 32 for k in KEYS},
        },
    )
    return data, history


def experiment(data, manifest):
    with run.exclusive(data):
        report = run.begin(data, manifest, KEYS, "로컬 비교")
        run.measure(data, report)
    return report


def test_decoding_includes_only_model_output():
    assert tuple(inference.CLASSES.values()) == CATEGORIES
    request = inference.request_body(b"pixel-bytes")
    assert not request["cache_prompt"] and request["temperature"] == 0
    assert len(request["messages"]) == 1
    assert not any(s in str(request) for s in ("private-", "secret", "sample1.invalid"))
    for label, category in inference.CLASSES.items():
        choice = {"message": {"content": json.dumps({"category": label})}}
        assert inference.parse_prediction({"choices": [choice]}) == category
        with pytest.raises(ValueError):
            inference.parse_prediction(
                {"choices": [{**choice, "finish_reason": "length"}]}
            )


@pytest.mark.parametrize(
    "patch",
    [
        {"label": "모름"},
        {"id": "../foo"},
        {"id": "PRIVATE-1"},
        {"image": "../fixture-no.png"},
        {"image": "img1.png"},
        {"image": "/etc/hosts"},
        {"url": "https://foo:pw@site.invalid"},
        {"url": "javascript:bad()"},
        {"label": ["목록"]},
    ],
)
def test_manifest_invalid_before_inference(fake, manifest, patch):
    data, history = fake
    content = json.loads(manifest.read_text())
    content["items"][1].update(patch)
    manifest.write_text(json.dumps(content))
    with pytest.raises(ValueError):
        experiment(data, manifest)
    assert not history
    assert not list((data / "comparisons").glob("*/report.json"))


def test_reproducible_input_and_api(fake, manifest):
    data, history = fake
    report = experiment(data, manifest)
    assert len(history) == 4
    assert [v[1] for v in history[:2]] == [v[1] for v in history[2:]]
    assert "secret" not in json.dumps(report)
    assert "fragment" not in json.dumps(report)
    assert report["models"][0]["accuracy"] == 50
    assert report["models"][0]["load_ms"] == 2345
    assert report["models"][0]["median_ms"] == 12.5
    root = data / "comparisons" / report["id"]
    with TestClient(server.app) as client:
        assert len(client.get(URL).json()["runs"]) == 1
        prefix = URL + "/" + report["id"]
        response = client.get(prefix)
        assert "no-store" in response.headers["cache-control"]
        detail = response.json()
        assert detail["mlflow"].endswith("a" * 32)
        assert detail["active_id"] is None
        assert client.get(URL + "/active").json() == {"active_id": None}
        assert detail["samples"][0]["host"] == "sample1.invalid"
        assert set(detail["samples"][1]["predictions"]) == set(KEYS)
        image_url = detail["samples"][0]["image"]
        img = client.get(image_url)
        assert img.content == history[0][1]
        assert Image.open(io.BytesIO(img.content)).width == inference.MAX_EDGE
        assert client.get(prefix + "/images/other.jpg").status_code == 404
        assert client.get(URL + "/fake").status_code == 404
        download = client.get(detail["csv"])
        text = download.content.decode("utf-8-sig")
        assert len(list(csv.DictReader(io.StringIO(text)))) == 4
        assert not any(
            private in text for private in ("private-", "sample1", "secret", "note")
        )
        assert client.post(prefix + "/repeat", json={"models": KEYS}).status_code == 403
        assert (
            client.post(
                prefix + "/repeat",
                json={"models": KEYS},
                headers={**HEADERS, "origin": "https://invalid.example"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                prefix + "/repeat", json={"models": ["qwen4", "qwen4"]}, headers=HEADERS
            ).status_code
            == 409
        )
        assert (
            client.post(
                prefix + "/repeat",
                json={"models": KEYS, "path": "secret"},
                headers=HEADERS,
            ).status_code
            == 422
        )
        proof = root / "images" / "private-1.jpg"
        proof.write_bytes(b"tampered")
        assert client.get(image_url).status_code == 404
        assert (
            client.post(
                prefix + "/repeat", json={"models": KEYS}, headers=HEADERS
            ).status_code
            == 409
        )


def test_replay_uses_exact_images_and_immutable_truth(fake, manifest):
    data, history = fake
    first = experiment(data, manifest)
    manifest.unlink()
    with run.exclusive(data):
        second = run.replay(data, first, KEYS[::-1])
        run.measure(data, second)
    assert first["id"] != second["id"]
    assert first["params"]["dataset_sha256"] == second["params"]["dataset_sha256"]
    assert [r[1] for r in history[:4]] == [r[1] for r in history[4:]]
    assert [m["id"] for m in second["models"]] == KEYS[::-1]


def test_replay_concurrency_and_cancel(fake, manifest, monkeypatch):
    data, _ = fake
    first = experiment(data, manifest)
    entered, go = Event(), Event()

    def synchronize(_, checkpoint=None):
        entered.set()
        go.wait(timeout=4)

    monkeypatch.setattr(run, "verify", synchronize)
    with TestClient(server.app, headers=HEADERS) as client:
        path = URL + "/" + first["id"]
        response = client.post(path + "/repeat", json={"models": KEYS})
        assert response.status_code == 202
        key = response.json()["id"]
        assert entered.wait(timeout=3)
        try:
            current = client.get(URL + "/" + key).json()
            assert current["status"] == "running" and current["can_stop"]
            assert client.get(path).json()["active_id"] == key
            assert client.get(URL + "/active").json() == {"active_id": key}
            assert (
                client.post(path + "/repeat", json={"models": KEYS}).status_code == 409
            )
            with pytest.raises(ValueError), run.exclusive(data):
                pass
            assert client.post(path + "/stop", json={}).status_code == 409
            assert client.post(URL + "/" + key + "/stop", json={}).status_code == 200
        finally:
            go.set()
    assert store.load_report(data, key)["status"] == "failed"
    assert store.load_report(data, first["id"]) == first
    assert not store.runner_active(data)
    failed = store.load_report(data, key)
    with pytest.raises(ValueError):
        run.publish(data, failed)
    assert store.load_report(data, key) == failed


def test_track_retry_does_not_repeat_inference(fake, manifest, monkeypatch):
    data, history = fake
    with monkeypatch.context() as patch:

        def reject(*_):
            raise OSError("cannot store")

        patch.setattr(run.model_metrics, "track", reject)
        with pytest.raises(RuntimeError, match="--track"):
            experiment(data, manifest)
    before = history.copy()
    path = next((data / "comparisons").glob("*/report.json"))
    report = json.loads(path.read_text())
    assert report["status"] == "complete" and "tracking" not in report
    run.publish(data, report)
    run.publish(data, report)
    assert history == before and report["tracking"]["parent_id"] == "a" * 32
    assert store.load_report(data, report["id"])["error"] is None


def test_interrupted_cli_does_not_block_web(fake, manifest):
    data, _ = fake
    with run.exclusive(data):
        record = run.begin(data, manifest, KEYS, "")
        assert store.load_report(data, record["id"])["status"] == "running"
    assert store.load_report(data, record["id"])["status"] == "failed"
    with run.exclusive(data):
        assert store.load_report(data, record["id"])["status"] == "failed"


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS physical footprint")
def test_footprint_of_current_process_is_measured():
    with inference.Sampler(os.getpid()) as sampler:
        pass
    assert sampler.peak_mib > 1


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--models", "qwen4"],
        ["f", "--models", "qwen4", "qwen4"],
        ["--track", "../"],
        ["--prepare", "f"],
    ],
)
def test_cli_rejects_wrong_commands(args):
    with pytest.raises(SystemExit) as e:
        run.parse_args(args)
    assert e.value.code == 2


def test_board_run_uses_only_selected_verified_pixels_and_labels(fake, manifest):
    import sqlite3

    data, _ = fake
    with TestClient(server.app, headers=HEADERS) as client:
        db = sqlite3.connect(data / "library.sqlite3")
        try:
            db.execute(
                "INSERT INTO boards(id,title,color) VALUES (1,'board-private','#fff')"
            )
            for i in range(1, 3):
                db.execute(
                    """INSERT INTO screens(id,title,category,verified,notes) VALUES
                    (?, 'private title', '목록', ?, 'private notes')""",
                    (i, int(i == 1)),
                )
                db.execute("INSERT INTO pins VALUES (?,1)", (i,))
                db.execute(
                    "INSERT INTO media(id,image) VALUES (?,?)",
                    (i, (manifest.parent / f"img{i}.png").read_bytes()),
                )
            db.commit()
        finally:
            db.close()
        route = URL + "/sources/boards"
        board = client.get(route).json()["boards"][0]
        assert board["total"] == 2 and board["verified"] == 1
        payload = {"models": KEYS, "verified": 1, "version": board["version"]}
        assert (
            client.post(route + "/1", json={**payload, "verified": 2}).status_code
            == 409
        )
        with sqlite3.connect(data / "library.sqlite3") as db:
            db.execute(
                "UPDATE screens SET revision=revision+1,category='목록' WHERE id=1"
            )
        assert client.post(route + "/1", json=payload).status_code == 409
        payload["version"] = client.get(route).json()["boards"][0]["version"]
        started = client.post(route + "/1", json=payload)
        assert started.status_code == 202
        key = started.json()["id"]
        worker = compare_jobs.jobs.worker
        if worker:
            worker.join(timeout=3)
        detail = client.get(URL + "/" + key).json()
        assert detail["count"] == 1
        assert detail["status"] == "complete"
        assert not any(
            k in json.dumps(detail)
            for k in ("board-private", "private notes", "private title")
        )
        assert detail["samples"][0]["label"] == "목록"


def test_interrupt_is_scoped_to_the_worker_process():
    from types import SimpleNamespace

    cancel, done, killed = Event(), Event(), Event()
    proc = SimpleNamespace(poll=lambda: None, kill=killed.set)
    cancel.set()
    inference._cancel_process(proc, cancel, done)
    assert killed.is_set()
    killed.clear()
    done.set()
    inference._cancel_process(proc, cancel, done)
    assert not killed.is_set()


def test_report_surfaces_system_sleep_as_bad_timing(fake, manifest, monkeypatch):
    data, _ = fake
    readings = iter((1000, 1000, 1060, 1060, 1060))
    monkeypatch.setattr(run, "_clock_offset", lambda: next(readings))
    report = experiment(data, manifest)
    assert report["params"]["timing_valid"] is False
    assert report["status"] == "complete"
    assert "잠자기" in store.expose(report)["error"]
    assert report["models"][0]["done"] == 2


@pytest.mark.parametrize(
    ("keys", "needed"),
    [
        (["qwen4"], "qwen4"),
        (["lazy", "queued"], "qwen4 qwen8"),
        (["qwen4", "gemma4"], "qwen4 gemma4"),
    ],
)
def test_missing_runtime_names_only_requested_weights(monkeypatch, keys, needed):
    monkeypatch.setattr(run.setup_vl, "valid_runtime", lambda _: False)
    with pytest.raises(ValueError) as exc:
        run.verify(keys)
    assert str(exc.value).endswith("./framepick compare --prepare --models " + needed)


def test_track_missing_run_has_actionable_message(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "DATA", tmp_path)
    with pytest.raises(ValueError, match="비교 기록.*FRAMEPICK_DATA"):
        run.main(["--track", "20260101-000000-abcdef01"])


def test_published_example_can_be_read_without_private_data(tmp_path):
    manifest_path = Path(__file__).resolve().parents[1] / "docs/demo/dataset.json"
    samples, digest = store.freeze(manifest_path, tmp_path / "images")
    assert len(digest) == 64
    assert [s["label"] for s in samples] == ["목록"]


def test_surface_protocol_uses_only_the_enabled_queue_and_loader(fake, manifest):
    data, _ = fake
    with run.exclusive(data):
        report = run.begin(data, manifest, ["search", "surface"], "")
    assert "4장, 12초" not in report["protocol"]
    assert "3장 또는 8초" in report["protocol"]
    assert "mmap for search, surface" in report["params"]["runtime"]
    assert [m["params"]["policy"] for m in store.expose(report)["models"]] == [
        "qwen-search-surface-v2",
        "qwen-search-task-v2",
    ]

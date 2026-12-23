"""Exercise Qwen handover, queueing and accounting without loading weights."""

from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import pytest

import compare_inference as ci
import compare_lazy as lm
import compare_models
import model_metrics


@pytest.fixture
def runtime(monkeypatch):
    history = []
    active = []
    scores = []

    def sample(self, *, mandatory=False):
        self.peak = max(self.peak, 4 if self.key == lm.FOUR else 7)

    def peak(self, release=False):
        assert self.peak
        self.peak, value = 0, self.peak
        return value

    @contextmanager
    def slot(key, cancel, *, warmup, observe):
        assert not active
        active.append(key)
        observe.key = key
        sample(observe)
        history.append(("open", key, warmup))
        try:
            yield SimpleNamespace(key=key, load_ms=2)
        finally:
            history.append(("exit", active.pop()))

    def query(current, body, score=False):
        assert current.key == active[0]
        assert (current.key == lm.FOUR) == score
        history.append(("query", current.key, body))
        if score:
            value = scores.pop(0)
            return ("도구", None, value, 0)
        return ("편집", None, None, 0)

    monkeypatch.setattr(lm.Footprint, "_sample", sample)
    monkeypatch.setattr(lm.Footprint, "finish", peak)
    monkeypatch.setattr(ci, "_slot", slot)
    monkeypatch.setattr(ci, "_query", query)
    # Deterministic fake process latencies.
    monkeypatch.setattr(lm, "_elapsed", lambda _: 1.0)
    yield scores, history
    assert not active


def _jobs(scores, values, queued, stop=None):
    scores.extend(values)
    with lm.session(stop) as engine:
        out = list(engine.evaluate(lambda i: bytes([i]), len(values), queued))
    return out


@pytest.mark.parametrize("queued", [True, False])
def test_never_start_eight_without_uncertain_screen(runtime, queued):
    scores, history = runtime
    rows = _jobs(scores, [1, 0.999, 0.99999], queued)
    assert [h for h in history if h[0] == "open"] == [("open", "qwen4", True)]
    for _, r in rows:
        assert not r["reviewed"] and r["peak8_mib"] is None
        assert r["peak_mib"] == 4 and r["switch_ms"] == r["wait_ms"] == 0


@pytest.mark.parametrize("queued", [True, False])
def test_only_requested_screens_and_one_at_a_time(runtime, queued):
    scores, history = runtime
    output = _jobs(scores, [0.1, 1, None, 0.999, 0.8], queued)
    assert [n for n, _ in output] == ([1, 3, 0, 2, 4] if queued else list(range(5)))
    calls = [h[1:] for h in history if h[0] == "open"]
    assert calls == [("qwen4", True), ("qwen8", False)] + (
        [] if queued else [("qwen4", False), ("qwen8", False)] * 2
    )
    checks = [h[2] for h in history if h[:2] == ("query", lm.EIGHT)]
    assert checks == [ci.request_body(bytes([i])) for i in (0, 2, 4)]
    rows = [r for _, r in sorted(output)]
    assert [r["predicted"] for r in rows] == ["편집", "도구", "편집", "도구", "편집"]
    assert [r["peak_mib"] for r in rows] == [7, 4, 7, 4, 7]
    assert all(bool(r["wait_ms"]) == (queued and r["reviewed"]) for r in rows)
    assert sum(bool(r["load8_ms"]) for r in rows) == (1 if queued else 3)
    assert sum(bool(r["load4_ms"]) for r in rows) == (0 if queued else 2)


@pytest.mark.parametrize("queued", [True, False])
def test_cancel_before_loading_reviewer(runtime, queued, monkeypatch):
    scores, history = runtime
    stop = Event()
    query = ci._query

    def cancel(*a, **kw):
        answer = query(*a, **kw)
        stop.set()
        return answer

    monkeypatch.setattr(ci, "_query", cancel)
    with pytest.raises(RuntimeError, match="중단"):
        _jobs(scores, [0.01], queued, stop)
    assert history[-1] == ("exit", "qwen4")
    assert all(h[1] != "qwen8" for h in history)


def test_queue_read_failure_closes_model(runtime):
    scores, history = runtime
    scores.append(0.1)
    reads = iter([b"pixels", None])

    def read(_):
        raw = next(reads)
        if not raw:
            raise ValueError("modified")
        return raw

    with pytest.raises(ValueError, match="modified"), lm.session() as engine:
        list(engine.evaluate(read, 1, True))
    assert history[-1] == ("exit", "qwen4")
    assert not any(h[1] == "qwen8" for h in history)


@pytest.mark.parametrize("key", ["lazy", "queued"])
def test_route_log_verifies_model_handover_and_peak_contract(runtime, key):
    scores, _ = runtime
    out = _jobs(scores, [0.1, 1, 0.1], key == "queued")
    rows = [
        dict(r, id=str(i), label="도구" if i == 1 else "편집", ms=100)
        for i, r in sorted(out)
    ]
    model_metrics.validate_switches(rows, key)
    model = {
        "id": key,
        "rows": rows,
        "params": {"threshold": 0.999},
        "status": "complete",
        "prepare_ms": 30,
        "batch_wall_ms": 345,
    }
    report = {"models": [model], "count": 3, "status": "complete"}
    _, ordered, stats = model_metrics._paired(report)[key]
    assert [r["id"] for r in ordered] == ["0", "1", "2"]
    assert stats["reload4_count"] == int(key == "lazy")
    assert stats["load8_count"] == (1 if key == "queued" else 2)
    assert stats["wait_mean_ms"] == int(key == "queued")
    assert stats["service_total_ms"] == 300
    assert stats["batch_wall_ms"] == 345
    assert stats["first_errors"] == stats["routed_errors"] == stats["fixed"] == 2
    assert stats["peak_mib"] == 7
    assert stats["peak4_mib"] == 4 and stats["peak8_mib"] == 7
    predictions = list(model_metrics._predictions(rows))
    assert set(compare_models.SWITCH_FIELDS) <= predictions[0].keys()
    assert compare_models.dependencies([key, "qwen4", "cascade"]) == ["qwen4", "qwen8"]
    for i, field, value in [
        (0, "ms", 0),
        (0, "load8_ms", 0),
        (1, "load8_ms", 1),
        (1, "wait_ms", 1),
        (0, "peak_mib", 11),
        (0, "switch_ms", 0),
        (1, "peak8_mib", 1),
        (2, "unload_ms", None),
        (1, "peak4_mib", 0),
    ]:
        bad = [dict(r) for r in rows]
        bad[i][field] = value
        with pytest.raises(ValueError, match="모델 교체"):
            model_metrics.validate_switches(bad, key)


def test_reviewer_crash_leaves_no_model(runtime, monkeypatch):
    scores, history = runtime
    query = ci._query

    def fault(current, *a, **kw):
        if current.key == lm.EIGHT:
            raise TimeoutError("offline")
        return query(current, *a, **kw)

    monkeypatch.setattr(ci, "_query", fault)
    with pytest.raises(TimeoutError):
        _jobs(scores, [0.1], True)
    assert history[-1] == ("exit", "qwen8")


def test_release_happens_before_8b_load_even_on_start_failure(runtime, monkeypatch):
    scores, history = runtime
    slot = ci._slot

    @contextmanager
    def fail(key, *a, **kw):
        if key == lm.EIGHT:
            assert history[-1] == ("exit", "qwen4")
            raise RuntimeError("missing reviewer")
        with slot(key, *a, **kw) as server:
            yield server

    monkeypatch.setattr(ci, "_slot", fail)
    with pytest.raises(RuntimeError, match="missing reviewer"):
        _jobs(scores, [0.1], False)


def test_unlabeled_queue_is_read_only_and_keeps_input_numbers(
    runtime, monkeypatch, tmp_path
):
    import classify_screen as screen

    scores, _ = runtime
    scores.extend([0.4, 1, 1])
    monkeypatch.setattr(screen.compare_run, "verify", lambda _: None)
    monkeypatch.setattr(screen.compare_store, "normalize", lambda x: bytes([x]))
    rows = list(screen.classify_many(tmp_path, [1, 2, 3]))
    assert [r["input"] for r in rows] == [2, 3, 1]
    assert all(r["mode"] == "queued" and "label" not in r for r in rows)
    assert not list(tmp_path.glob("comparisons/*/report.json"))
    assert not (tmp_path / "library.sqlite3").exists()


def test_unlabeled_queue_rejects_changed_image(runtime, monkeypatch, tmp_path):
    import classify_screen as screen

    scores, _ = runtime
    scores.extend([0.2, 1])
    monkeypatch.setattr(screen.compare_run, "verify", lambda _: None)
    pixels = iter([b"one", b"two", b"different"])
    monkeypatch.setattr(screen.compare_store, "normalize", lambda _: next(pixels))
    with pytest.raises(ValueError, match="변경"):
        list(screen.classify_many(tmp_path, [1, 2]))


def test_csv_keeps_input_number_when_earlier_review_is_pending():
    import csv
    import io

    import compare_store

    report = {
        "samples": [{"id": "hold"}, {"id": "done"}],
        "models": [
            {
                "id": "queued",
                "rows": [
                    {
                        "id": "done",
                        "label": "도구",
                        "predicted": "도구",
                        "ms": 10,
                        "peak_mib": 45,
                        "error": None,
                    }
                ],
            }
        ],
    }
    rows = list(
        csv.DictReader(
            io.StringIO(compare_store.csv_output(report).decode("utf-8-sig"))
        )
    )
    assert rows[0]["sample"] == "2"


def test_cancel_while_waiting_for_regular_review(tmp_path):
    import compare_run
    import vl_engine

    def stop():
        raise compare_run.Cancelled

    with (
        vl_engine._serial,
        pytest.raises(compare_run.Cancelled),
        vl_engine.reserve_for_comparison(tmp_path, stop),
    ):
        pytest.fail("should not start")
    assert not vl_engine._serial.locked()


def test_model_lifetime_lock_respects_active_and_idle_web_server(monkeypatch, tmp_path):
    import compare_run
    import inference_lease
    import vl_engine

    monkeypatch.setenv("FRAMEPICK_DATA", str(tmp_path))
    done = Event()

    class Child:
        def poll(self):
            return 0 if done.is_set() else None

        def terminate(self):
            done.set()

        def wait(self, timeout):
            assert done.is_set()

    monkeypatch.setattr(vl_engine, "_process", Child())
    monkeypatch.setattr(vl_engine, "_lease", inference_lease.acquire(tmp_path))
    with pytest.raises(RuntimeError):
        inference_lease.acquire(tmp_path)
    vl_engine._release()
    with compare_run.exclusive(tmp_path):
        assert done.wait(2)
        with vl_engine.reserve_for_comparison(tmp_path):
            assert vl_engine._process is None
            with pytest.raises(RuntimeError):
                inference_lease.acquire(tmp_path)
    with inference_lease.acquire(tmp_path):
        assert not inference_lease.comparison_pending(tmp_path)


def test_queued_progress_does_not_expose_pending_as_final(runtime):
    scores, _ = runtime
    scores.extend([0.1, 0.2, 1])
    progress = []
    with lm.session() as engine:
        for i, r in engine.evaluate(
            lambda i: b"pixels", 3, True, lambda: progress.append("waiting")
        ):
            progress.append((i, r["reviewed"]))
    assert progress == ["waiting", "waiting", (2, False), (0, True), (1, True)]


def test_progress_and_order_survive_export_and_local_tracking(
    runtime, monkeypatch, tmp_path
):
    import json
    import time

    from PIL import Image

    import compare_run
    import compare_store as store
    import site_experiments

    scores, _ = runtime
    scores.extend([0.5, 1, 0.6] * 2)
    manifest = tmp_path / "dataset.json"
    items = []
    for i, color in enumerate(["red", "green", "blue"]):
        path = tmp_path / f"{i}.png"
        Image.new("RGB", (60, 40), color).save(path)
        items.append(
            {"image": path.name, "id": f"x{i}", "label": "도구" if i == 1 else "편집"}
        )
    manifest.write_text(json.dumps({"items": items}))
    saved = []
    save = store.save

    def snapshot(path, report):
        save(path, report)
        m = report["models"][-1]
        saved.append((m.get("first_done"), m.get("waiting"), m["done"]))

    monkeypatch.setattr(store, "save", snapshot)
    monkeypatch.setattr(
        lm, "_elapsed", lambda start: max(0.01, (time.perf_counter() - start) * 1000)
    )
    data = tmp_path / "data"
    with compare_run.exclusive(data):
        report = compare_run.begin(data, manifest, ["lazy", "queued"], "models")
        compare_run.measure(data, report)
    assert (1, 1, 0) in saved and (3, 2, 1) in saved and saved[-1] == (3, 0, 3)
    client = site_experiments.client_for(data)
    assert report["status"] == "complete"
    for m in report["models"]:
        assert [r["id"] for r in m["rows"]] == ["x0", "x1", "x2"]
        assert m["correct"] == 3
        run = client.get_run(report["tracking"]["children"][m["id"]])
        assert run.data.metrics["load8_count"] == (1 if m["id"] == "queued" else 2)
        assert run.data.metrics["peak_mib"] == 7
        assert run.data.metrics["service_total_ms"] > 0
        assert run.data.metrics["batch_wall_ms"] > 0
    assert store.expose(report)["samples"][0]["predictions"]["queued"]["load8_ms"] > 0

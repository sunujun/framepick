"""Check the fast-switch loader without accessing real weights or starting Metal."""

import ctypes
import struct
from threading import Event
from types import SimpleNamespace

import pytest

import compare_inference as inference
import compare_lazy
import compare_models
import compare_run
import model_metrics


def test_mapped_runs_keep_the_queue_and_both_weight_revisions():
    prev = compare_run.entry("windowed", 1)["params"]
    new = compare_run.entry("mapped", 2)["params"]
    for k in (
        "revision", "review_revision", "weights_sha256", "review_weights_sha256",
        "projector_sha256", "review_projector_sha256", "threshold", "policy",
        "window_max_reviews", "window_target_ms", "scheduling",
    ):
        assert new[k] == prev[k]
    assert compare_models.dependencies(["windowed", "mapped"]) == ["qwen4", "qwen8"]
    assert new["load_mode"] == "mmap" and prev["load_mode"] == "none"


def test_advice_bounded_regions_and_short_tail(tmp_path, monkeypatch):
    path = tmp_path / "small.gguf"
    chunk = 32 * 1024**2
    with path.open("wb") as fh:
        fh.truncate(chunk + 31)
    reads = []
    monkeypatch.setattr(inference.sys, "platform", "darwin")

    def record(handle, operation, spec):
        assert handle.mode == "rb" and operation == 44
        reads.append(struct.unpack("@qi4x", spec))

    monkeypatch.setattr(inference.fcntl, "fcntl", record)
    inference._advise(path, None)
    assert reads == [(0, chunk), (chunk, 31)]


def test_advice_cancelled_before_second_chunk(tmp_path, monkeypatch):
    path = tmp_path / "small.gguf"
    with path.open("wb") as fh:
        fh.truncate(32 * 1024**2 + 1)
    stop = Event()
    monkeypatch.setattr(inference.sys, "platform", "darwin")

    def cancel(*_):
        assert not stop.is_set()
        stop.set()

    monkeypatch.setattr(inference.fcntl, "fcntl", cancel)
    inference._advise(path, stop)
    assert stop.is_set()


def test_unsupported_hint_does_not_prevent_loading(tmp_path, monkeypatch):
    path = tmp_path / "weights"
    path.write_bytes(b"tiny")
    calls = []

    def unsupported(*a):
        calls.append(a[1])
        raise OSError("not supported")

    monkeypatch.setattr(inference.sys, "platform", "darwin")
    monkeypatch.setattr(inference.fcntl, "fcntl", unsupported)
    inference._prepare_mapping(SimpleNamespace(weights=path, projector=path), None)
    assert calls == [44, 44]


def test_stop_during_prepare_never_spawns_a_server(monkeypatch):
    stop = Event()

    def request(path, flag):
        flag.set()

    monkeypatch.setattr(inference, "_advise", request)
    monkeypatch.setattr(
        inference.subprocess, "Popen", lambda *a, **k: pytest.fail("unexpected process")
    )
    with pytest.raises(RuntimeError, match="중단"):
        with inference._slot("qwen8", stop, mapped=True, warmup=False):
            pytest.fail("should not reach inference")


@pytest.mark.parametrize("mapped", [True, False])
def test_model_arguments_match_the_protocol(monkeypatch, mapped):
    calls = []
    files = compare_models.MODELS["qwen8"].files
    monkeypatch.setattr(inference, "_prepare_mapping", lambda m, _: calls.append(m))
    monkeypatch.setattr(inference, "wait_ready", lambda *_: None)

    def spawn(args, **kwargs):
        assert calls == ([files] if mapped else [])
        assert args[args.index("--load-mode") + 1] == ("mmap" if mapped else "none")
        assert args[args.index("--ctx-size") + 1] == ("2048" if mapped else "4096")
        if mapped:
            assert args[args.index("--ubatch-size") + 1] == "1024"
        else:
            assert "--ubatch-size" not in args
        assert "--offline" in args and "--no-cache-prompt" in args
        return SimpleNamespace(pid=11, poll=lambda: 0)

    monkeypatch.setattr(inference.subprocess, "Popen", spawn)
    with inference._slot("qwen8", mapped=mapped, warmup=False) as slot:
        assert slot.pid == 11


def test_rss_and_footprint_peaks_are_independent_per_sample():
    probe = compare_lazy.Footprint()
    probe.pids = (123,)
    probe.lost = False  # Simulate start() without running the sampler thread.
    observations = iter([(10, 2), (4, 17), (1, 3)])

    def read(pid, version, address):
        assert (pid, version) == (123, 0)
        info = ctypes.cast(address, ctypes.POINTER(inference.Usage)).contents
        physical, rss = next(observations)
        info.physical = physical * 1048576
        info.resident = rss * 1048576
        return 0

    probe.read = read
    probe._sample()
    assert probe.finish() == 10 and probe.last_rss_mib == 17
    assert probe.finish() == 1 and probe.last_rss_mib == 3
    assert model_metrics.switch_stats([])["peak_rss_mib"] is None


@pytest.mark.parametrize("key,compact,cap", [
    ("qwen4", False, 1024),
    ("qwen8", False, 1024),
    ("qwen4", True, 320),
    ("qwen8", True, 1024),
])
def test_compact_changes_only_the_first_pass_token_limit(monkeypatch, key, compact, cap):
    monkeypatch.setattr(inference, "_prepare_mapping", lambda *_: None)
    monkeypatch.setattr(inference, "wait_ready", lambda *_: None)

    def spawn(args, **kwargs):
        assert args[args.index("--image-max-tokens") + 1] == str(cap)
        assert args[args.index("--load-mode") + 1] == "mmap"
        assert args[args.index("--ctx-size") + 1] == "2048"
        return SimpleNamespace(pid=11, poll=lambda: 0)

    monkeypatch.setattr(inference.subprocess, "Popen", spawn)
    with inference._slot(key, warmup=False, mapped=True, compact=compact):
        pass


def test_compact_keeps_the_same_models_and_review_policy():
    params = compare_run.entry("compact", 1)["params"]
    baseline = compare_run.entry("mapped", 1)["params"]
    assert {k for k in params if baseline[k] != params[k]} == {"first_image_max_tokens"}
    assert compare_models.dependencies(["compact", "mapped"]) == ["qwen4", "qwen8"]
    assert "compact" not in compare_run.parse_args(["data.json"]).models


@pytest.mark.parametrize("mapped,compact", [(False, False), (True, False), (True, True)])
def test_single_screen_reloads_with_the_same_pixels_and_full_review_budget(
    monkeypatch, mapped, compact
):
    from contextlib import contextmanager

    history = []

    @contextmanager
    def slot(key, **kwargs):
        assert not kwargs["warmup"]
        assert kwargs["mapped"] == mapped
        assert kwargs.get("compact", False) == (compact and key == "qwen4")
        history.append(("start", key))
        yield key
        history.append(("end", key))

    def ask(key, body, score=False):
        assert body == (
            inference._scoring_body(inference.request_body(b"pixels"))
            if score else inference.request_body(b"pixels")
        )
        return ("목록", None, 0.2, 1.0) if score else ("편집", None, None, 2.0)

    monkeypatch.setattr(inference, "_slot", slot)
    monkeypatch.setattr(inference, "_query", ask)
    result = inference.on_demand(
        b"pixels", lambda _: None, mapped=mapped, compact=compact
    )
    assert result["first"] == "목록" and result["predicted"] == "편집"
    assert result["first_image_max_tokens"] == (320 if compact else 1024)
    assert result["review_image_max_tokens"] == 1024
    assert history == [
        ("start", "qwen4"), ("end", "qwen4"), ("start", "qwen8"), ("end", "qwen8")
    ]

"""Public edge evidence is structural. Never persist OCR text or count overlap twice."""
import io
import json
import subprocess
import threading

import pytest
from PIL import Image, ImageDraw

import banner_geometry
import compare_inference
import compare_lazy
import compare_models
import compare_run
import model_metrics
import review_banner as b
import review_fused as f


def line(text, x=.2, y=.91, width=.5):
    return dict(text=text, x=x, y=y, w=width, h=.026, confidence=.92)


def page(dim=False):
    image = Image.new("L", (864, 540), 134 if dim else 254)
    drawing = ImageDraw.Draw(image)
    for y in range(18, 518, 60):
        drawing.rectangle((16, y, 665, y+11), fill=54)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue()


def answer(primary=True):
    return dict(category="상세", page="one_item", overlay="none", layer="page",
                confidence=.61, ms=2, edge=672 if primary else 576, error=None)


@pytest.mark.parametrize("content,kind,place", [
    ([line("We use cookies to improve your experience"), line("Reject all")], "consent", "bottom"),
    ([line("이 웹사이트는 쿠키를 사용합니다", y=.06), line("동의", y=.12)], "consent", "top"),
    ([line("Cookies on this website", .02, .55, .32), line("Accept all cookies", .02, .9, .32)],
     "consent", "corner"),
    ([line("Cookies on this website", .67, .55, .3), line("Accept", .71, .88, .1)],
     "consent", "corner"),
    ([line("Cookies on this website", .02, .55, .32), line("Accept", .71, .88, .1)],
     "none", None),
    ([line("Temporary service disruption", y=.04)], "notice", "top"),
    ([line("Free shipping on orders today", y=.94)], "offer", "bottom"),
    ([line("Our website uses cookies", y=.42), line("Cookies"), line("Accept")], "none", None),
    ([line("Privacy policy"), line("Manage account")], "none", None),
    ([line("Cookies"), line("Contact")], "none", None),
])
def test_word_and_location(content, kind, place):
    assert b.identify(content)[:2] == (kind, place)


@pytest.mark.parametrize("position,shape", [("corner", "compact"), ("bottom", "trim"), ("top", "trim")])
def test_only_wide_strips_crop_the_image(monkeypatch, position, shape):
    monkeypatch.setattr(banner_geometry, "inspect_layers", lambda *args, **kw: ("unknown", None))
    first = b.prepare(page(), answer(), ("consent", position, None if position == "corner" else .18))
    first.update(scan_ms=3, scan_overlap_ms=2)
    row = b.finish(first, lambda: answer(False))
    assert row["is_banner"] and not row["modal_active"] and row["review_view"] == shape
    model_metrics.validate_route([row], f.THRESHOLD, banner=True)
    for field, bad in (("scan_overlap_ms", 4), ("scan_ms", float("nan")),
                       ("banner_signal", "arbitrary OCR"), ("banner_position", "middle")):
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, field: bad}], f.THRESHOLD, banner=True)


def test_notice_never_overrides_dimming_or_a_centered_panel(monkeypatch):
    monkeypatch.setattr(banner_geometry, "inspect_layers", lambda *a, **kw: ("unknown", None))
    detection = ("consent", "bottom", .17)
    assert b.prepare(page(dim=True), answer(), detection)["visual"] == "unknown"
    monkeypatch.setattr(banner_geometry, "inspect_layers", lambda *a, **kw: ("panel", [.2,.1,.6,.7]))
    assert b.prepare(page(), answer(), detection)["visual"] == "panel"


def test_no_second_call_and_no_raw_strings_retained(monkeypatch):
    signal = threading.Event()
    entered = threading.Event()
    def scan(raw, observe):
        entered.set()
        assert signal.wait(2)
        return b.identify([line("Secret42 we use cookies for analytics"), line("Accept all")])
    def query():
        assert entered.wait(2)
        signal.set()
        return answer()
    monkeypatch.setattr(b, "scan", scan)
    result = b.primary(page(), query)
    assert result["banner_signal"] == "consent"
    assert "Secret42" not in json.dumps(result)
    assert 0 <= result["scan_overlap_ms"] <= result["scan_ms"]


def test_child_timeout_reaps_helper_and_resets_memory_observer(monkeypatch):
    history = []
    class Helper:
        pid = 777
        def __init__(self, *args, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def communicate(self, input, timeout):
            raise subprocess.TimeoutExpired("reader", timeout)
        def kill(self): history.append("kill")
        def wait(self): history.append("wait")
    monkeypatch.setattr(b.sys, "platform", "darwin")
    monkeypatch.delenv("FRAMEPICK_VISION", raising=False)
    monkeypatch.setattr(b.vision, "_binary", lambda: "test")
    monkeypatch.setattr(subprocess, "Popen", Helper)
    assert b.scan(b"test", history.append) == ("unavailable", None, None)
    assert history == [777, "kill", "wait", None]


def test_queue_flushes_before_next_long_request_or_after_a_slow_review():
    assert b.flush(1, 5100, [2100, 2080], 3550) == (False, False)
    assert b.flush(2, 6100, [2100, 2080], 3550) == (True, True)
    assert b.flush(1, 0, [27000], 0) == (True, True)
    assert b.flush(1, 0, [1800], 33000) == (True, True)
    assert b.flush(1, 8010, [5000], 10000) == (True, False)
    assert b.flush(3, 4000, [1500], 5000) == (True, False)


def test_memory_accounting_is_a_sum_at_the_same_tick():
    import ctypes
    usage = {101: (4, 5), 102: (9, 12)}
    def read(pid, mode, obj):
        point = ctypes.cast(obj, ctypes.POINTER(compare_inference.Usage)).contents
        point.physical, point.resident = usage[pid]
        return 0
    tracker = compare_lazy.Footprint()
    tracker.pids, tracker.read = [101], read
    tracker.observe_helper(102)
    tracker._sample()
    tracker.observe_helper(None)
    usage[101] = (11, 14)
    tracker._sample()
    assert (tracker.peak, tracker.rss) == (13, 17)


def test_strategy_explicit_and_shares_weights():
    assert "banner" not in compare_run.parse_args(["dataset.json"]).models
    assert compare_models.dependencies(["fused", "banner"]) == ["qwen4", "qwen8"]
    assert compare_run.entry("banner", 1)["params"]["window_max_reviews"] == 3
    assert compare_run.entry("fused", 2)["params"]["window_max_reviews"] == 4
    with pytest.raises(ValueError):
        compare_inference.on_demand(b"no", lambda keys: None, fused=True, banner=True)

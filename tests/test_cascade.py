"""Selective Qwen evaluation, same decision on warm and on-demand paths."""

import csv
import io
import math
from contextlib import contextmanager
from pathlib import Path
from threading import Event

import pytest

import classify_screen
import compare_inference as ci
import compare_models
import compare_run
import compare_store as store
import model_metrics
import site_experiments


def response(value, logprob=None):
    parts = ['{\n  "category": "', value, '"}']
    choice = {"message": {"content": "".join(parts)}, "finish_reason": "stop"}
    if logprob is not None:
        choice["logprobs"] = {
            "content": [
                {"bytes": list(p.encode()), "logprob": logprob if i == 1 else -8}
                for i, p in enumerate(parts)
            ]
        }
    return {"choices": [choice]}


@pytest.mark.parametrize(
    "invalid", [None, True, 0.5, math.nan, math.inf, -math.inf, "bad"]
)
def test_do_not_trust_invalid_category_scores(invalid):
    assert ci.token_score(response("dashboard", invalid)) is None


def test_alignment_is_to_category_not_syntax():
    reply = response("dashboard", math.log(0.98))
    assert ci.token_score(reply) == pytest.approx(0.98)
    reply["choices"][0]["logprobs"]["content"][0]["bytes"] = [78]
    assert ci.token_score(reply) is None


@pytest.fixture
def slots(monkeypatch):
    log = []

    @contextmanager
    def sampler(*pids):
        log.append(pids)
        yield type("Sample", (), {"peak_mib": 1234})()

    monkeypatch.setattr(ci, "Sampler", sampler)
    return ci.Slot(123, Path("4b"), 10), ci.Slot(456, Path("8b"), 20), log


@pytest.mark.parametrize(
    "score,reviewed",
    [
        (1, False),
        (ci.THRESHOLD, False),
        (ci.THRESHOLD - 1e-6, True),
        (0.2, True),
        (None, True),
    ],
)
def test_selective_measurement(monkeypatch, slots, score, reviewed):
    a, b, sample_log = slots
    calls = []

    def request(address, body, timeout):
        calls.append((address, body))
        if address == a.address:
            return response("list", None if score is None else math.log(score))
        return response("tool")

    monkeypatch.setattr(ci, "_post", request)
    r = ci.classify(a, b"same pixels", b)
    assert sample_log == [(123, 456)] and r["peak_mib"] == 1234
    assert r["reviewed"] is reviewed and r["first"] == "목록"
    assert r["predicted"] == ("도구" if reviewed else "목록")
    assert (r["review_ms"] is not None) == reviewed
    assert r["ms"] + 0.02 >= r["first_ms"] + (r["review_ms"] or 0)
    assert calls[0][1]["logprobs"] and calls[0][1]["top_logprobs"] == 10
    assert len(calls) == 1 + int(reviewed)
    if reviewed:
        # The second request is exactly the standalone prompt, with no draft answer.
        assert calls[1] == (b.address, ci.request_body(b"same pixels"))
    assert ci.classify(a, b"same pixels")["predicted"] == "목록"
    assert sample_log[-1] == (123,)


def test_cancel_between_stages_and_invalid_second_response(monkeypatch, slots):
    a, b, _ = slots
    stop = Event()

    def post(address, body, timeout):
        if address == a.address:
            return response("editor", -2)
        assert not stop.is_set()
        return response("outside")

    monkeypatch.setattr(ci, "_post", post)
    result = ci.classify(a, b"x", b, stop)
    assert result["reviewed"] and result["review_error"]
    assert result["error"] is None and result["predicted"] == "편집"
    stop.set()
    with pytest.raises(RuntimeError):
        ci.classify(a, b"x", b, stop)


def test_simultaneous_footprint_is_not_sum_of_separate_peaks():
    sampler = ci.Sampler.__new__(ci.Sampler)
    sampler.child_of = None
    sampler.peak, sampler.pids, sampler.lost = 0, (4, 8), False
    values = iter([(4, 6), (8, 1), (4, 2), (8, 7)])

    def read(pid, _, ptr):
        expected, value = next(values)
        assert pid == expected
        ptr._obj.physical = value * 1048576
        return 0

    sampler.read = read
    sampler._sample()
    sampler._sample()
    assert sampler.peak_mib == 9
    sampler.read = lambda *_: 1
    sampler._sample()
    with pytest.raises(RuntimeError):
        _ = sampler.peak_mib


@pytest.mark.parametrize("mode", ["skip", "use", "fail"])
def test_single_image_lazy_loading(monkeypatch, mode):
    events = []

    @contextmanager
    def slot(key, *, warmup, mapped, compact=False):
        assert not warmup and mapped and not compact
        events.append(key)
        try:
            yield ci.Slot(99, Path(key), 0)
        finally:
            events.append("released")

    def verify(keys):
        events.append("check:" + keys[0])
        if keys == ["qwen8"] and mode == "fail":
            raise OSError("/secret-path")

    def post(address, body, timeout):
        if address == Path("qwen4"):
            return response("tool", 0 if mode == "skip" else -0.5)
        return response("editor")

    monkeypatch.setattr(ci, "_slot", slot)
    monkeypatch.setattr(ci, "_post", post)
    result = ci.on_demand(b"x", verify)
    assert events[:3] == ["check:qwen4", "qwen4", "released"]
    assert result["reviewed"] == (mode != "skip")
    assert result["predicted"] == ("편집" if mode == "use" else "도구")
    assert "/secret-path" not in str(result)
    if mode == "skip":
        assert len(events) == 3
    elif mode == "use":
        assert events[3:] == ["check:qwen8", "qwen8", "released"]
    else:
        assert "--prepare --models qwen8" in result["review_error"]


def test_busy_classification_rejects_before_decoding(tmp_path):
    with compare_run.exclusive(tmp_path), pytest.raises(ValueError, match="비교"):
        classify_screen.classify(tmp_path, lambda: pytest.fail("unexpected decode"))


def test_cascade_is_opt_in_and_reuses_weights():
    assert "cascade" not in compare_run.parse_args(["dataset.json"]).models
    assert compare_models.dependencies(["cascade", "qwen8", "qwen4"]) == [
        "qwen4",
        "qwen8",
    ]
    assert compare_run.parse_args(
        ["dataset.json", "--models", "qwen4", "qwen8", "cascade"]
    ).models == ["qwen4", "qwen8", "cascade"]
    assert compare_models.dependencies(["cascade"]) == ["qwen4", "qwen8"]


def test_mlflow_route_integrity_and_local_csv(tmp_path):
    model = compare_run.entry("cascade", 1)
    rows = []
    samples = []
    for index, (label, first, second, score) in enumerate(
        [
            ("목록", "랜딩", "목록", 0.95),
            ("상세", "상세", "편집", 0.4),
            ("상세", "랜딩", None, 1),
            ("도구", "도구", None, None),
        ]
    ):
        id_ = "private" + str(index)
        samples.append(
            {"id": id_, "label": label, "host": "private.example", "note": "private"}
        )
        result = ci._route(
            (first, None, score, 2),
            lambda second=second: (
                second,
                None if second else "private error",
                None,
                4,
            ),
        )
        rows.append(
            {
                "id": id_,
                "label": label,
                "ms": 6 if result["reviewed"] else 2,
                "peak_mib": 1234,
                **result,
            }
        )
    model.update(rows=rows, status="complete")
    report = {
        "id": "20261112-201205-00000000",
        "status": "complete",
        "models": [model],
        "count": 4,
        "samples": samples,
        "title": "private",
        "created": "",
        "protocol": "",
        "params": {},
    }
    ids = model_metrics.track(tmp_path, report)
    client = site_experiments.client_for(tmp_path)
    child = client.get_run(ids["children"]["cascade"])
    assert child.data.params["threshold"] == str(ci.THRESHOLD)
    assert (
        child.data.params["review_weights_sha256"]
        == compare_models.MODELS["qwen8"].files.weight_sha256
    )
    assert child.data.metrics["accuracy"] == 50
    assert child.data.metrics["reviewed"] == 3
    assert child.data.metrics["changed"] == 2
    assert child.data.metrics["fixed"] == child.data.metrics["regressed"] == 1
    assert (
        child.data.metrics["missing_score"] == child.data.metrics["review_failed"] == 1
    )
    assert child.data.metrics["missed"] == 1
    assert client.get_run(ids["parent_id"]).data.metrics["cascade.review_rate"] == 75
    view = store.expose(report)
    assert view["samples"][0]["predictions"]["cascade"]["first"] == "랜딩"
    published = next(tmp_path.rglob("predictions.csv")).read_text("utf-8-sig")
    assert "private" not in published and "confidence" in published
    saved = list(
        csv.DictReader(io.StringIO(store.csv_output(report).decode("utf-8-sig")))
    )
    assert saved[2]["reviewed"] == "False" and saved[2]["review_ms"] == ""
    rows[2]["confidence"] = 0.8
    with pytest.raises(ValueError, match="재검토"):
        model_metrics.track(tmp_path, report)

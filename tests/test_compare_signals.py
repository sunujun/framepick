"""Select reviews and verify their evidence before recording an experiment."""

import csv
import io
import math
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

import compare_inference as ci
import compare_models
import compare_run
import compare_signals as sig
import compare_store as store
import model_metrics


def _vote(c="상세", s="상세", cg=0.06, sg=0.55):
    return {"classifier": c, "siglip": s, "classifier_gap": cg, "siglip_gap": sg}


def _run(confidence, votes, answer="상세"):
    return ci._route(
        ("목록", None, confidence, 10),
        lambda: (answer, None, None, 20),
        lambda: votes,
    )


@pytest.mark.parametrize(
    ("p", "vote", "limit", "reviewed"),
    [
        (0.9998, _vote(), 0.9999, True),
        (0.999, _vote(), 0.9999, True),
        (0.95, _vote("목록", "목록"), 0.95, False),
        (0.98, _vote("목록", cg=0.05), 0.98, False),
        (0.98, _vote(s="목록", sg=0.5), 0.98, False),
        (0.979, _vote("목록"), 0.98, True),
        (0.98, _vote("목록", cg=0.049), 0.999, True),
        (0.98, _vote(s="목록", sg=0.4999), 0.999, True),
        (0.999, _vote("랜딩", "도구"), 0.999, False),
        (0.998, _vote("랜딩", "도구"), 0.999, True),
    ],
)
def test_support_or_disagreement(p, vote, limit, reviewed):
    r = _run(p, vote)
    assert r["effective_threshold"] == limit
    assert r["reviewed"] is reviewed
    assert r["predicted"] == ("상세" if reviewed else "목록")
    assert r["signal_ms"] >= 0
    model_metrics.validate_route([r], sig.BASE, True)


@pytest.mark.parametrize(
    ("p", "reviewed"), [(None, True), (0.949999, True), (0.9999, False), (1, False)]
)
def test_no_auxiliary_if_no_vote_can_change_decision(p, reviewed):
    r = ci._route(
        ("목록", None, p, 1),
        lambda: ("도구", None, None, 2),
        lambda: pytest.fail("unnecessary"),
    )
    assert r["reviewed"] is reviewed and r["signal_ms"] is None
    assert all(r[k] is None for k in sig.VOTES)
    model_metrics.validate_route([r], sig.BASE, True)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("effective_threshold", sig.BASE),
        ("classifier", "목록"),
        ("siglip", "unknown"),
        ("siglip_gap", -1),
        ("classifier_gap", math.nan),
        ("signal_ms", None),
        ("reviewed", False),
        ("review_ms", None),
        ("confidence", 0.92),
    ],
)
def test_do_not_publish_altered_route(key, value):
    with pytest.raises(ValueError):
        model_metrics.validate_route(
            [{**_run(0.9994, _vote()), key: value}], sig.BASE, True
        )


def test_anonymous_route_statistics_and_csv():
    rows = [
        {"id": str(i), "label": truth, "ms": 50, "peak_mib": 123, **_run(p, votes)}
        for i, (truth, p, votes) in enumerate(
            [
                ("상세", 0.9995, _vote()),
                ("목록", 0.98, _vote("목록", "목록")),
                ("편집", 1, None),
                ("목록", 0.2, None),
            ]
        )
    ]
    stats = model_metrics.routing_stats(rows)
    assert stats["reviewed"] == 2 and stats["first_errors"] == 2
    assert stats["error_recall"] == stats["error_precision"] == 50
    assert stats["signal_saved"] == stats["signal_added"] == 1
    assert stats["fixed"] == stats["missed"] == stats["regressed"] == 1
    assert model_metrics.routing_stats([])["error_precision"] is None
    assert model_metrics.routing_stats([rows[1]])["error_recall"] is None
    report = {
        "count": 4,
        "status": "complete",
        "models": [
            {
                "id": "consensus",
                "status": "complete",
                "rows": rows,
                "params": {"threshold": sig.BASE},
            }
        ],
    }
    model_metrics._paired(report)
    exported = list(model_metrics._predictions(rows))
    assert all(k in exported[0] for k in sig.FIELDS)
    assert all("id" not in d for d in exported)
    local = list(
        csv.DictReader(io.StringIO(store.csv_output(report).decode("utf-8-sig")))
    )
    assert local[0]["classifier"] == "상세" and local[2]["siglip"] == ""
    assert compare_models.dependencies(["cascade", "consensus"]) == ["qwen4", "qwen8"]
    assert compare_run.parse_args(
        ["test.json", "--models", "cascade", "consensus"]
    ).models == ["cascade", "consensus"]


def test_auxiliary_process_and_transient_vision_memory():
    sampler = ci.Sampler.__new__(ci.Sampler)
    sampler.peak, sampler.pids, sampler.lost = 0, (4, 8, 9), False
    sampler.child_of, sampler.children_seen = 9, False

    def children(pid, target, _):
        assert pid == 9
        target[0] = 10
        return 1

    def read(pid, _, ptr):
        ptr._obj.physical = pid * 1048576
        return 0

    sampler.read, sampler.child_pids = read, children
    sampler._sample()
    assert sampler.peak_mib == 31 and sampler.children_seen


def test_only_image_goes_to_auxiliary_and_reviewer(monkeypatch):
    raw = b"sentinel image"
    calls = []

    class Auxiliary:
        pid = 9

        def __call__(self, data):
            assert data == raw
            calls.append("aux")
            return _vote()

    @contextmanager
    def sample(*pids, child_of):
        assert pids == (4, 8, 9) and child_of == 9
        yield SimpleNamespace(peak_mib=111, children_seen=True)

    def query(slot, body, score=False):
        calls.append(slot.pid)
        if score:
            return "목록", None, 0.9991, 10
        assert body == ci.request_body(raw)
        return "상세", None, None, 20

    monkeypatch.setattr(ci, "Sampler", sample)
    monkeypatch.setattr(ci, "_query", query)
    r = ci.classify(
        SimpleNamespace(pid=4), raw, SimpleNamespace(pid=8), auxiliary=Auxiliary()
    )
    assert calls == [4, "aux", 8]
    assert r["predicted"] == "상세" and r["peak_mib"] == 111


def test_standalone_missing_signal_keeps_token_routing(monkeypatch):
    @contextmanager
    def slot(key, *, warmup, mapped, compact=False):
        yield key

    @contextmanager
    def worker():
        def fail(_):
            raise RuntimeError("private path")

        yield fail

    monkeypatch.setattr(ci, "_slot", slot)
    monkeypatch.setattr(sig, "worker", worker)
    monkeypatch.setattr(ci, "_query", lambda s, *a, **kw: ("목록", None, 0.9995, 1))
    r = ci.on_demand(b"x", lambda _: None, enhanced=True)
    assert not r["reviewed"] and "signal_error" in r and "private path" not in str(r)


def test_snapshot_detects_weight_changes_even_if_paths_stay_the_same(
    tmp_path, monkeypatch
):
    f = tmp_path / "index"
    f.write_bytes(b"abc")
    monkeypatch.setattr(sig, "assets", lambda: {"index_sha256": f})
    model = {"id": "consensus", "params": sig.settings()}
    assert compare_run._auxiliary_snapshot(model)
    f.write_bytes(b"xyz")
    with pytest.raises(ValueError, match="변경"):
        compare_run._auxiliary_snapshot(model)
    assert compare_run._auxiliary_snapshot({"id": "cascade"}) is None

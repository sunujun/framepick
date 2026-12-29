"""A hit needs identical pixels and policy, never a benchmark sample ID."""

import hashlib
import time
from contextlib import closing, nullcontext

import pytest
from test_review_pixel import screen

import classify_screen as app
import semantic_cache as cache


def read(root, digest, policy="policy"):
    return cache.get(root, policy, digest, time.perf_counter())


def result(**kwargs):
    return dict(
        predicted="기타",
        decision="입력",
        retry_status="skip",
        banner_signal="none",
        element_ms=4.5,
        **kwargs,
    )


def test_cache_is_bounded_private_versioned_and_tamper_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "LIMIT", 2)
    assert cache.put(
        tmp_path,
        "policy",
        "first",
        result(url="private", label="설정", id="private", note="private"),
    )
    got = read(tmp_path, "first")
    assert got["predicted"] == "기타" and got["cache_hit"]
    assert got["element_ms"] == 0 and got["ms"] == got["wall_ms"] == got["cache_ms"]
    assert not ({"note", "url", "label", "id"} & got.keys())
    assert read(tmp_path, "first", "updated") is None
    assert read(tmp_path, "other") is None
    for k in ("second", "third"):
        assert cache.put(tmp_path, "policy", k, result())
    assert read(tmp_path, "first") is None
    with closing(cache.connect(tmp_path)) as db, db:
        db.execute("update results set payload='{}'")
    assert read(tmp_path, "third") is None


@pytest.mark.parametrize(
    "change",
    [
        {"error": "failed"},
        {"first_error": "failed"},
        {"review_error": "failed"},
        {"retry_status": "failed"},
        {"banner_signal": "unavailable"},
        {"predicted": None},
    ],
)
def test_no_failed_or_incomplete_result_reuse(tmp_path, change):
    assert not cache.put(tmp_path, "policy", "digest", {**result(), **change})
    assert read(tmp_path, "digest") is None


def test_broken_sqlite_is_nonfatal(tmp_path):
    path = tmp_path / "cache"
    path.mkdir()
    (path / "semantic.sqlite").write_bytes(b"broken" * 512)
    assert not cache.put(tmp_path, "policy", "key", result())
    assert read(tmp_path, "key") is None


def test_hit_skips_model_reservation_refresh_and_invalidation(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        app.compare_inference,
        "on_demand",
        lambda im, *a, **kw: calls.append(im) or result(),
    )
    monkeypatch.setattr(
        app.vl_engine, "reserve_for_comparison", lambda data: nullcontext()
    )

    def run(**kw):
        return app.classify(tmp_path, lambda: b"image", semantic=True, **kw)

    assert not run()["cache_hit"]
    with app.compare_run.exclusive(tmp_path):
        assert run()["cache_hit"]
    assert not run(refresh=True)["cache_hit"]
    monkeypatch.setattr(cache, "VERSION", "v2")
    assert not run()["cache_hit"]
    assert calls == [b"image"] * 3


def test_mixed_batch_retains_input_numbers_and_avoids_duplicate_models(
    tmp_path, monkeypatch
):
    a = tmp_path / "a.jpg"
    b = tmp_path / "b.jpg"
    a.write_bytes(screen())
    b.write_bytes(screen(dark=True))
    key = hashlib.sha256(app.compare_store.normalize(a)).hexdigest()
    cache.put(tmp_path, cache.identity(), key, result())
    calls = []

    class Fake:
        def evaluate(self, read, count, **kw):
            calls.append(count)
            for idx in range(count):
                assert read(idx) == app.compare_store.normalize(b)
                yield idx, result()

    monkeypatch.setattr(app.compare_lazy, "session", lambda **kw: nullcontext(Fake()))
    monkeypatch.setattr(app.compare_run, "verify", lambda *a: None)
    monkeypatch.setattr(
        app.vl_engine, "reserve_for_comparison", lambda data: nullcontext()
    )
    rows = {
        i["input"]: i for i in app.classify_many(tmp_path, [b, a, b], semantic=True)
    }
    assert set(rows) == {1, 2, 3} and rows[3]["deduplicated"] and rows[2]["cache_hit"]
    assert all(
        i["cache_hit"] for i in app.classify_many(tmp_path, [b, a, b], semantic=True)
    )
    assert calls == [1]

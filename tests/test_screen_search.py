"""Small synthetic fixtures only. No network, user library or public index required."""

import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi import HTTPException
from PIL import Image

import screen_search as s
import site_review as app
from train_screens import corrections, folds


def test_metadata_not_a_model_feature():
    raw = Image.new("RGB", (125, 100), "gray")
    vector = np.linspace(0, 1, 768)
    a = s.describe(
        raw,
        {"url": "https://a.example", "primary": "목록", "file": "aaa.png"},
        vector,
        [],
    )
    b = s.describe(
        raw,
        {"url": "https://b.example", "primary": "로그인", "file": "bbb.png"},
        vector,
        [],
    )
    for name in s.CHANNELS:
        np.testing.assert_equal(a[name], b[name])


def test_domains_do_not_cross_folds():
    items = [{"group": str(i % 7)} for i in range(22)]
    seen = []
    for train, test in folds(items):
        assert not (
            {items[k]["group"] for k in train} & {items[k]["group"] for k in test}
        )
        seen.extend(test)
    assert sorted(seen) == list(range(len(items)))


def test_train_query_roundtrip_and_preview_restrictions(monkeypatch, tmp_path):
    n = len(s.LABELS)
    train = [
        {
            "visual": x,
            "text": {"shared": 2, "other": i},
            "structure": {"link": 1},
            "layout": x,
        }
        for i, x in enumerate(np.eye(n))
    ]
    state = s.channels(train)
    weights = np.array([0.75, 0.05, 0.05, 0.15])
    m = s.kernel(s.sim_matrix(state), weights)
    coef, offset = s.fit(m, np.arange(n), 0.01)
    items = [
        {"id": f"{i:016x}", "title": str(i), "category": k}
        for i, k in enumerate(s.LABELS)
    ]
    file = tmp_path / "index.npz"
    np.savez(
        file,
        **state,
        coef=coef,
        offset=offset,
        y=np.arange(n),
        version=s.VERSION,
        classes=s.LABELS,
        items=json.dumps(items),
        boost=0.15,
        prior=np.eye(n),
        threshold=0.15,
        blend=0.0,
        weights=weights,
    )
    monkeypatch.setattr(s, "MODEL", file)
    pred = s.index().predict(train[4])
    assert pred.category == s.LABELS[4]
    assert len(pred.neighbors) == 3 and pred.neighbors[0]["id"] == items[4]["id"]
    assert pred.combine("도구") == pred.category
    assert "values" not in pred.display("primary")
    (tmp_path / "previews").mkdir()
    key = items[4]["id"]
    (tmp_path / "previews" / (key + ".jpg")).write_bytes(b"test")
    assert app.reference(key).body == b"test"
    (tmp_path / "withheld").mkdir()
    (tmp_path / "withheld" / (key + ".jpg")).touch()
    for value in [key, "../index", "ffff" * 4]:
        with pytest.raises(HTTPException) as exc:
            app.reference(value)
        assert exc.value.status_code == 404


def test_prior_is_regularized_even_without_samples_of_class():
    v = corrections([0, 2, 1, 3], [0, 0, 0, 3])
    assert np.isfinite(v).all()
    np.testing.assert_allclose(v.sum(axis=1), 1)


def test_bad_index_falls_back(monkeypatch, tmp_path):
    invalid = tmp_path / "index.npz"
    invalid.write_bytes(b"not-an-index")
    monkeypatch.setattr(s, "MODEL", invalid)
    monkeypatch.setattr(s, "available", lambda: True)
    assert not app.learning_ready()


@pytest.mark.parametrize(
    "fast,only,verify,expect_calls",
    [
        (True, False, False, 0),
        (False, False, False, 1),
        (False, True, False, 0),
        (True, False, True, 1),
    ],
)
def test_automatic_routing(monkeypatch, fast, only, verify, expect_calls):
    monkeypatch.setattr(app, "AUTO_LEARNED", True)
    monkeypatch.setattr(app, "learning_ready", lambda: True)
    monkeypatch.setattr(app.default_classifier, "available", lambda: True)
    monkeypatch.setattr(
        app,
        "browser",
        lambda *_: (
            {"timings": {}, "warning": "", "evidence": {"actions": ["sensitive"]}},
            b"png",
        ),
    )
    calls = []

    def qwen(*args):
        calls.append(1)
        return "로그인", {}

    monkeypatch.setattr(app.default_classifier, "classify", qwen)
    monkeypatch.setattr(app.viewport_classifier, "classify", lambda *_: ("목록", {}))
    result = s.Prediction(
        np.zeros(len(s.LABELS)),
        {"y": [0, 1, 2], "prior": np.eye(len(s.LABELS)), "boost": 0.2},
        [],
        fast,
    )
    monkeypatch.setattr(s, "classify", lambda *_: result)
    data = SimpleNamespace(useAI=True, learnedOnly=only, verifyAI=verify)
    out, _ = app.analyze(data, threading.Event(), lambda _: None)
    assert len(calls) == expect_calls
    assert "evidence" not in out and "sensitive" not in json.dumps(out)
    assert out["category"] == ("로그인" if calls else result.category)
    if verify:
        assert out["crossCheck"]["status"] == "disagree"
    assert out["learning"]["category"] == result.category
    assert out["learning"]["mode"] == (
        "assist" if verify else ("hybrid" if calls else "primary")
    )

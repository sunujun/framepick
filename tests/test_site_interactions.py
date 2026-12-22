"""Reproducibility, redaction and local screen inference boundaries."""

import hashlib
import io
import json

import numpy as np
import pytest
from PIL import Image

import site_interactions as act
import site_review as app


def observation():
    return {
        "box": [0.12, 0.4, 0.35, 0.1],
        "scope": "main",
        "role": "button",
        "inputType": "button",
        "event": "hover",
        "origin": "page",
        "before": {
            "focus": False,
            "expanded": False,
            "counts": dict.fromkeys(act.ROLES, 0),
        },
        "after": {
            "focus": True,
            "expanded": True,
            "counts": dict.fromkeys(act.ROLES, 1),
        },
        "delta": {"style": False, "revealed": 500, "counts": {"input": 500}},
        "restored": True,
        "title": "private",
        "text": "private",
        "url": "private",
    }


def test_state_differences_are_rebuilt():
    example = observation()
    example["before"]["value"] = "private"
    result = act.bounded([example])
    assert "private" not in json.dumps(result)
    assert result[0]["delta"]["counts"]["input"] == 1
    assert result[0]["delta"]["revealed"] == len(act.ROLES)
    assert result[0]["delta"]["expanded"] == 1
    assert result[0]["delta"]["focus"] == 1
    assert result[0]["delta"]["changed"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("scope", "anything"),
        ("role", "key"),
        ("event", "click"),
        ("box", [0, 0, 0, 0]),
        ("box", [1, 1, 0.1, 0.3]),
        ("box", [0, float("nan"), 0.12, 0.2]),
        ("inputType", "password"),
        ("origin", "demo"),
        ("event", "details"),
    ],
)
def test_only_valid_probes(key, value):
    with pytest.raises(ValueError):
        act.bounded([observation() | {key: value}])


def test_replica_is_separate():
    item = observation() | {
        "event": "details",
        "inputType": "summary",
        "origin": "replica",
    }
    assert act.bounded([item])[0]["origin"] == "replica"
    with pytest.raises(ValueError):
        act.bounded([item] * 500)


def test_no_background_candidate_and_no_duplicates():
    x = np.array([0.4, 0.8, 0.5, 0.4, 0.7, 0.9, 0.9, 0.3, 0.5, 0.92])
    cut = np.full(act.K, 0.45)
    assert act.suggestions("기타", ["기타"], False, x, cut) == ([], [])
    assert act.suggestions("목록", ["목록"], True, x, cut) == ([], [])
    accepted, held = act.suggestions("편집", ["편집"], False, x, cut)
    assert [v["category"] for v in accepted] == ["캘린더", "목록"]
    assert not {"캘린더", "목록", "편집", "기타"}.intersection(held)


def test_only_valid_requests():
    with pytest.raises(app.HTTPException) as err:
        app.submit(app.Target(url="https://example.org/", interactions=True))
    assert err.value.status_code == 422
    with pytest.raises(app.HTTPException) as err:
        app.history_url(app.Target(url="http://127.0.0.1:4829/", allowLocal=True))
    assert err.value.status_code == 400


@pytest.fixture
def actual():
    if not act.MODEL.is_file():
        pytest.skip("requires optional trained artifact")
    return act.current()


def test_bundle_binding_and_independent_action_weights(actual):
    data = actual.params
    assert int(data["count"]) > 0
    assert data["control_weight"].shape == (act.CONTROL, act.OUTPUT)
    assert np.any(data["weight"][-act.ACTION_DIM :])
    assert np.any(
        data["feature"] >= len(act.affordances({}, None, [], None)) - act.ACTION_DIM
    )
    assert hashlib.sha256(act.MODEL.read_bytes()).hexdigest()[:16] == actual.model_id
    with pytest.raises(ValueError):
        act.load(act.MODEL.read_bytes(), "different parent")


@pytest.mark.parametrize("empty,modal", [(True, False), (False, True), (False, False)])
def test_automatic_inference_and_abstention(monkeypatch, actual, empty, modal):
    buf = io.BytesIO()
    Image.new("RGB", (350, 220), "white").save(buf, "PNG")
    monkeypatch.setattr(
        act.vision,
        "encode_batch",
        lambda imgs: np.zeros((len(imgs), act.vision.DIM), dtype="f"),
    )
    items = [] if empty else [observation()]
    obs = {"mode": "offline-observe", "items": items, "ms": 22}
    params = actual.params | {
        "cuts": np.full(3, 1.1),
        "threshold": np.full(act.K, -1.0),
    }
    for enabled in [True, False]:
        model = act.Model(actual.model_id, params | {"enabled": enabled})
        result, chosen = model.evaluate(
            buf.getvalue(),
            {},
            None,
            obs,
            "도구",
            ["도구"],
            modal,
            "https://example.org",
        )
        assert result["modelId"] == actual.model_id and result["personalCount"] == 0
        assert "private" not in json.dumps(result)
        assert all(r["task"] is None and r["score"] is None for r in result["items"])
        assert bool(chosen) == (enabled and not modal)
        assert len(chosen) <= 2 and all(
            r["category"] not in ("도구", "기타") for r in chosen
        )
        assert result["applied"] == bool(chosen)
        if not enabled and not modal:
            assert result["reviewCandidates"]


@pytest.fixture
def bundle_arrays(actual):
    # The runtime model also contains nested objects derived from several arrays.
    # Corrupt just one stored array, preserving the original format and version.
    with np.load(act.MODEL, allow_pickle=False) as archive:
        return dict(archive)


def test_rejected_model_weights_and_safe_unavailability(
    monkeypatch, tmp_path, bundle_arrays
):
    f = tmp_path / "model.npz"
    f.write_bytes(b"wrong")
    f.with_suffix(".sha256").write_text("0" * 64)
    monkeypatch.setattr(act, "MODEL", f)
    assert not act.available()
    bad = {**bundle_arrays, "weight": np.full((act.DIM, act.K), np.nan)}
    buf = io.BytesIO()
    np.savez_compressed(buf, **bad)
    with pytest.raises(ValueError):
        act.load(buf.getvalue(), str(bundle_arrays["parent"]))


@pytest.mark.parametrize(
    "final",
    [
        None,
        "https://example.org/",
        "http://localhost:3000/test",
        "http://127.0.0.1:4000/",
        "http://user@127.0.0.1:3000/",
        "http://127.0.0.1:bad/",
    ],
)
def test_demo_requires_same_origin(final):
    data = app.Target(url="http://127.0.0.1:3000/query", allowLocal=True)
    assert app.demo_origin(data, {"finalUrl": final}) == ""
    assert (
        app.demo_origin(data, {"finalUrl": "http://127.0.0.1:3000/two"})
        == "http://127.0.0.1:3000"
    )
    data.allowLocal = False
    assert not app.demo_origin(data, {"finalUrl": "http://127.0.0.1:3000/x"})


def test_corrupted_node_shape(monkeypatch, tmp_path, bundle_arrays):
    f = tmp_path / "model.npz"
    np.savez_compressed(f, **{**bundle_arrays, "left": np.zeros(2, dtype="i")})
    f.with_suffix(".sha256").write_text(hashlib.sha256(f.read_bytes()).hexdigest())
    monkeypatch.setattr(act, "MODEL", f)
    assert not act.available()


@pytest.mark.parametrize("port", [4829, 4831])
def test_tracking_not_a_local_target(port):
    with pytest.raises(app.HTTPException) as err:
        app.history_url(app.Target(url=f"http://127.0.0.1:{port}/", allowLocal=True))
    assert err.value.status_code == 400


def test_local_model_does_not_promote_weak_predictions(actual):
    if "workflows" not in actual.params:
        pytest.skip("local workflow artifact unavailable")
    assert not actual.params["enabled"]
    weights = actual.params["weights"]
    assert np.isclose(weights.sum(), 1) and min(weights) > 0
    assert not np.any(actual.params["spread"] <= 0)
    assert actual.params["workflows"]["values"].shape[1] == 2 * act.K


def test_workflow_features_ignore_page_identity():
    a = {
        "title": "irrelevant private value",
        "url": "https://example.org/",
        "fields": ["search"],
        "layout": ["in view: action=3, link=12"],
    }
    x = act.workflows.features(a, None, [], "목록", act.LABELS)
    assert np.array_equal(
        x,
        act.workflows.features(
            a | {"title": "unrelated", "url": "https://example.net"},
            None,
            [],
            "목록",
            act.LABELS,
        ),
    )
    assert not np.array_equal(
        x,
        act.workflows.features(
            a | {"fields": ["color", "display", "settings"]},
            None,
            [],
            "목록",
            act.LABELS,
        ),
    )
    assert not np.array_equal(
        x, act.workflows.features(a, None, [], "편집", act.LABELS)
    )
    assert x.shape == (160,) and np.isfinite(x).all()

"""Offline web-only SigLIP integration. No real screenshots, weights or GPU."""

import hashlib
from unittest.mock import Mock

import numpy as np
import pytest
import test_site_feedback as feedback
from test_site_review import wait

import screen_search as base
import server
import site_multilabel as multi
import site_review as review
import site_sigweb as web
import site_training as single

examples = feedback.examples
client = feedback.client
URL = feedback.URL
K = len(base.LABELS)
A, B, C, D = base.LABELS[:4]
REQUEST = {"url": "https://example.org", "multiLabel": True, "siglip": True}


@pytest.fixture
def model(examples, tmp_path, monkeypatch):
    idx, _ = examples
    monkeypatch.setattr(multi, "MODEL", tmp_path / "unused.npz")
    monkeypatch.setattr(web, "MODEL", tmp_path / "web.npz")
    monkeypatch.setattr(web.encoder, "MODEL", tmp_path / "unused.safetensors")
    monkeypatch.setattr(web.encoder, "signature", lambda: "0123456789abcdef" * 4)
    monkeypatch.setattr(web.encoder, "available", lambda: True)
    unit = np.zeros(web.encoder.DIM, dtype=np.float32)
    unit[0] = 1
    monkeypatch.setattr(web.encoder, "encode", Mock(return_value=unit))
    monkeypatch.setattr(review, "runtime", lambda: "node")
    monkeypatch.setattr(review.default_classifier, "available", lambda: True)
    monkeypatch.setattr(
        review.default_classifier, "classify", Mock(return_value=(C, None))
    )
    # The appended unit vector contributes 0.50 to B, so B narrowly beats C.
    # Without the image branch C would always win, even without Qwen.
    width = single.dimension(idx)
    weights = np.zeros((width + web.encoder.DIM, 2 * K), dtype=np.float32)
    weights[width, 1] = 1
    bias = np.zeros(2 * K)
    bias[2] = 0.45
    bias[K : K + 4] = [0.1, 0.9, 0.95, 0.6]
    return {
        "version": multi.VERSION,
        "labels": base.LABELS,
        "signature": single.signature(idx),
        "count": 37,
        "weights": weights,
        "bias": bias,
        "threshold": 0.5,
        "discount": 0.25,
        "encoder": web.encoder.signature(),
        "sigweight": 0.25,
    }


def publish(fields):
    np.savez_compressed(web.MODEL, **fields)
    digest = hashlib.sha256(web.MODEL.read_bytes()).hexdigest()
    web.MODEL.with_suffix(".sha256").write_text(digest)
    return digest[:16]


def test_train_and_serve_have_same_weighted_kernel():
    key = np.eye(2, dtype=np.float32)
    emb = np.zeros((2, web.encoder.DIM), dtype=np.float32)
    emb[:, 0] = 1
    joined = web.combine(key, emb, 0.25)
    assert joined.dtype == np.float32
    np.testing.assert_allclose(
        joined @ joined.T, 0.75 * (key @ key.T) + 0.25 * (emb @ emb.T)
    )
    np.testing.assert_array_equal(joined[1], web.combine(key[1], emb[1], 0.25))
    for wrong in (emb[:1], emb[:, :-1], emb * 0, emb * np.nan):
        with pytest.raises(ValueError):
            web.combine(key, wrong, 0.25)


@pytest.mark.parametrize("value", [0, 1, -0.5, np.nan, np.inf, np.array([0.2])])
def test_siglip_weight_must_be_finite_scalar_inside_unit_interval(model, value):
    publish({**model, "sigweight": value})
    assert web.available() == 0


@pytest.mark.parametrize(
    "failure",
    ["missing", "corrupt", "encoder", "runtime", "index", "shape", "nan", "count"],
)
def test_unavailable_does_not_queue(client, model, monkeypatch, failure):
    if failure == "corrupt":
        publish(model)
        assert web.available() == model["count"]
        web.MODEL.with_suffix(".sha256").write_text("changed")
    elif failure == "runtime":
        publish(model)
        monkeypatch.setattr(web.encoder, "available", lambda: False)
    elif failure == "index":
        publish(model)
        monkeypatch.setattr(base, "available", lambda: False)
    elif failure != "missing":
        fields = {
            "encoder": {"encoder": "outdated"},
            "shape": {"weights": model["weights"][: -web.encoder.DIM]},
            "nan": {"bias": np.full(2 * K, np.nan)},
            "count": {"count": -1},
        }
        publish({**model, **fields[failure]})
    state = client.get(URL).json()
    assert not state["siglipReady"] and state["siglipCount"] == 0
    assert client.post(URL, json=REQUEST).status_code == 503
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize(
    "invalid",
    [
        {"siglip": 1},
        {"siglip": "true"},
        {"multiLabel": False},
        {"useAI": False},
        {"verifyAI": True},
    ],
)
def test_invalid_flags_rejected_before_work(client, model, invalid):
    publish(model)
    assert client.post(URL, json={**REQUEST, **invalid}).status_code == 422
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize("local,expected", [(True, [B, C, D]), (False, [C, B, D])])
def test_siglip_head_and_qwen_preserve_final_primary_and_original_vector(
    client, examples, model, monkeypatch, local, expected
):
    idx, xs = examples
    mid = publish(model)
    monkeypatch.setattr(
        review.site_feedback,
        "active",
        lambda *_: pytest.fail("used personalized model"),
    )
    response = client.post(URL, json={**REQUEST, "learnedOnly": local})
    assert response.status_code == 202
    detail = wait(client, response.json()["id"])
    assert detail["status"] == "done"
    state = client.get(URL).json()
    assert (
        state["siglipReady"] and state["siglipCount"] == 37 and not state["multiReady"]
    )
    for r in (response.json(), detail, state["runs"][0]):
        assert r["siglip"] is True and r["multiLabel"] is True
        assert r["learnedOnly"] is local and r["verifyAI"] is False
    result = detail["result"]
    assert result["category"] == expected[0] and result["categories"] == expected
    assert result["classifier"] == (
        "siglip-multi-visual-index-v1" if local else "siglip-multi-visual-hybrid-v1"
    )
    assert not result["warning"] and result["trainingCount"] == 0
    info = result["learning"]
    assert info["category"] == B and info["count"] == 37
    assert info["multiId"] == mid and info["siglipId"] == model["encoder"][:16]
    assert info["qwen"] == (None if local else C)
    assert info["mode"] == ("primary" if local else "hybrid")
    web.encoder.encode.assert_called_once_with(b"old")
    assert review.default_classifier.classify.call_count == int(not local)
    assert "PRIVATE" not in str(detail) and "vector" not in result
    with server.db() as db:
        signature, encoded = db.execute(
            "SELECT signature, vector FROM web_vectors WHERE run_id=?", (detail["id"],)
        ).fetchone()
    assert signature == single.signature(idx)
    np.testing.assert_array_equal(
        single.decode(idx, encoded), single.project(idx, xs[0])
    )


def test_confident_siglip_prediction_skips_qwen(client, model):
    publish({**model, "sigweight": 0.64})
    r = client.post(URL, json=REQUEST)
    result = wait(client, r.json()["id"])["result"]
    assert result["category"] == B and result["learning"]["mode"] == "primary"
    web.encoder.encode.assert_called_once_with(b"old")
    review.default_classifier.classify.assert_not_called()


@pytest.mark.parametrize("failure", ["runtime", "import", "malformed", "lost_file"])
def test_failed_encoding_falls_back_without_exposing_errors(
    client, model, monkeypatch, failure
):
    publish(model)
    if failure == "malformed":
        web.encoder.encode.return_value = np.zeros(web.encoder.DIM)
    elif failure == "lost_file":
        browser = review.browser

        def lose_weights(*args):
            web.MODEL.unlink()
            return browser(*args)

        monkeypatch.setattr(review, "browser", lose_weights)
    else:
        web.encoder.encode.side_effect = (
            RuntimeError if failure == "runtime" else ImportError
        )("PRIVATE")
    response = client.post(URL, json={**REQUEST, "learnedOnly": True})
    assert response.status_code == 202
    detail = wait(client, response.json()["id"])
    assert detail["status"] == "done"
    result = detail["result"]
    assert result["warning"] and "PRIVATE" not in str(detail)
    assert result["category"] == A and "categories" not in result
    assert result["classifier"] == "visual-index-v1"
    assert "multiId" not in result["learning"] and "siglipId" not in result["learning"]


def test_migration_and_default_never_opt_into_web_model(client, model):
    publish(model)
    previous = feedback.add(category=D)
    review.shutdown()
    with server.db() as db:
        db.execute("ALTER TABLE web_runs DROP COLUMN siglip")
    review.init()
    old = client.get(f"{URL}/{previous}").json()
    assert old["siglip"] is False and old["result"] == {"category": D}
    response = client.post(URL, json={"url": REQUEST["url"], "learnedOnly": True})
    detail = wait(client, response.json()["id"])
    assert detail["siglip"] is False and detail["result"]["category"] == A
    web.encoder.encode.assert_not_called()


def test_multi_without_siglip_uses_legacy_head(client, model):
    publish(model)
    legacy = {k: v for k, v in model.items() if k not in ("encoder", "sigweight")}
    legacy["weights"] = model["weights"][: -web.encoder.DIM]
    legacy["count"] = 11
    np.savez_compressed(multi.MODEL, **legacy)
    multi.MODEL.with_suffix(".sha256").write_text(
        hashlib.sha256(multi.MODEL.read_bytes()).hexdigest()
    )
    response = client.post(URL, json={**REQUEST, "siglip": False, "learnedOnly": True})
    assert response.status_code == 202
    result = wait(client, response.json()["id"])["result"]
    assert result["category"] == C and result["learning"]["count"] == 11
    assert "siglipId" not in result["learning"]
    web.encoder.encode.assert_not_called()


def test_qwen_failure_keeps_valid_web_labels(client, model):
    publish(model)
    review.default_classifier.classify.side_effect = RuntimeError("PRIVATE")
    response = client.post(URL, json=REQUEST)
    detail = wait(client, response.json()["id"])
    result = detail["result"]
    assert result["warning"] and "PRIVATE" not in str(detail)
    assert result["categories"] == [B, C, D] and result["learning"]["mode"] == "primary"
    assert result["learning"]["siglipId"] == model["encoder"][:16]
    review.default_classifier.classify.assert_called_once()

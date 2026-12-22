"""Exercise multi-label inference with synthetic features and an isolated library."""

import hashlib

import numpy as np
import pytest
import test_site_feedback as feedback
from test_site_review import wait

import screen_search as base
import server
import site_multilabel as multi
import site_review as review
import site_training as single

examples = feedback.examples
client = feedback.client
URL = feedback.URL
K = len(base.LABELS)
A, B, C, D = base.LABELS[:4]
REQUEST = {"url": "https://example.org", "multiLabel": True}


@pytest.fixture
def model(examples, tmp_path, monkeypatch):
    idx, _ = examples
    monkeypatch.setattr(multi, "MODEL", tmp_path / "multi.npz")
    monkeypatch.setattr(review, "runtime", lambda: "node")
    monkeypatch.setattr(review.default_classifier, "available", lambda: True)
    monkeypatch.setattr(review.default_classifier, "classify", lambda *_: (C, None))
    # B wins locally by a small margin. The synthetic Qwen vote switches it to C.
    bias = np.zeros(2 * K)
    bias[:3] = [0, 0.5, 0.45]
    bias[K : K + 4] = [0.1, 0.9, 0.95, 0.6]
    return {
        "version": multi.VERSION,
        "labels": base.LABELS,
        "signature": single.signature(idx),
        "count": 41,
        "weights": np.zeros((single.dimension(idx), 2 * K)),
        "bias": bias,
        "threshold": 0.5,
        "discount": 0.25,
    }


def publish(fields):
    np.savez_compressed(multi.MODEL, **fields)
    digest = hashlib.sha256(multi.MODEL.read_bytes()).hexdigest()
    multi.MODEL.with_suffix(".sha256").write_text(digest)
    return digest[:16]


def test_decode_ranks_discounted_labels_without_padding_or_duplicates():
    scores = np.zeros(2 * K)
    scores[1] = 0.8
    scores[K : K + 4] = [1, 0.9, 0.75, 0.6]
    scores[K + multi.OTHER] = 1
    assert multi.decode(0, scores, 0.5, 0.5) == [0, 2, 3]
    assert multi.decode(0, scores, 0.75, 0.5) == [0, 2]
    assert multi.decode(0, scores, 0.8, 0.5) == [0]
    assert multi.decode(multi.OTHER, scores, 0.5, 0.5) == [multi.OTHER]


def test_fit_distinguishes_primary_and_membership_with_sample_weights():
    x = np.zeros((2, 3))
    primary = np.array([0, 1])
    positive = np.eye(K)[:2]
    positive[:, 2] = 1
    weights, bias = multi.fit(x, primary, positive, np.array([1, 3]), 0.1)
    np.testing.assert_allclose(weights, 0)
    np.testing.assert_allclose(bias[:3], [0.25, 0.75, 0])
    np.testing.assert_allclose(bias[K : K + 3], [0.25, 0.75, 1])
    positive[1, 1] = 0
    with pytest.raises(ValueError):
        multi.fit(x, primary, positive, np.ones(2), 0.1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", -1),
        ("labels", base.LABELS[::-1]),
        ("signature", "old"),
        ("count", np.inf),
        ("threshold", 0),
        ("discount", 1.1),
        ("weights", np.zeros((1, K))),
        ("bias", np.full(2 * K, np.nan)),
    ],
)
def test_invalid_model_is_unavailable(model, field, value):
    publish({**model, field: value})
    assert multi.available() == 0


@pytest.mark.parametrize("failure", ["missing", "checksum", "invalid", "index"])
def test_unavailable_model_rejects_submission(client, model, monkeypatch, failure):
    if failure == "checksum":
        publish(model)
        assert multi.available() == model["count"]
        multi.MODEL.with_suffix(".sha256").write_text("wrong")
    elif failure == "invalid":
        publish({**model, "count": np.inf})
    elif failure == "index":
        publish(model)
        monkeypatch.setattr(base, "available", lambda: False)
    state = client.get(URL).json()
    assert state["multiReady"] is False and state["multiCount"] == 0
    assert client.post(URL, json=REQUEST).status_code == 503
    assert client.get(URL).json()["runs"] == []


@pytest.mark.parametrize(
    "options", [{"useAI": False}, {"verifyAI": True}, {"multiLabel": "true"}]
)
def test_invalid_options_never_queue(client, model, options):
    publish(model)
    assert client.post(URL, json={**REQUEST, **options}).status_code == 422
    assert client.get(URL).json()["runs"] == []


@pytest.mark.parametrize("local,expected", [(True, [B, C, D]), (False, [C, B, D])])
def test_saved_result_uses_final_primary(client, model, monkeypatch, local, expected):
    model_id = publish(model)
    monkeypatch.setattr(
        review.site_feedback, "active", lambda *_: pytest.fail("private model read")
    )
    if local:
        monkeypatch.setattr(
            review.default_classifier, "classify", lambda *_: pytest.fail("Qwen called")
        )
    response = client.post(URL, json={**REQUEST, "learnedOnly": local})
    assert response.status_code == 202
    detail = wait(client, response.json()["id"])
    assert detail["status"] == "done"
    state = client.get(URL).json()
    assert state["multiReady"] is True and state["multiCount"] == model["count"]
    for row in (response.json(), state["runs"][0], detail):
        assert row["multiLabel"] is True and row["learnedOnly"] is local
        assert row["verifyAI"] is False
    result = detail["result"]
    assert result["category"] == expected[0]
    assert result["categories"] == expected
    assert result["trainingCount"] == 0
    assert result["learning"]["multiId"] == model_id
    assert result["learning"]["count"] == model["count"]
    assert result["learning"]["qwen"] == (None if local else C)
    assert "vector" not in result and "PRIVATE" not in str(detail)


def test_prediction_failure_preserves_single_category(client, model, monkeypatch):
    publish(model)

    def fail(*_):
        raise ValueError("PRIVATE")

    monkeypatch.setattr(multi.Model, "predict", fail)
    response = client.post(URL, json={**REQUEST, "learnedOnly": True})
    detail = wait(client, response.json()["id"])
    assert detail["status"] == "done"
    result = detail["result"]
    assert result["warning"] and "PRIVATE" not in str(detail)
    assert result["category"] == A and "categories" not in result
    assert "multiId" not in result["learning"]


def test_migration_and_default_keep_single_label_results(client, model):
    publish(model)
    previous = feedback.add(category=D)
    # Recreate the schema before multiLabel was introduced, then restart.
    review.shutdown()
    with server.db() as conn:
        conn.execute("ALTER TABLE web_runs DROP COLUMN multiLabel")
    review.init()
    old = client.get(f"{URL}/{previous}").json()
    assert old["multiLabel"] is False and old["result"] == {"category": D}
    response = client.post(URL, json={"url": REQUEST["url"], "learnedOnly": True})
    detail = wait(client, response.json()["id"])
    assert detail["multiLabel"] is False
    assert detail["result"]["category"] == A and "categories" not in detail["result"]


@pytest.mark.parametrize("local", [True, False])
def test_index_missing_after_submission_reports_failure(
    client, model, monkeypatch, local
):
    import threading

    publish(model)
    monkeypatch.setattr(review, "learning_ready", lambda: False)
    monkeypatch.setattr(
        review,
        "browser",
        lambda *_: ({"category": None, "warning": "", "timings": {}}, b"test"),
    )
    result, _ = review.analyze(
        review.Target(**REQUEST, learnedOnly=local), threading.Event(), lambda *_: None
    )
    assert result["category"] == (None if local else C)
    assert "다중 유형" in result["warning"] and "categories" not in result

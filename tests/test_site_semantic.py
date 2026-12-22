"""Offline image/text scoring and API contracts using synthetic unit vectors."""

import hashlib

import numpy as np
import pytest
import test_site_sigweb as fixtures
from test_site_feedback import add
from test_site_review import wait

import site_review as review
import site_semantic as semantic
import site_sigweb as web

# Reuse the isolated TestClient, temporary index and mocked browser/Qwen/encoder.
examples = fixtures.examples
model = fixtures.model
client = fixtures.client
URL = fixtures.URL
REQUEST = {**fixtures.REQUEST, "semantic": True}
K = semantic.CLASSES
A, B, C, D = semantic.base.LABELS[:4]


@pytest.fixture
def fields(model, tmp_path, monkeypatch):
    monkeypatch.setattr(semantic, "MODEL", tmp_path / "semantic.npz")
    fixtures.publish(model)
    # The fake image is e0. C matches, A opposes, all other categories tie at 0.
    bank = np.zeros((K, 6, web.encoder.DIM), dtype=np.float32)
    bank[:, :, 1] = 1
    bank[[0, 2], :, 1] = 0
    bank[0, :, 0] = -1
    bank[2, :, 0] = 1
    return {
        **model,
        "count": 51,
        "discount": 1.0,
        "semantic_version": semantic.VERSION,
        "text_vectors": bank,
        "text_digest": "abcdef01" * 8,
        "origin": np.zeros(K),
        "spread": np.ones(K),
        "strength": 0.3,
    }


def publish(fields):
    path = semantic.MODEL
    np.savez_compressed(path, **fields)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(digest)
    return digest[:16]


def test_mean_cosines_for_single_and_batched_images():
    x, y = np.eye(2, web.encoder.DIM, dtype=np.float32)
    prompts = np.array([[x, x, x, x, y, -y], [y, y, y, x, x, -x]])
    expected = [[4 / 6, 1 / 6], [0, 3 / 6]]
    np.testing.assert_allclose(semantic.similarities([x, y], prompts), expected)
    np.testing.assert_allclose(semantic.similarities(x, prompts), expected[0])
    for invalid in (x[:-1], x * 0, x * np.nan, [[x]]):
        with pytest.raises(ValueError):
            semantic.similarities(invalid, prompts)


def test_adjust_centers_each_image_clips_and_preserves_secondary_support():
    raw = np.array([[0.6, 0.1, 0.7, 0.9], [0.3, 0.4, 0.3, 0.6]])
    sim = np.array([[1.0, -1.0], [0.8, 0.6]])
    adjusted = semantic.adjust(
        raw, sim, np.array([0.1, 0.1]), np.array([0.2, 0.1]), 0.1
    )
    np.testing.assert_allclose(
        adjusted - raw, [[0.3, -0.3, 0.3, -0.3], [0, -0.2, 0, -0.2]], atol=1e-7
    )
    np.testing.assert_allclose(
        adjusted[:, 2:] - adjusted[:, :2], raw[:, 2:] - raw[:, :2], atol=1e-7
    )


@pytest.mark.parametrize(
    "invalid",
    [
        {"semantic_version": semantic.VERSION + 1},
        {"semantic_version": semantic.VERSION + 0.5},
        {"semantic_version": str(semantic.VERSION)},
        {"semantic_version": [semantic.VERSION]},
        {"text_digest": "not-a-digest"},
        {"text_vectors": np.zeros((K, 5, web.encoder.DIM), dtype=np.float32)},
        {"text_vectors": np.zeros((K, 6, web.encoder.DIM), dtype=np.float32)},
        {"origin": np.full(K, np.nan)},
        {"spread": np.zeros(K)},
        {"spread": np.ones(K - 1)},
        {"strength": 0},
        {"strength": np.inf},
        {"strength": np.array([0.2])},
        {"discount": 0.5},
        {"encoder": "wrong-encoder"},
    ],
)
def test_invalid_model_is_not_available(fields, invalid):
    publish({**fields, **invalid})
    assert semantic.available() == 0
    web.encoder.encode.assert_not_called()


def test_get_handles_missing_and_replaced_artifacts_without_inference(client, fields):
    def check(count):
        response = client.get(URL)
        assert response.status_code == 200
        state = response.json()
        assert state["semanticReady"] is bool(count)
        assert state["semanticCount"] == count
        assert state["siglipReady"] and state["siglipCount"] == 37
        assert state["runs"] == []

    check(0)
    publish(fields)
    check(51)
    semantic.MODEL.with_suffix(".sha256").write_text("changed")
    check(0)
    assert client.post(URL, json=REQUEST).status_code == 503
    publish({**fields, "count": 52})
    check(52)
    web.encoder.encode.assert_not_called()


def test_get_and_submit_require_the_web_model(client, fields, monkeypatch):
    publish(fields)
    web.MODEL.unlink()
    monkeypatch.setattr(
        semantic, "available", lambda: pytest.fail("missing image model")
    )
    state = client.get(URL).json()
    assert not state["semanticReady"] and state["semanticCount"] == 0
    assert client.post(URL, json=REQUEST).status_code == 503
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize("invalid", [{"semantic": 1}, {"siglip": False}])
def test_reject_invalid_flags_before_queueing(client, fields, invalid):
    publish(fields)
    assert client.post(URL, json={**REQUEST, **invalid}).status_code == 422
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()


def test_semantic_changes_primary_and_exposes_only_top_matches(client, fields):
    model_id = publish(fields)
    queued = client.post(URL, json=REQUEST)
    assert queued.status_code == 202
    detail = wait(client, queued.json()["id"])
    assert detail["status"] == "done"
    for record in (queued.json(), detail, client.get(URL).json()["runs"][0]):
        assert record["semantic"] is True
    result = detail["result"]
    assert result["classifier"] == "text-siglip-multi-visual-index-v1"
    assert result["category"] == C and result["categories"] == [C, D]
    assert not result["warning"] and "PRIVATE" not in str(detail)
    info = result["learning"]
    assert info["multiId"] == model_id and info["count"] == fields["count"]
    assert info["semantic"] == {
        "prompts": K * 6,
        "weight": fields["strength"],
        "textId": fields["text_digest"][:16],
        "matches": [
            {"category": C, "similarity": 1.0},
            {"category": B, "similarity": 0.0},
            {"category": D, "similarity": 0.0},
        ],
    }
    web.encoder.encode.assert_called_once_with(b"old")
    review.default_classifier.classify.assert_not_called()


def test_semantic_is_opt_in_even_when_ready(client, fields):
    publish(fields)
    queued = client.post(URL, json={**fixtures.REQUEST, "learnedOnly": True})
    detail = wait(client, queued.json()["id"])
    assert detail["semantic"] is False
    assert detail["result"]["category"] == B
    assert "semantic" not in detail["result"]["learning"]


def test_existing_record_is_not_marked_semantic_after_migration(client, fields):
    publish(fields)
    old_id = add(category=D)
    review.shutdown()
    with review.db() as db:
        db.execute("ALTER TABLE web_runs DROP COLUMN semantic")
    review.init()
    old = client.get(f"{URL}/{old_id}").json()
    assert old["semantic"] is False and old["result"] == {"category": D}
    assert client.get(URL).json()["runs"][0]["semantic"] is False
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize("failure", ["removed", "encoder", "invalid_scores"])
def test_failure_after_queue_keeps_base_prediction_and_redacts_errors(
    client, fields, monkeypatch, failure
):
    publish(fields)
    if failure == "removed":
        browser = review.browser

        def remove_file(*args):
            semantic.MODEL.unlink()
            return browser(*args)

        monkeypatch.setattr(review, "browser", remove_file)
    elif failure == "encoder":
        web.encoder.encode.side_effect = RuntimeError("PRIVATE")
    else:
        monkeypatch.setattr(semantic, "adjust", lambda *_: np.full(2 * K, np.nan))
    queued = client.post(URL, json={**REQUEST, "learnedOnly": True})
    assert queued.status_code == 202
    detail = wait(client, queued.json()["id"])
    assert detail["status"] == "done" and "PRIVATE" not in str(detail)
    result = detail["result"]
    assert result["warning"] and result["category"] == A
    assert result["classifier"] == "visual-index-v1" and "categories" not in result
    assert not {"semantic", "siglipId", "multiId"}.intersection(result["learning"])

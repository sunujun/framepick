"""Foreground-intent contract using only toy weights, synthetic PNGs and stubbed inference."""

import hashlib
import threading
from unittest.mock import Mock

import numpy as np
import pytest
import test_site_regions as fixtures
from test_site_feedback import add
from test_site_focus import image
from test_site_review import wait

import screen_search as base
import site_intent as intent
import site_review as review
import site_sigweb as web
import site_training as training

examples = fixtures.examples
model = fixtures.model
client = fixtures.client
fields = fixtures.fields
params = fixtures.params
config = fixtures.config
browser = fixtures.browser
evidence = fixtures.evidence
viewport = fixtures.viewport
URL = fixtures.URL
REQUEST = {**fixtures.REQUEST, "intent": True}
D = web.encoder.DIM
M = intent.M


def arrays():
    return {
        "weight": np.zeros((D, M), dtype="f"),
        "bias": np.zeros(M, dtype="f"),
        "prompts": np.zeros((M, D), dtype="f"),
        "language": np.zeros((intent.TEXT_WIDTH, M), dtype="f"),
    }


@pytest.fixture
def bundle(config, tmp_path, monkeypatch):
    monkeypatch.setattr(intent, "MODEL", tmp_path / "intent.npz")
    prior = fixtures.publish(config)
    return {
        **config,
        "prior": prior,
        "purposes": intent.PURPOSES,
        "reviewed": 21,
        "examples": 17,
        **{"action_" + k: v for k, v in arrays().items()},
    }


def publish(payload):
    path = intent.MODEL
    np.savez_compressed(path, **payload)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(digest)
    return digest[:16]


def test_only_headings_and_buttons_contribute_ephemeral_features():
    text, tags = intent.controls(
        {
            "actions": ["action", "Allow", None, 4],
            "heading": ["heading", "Privacy"],
            "elements": ["switch", None],
            "fields": ["PRIVATE"],
            "title": "PRIVATE",
            "samples": ["PRIVATE"],
            "value": "PRIVATE",
        }
    )
    assert text == "Allow Privacy" and tags == ["switch"]
    assert intent.controls({"actions": "PRIVATE", "elements": None}) == ("", [])
    a = intent.lexical("ＡＬＬＯＷ 123 PRIVACY")
    assert np.linalg.norm(a) == pytest.approx(1.0)
    np.testing.assert_array_equal(a, intent.lexical(text))
    assert not intent.lexical("123____  ").any()
    assert (
        intent.controls({"actions": ["long" * 90] * 100})[0].split()
        == ["long" * 24] * 10
    )


@pytest.mark.parametrize(
    ("purpose", "tags", "label"),
    [
        ("acknowledge", ["action"], "기타"),
        ("consent", ["action", "link"], "기타"),
        ("navigation", ["link"], "기타"),
        ("preferences", ["radio"], "설정"),
        ("authentication", ["password"], "로그인"),
        ("input", ["textarea"], "편집"),
        ("other", [], None),
        ("input", ["action"], None),
        ("preferences", ["link"], None),
        ("authentication", [], None),
        ("consent", ["email"], None),
        ("navigation", ["grid"], None),
    ],
)
def test_dominant_visual_purpose_needs_compatible_controls(purpose, tags, label):
    p = arrays()
    p["weight"][0, intent.PURPOSES.index(purpose)] = 3.0
    z = np.eye(1, D, dtype="f")[0]
    name, confidence, category = intent.ActionModel(**p).predict(z, {"elements": tags})
    assert name == purpose and 0.5 <= confidence <= 1
    assert category == label


@pytest.mark.parametrize(
    ("controls", "purpose", "label"),
    [
        (["password"], "authentication", "로그인"),
        (["radio", "switch"], "preferences", "설정"),
    ],
)
def test_structural_evidence_breaks_visual_ties(controls, purpose, label):
    actual = intent.ActionModel(**arrays()).predict(np.zeros(D), {"elements": controls})
    assert actual[0] == purpose and actual[2] == label


def test_language_votes_use_only_permitted_control_text():
    p = arrays()
    phrase = "Sign in"
    p["language"][:, 3] = intent.lexical(phrase)
    action = intent.ActionModel(**p)
    z = np.zeros(D)
    name, confidence, category = action.predict(z, {"actions": [phrase]})
    assert (name, category) == ("authentication", "로그인") and confidence > 0.5
    _, confidence, category = action.predict(
        z, {"fields": [phrase], "samples": [phrase]}
    )
    assert confidence < 0.5 and category is None
    with pytest.raises(ValueError, match="점수"):
        action.predict(np.full(D, np.nan), {})


@pytest.mark.parametrize(
    "invalid",
    [
        {"prior": "0" * 64},
        {"purposes": intent.PURPOSES[::-1]},
        {"reviewed": 0},
        {"examples": 64},
        {"examples": np.array([1])},
        {"reviewed": 1.5},
        {"action_weight": np.zeros((D, M + 1))},
        {"action_bias": np.zeros(M, dtype=int)},
        {"action_prompts": np.full((M, D), np.nan)},
        {"action_language": np.full((intent.TEXT_WIDTH, M), np.inf)},
        {"count": 64, "active_count": 5},
    ],
)
def test_invalid_model_never_runs(bundle, invalid):
    publish({**bundle, **invalid})
    assert not intent.available()
    web.encoder.encode.assert_not_called()
    web.encoder.encode_batch.assert_not_called()


def test_availability_tracks_checksums_and_prior_model(client, bundle, config):
    def ready(count):
        state = client.get(URL).json()
        assert state["intentReady"] is bool(count)
        assert state["intentCount"] == count
        assert state["runs"] == []
        if not count:
            assert client.post(URL, json=REQUEST).status_code == 503

    ready(0)
    publish(bundle)
    ready(63)
    intent.MODEL.with_suffix(".sha256").write_text("tampered")
    ready(0)
    publish(bundle)
    ready(63)
    fixtures.publish({**config, "hard_pairs": 29})
    ready(0)
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize(
    "invalid",
    [
        {"intent": 1},
        {"regions": False},
        {"focus": False},
        {"semantic": False},
        {"siglip": False},
        {"multiLabel": False},
        {"verifyAI": True},
        {"useAI": False},
    ],
)
def test_intent_dependencies_before_enqueue(client, bundle, invalid):
    publish(bundle)
    assert client.post(URL, json={**REQUEST, **invalid}).status_code == 422
    assert not client.get(URL).json()["runs"]
    web.encoder.encode.assert_not_called()


def test_previous_mode_and_migration_preserve_opt_out(
    client, bundle, browser, monkeypatch
):
    publish(bundle)
    i = add(category=fixtures.A)
    review.shutdown()
    with review.db() as db:
        db.execute("ALTER TABLE web_runs DROP COLUMN intent")
    review.init()
    assert client.get(f"{URL}/{i}").json()["intent"] is False
    predict = Mock(side_effect=AssertionError("intent must be opt-in"))
    monkeypatch.setattr(intent.ActionModel, "predict", predict)
    queued = client.post(URL, json={**fixtures.REQUEST, "learnedOnly": True})
    detail = wait(client, queued.json()["id"])
    assert detail["status"] == "done" and detail["intent"] is False
    assert "intent" not in detail["result"]["learning"]
    assert "regions" in detail["result"]["learning"]
    predict.assert_not_called()


@pytest.mark.parametrize(("modal", "cancel"), [(False, False), (True, True)])
def test_inactive_or_cancelled_skips_action_model(
    bundle, examples, browser, evidence, viewport, monkeypatch, modal, cancel
):
    model_id = publish(bundle)
    idx, xs = examples
    active = intent.current(idx)
    predict = Mock(side_effect=AssertionError("no foreground"))
    monkeypatch.setattr(intent.ActionModel, "predict", predict)
    if not modal:
        evidence.pop("focus")
        evidence["regions"] = {
            "items": [
                fixtures.part(
                    "dialog",
                    fixtures.CENTER,
                    "shadow",
                    False,
                    {"elements": ["password"]},
                )
            ]
        }
    stop = threading.Event()
    if cancel:
        stop.set()
    pred = base.classify(viewport, evidence, stop)
    *_, info = active.predict(
        pred, training.project(idx, xs[0]), viewport, evidence, stop
    )
    assert info == {
        "modelId": model_id,
        "modal": modal,
        "purpose": None,
        "confidence": None,
        "trainingCount": 63,
        "reviewedCount": 21,
        "modalCount": 17,
        "applied": False,
    }
    predict.assert_not_called()


def test_api_foreground_only_private_text_and_original_png(
    client, bundle, browser, evidence, viewport
):
    # A foreground-only lexical cue overrides the weak regional vote.
    phrase = "PRIVATE confirmation"
    bundle["action_language"][:, 4] = intent.lexical(phrase) * 2
    model_id = publish(bundle)
    dom = {"elements": ["text"], "actions": [phrase], "fields": ["PRIVATE value"]}
    evidence["regions"] = {
        "items": [
            fixtures.part(),
            fixtures.part("dialog", fixtures.CENTER, "iframe", True, dom),
        ]
    }
    queued = client.post(URL, json=REQUEST)
    assert queued.status_code == 202
    i = queued.json()["id"]
    detail = wait(client, i)
    assert detail["status"] == "done"
    state = client.get(URL).json()
    for obj in (queued.json(), detail, state["runs"][0]):
        assert obj["intent"] and "PRIVATE" not in str(obj)
    result = detail["result"]
    assert not result["warning"]
    assert (
        result["classifier"] == "intent-regions-focus-text-siglip-multi-visual-index-v1"
    )
    learning = result["learning"]
    info = learning["intent"]
    assert info["modelId"] == learning["multiId"] == model_id
    assert (
        info["trainingCount"] == 63
        and info["reviewedCount"] == 21
        and info["modalCount"] == 17
    )
    assert info["applied"] and info["modal"] and info["purpose"] == "input"
    assert 0.5 <= info["confidence"] <= 1
    assert learning["regions"]["items"][0]["source"] == "iframe"
    assert learning["regions"]["items"][0]["category"] == result["category"] == "편집"
    assert (
        learning["focus"]["foreground"] == "편집"
        and learning["focus"]["background"] == fixtures.A
    )
    assert client.get(f"{URL}/{i}/image").content == viewport
    np.testing.assert_array_equal(
        image(web.encoder.encode.call_args.args[0]), image(viewport)[30:90, 50:150]
    )
    review.default_classifier.classify.assert_not_called()


def test_uncertain_intent_preserves_underlying_vote_and_requests_review(
    client, bundle, browser, evidence
):
    publish(bundle)
    evidence["focus"]["foreground"] = {"elements": ["link"], "fields": ["PRIVATE"]}
    queued = client.post(URL, json={**REQUEST, "learnedOnly": True})
    i = queued.json()["id"]
    detail = wait(client, i)
    result = detail["result"]
    info = result["learning"]["intent"]
    regions = result["learning"]["regions"]
    assert info["modal"] and not info["applied"]
    assert info["confidence"] == pytest.approx(1 / M, abs=1e-6)
    assert result["category"] == regions["items"][0]["category"] == fixtures.B
    assert regions["review"] and regions["uncertainty"] >= round(1 - 1 / M, 6)
    assert client.get(URL).json()["reviewQueue"] == [
        {"id": i, "uncertainty": regions["uncertainty"]}
    ]
    assert "PRIVATE" not in str(detail)


def test_intent_failure_falls_back_without_private_details(
    client, bundle, browser, monkeypatch
):
    publish(bundle)
    monkeypatch.setattr(
        intent.ActionModel, "predict", Mock(side_effect=ValueError("PRIVATE"))
    )
    queued = client.post(URL, json={**REQUEST, "learnedOnly": True})
    detail = wait(client, queued.json()["id"])
    assert detail["status"] == "done" and "PRIVATE" not in str(detail)
    result = detail["result"]
    assert result["warning"] and result["classifier"] == "visual-index-v1"
    assert "intent" not in result["learning"]


@pytest.mark.parametrize(
    "tags", [["search"], ["form", "search"], ["form", "action", "search", "li"]]
)
def test_standalone_search_is_an_input_for_discovery(tags):
    action = intent.ActionModel(**arrays())
    purpose, score, category = action.predict(np.zeros(D), {"elements": tags})
    assert (purpose, category) == ("input", "목록")
    assert score > 0.50


@pytest.mark.parametrize(
    "tags",
    [
        ["password", "search"],
        ["switch", "switch", "search"],
        ["textarea", "search"],
        ["search", "text"],
    ],
)
def test_search_inside_another_task_does_not_override_it(tags):
    assert (
        intent.ActionModel(**arrays()).predict(np.zeros(D), {"elements": tags})[2]
        != "목록"
    )

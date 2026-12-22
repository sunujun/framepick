"""Run the focus path with synthetic PNGs, local test databases and stub inference."""

import hashlib
import io
from unittest.mock import Mock

import numpy as np
import pytest
import test_site_semantic as fixtures
from PIL import Image
from test_site_feedback import add
from test_site_review import wait

import screen_search as base
import site_focus as focus
import site_review as review
import site_semantic as semantic
import site_sigweb as web
import site_training as training

examples = fixtures.examples
model = fixtures.model
client = fixtures.client
fields = fixtures.fields
URL = fixtures.URL
REQUEST = {**fixtures.REQUEST, "focus": True}
K = len(base.LABELS)
A, B, C, D, E = base.LABELS[:5]
MASK = (183, 188, 202)
FRONT = (50, 10, 130)
BACK = (15, 60, 100)


def image(raw):
    with Image.open(io.BytesIO(raw)) as im:
        return np.array(im.convert("RGB"))


@pytest.fixture
def viewport():
    # Include an already redacted field in the front layer.
    im = Image.new("RGB", (200, 120), BACK)
    im.paste(FRONT, (50, 30, 150, 90))
    im.paste(MASK, (60, 40, 80, 50))
    raw = io.BytesIO()
    im.save(raw, format="PNG")
    return raw.getvalue()


@pytest.fixture
def evidence():
    return {
        "title": "PRIVATE full page",
        "layout": ["in view: h1=1"],
        "focus": {
            "box": [0.25, 0.25, 0.5, 0.5],
            "reason": "aria",
            "foreground": {
                "title": "PRIVATE form",
                "layout": ["in view: text=1, action=1"],
                "fields": ["Input"],
                "actions": ["Send"],
                "elements": ["text"],
            },
            "background": {"title": "PRIVATE background", "heading": ["Only behind"]},
        },
    }


@pytest.fixture
def params(fields, examples, tmp_path, monkeypatch):
    monkeypatch.setattr(focus, "MODEL", tmp_path / "focus.npz")
    # Identical prompts give zero centered contribution for all classes.
    bank = np.zeros_like(fields["text_vectors"])
    bank[:, :, 0] = 1
    fixtures.publish({**fields, "text_vectors": bank})
    dim = fields["weights"].shape[0]
    idx, _ = examples
    offset = training.dimension(idx)
    weights = np.zeros((dim, K), dtype="f")
    weights[offset, 1] = 1
    weights[offset + 1, 0] = 2
    bias = np.zeros(K)
    bias[2] = 0.45
    return {
        "version": 1,
        "labels": base.LABELS,
        "signature": training.signature(idx),
        "teacher": hashlib.sha256(semantic.MODEL.read_bytes()).hexdigest(),
        "count": 59,
        "hard_pairs": 11,
        "weights": weights,
        "bias": bias,
        "center": np.zeros(dim),
        "projection": np.zeros((dim, focus.RANK), dtype="f"),
        "metric_head": np.zeros((focus.RANK, K)),
        "secondary_weights": np.zeros((dim, K)),
        "secondary_bias": np.zeros(K),
        "limits": np.full(K, 0.5),
    }


def publish(params):
    path = focus.MODEL
    np.savez_compressed(path, **params)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(digest)
    return digest[:16]


@pytest.fixture
def browser(viewport, evidence, examples, monkeypatch):
    idx, features = examples

    def classify(raw, dom, stop):
        # Each image has distinct base features to catch a swapped stored vector.
        index = 0 if raw == viewport else (1 if image(raw).shape[1] == 200 else 2)
        pred = idx.predict(features[index])
        pred.index = idx
        pred.features = features[index]
        return pred

    def encode(raw):
        # Background gets A. Foreground gets B by 0.05 before Qwen votes C.
        index = int(image(raw).shape[1] == 200 and raw != viewport)
        return np.eye(2, web.encoder.DIM, dtype="f")[index]

    monkeypatch.setattr(base, "classify", Mock(side_effect=classify))
    web.encoder.encode.side_effect = encode
    monkeypatch.setattr(
        review,
        "browser",
        lambda *_: (
            {"title": "test", "timings": {}, "warning": "", "evidence": evidence},
            viewport,
        ),
    )


def test_masking_preserves_original_and_never_places_dialog_pixels_in_background(
    viewport, evidence
):
    pixels = image(viewport)
    layers = focus.split_layers(viewport, evidence)
    assert layers.reason == focus.REASONS["aria"]
    assert layers.fg_dom == evidence["focus"]["foreground"]
    assert layers.bg_dom == evidence["focus"]["background"]
    np.testing.assert_array_equal(image(layers.foreground), pixels[30:90, 50:150])
    masked = pixels.copy()
    masked[30:90, 50:150] = MASK
    np.testing.assert_array_equal(image(layers.background), masked)
    np.testing.assert_array_equal(image(viewport), pixels)


@pytest.mark.parametrize(
    "invalid",
    [
        {"reason": "PRIVATE"},
        {"reason": []},
        {"foreground": False},
        {"background": "private"},
        {"box": None},
        {"box": [0, 0, 1]},
        {"box": [False, 0, 1, 1]},
        {"box": [0, 0, np.nan, 0.5]},
        {"box": [0, 0, 0.5, np.inf]},
        {"box": [0, 0.2, -0.1, 0.2]},
        {"box": [0.2, 0.2, 0.85, 0.2]},
        {"box": [0.1, 0.1, 0.01, 0.9]},
        {"box": [0.1, 0.1, 0.7, 0]},
    ],
)
def test_invalid_geometry_or_region_falls_back_to_whole_viewport(
    viewport, evidence, invalid
):
    evidence["focus"].update(invalid)
    assert focus.split_layers(viewport, evidence) is None


@pytest.mark.parametrize(
    "change", [{"box": [0, 0, 0.95, 1]}, {"background": {"title": "Only title"}}]
)
def test_no_background_prediction_for_hidden_or_evidenceless_page(
    viewport, evidence, change
):
    evidence["focus"].update(change)
    assert focus.split_layers(viewport, evidence).background is None


@pytest.mark.parametrize(
    "invalid",
    [
        {"version": 2},
        {"version": 1.5},
        {"count": 0},
        {"hard_pairs": [5]},
        {"teacher": "0" * 64},
        {"signature": "old"},
        {"labels": base.LABELS[::-1]},
        {"projection": np.zeros((1, focus.RANK))},
        {"metric_head": np.full((focus.RANK, K), np.nan)},
        {"secondary_bias": np.array([1] * K)},
        {"bias": np.full(K, np.inf)},
        {"limits": np.zeros(K)},
        {"limits": np.full(K, 2.1)},
    ],
)
def test_invalid_model_is_unavailable_without_inference(params, invalid):
    publish({**params, **invalid})
    assert focus.available() == 0
    web.encoder.encode.assert_not_called()


@pytest.mark.parametrize(
    "invalid",
    [
        {"focus": 1},
        {"semantic": False},
        {"siglip": False},
        {"multiLabel": False},
        {"useAI": False},
        {"verifyAI": True},
    ],
)
def test_api_rejects_conflicting_flags_without_queue_or_inference(
    client, params, invalid
):
    publish(params)
    assert client.post(URL, json={**REQUEST, **invalid}).status_code == 422
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()


def test_readiness_validates_dependencies_and_invalidates_cache(client, params, fields):
    def check(count):
        state = client.get(URL).json()
        assert state["focusReady"] is bool(count)
        assert state["focusCount"] == count
        assert state["runs"] == []
        if not count:
            assert client.post(URL, json=REQUEST).status_code == 503

    check(0)
    publish(params)
    check(59)
    focus.MODEL.with_suffix(".sha256").write_text("modified")
    check(0)
    publish({**params, "count": 60})
    check(60)
    # A valid replacement teacher still invalidates an old projection.
    fixtures.publish({**fields, "count": 52})
    check(0)
    semantic.MODEL.unlink()
    check(0)
    web.encoder.encode.assert_not_called()


def test_default_and_migrated_rows_remain_opt_out(client, params):
    publish(params)
    record = add(category=A)
    review.shutdown()
    with review.db() as db:
        db.execute("ALTER TABLE web_runs DROP COLUMN focus")
    review.init()
    assert client.get(f"{URL}/{record}").json()["focus"] is False
    queued = client.post(URL, json={**fixtures.REQUEST, "learnedOnly": True}).json()
    detail = wait(client, queued["id"])
    assert detail["focus"] is False
    assert "focus" not in detail["result"]["learning"]


def test_secondary_scores_respect_margin_order_and_class_specific_cutoffs(
    params, examples
):
    params["limits"][:5] = [0.5, 0.6, 0.4, 0.2, 0.9]
    publish(params)
    model = focus.current(examples[0])
    scores = np.zeros(K)
    scores[:5] = [1, 0.6, 0.5, 0.5, 0.87]
    scores[focus.OTHER] = 1
    assert model.labels(A, scores) == [A, D, C]
    assert model.labels("기타", scores) == ["기타"]
    scores[2:5] = 0
    assert model.secondary(A, scores) == [
        {"category": B, "score": 0.6, "threshold": 0.6}
    ]


def test_metric_projection_affects_only_the_primary_model(params, examples):
    idx, xs = examples
    offset = training.dimension(idx)
    params["projection"][offset, 0] = 0.02
    params["metric_head"][0, 3] = 0.8
    params["secondary_bias"][4] = 0.6
    publish(params)
    pred = base.classify(b"old")
    model = focus.current(idx)
    p, scores, _ = model.score(pred, training.project(idx, xs[0]), b"old")
    # A normalized metric direction's contribution is 0.8, not 0.8 * 0.01.
    assert p.category == D
    assert p.values[3] == pytest.approx(0.8)
    assert model.labels(p.category, scores) == [D, E]


def test_modal_routes_only_crop_to_qwen_and_keeps_full_image_and_vector(
    client, params, browser, examples, evidence, viewport
):
    model_id = publish(params)
    queued = client.post(URL, json=REQUEST)
    assert queued.status_code == 202
    i = queued.json()["id"]
    detail = wait(client, i)
    for row in (queued.json(), detail, client.get(URL).json()["runs"][0]):
        assert row["focus"] is True and "PRIVATE" not in str(row)
    assert detail["status"] == "done"
    result = detail["result"]
    assert result["classifier"] == "focus-text-siglip-multi-visual-hybrid-v1"
    assert result["categories"] == [C] and not result["warning"]
    info = result["learning"]
    assert info["category"] == B and info["qwen"] == C
    assert info["count"] == 59 and info["multiId"] == model_id
    assert info["focus"] == {
        "modal": True,
        "foreground": C,
        "background": A,
        "reason": focus.REASONS["aria"],
        "modelId": model_id,
        "hardPairs": 11,
        "secondary": [],
    }
    layers = focus.split_layers(viewport, evidence)
    assert [(c.args[0], c.args[1]) for c in base.classify.call_args_list] == [
        (viewport, evidence),
        (layers.background, layers.bg_dom),
        (layers.foreground, layers.fg_dom),
    ]
    assert [c.args[0] for c in web.encoder.encode.call_args_list] == [
        layers.background,
        layers.foreground,
    ]
    qwen = review.default_classifier.classify
    qwen.assert_called_once()
    assert qwen.call_args.args[:2] == (layers.foreground, layers.fg_dom)
    assert client.get(f"{URL}/{i}/image").content == viewport
    idx, xs = examples
    with review.db() as db:
        sig, encoded = db.execute(
            "SELECT signature,vector FROM web_vectors WHERE run_id=?", (i,)
        ).fetchone()
    assert sig == training.signature(idx)
    np.testing.assert_array_equal(
        training.decode(idx, encoded), training.project(idx, xs[0])
    )


@pytest.mark.parametrize(
    "dom,expected",
    [
        ({"elements": ["form", "password"]}, "로그인"),
        (
            {
                "elements": ["checkbox", "select"],
                "fields": ["Notifications", "Language"],
            },
            "설정",
        ),
        (
            {
                "actions": ["Accept", "Reject"],
                "elements": [],
                "layout": ["in view: h2=1, action=2"],
            },
            "기타",
        ),
    ],
)
def test_clear_modal_actions_use_structure_without_qwen(
    client, params, browser, evidence, dom, expected
):
    evidence["focus"]["foreground"] = dom
    publish(params)
    detail = wait(client, client.post(URL, json=REQUEST).json()["id"])
    result = detail["result"]
    assert result["category"] == expected
    assert result["learning"]["focus"]["foreground"] == expected
    assert result["learning"]["focus"]["background"] == A
    review.default_classifier.classify.assert_not_called()


def test_absent_modal_keeps_one_whole_screen_analysis(
    client, params, browser, evidence, viewport
):
    evidence.pop("focus")
    publish(params)
    detail = wait(
        client, client.post(URL, json={**REQUEST, "learnedOnly": True}).json()["id"]
    )
    info = detail["result"]["learning"]["focus"]
    assert (
        not info["modal"] and info["foreground"] is None and info["background"] is None
    )
    web.encoder.encode.assert_called_once_with(viewport)
    base.classify.assert_called_once()
    review.default_classifier.classify.assert_not_called()


@pytest.mark.parametrize("failure", ["removed", "encoder", "nonfinite"])
def test_inference_failure_falls_back_without_dumping_secrets(
    client, params, browser, monkeypatch, viewport, failure
):
    publish(params)
    if failure == "removed":
        previous = review.browser

        def remove(*args):
            focus.MODEL.unlink()
            return previous(*args)

        monkeypatch.setattr(review, "browser", remove)
    elif failure == "encoder":
        web.encoder.encode.side_effect = RuntimeError("PRIVATE")
    else:
        monkeypatch.setattr(semantic, "adjust", lambda *_: np.full(2 * K, np.nan))
    detail = wait(
        client, client.post(URL, json={**REQUEST, "learnedOnly": True}).json()["id"]
    )
    assert detail["status"] == "done" and "PRIVATE" not in str(detail)
    result = detail["result"]
    assert result["category"] == A and result["warning"]
    assert result["classifier"] == "visual-index-v1"
    assert "focus" not in result["learning"] and "categories" not in result
    assert client.get(f"{URL}/{detail['id']}/image").content == viewport


@pytest.mark.parametrize(
    ("dom", "expected"),
    [
        ({"layout": ["in view: action=1, h1=1"]}, "기타"),
        ({"actions": ["Apply"]}, "기타"),
        ({"layout": ["in view: action=5"], "actions": ["Apply"]}, None),
        ({"layout": ["in view: action=1, link=4"]}, None),
        ({"actions": ["Apply"], "samples": ["a", "b", "c", "d"]}, None),
        ({"layout": ["h1 untrusted action=2"]}, None),
        ({"fields": ["Note"], "actions": ["Send"]}, None),
        ({"elements": ["checkbox", "select", "text"]}, None),
        ({"elements": "password"}, None),
    ],
)
def test_dialog_role_distinguishes_simple_confirmation_from_other_controls(
    dom, expected
):
    assert focus.dialog_role(dom) == expected

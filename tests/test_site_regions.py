"""Exercise region planning and active learning with mock inference, local DB and PNGs."""

import hashlib
import io
import threading
from unittest.mock import Mock

import numpy as np
import pytest
import test_site_focus as fixtures
from PIL import Image
from test_site_feedback import add
from test_site_review import wait

import screen_search as base
import site_focus as focus
import site_regions as region
import site_review as review
import site_sigweb as web
import site_training as training

examples = fixtures.examples
model = fixtures.model
client = fixtures.client
fields = fixtures.fields
params = fixtures.params
browser = fixtures.browser
evidence = fixtures.evidence
viewport = fixtures.viewport
URL = fixtures.URL
REQUEST = {**fixtures.REQUEST, "regions": True}
FULL = [0, 0, 1, 1]
CENTER = [0.25, 0.25, 0.5, 0.5]
A, B, C = base.LABELS[:3]


def part(kind="main", box=None, source="document", blocking=False, dom=None):
    return {
        "kind": kind,
        "source": source,
        "box": FULL if box is None else box,
        "dom": {} if dom is None else dom,
        "blocking": blocking,
    }


@pytest.fixture
def config(params, tmp_path, monkeypatch):
    fixtures.publish(params)
    monkeypatch.setattr(region, "MODEL", tmp_path / "regions.npz")

    def batch(pngs):
        return np.tile(np.eye(1, web.encoder.DIM, dtype=np.float32), (len(pngs), 1))

    monkeypatch.setattr(web.encoder, "encode_batch", Mock(side_effect=batch))
    return {
        **params,
        "baseline": hashlib.sha256(focus.MODEL.read_bytes()).hexdigest(),
        "active_count": 4,
        "count": params["count"] + 4,
    }


def publish(config):
    path = region.MODEL
    np.savez_compressed(path, **config)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix(".sha256").write_text(digest)
    return digest[:16]


@pytest.mark.parametrize("source", ["document", "shadow", "iframe"])
def test_embedded_panel_replaces_shell_without_leaking_root_contents(evidence, source):
    shell = evidence["focus"]
    shell["box"] = FULL
    panel = part("dialog", CENTER, source, True, {"elements": ["password"]})
    evidence["regions"] = {
        "items": [part("dialog", FULL, "document", True), part(), panel],
        "frames": 2,
        "shadows": 1,
        "ms": 18,
    }
    clean, items, meta = region.plan(evidence)
    assert items[0] == panel and items[1:] == [part()]
    assert clean["focus"]["box"] == CENTER
    assert clean["focus"]["foreground"] == panel["dom"]
    assert clean["focus"]["background"] == shell["background"]
    assert clean["title"] == evidence["title"] and "regions" not in clean
    assert shell["box"] == FULL
    assert meta == {"frames": 2, "shadows": 1, "ms": 18}


def test_main_beats_similarly_sized_frame_and_nonblocking_popover():
    main = part("main", [0, 0.12, 1, 0.8])
    panel = part("dialog", CENTER, "iframe")
    wrapper = part("frame", [0, 0.1, 1, 0.85], "iframe")
    clean, items, _ = region.plan({"regions": {"items": [wrapper, panel, main, main]}})
    assert items[0] == main and items.count(main) == 1
    assert panel in items and "focus" not in clean


def test_valid_top_layer_remains_and_tiny_dialog_does_not_take_over(evidence):
    evidence["regions"] = {
        "items": [part("dialog", [0, 0, 0.01, 0.02], "iframe", True)]
    }
    clean, items, _ = region.plan(evidence)
    assert clean["focus"] == evidence["focus"]
    assert items[0]["source"] == "document" and items[0]["blocking"]


def test_invalid_regions_are_dropped_and_defaults_use_full_viewport():
    bad = [
        None,
        part("bad"),
        part(source="url"),
        part(box=[0, 0, 0, 0.4]),
        part(box=[1, 0, 1, 1]),
        part(box=[False, 0, 1, 1]),
        part(box=[0, np.nan, 1, 1]),
        part(box=[-0.1, 0, 1, 1]),
        part(dom="private"),
    ]
    clean, items, meta = region.plan(
        {
            "regions": {"items": bad, "frames": 999, "shadows": True, "ms": -1},
            "focus": {"reason": "unknown", "box": FULL},
        }
    )
    assert items == [part()] and clean == {}
    assert meta == {"frames": 0, "shadows": 0, "ms": 0}


def test_plan_bounds_large_lists_and_ignores_untrusted_blocking_metadata():
    many = [part("header", [i / 100, 0, 0.3, 0.1], blocking=True) for i in range(30)]
    many.append(part("dialog", CENTER, "iframe", True))
    clean, items, _ = region.plan({"regions": {"items": many}})
    assert len(items) == region.MAX_ITEMS
    assert items[0] == part()
    assert not any(i["blocking"] for i in items)
    assert "focus" not in clean


def test_patches_reuse_pixels_and_skip_tiny_and_redundant_modal_crops(viewport):
    small = part("aside", [0, 0, 0.1, 0.1])
    main = part("main", CENTER)
    repeated = part("frame", CENTER, "iframe")
    crops = region.patches(viewport, [part(), main, small, repeated], False)
    assert len(crops) == 1 and crops[0][1] == [1, 3]
    np.testing.assert_array_equal(
        fixtures.image(crops[0][0]), fixtures.image(viewport)[30:90, 50:150]
    )
    assert region.patches(viewport, [main, small], True) == []


def test_patches_downscale_and_keep_aspect_ratio():
    buf = io.BytesIO()
    Image.new("RGB", (2048, 1024)).save(buf, format="PNG")
    [(crop, ids)] = region.patches(buf.getvalue(), [part(box=CENTER)], False)
    assert fixtures.image(crop).shape == (256, 512, 3)
    assert ids == [0]


@pytest.mark.parametrize(
    "invalid",
    [
        {"active_count": 0},
        {"active_count": 4.0},
        {"active_count": [4]},
        {"active_count": -1},
        {"count": 64},
        {"baseline": "0" * 64},
        {"teacher": "0" * 64},
        {"limits": np.full(len(base.LABELS), np.nan)},
    ],
)
def test_invalid_models_cannot_run(config, invalid):
    publish({**config, **invalid})
    assert region.available() == 0
    web.encoder.encode.assert_not_called()
    web.encoder.encode_batch.assert_not_called()


@pytest.mark.parametrize("cancelled", [True, False])
def test_predict_batch_and_cancellation_are_isolated(
    config, examples, browser, evidence, viewport, cancelled
):
    publish(config)
    idx, xs = examples
    model = region.current(idx)
    stop = threading.Event()
    if cancelled:
        stop.set()
    evidence.pop("focus")
    evidence["regions"] = {
        "items": [
            part(box=CENTER),
            part("aside", [0, 0, 0.25, 0.5]),
            part("header", [0, 0, 0.25, 0.5]),
        ]
    }
    pred = base.classify(viewport, evidence, stop)
    p, _, _, details, inference, dom, info = model.predict(
        pred, training.project(idx, xs[0]), viewport, evidence, stop
    )
    assert not details["modal"] and p.category == B
    assert inference == viewport and "regions" not in dom
    assert info["activeCount"] == 4 and info["items"][0]["primary"]
    assert info["items"][0]["category"] == p.category
    assert 0 <= info["uncertainty"] <= 1
    assert info["review"] == (info["uncertainty"] >= 0.55)
    if cancelled:
        web.encoder.encode_batch.assert_not_called()
        assert info["items"][1]["category"] is None
    else:
        web.encoder.encode_batch.assert_called_once()
        assert len(web.encoder.encode_batch.call_args.args[0]) == 2
        assert info["items"][1]["category"] == info["items"][2]["category"] == A


def test_strong_patch_never_overrides_structural_modal_label(
    config, examples, browser, evidence, viewport
):
    publish(config)
    idx, xs = examples
    model = region.current(idx)
    evidence["regions"] = {
        "items": [
            part("dialog", CENTER, "iframe", True, {"elements": ["password"]}),
            part(),
        ]
    }
    pred = base.classify(viewport, evidence, None)
    p, _, _, details, raw, dom, info = model.predict(
        pred, training.project(idx, xs[0]), viewport, evidence, threading.Event()
    )
    assert p.category == details["foreground"] == "로그인"
    assert details["modal"] and details["background"] == A
    assert info["items"][0]["source"] == "iframe"
    assert info["items"][0]["category"] == "로그인"
    assert info["items"][1]["category"] == A
    assert dom == {"elements": ["password"]}
    np.testing.assert_array_equal(
        fixtures.image(raw), fixtures.image(viewport)[30:90, 50:150]
    )
    assert "PRIVATE" not in str(info) and "dom" not in str(info)


def test_readiness_and_cache_invalidation(client, params, config):
    def ready(n):
        state = client.get(URL).json()
        assert state["regionsReady"] is bool(n)
        assert state["regionsCount"] == n
        assert state["reviewQueue"] == state["runs"] == []
        if not n:
            assert client.post(URL, json=REQUEST).status_code == 503

    ready(0)
    publish(config)
    ready(63)
    region.MODEL.with_suffix(".sha256").write_text("tampered")
    ready(0)
    publish(config)
    ready(63)
    fixtures.publish({**params, "hard_pairs": 12})
    ready(0)
    focus.MODEL.unlink()
    ready(0)
    web.encoder.encode.assert_not_called()
    web.encoder.encode_batch.assert_not_called()


@pytest.mark.parametrize(
    "invalid",
    [
        {"regions": 1},
        {"focus": False},
        {"semantic": False},
        {"siglip": False},
        {"multiLabel": False},
        {"verifyAI": True},
        {"useAI": False},
    ],
)
def test_submit_checks_sibling_features(client, config, invalid):
    publish(config)
    assert client.post(URL, json={**REQUEST, **invalid}).status_code == 422
    assert client.get(URL).json()["runs"] == []
    web.encoder.encode.assert_not_called()
    web.encoder.encode_batch.assert_not_called()


def test_migration_and_previous_mode_stay_opt_out(client, config, browser, evidence):
    publish(config)
    i = add(category=A)
    review.shutdown()
    with review.db() as db:
        db.execute("ALTER TABLE web_runs DROP COLUMN regions")
    review.init()
    assert client.get(f"{URL}/{i}").json()["regions"] is False
    evidence["regions"] = {
        "items": [part("dialog", CENTER, "iframe", True, {"elements": ["password"]})]
    }
    queued = client.post(URL, json={**fixtures.REQUEST, "learnedOnly": True})
    result = wait(client, queued.json()["id"])
    assert result["regions"] is False
    assert "regions" not in result["result"]["learning"]
    assert client.get(URL).json()["reviewQueue"] == []
    web.encoder.encode_batch.assert_not_called()


def test_api_exposes_safe_region_votes_and_queue_and_preserves_user_data(
    client, config, browser, evidence, examples, viewport
):
    # Tie the primary scores so a Qwen vote decides the top class.
    config["bias"][2] = 0.5
    model_id = publish(config)
    panel = part("dialog", CENTER, "shadow", True, {"elements": ["text"]})
    evidence["regions"] = {"items": [part(), panel], "frames": 0, "shadows": 2, "ms": 8}
    queued = client.post(URL, json=REQUEST)
    assert queued.status_code == 202
    i = queued.json()["id"]
    detail = wait(client, i)
    assert detail["status"] == "done"
    state = client.get(URL).json()
    for rec in (queued.json(), detail, state["runs"][0]):
        assert rec["regions"] is True and "PRIVATE" not in str(rec)
    result = detail["result"]
    assert result["classifier"] == "regions-focus-text-siglip-multi-visual-hybrid-v1"
    assert result["category"] == C and not result["warning"]
    learning = result["learning"]
    info = learning["regions"]
    assert learning["multiId"] == info["modelId"] == model_id
    assert learning["count"] == 63 and info["activeCount"] == 4
    assert info["frames"] == 0 and info["shadows"] == 2 and info["ms"] == 8
    assert info["items"][0]["primary"] and info["items"][0]["source"] == "shadow"
    assert info["items"][0]["category"] == learning["focus"]["foreground"] == C
    assert all("dom" not in item for item in info["items"])
    assert info["review"] and state["reviewQueue"] == [
        {"id": i, "uncertainty": info["uncertainty"]}
    ]
    qwen = review.default_classifier.classify
    qwen.assert_called_once()
    raw, dom, _ = qwen.call_args.args
    np.testing.assert_array_equal(
        fixtures.image(raw), fixtures.image(viewport)[30:90, 50:150]
    )
    assert dom == panel["dom"]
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
    endpoint = f"{URL}/{i}/review"
    assert detail["confirmed"] is False
    assert client.post(endpoint, json={"confirmed": "false"}).status_code == 422
    for confirmed in (True, True, False, True):
        assert client.post(endpoint, json={"confirmed": confirmed}).json() == {
            "id": i,
            "confirmed": confirmed,
        }
        detail = client.get(f"{URL}/{i}").json()
        assert detail["confirmed"] is confirmed and detail["correction"] is None
        assert bool(client.get(URL).json()["reviewQueue"]) is not confirmed
    assert client.post(f"{URL}/{i}/correction", json={"category": B}).status_code == 200
    assert client.get(f"{URL}/{i}").json()["confirmed"] is False
    assert client.post(endpoint, json={"confirmed": True}).status_code == 409
    assert client.get(URL).json()["reviewQueue"] == []
    assert (
        client.post(f"{URL}/{i}/correction", json={"category": None}).status_code == 200
    )
    assert client.get(URL).json()["reviewQueue"] == state["reviewQueue"]


@pytest.mark.parametrize("problem", ["deleted", "batch", "scores"])
def test_region_analysis_failure_returns_plain_result(
    client, config, browser, evidence, monkeypatch, problem
):
    publish(config)
    evidence["regions"] = {"items": [part()]}
    if problem == "deleted":
        previous = review.browser

        def remove(*args):
            region.MODEL.unlink()
            return previous(*args)

        monkeypatch.setattr(review, "browser", remove)
    elif problem == "batch":
        web.encoder.encode_batch.side_effect = RuntimeError("PRIVATE")
    else:
        web.encoder.encode_batch.side_effect = lambda batch: np.full(
            (len(batch), web.encoder.DIM), np.nan
        )
    response = client.post(URL, json={**REQUEST, "learnedOnly": True})
    detail = wait(client, response.json()["id"])
    assert detail["status"] == "done" and "PRIVATE" not in str(detail)
    result = detail["result"]
    assert result["warning"] and result["category"] == A
    assert result["classifier"] == "visual-index-v1"
    assert "regions" not in result["learning"]
    assert client.get(URL).json()["reviewQueue"] == []


def test_dialog_containing_only_a_frame_uses_visible_child_controls(evidence):
    shell = evidence["focus"]
    shell["box"] = FULL
    shell["foreground"] = {"elements": ["iframe"]}
    child = part(
        "frame",
        [0, 0.02, 1, 0.98],
        "iframe",
        False,
        {"elements": ["password"], "layout": ["in view: password=1"]},
    )
    evidence["regions"] = {"items": [child]}
    clean, items, _ = region.plan(evidence)
    assert items[0]["source"] == "iframe" and items[0]["kind"] == "dialog"
    assert clean["focus"]["foreground"] == child["dom"] and len(items) == 1
    assert shell["foreground"] == {"elements": ["iframe"]}
    for candidates in (
        [child, child],
        [{**child, "box": CENTER}],
        [{**child, "dom": {}}],
    ):
        evidence["regions"] = {"items": candidates}
        assert region.plan(evidence)[0]["focus"] == shell


def test_counts_are_bounded_and_drop_untrusted_content():
    assert region.summary(
        {
            "actions": ["PRIVATE"] * 30,
            "fields": None,
            "layout": ["SECRET"],
            "heading": ["PRIVATE"],
        }
    ) == {"actions": 14, "heading": 1}

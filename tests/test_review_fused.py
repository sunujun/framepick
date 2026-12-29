"""Integrated classification must account for every request and every pixel path."""
import base64
import io
import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from PIL import Image

import banner_geometry
import compare_inference as inference
import compare_models
import compare_run
import model_metrics
import review_fused as f

BOX = [0.25, 0.25, 0.5, 0.5]
STRIP = [0.0, 0.75, 1.0, 0.25]


def jpeg():
    img = Image.new("RGB", (864, 540), "white")
    img.paste((0, 0, 0), (0, 405, 864, 540))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


def observation(label="상세", layer="page", page="one_item", overlay="none",
                score=1.0, edge=672):
    return dict(category=label, layer=layer, page=page, overlay=overlay, ms=0,
                confidence=score, edge=edge, error=None)


@pytest.mark.parametrize("box,strip,primary,edge", [
    (None, None, True, 672), (None, None, False, 576),
    (None, STRIP, False, 576), (BOX, None, False, 768),
])
def test_view_and_schema_do_not_leak_the_first_labels(box, strip, primary, edge):
    body = inference.request_body(jpeg())
    frozen = json.dumps(body)
    req, measured = f.request(body,box,primary,strip)
    img, prompt = req["messages"][0]["content"]
    pixels = base64.b64decode(img["image_url"]["url"].split(",")[1])
    view = Image.open(io.BytesIO(pixels))
    assert max(view.size) == measured == edge
    assert set(req["response_format"]["json_schema"]["schema"]["required"]) == {"category", "layer", "page", "overlay"}
    assert frozen == json.dumps(body) and "confidence" not in prompt["text"]
    if strip:
        assert view.height == 270 and view.getpixel((100, 240))[0] > 235
    if box:
        assert view.size == (768, 416) and "Right" in prompt["text"]


def test_banner_bypasses_active_modal_vote(monkeypatch):
    monkeypatch.setattr(banner_geometry, "inspect_layers", lambda *_a, **_kw: ("banner",STRIP))
    primary = f.prepare(jpeg(),observation("설정","modal","intro","preferences"))
    result = f.finish(primary, lambda: observation("상세","page",edge=576))
    assert result["is_banner"] and not result["modal_active"] and result["predicted"] == "상세"
    assert result["review_view"] == "trim" and result["high_review"]
    model_metrics.validate_route([result], f.THRESHOLD, fused=True)
    for key,bad in [("banner_box", BOX), ("is_banner", False), ("review_view", "focus"),
                    ("review_edge", 768), ("cue8", "external"), ("predicted", "설정"),
                    ("evidence4_ms", 0), ("reviewed", False), ("disputed", False)]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**result,key:bad}], f.THRESHOLD, fused=True)


def test_panel_needs_model_support(monkeypatch):
    monkeypatch.setattr(banner_geometry, "inspect_layers", lambda *_a, **_kw: ("panel",BOX))
    primary = f.prepare(jpeg(),observation())
    shared = f.finish(primary, lambda: observation(edge=768))
    assert shared["review_view"] == "focus" and not shared["modal_active"]
    row = f.finish(primary, lambda: observation("기타","modal","one_item","preferences",edge=768))
    assert row["modal_active"] and row["foreground"] == "설정" and row["background"] == "상세"
    assert row["modal_trigger"] and row["disputed"] and row["predicted"] == "설정"
    model_metrics.validate_route([row], f.THRESHOLD, fused=True)


def test_one_actual_request_for_first_category_and_cues(monkeypatch):
    calls = []
    def post(sock, body, timeout):
        calls.append((sock,body))
        assert body["logprobs"]
        return {"choices":[{"message":{"content":json.dumps(
            dict(category="detail", layer="page", page="one_item", overlay="none"))}}]}
    monkeypatch.setattr(f, "_post", post)
    monkeypatch.setattr(inference, "token_score", lambda _: 1)
    primary = f.query(SimpleNamespace(address="local"),inference.request_body(jpeg()), None, True)
    row = f.finish(f.prepare(jpeg(),primary), lambda: pytest.fail("no review"))
    assert len(calls) == 1 and row["predicted"] == "상세" and row["cue4"]
    assert row["evidence4_ms"] is None
    model_metrics.validate_route([row], f.THRESHOLD, fused=True)


def test_reviewer_failure_retains_first_and_releases_both(monkeypatch):
    history = []
    @contextmanager
    def slot(key, **kw):
        history.append(key)
        try:
            yield key
        finally:
            history.append("closed")
    monkeypatch.setattr(inference, "_slot", slot)
    def query(key,body,box,primary,strip=None):
        if not primary:
            raise RuntimeError("8B unavailable")
        return observation(score=None)
    monkeypatch.setattr(f, "query", query)
    row = inference.on_demand(jpeg(),lambda _: None,fused=True)
    assert row["review_error"] and not row["error"] and row["predicted"] == "상세"
    assert row["review_view"] is row["review_edge"] is None
    assert history==["qwen4","closed","qwen8","closed"]


@pytest.mark.parametrize("key", ["layer", "overlay", "page", "category"])
def test_structured_observations_reject_unknown_values(key):
    obj=dict(category="list", layer="page", page="peers", overlay="none")
    obj[key]="not-an-enum"
    with pytest.raises(ValueError):
        f.parse({"choices":[{"message":{"content":json.dumps(obj)}}]},inference.CLASSES)


def test_new_mode_records_its_own_policy_and_requires_explicit_selection():
    assert "fused" not in compare_run.parse_args(["dataset.json"]).models
    assert compare_models.dependencies(["evidence","fused"])==["qwen4","qwen8"]
    item=compare_run.entry("fused",1)
    assert item["threshold"]==f.THRESHOLD and item["params"]["first_edge"]==f.FIRST_EDGE
    assert "calibration_sha256" not in item["params"]
    assert item["params"]["review_prompt_sha256"]!=item["params"]["first_prompt_sha256"]
    for key in ("compact","enhanced","calibrated","evidence"):
        with pytest.raises(ValueError):
            inference.on_demand(b"",None,fused=True,**{key:True})


@pytest.mark.parametrize("layer4, layer8", [
    ("banner", "page"), ("page", "banner"), ("banner", "banner")
])
def test_a_banner_control_is_not_a_modal_vote_even_inside_a_candidate(layer4, layer8):
    result = f.decision("상세", "설정", "panel", layer4, layer8,
                        "one_item", "one_item", "preferences", "preferences")
    assert result["is_banner"] and not result["modal_active"]
    assert result["predicted"] == "상세" and result["foreground"] is None


def test_non_modal_model_cannot_override_the_foreground_task():
    result = f.decision("기타", "설정", "panel", "modal", "banner",
                        "intro", "intro", "notice", "preferences")
    assert result["modal_active"] and not result["is_banner"]
    assert result["foreground"] == result["predicted"] == "기타"


def test_preserve_first_banner_when_no_review_is_available():
    result = f.decision("목록", None, "unknown", "banner", None, "peers", None, "notice", None)
    assert result["is_banner"] and not result["modal_active"]
    assert result["predicted"] == "목록"


def test_review_hash_matches_each_request():
    import hashlib
    settings = f.settings()
    for box, strip, key in ((None, None, "review"), (None, STRIP, "review"), (BOX, None, "focus")):
        req, _ = f.request(inference.request_body(jpeg()), box, False, strip)
        prompt = req["messages"][0]["content"][1]["text"]
        assert settings[key+"_prompt_sha256"] == hashlib.sha256(prompt.encode()).hexdigest()


def test_unconfirmed_foreground_cannot_overrule_two_aligned_answers():
    result = f.decision("목록", "목록", "panel", "modal", "modal",
                        "intro", "peers", "none", "preferences")
    assert result["predicted"] == "목록" and not result["modal_active"]
    # Without page support, a strong foreground signal can still fix a shared error.
    blocked = f.decision("랜딩", "랜딩", "panel", "modal", "modal",
                         "intro", "intro", "preferences", "preferences")
    assert blocked["predicted"] == "설정" and blocked["modal_active"]


def test_replay_of_archived_answers_only_changes_two_tasks_and_one_banner():
    """A post-hoc consistency check, independent of the archived time measurements."""
    from evaluation import verify_benchmarks as v

    samples = v.paired("fused", v.read("fused"))["fused"]
    results = [
        f.decision(row["first"], row["reviewer"], row["visual_layer"],
                   row["layer4"], row["layer8"], row["page4"], row["page8"],
                   row["overlay4"], row["overlay8"])
        for row in samples
    ]
    pairs = list(zip(samples, results, strict=True))
    assert sum(x["predicted"] != y["predicted"] for x, y in pairs) == 2
    assert sum(x["is_banner"] != y["is_banner"] for x, y in pairs) == 1
    assert sum(x["label"] == y["predicted"] for x, y in pairs) == 40
    assert sum(x["banner_reference"] and y["is_banner"] for x, y in pairs) == 2
    assert sum(x["banner_reference"] and y["modal_active"] for x, y in pairs) == 2
    assert sum(x["modal_reference"] and y["modal_active"] for x, y in pairs) == 10

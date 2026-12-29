"""Use paired controls, not real site identifiers or private OCR strings."""

import io
import json

import pytest
from PIL import Image, ImageDraw

import compare_models
import compare_run
import model_metrics
import review_fused as fused
import review_surface as surface


def word(text, x=0.17, y=0.10, w=0.13):
    return {
        "text": text,
        "x": x,
        "y": y - 0.012,
        "w": w,
        "h": 0.024,
        "confidence": 0.96,
    }


def screenshot(drawer=False, offset=False):
    image = Image.new("L", (800, 500), 104 if drawer else 255)
    pen = ImageDraw.Draw(image)
    if drawer:
        pen.rectangle((500, 0, 799, 499), fill=255)
        pen.rectangle((530, 32, 769, 68), outline=50, width=2)
    else:
        pen.rectangle((126, 32, 662, 68), outline=50, width=2)
        if offset:
            pen.line((728, 25, 738, 35), fill=0, width=2)
            pen.line((728, 35, 738, 25), fill=0, width=2)
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def vote(first=True, **kwargs):
    return {
        "category": "랜딩",
        "confidence": 0.99997,
        "page": "intro",
        "overlay": "none",
        "layer": "page",
        "ms": 2000,
        "edge": 672 if first else 768,
        "error": None,
        **kwargs,
    }


def result(raw, lines, review=None, ocr=True):
    seen = surface.extract(raw, lines) if ocr else ("unavailable", None, None)
    candidate = surface.prepare(raw, vote(), seen)
    candidate.update(scan_ms=145, scan_overlap_ms=143)
    row = surface.finish(
        candidate, lambda: review if review is not None else vote(False)
    )
    model_metrics.validate_route([row], fused.THRESHOLD, surface=True)
    return row


def test_same_surface_different_tasks_and_external_cards():
    raw = screenshot(drawer=True)
    lines = [word("Search private input", 0.67), word("Recent searches", 0.67, 0.24)]
    terms = result(
        raw,
        lines + [word("$50", 0.04, 0.34), word("$20", 0.3, 0.34)],
        vote(False, category="목록", page="peers"),
    )
    products = result(raw, lines + [word("$50", 0.67, 0.34), word("$20", 0.67, 0.56)])
    for key in ("modal_box", "surface_kind", "search_state", "search_signal"):
        assert terms[key] == products[key]
    assert terms["surface_kind"] == "side"
    assert (terms["task_signal"], terms["search_task"], terms["predicted"]) == (
        "terms",
        "query",
        "기타",
    )
    assert (
        products["task_signal"],
        products["search_task"],
        products["predicted"],
    ) == ("items", "results", "목록")
    assert "private input" not in json.dumps(products)
    for key, bad in (
        ("search_task", "query"),
        ("surface_kind", "none"),
        ("task_signal", "empty"),
        ("foreground", "기타"),
        ("task_signal", "private text"),
    ):
        with pytest.raises(ValueError):
            model_metrics.validate_route(
                [{**products, key: bad}], fused.THRESHOLD, surface=True
            )


@pytest.mark.parametrize(
    "lines",
    [
        [word("Email address"), word("×", 0.85)],
        [word("Search"), word("Home", 0.46), word("About", 0.65), word("×", 0.89)],
        [word("Search"), word("×", 0.85), word("Password", 0.33, 0.17)],
        [word("Popular searches"), word("$20", 0.3, 0.6), word("$10", 0.7, 0.6)],
        [
            word("Search"),
            word("Search results", 0.3, 0.7),
            word("$10", 0.2, 0.55),
            word("$20", 0.6, 0.55),
        ],
        [word("Search"), word("Cancel", 0.85, 0.57)],
    ],
)
def test_no_panel_from_products_or_a_normal_form(lines):
    row = result(screenshot(), lines)
    assert row["search_state"] != "active"
    assert [row[k] for k in surface.FIELDS] == ["none", "none", "unknown"]


def test_close_glyph_above_query_and_hidden_results():
    row = result(
        screenshot(offset=True),
        [word("Search ..."), word("Shop now", 0.1, 0.52), word("Shop now", 0.52, 0.52)],
    )
    assert row["search_state"] == "active"
    assert row["surface_kind"] == "bar" and row["search_task"] == "query"
    assert row["modal_box"][1] + row["modal_box"][3] < 0.52


def test_ocr_or_review_failure_is_never_a_task_prediction():
    unknown = result(screenshot(), [], ocr=False)
    assert unknown["search_signal"] == "unavailable"
    assert unknown["search_task"] == "unknown"
    failed = result(
        screenshot(),
        [word("Search"), word("Close", 0.88)],
        vote(False, category=None, layer=None, overlay=None, page=None, error="failed"),
    )
    assert failed["review_error"] and failed["search_task"] == "unknown"
    assert failed["predicted"] == failed["first"]


def test_uncertain_only_uses_peers_confirmed_inside_overlay():
    data = screenshot(drawer=True)
    lines = [word("Search", 0.67), word("Results", 0.71, 0.47)]
    for layer, overlay, task in (
        ("page", "none", "query"),
        ("modal", "peers", "results"),
    ):
        row = result(
            data,
            lines,
            vote(False, category="목록", page="peers", layer=layer, overlay=overlay),
        )
        assert row["task_signal"] == "unclear" and row["search_task"] == task


def test_reuses_the_same_models_and_prompts():
    assert compare_models.dependencies(["search", "surface"]) == ["qwen4", "qwen8"]
    left, right = (
        compare_run.entry(k, i)["params"]
        for i, k in enumerate(["search", "surface"], 1)
    )
    for key in (
        "first_prompt_sha256",
        "search_sha256",
        "weights_sha256",
        "review_weights_sha256",
        "window_target_ms",
        "ocr_timeout_ms",
    ):
        assert left[key] == right[key]
    assert right["policy"] == surface.settings()["policy"] and "surface_sha256" in right
    assert "surface" not in compare_run.parse_args(["input.json"]).models


def test_dialog_coordinates_pass_validation_before_any_json_roundtrip():
    image = Image.new("L", (800, 500), 75)
    pen = ImageDraw.Draw(image)
    pen.rectangle((120, 30, 680, 300), fill=244)
    pen.rectangle((134, 41, 661, 69), outline=40, width=2)
    data = io.BytesIO()
    image.save(data, "PNG")
    row = result(
        data.getvalue(),
        [word("Search", 0.18, 0.11), word("$14", 0.25, 0.48), word("$29", 0.48, 0.48)],
    )
    assert row["surface_kind"] == "dialog"
    assert all(type(n) is float for n in row["modal_box"])
    assert row["search_task"] == "results"


@pytest.mark.parametrize(
    "tone,expected", [(255, "results"), (196, "query"), (55, "query")]
)
def test_task_excludes_prices_across_a_background_transition(tone, expected):
    raw = Image.new("L", (800, 500), 255)
    pen = ImageDraw.Draw(raw)
    pen.rectangle((0, 144, 799, 499), fill=tone)
    pen.line((0, 112, 799, 112), fill=15)
    # Same expanded surface, but different evidence of where results belong.
    lines = [
        ("popular searches", 0.14, 0.19, 0.24),
        ("$39", 0.30, 0.55, 0.1),
        ("$59", 0.65, 0.55, 0.10),
    ]
    import numpy as np

    gray = np.asarray(raw, dtype=np.int16)
    zone = [0.0, 0.04, 1.0, 0.89]
    signal = surface._task(gray, lines, zone, 0.10)
    assert signal == ("items" if expected == "results" else "terms")
    assert zone == [0.0, 0.04, 1.0, 0.89]

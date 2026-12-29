"""Paired raster controls. No OCR, browser, or model downloads required."""

import io
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

import compare_models
import compare_run
import model_metrics
import pixel_geometry
import review_fused
import review_pixel as pixel


def screen(
    *,
    lens=True,
    field=True,
    close=True,
    shade=False,
    dark=False,
    noise=False,
    clear=False,
    size=(800, 500),
):
    fg, bg = (253, 16) if dark else (15, 255)
    im = Image.new("L", (800, 500), 110 if shade else bg)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 799, 104), fill=bg)
    if field:
        d.rounded_rectangle((100, 34, 680, 76), radius=8, outline=fg, width=2)
    if lens:
        d.ellipse((115, 46, 128, 59), outline=fg, width=2)
        d.line((126, 57, 132, 63), fill=fg, width=2)
    if close:
        x = 650 if clear else 714
        d.line((x, 49, x + 12, 61), fill=fg, width=2)
        d.line((x, 61, x + 12, 49), fill=fg, width=2)
    if noise:
        for x in range(10, 800, 24):
            d.line((x, 46, x, 66), fill=fg, width=4)
    buf = io.BytesIO()
    im.resize(size).save(buf, "JPEG", quality=87)
    return buf.getvalue()


def vote(second=False):
    return {
        "category": "랜딩",
        "confidence": 0.99998,
        "page": "intro",
        "overlay": "none",
        "layer": "page",
        "ms": 1990,
        "edge": 768 if second else 672,
        "error": None,
    }


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("size", [(800, 500), (640, 400), (864, 540)])
def test_thumbnail_recognizes_opposite_polarities_and_independent_close(dark, size):
    raw = screen(dark=dark, size=size)
    gray, evidence, _ = pixel.visual(raw)
    assert evidence.icon and evidence.field and evidence.cue == "close"
    assert evidence.box and evidence.y == pytest.approx(0.11, abs=0.01)
    assert gray.shape == size[::-1]


@pytest.mark.parametrize(
    "options",
    [
        {"field": False, "close": False},
        {"close": False},
        {"lens": False, "close": False},
        {"lens": False, "field": False},
        {"clear": True},
        {"noise": True, "field": False},
    ],
)
def test_static_icon_inline_clear_and_menu_are_not_open(options):
    assert pixel.visual(screen(**options))[1].cue == "none"


@pytest.mark.parametrize("ocr", [True, False])
def test_visual_recovery_when_ocr_fails_or_is_disabled(monkeypatch, ocr):
    calls = []

    def scan(*args, **kwargs):
        calls.append(1)
        return "unavailable", None, None

    monkeypatch.setattr(pixel.banner, "scan", scan)
    first = pixel.primary(screen(), vote, ocr=ocr)
    result = pixel.finish(first, lambda: vote(True))
    assert len(calls) == int(ocr)
    assert (
        result["banner_signal"] == "unavailable" and result["search_state"] == "active"
    )
    assert result["reviewed"] and result["search_task"] == "query"
    assert 0 <= result["pixel_ms"] <= result["scan_ms"] + 0.01
    model_metrics.validate_route([result], 0.998, pixel=True)
    for diff in [
        {"pixel_cue": "none"},
        {"pixel_ms": -3},
        {"pixel_field": None},
        {"pixel_ms": float("nan")},
        {"pixel_icon": False, "pixel_field": False},
        {"search_state": "unknown"},
        {"banner_position": "top"},
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**result, **diff}], 0.998, pixel=True)


def test_input_text_is_never_exported_and_prices_are_inside_the_panel(monkeypatch):
    def scan(data, watch, *, extract):
        return extract(
            [
                {
                    "text": "private sample $70",
                    "x": x,
                    "y": 0.27,
                    "w": 0.12,
                    "h": 0.03,
                    "confidence": 0.95,
                }
                for x in (0.21, 0.61)
            ]
        )

    monkeypatch.setattr(pixel.banner, "scan", scan)
    first = pixel.primary(screen(), vote)
    row = pixel.finish(first, lambda: vote(True))
    assert row["search_task"] == "results"
    assert "private sample" not in json.dumps(row)
    model_metrics.validate_route([row], 0.998, pixel=True)


def test_input_edges_with_dimmed_sibling_do_not_require_any_glyph():
    _, ev, _ = pixel.visual(screen(shade=True, lens=False, close=False))
    assert ev.cue == "shade" and ev.field and not ev.icon


def test_tiny_or_constant_image():
    for shape in ((20, 20), (800, 540), (100, 300)):
        assert pixel_geometry.detect(np.zeros(shape, dtype=np.int16)).cue == "none"


def test_settings_preserve_modal_and_model_hashes():
    original = compare_run.entry("surface", 1)["params"]
    new = compare_run.entry("pixel", 2)["params"]
    for key in (
        "geometry_sha256",
        "surface_sha256",
        "first_prompt_sha256",
        "weights_sha256",
        "review_weights_sha256",
        "ocr_sha256",
        "window_max_reviews",
    ):
        assert original[key] == new[key]
    assert new["pixel_geometry_sha256"] != new["geometry_sha256"]
    assert compare_models.dependencies(["surface", "pixel"]) == ["qwen4", "qwen8"]
    assert new["threshold"] == review_fused.THRESHOLD


def test_background_icon_cannot_override_a_credential_form():
    img = Image.open(io.BytesIO(screen(lens=False)))
    pen = ImageDraw.Draw(img)
    pen.ellipse((70, 10, 83, 23), outline=0, width=2)
    pen.line((81, 21, 87, 27), fill=0, width=2)
    data = io.BytesIO()
    img.save(data, "PNG")
    raw = data.getvalue()
    _gray, ev, _cost = pixel.visual(raw)
    assert ev.icon and not ev.linked_icon and ev.field
    obs, flags = pixel.extract(
        raw,
        [
            {
                "text": "Password",
                "x": 0.25,
                "y": 0.09,
                "w": 0.18,
                "h": 0.033,
                "confidence": 0.96,
            }
        ],
    )
    assert not obs[2] and flags[2] == "none"


def test_icons_and_whitespace_are_not_counted_as_a_field_outline():
    _gray, ev, _cost = pixel.visual(screen(field=False))
    assert ev.icon and ev.linked_icon and not ev.field and ev.cue == "close"


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("height", [46, 68, 99])
def test_short_search_panel_is_localized_without_ocr(dark, height):
    # The whole floating UI can be shorter than a conventional dialog.
    bg, fg = (18, 230) if dark else (248, 24)
    im = Image.new("L", (800, 500), 127)
    draw = ImageDraw.Draw(im)
    draw.rectangle((148, 32, 652, 32 + height), fill=bg)
    draw.rectangle((157, 38, 643, 71), outline=fg, width=2)
    draw.ellipse((169, 46, 182, 59), outline=fg, width=2)
    draw.line((180, 57, 186, 63), fill=fg, width=2)
    raw = io.BytesIO()
    im.save(raw, "JPEG", quality=93)
    obs, flags = pixel.extract(raw.getvalue(), None)
    assert flags[:3] == (True, True, "dialog")
    assert obs[2] == pytest.approx(
        [148 / 800, 32 / 500, 504 / 800, height / 500], abs=0.014
    )
    assert obs[-1] == "unclear"


def test_archive_settings_do_not_change_current_geometry_digest():
    v1 = pixel.settings(original=True)
    v2 = pixel.settings()
    assert v1["policy"] == "qwen-pixel-search-v1"
    assert v2["policy"] == "qwen-pixel-search-v2"
    for field in ("pixel_sha256", "pixel_geometry_sha256"):
        assert v1[field] != v2[field]
    assert v1["surface_sha256"] == v2["surface_sha256"]


def test_small_popup_under_its_close_icon_but_not_under_an_unrelated_cross():
    for cross_x, expected in ((734, "close"), (380, "none")):
        im = Image.new("L", (800, 500), 252)
        draw = ImageDraw.Draw(im)
        draw.rectangle((556, 93, 749, 125), outline=17, width=2)
        draw.line((cross_x, 67, cross_x + 12, 79), fill=17, width=2)
        draw.line((cross_x, 79, cross_x + 12, 67), fill=17, width=2)
        ev = pixel_geometry.detect(np.asarray(im, dtype=np.int16))
        assert ev.field and ev.cue == expected


def test_high_contrast_full_bleed_toolbar_is_not_a_floating_panel():
    im = Image.new("L", (800, 500), 96)
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 799, 72), fill=254)
    draw.rectangle((298, 21, 610, 57), outline=13, width=2)
    ev = pixel_geometry.detect(np.asarray(im, dtype=np.int16))
    assert ev.cue == "none"

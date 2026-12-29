"""Only actual search UI may displace a page or a nonblocking notice."""

import io
import json

import pytest
from PIL import Image, ImageDraw

import banner_geometry
import compare_models
import compare_run
import model_metrics
import review_banner
import review_fused as fused
import review_search as s


def word(text, x=0.18, y=0.09, w=0.15, h=0.03):
    return {"text": text, "x": x, "y": y, "w": w, "h": h, "confidence": 0.94}


def screen(dark=False, field=True, drawer=False):
    img = Image.new("L", (800, 500), 120 if dark else 255)
    d = ImageDraw.Draw(img)
    for y in range(112, 470, 40):
        d.rectangle((30, y, 670, y + 12), fill=47)
    if drawer:
        d.rectangle((510, 0, 799, 499), fill=253)
        d.rectangle((546, 36, 770, 70), outline=20, width=2)
    elif field:
        d.rectangle((0, 0, 799, 90), fill=255)
        d.rectangle((130, 34, 643, 70), outline=20, width=2)
    data = io.BytesIO()
    img.save(data, "JPEG", quality=95)
    return data.getvalue()


def obs(first=True, **changes):
    data = {
        "category": "랜딩",
        "confidence": 0.99996,
        "page": "intro",
        "overlay": "none",
        "layer": "page",
        "ms": 2100,
        "edge": 672 if first else 576,
        "error": None,
    }
    return {**data, **changes}


def read(raw, regions, model=None):
    result = s.prepare(raw, model or obs(), s.extract(raw, regions))
    result.update(scan_ms=330, scan_overlap_ms=310)
    return result


def test_active_search_beats_promo_even_when_first_model_misses_it():
    item = read(
        screen(True),
        [
            word("Search here"),
            word("×", 0.83, 0.09, 0.02),
            word("Free shipping on every order", 0.22, 0.01, 0.42),
        ],
    )
    assert item["search_state"] == "active" and item["modal_box"]
    assert item["reviewed"] and not item["banner_box"]
    result = s.finish(item, lambda: obs(False, edge=768))
    assert (
        result["predicted"] == "기타"
        and result["modal_active"]
        and not result["is_banner"]
    )
    assert result["background"] == "랜딩"
    assert result["first"] == result["reviewer"] == "랜딩"
    model_metrics.validate_route([result], fused.THRESHOLD, search=True)
    for key, value in [
        ("search_signal", "RAW OCR"),
        ("search_state", "inline"),
        ("is_banner", True),
        ("modal_box", None),
        ("predicted", "랜딩"),
        ("decision", "invented"),
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route(
                [{**result, key: value}], fused.THRESHOLD, search=True
            )


def test_aligned_dismiss_and_field_without_ocr_reading_the_placeholder():
    assert (
        read(screen(True), [word("×", 0.84, 0.09, 0.015)])["search_state"] == "active"
    )
    assert (
        read(screen(True, field=False), [word("×", 0.84, 0.09, 0.015)])["search_state"]
        != "active"
    )


def test_isolated_side_drawer():
    assert (
        read(screen(True, drawer=True), [word("Search", 0.71, 0.09, 0.10)])[
            "search_state"
        ]
        == "active"
    )


@pytest.mark.parametrize(
    "title", ["Recent searches", "인기 검색어", "Trending searches"]
)
def test_suggestions_follow_input(title):
    item = read(screen(), [word("Search products"), word(title, 0.2, 0.2, 0.24)])
    assert item["search_signal"] == "suggestions"


@pytest.mark.parametrize(
    "lines",
    [
        [word("Research")],
        [word("Search"), word("Close", 0.88, 0.92)],
        [word("Search"), word("Home", 0.4), word("Login", 0.57), word("X", 0.93)],
        [word("Email address"), word("Password", 0.2, 0.22)],
        [word("Popular searches", 0.3, 0.6)],
        [word("검색", 0.76, 0.68)],
        [word("🔍")],
        [word("Search"), word("Trending searches", 0.3, 0.86)],
    ],
)
def test_no_dialog_for_navigation_inline_and_non_search(lines):
    assert read(screen(), lines)["search_state"] != "active"


def test_inline_form_and_banner_survive_hallucinated_search():
    raw = screen()
    model = obs(layer="modal", category="기타", overlay="empty_search")
    item = read(
        raw,
        [
            word("Search..."),
            word("We use cookies", 0.05, 0.82, 0.43),
            word("Accept all", 0.74, 0.91),
        ],
        model,
    )
    assert item["search_state"] == "inline" and item["visual"] == "banner"
    result = s.finish(item, lambda: obs(False))
    assert (
        result["predicted"] == "랜딩"
        and result["is_banner"]
        and not result["modal_active"]
    )
    model_metrics.validate_route([result], fused.THRESHOLD, search=True)


def test_inline_preserves_raw_votes_and_hides_false_modal(monkeypatch):
    monkeypatch.setattr(
        banner_geometry, "inspect_layers", lambda *a, **k: ("unknown", None)
    )
    item = read(
        screen(), [word("Search...")], obs(layer="modal", overlay="empty_search")
    )
    result = s.finish(item, lambda: obs(False, layer="modal", overlay="empty_search"))
    assert result["layer4"] == result["layer8"] == "modal"
    assert not result["modal_active"] and result["predicted"] == "랜딩"
    model_metrics.validate_route([result], fused.THRESHOLD, search=True)


def test_failed_reviewer_retains_first():
    item = read(screen(True), [word("Search..."), word("×", 0.83, 0.09, 0.02)])
    result = s.finish(item, lambda: None)
    assert result["review_error"] and result["predicted"] == result["first"]


def test_unavailable_and_private_ocr(monkeypatch):
    raw = screen()
    assert s.extract(raw, [])[1] == "none"
    monkeypatch.setattr(
        review_banner,
        "scan",
        lambda raw, observe, **kw: ("unavailable", None, None),
    )
    item = s.primary(raw, lambda: obs())
    assert item["search_state"] == "unknown" and item["search_signal"] == "unavailable"
    assert item["banner_signal"] == "unavailable"
    monkeypatch.setattr(
        review_banner,
        "scan",
        lambda raw, observe, **kw: kw["extract"]([word("Search private-example")]),
    )
    item = s.primary(raw, lambda: obs())
    assert "private-example" not in json.dumps(item)
    assert item["search_state"] == "inline"


def test_modes():
    assert compare_models.dependencies(["banner", "search"]) == ["qwen4", "qwen8"]
    assert "search" not in compare_run.parse_args(["input.json"]).models
    assert compare_run.entry("search", 2)["params"]["window_max_reviews"] == 3
    assert (
        compare_run.entry("search", 2)["params"]["first_prompt_sha256"]
        == compare_run.entry("banner", 1)["params"]["first_prompt_sha256"]
    )


def test_unread_close_icon_requires_crossed_diagonals_and_a_separate_field():
    for glyph in ("cross", "square"):
        img = Image.open(io.BytesIO(screen(True)))
        draw = ImageDraw.Draw(img)
        if glyph == "cross":
            draw.line((669, 47, 679, 57), fill=0, width=2)
            draw.line((669, 57, 679, 47), fill=0, width=2)
        else:
            draw.rectangle((669, 47, 679, 57), outline=0, width=2)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=95)
        signal = s.extract(buf.getvalue(), [word("Search")])[1]
        assert signal == ("dismiss" if glyph == "cross" else "drawer")


def test_single_screen_releases_first_before_review_and_keeps_only_structure(
    monkeypatch,
):
    from contextlib import contextmanager

    import compare_inference as inference

    history = []

    @contextmanager
    def slot(key, **options):
        history.append(("start", key))
        try:
            yield key
        finally:
            history.append(("stop", key))

    def scan(_, observe, *, extract):
        history.append(("ocr", None))
        return extract([word("Search secret-text"), word("×", 0.84, 0.09, 0.02)])

    def query(key, body, box, *, primary, strip=None):
        assert "secret-text" not in json.dumps(body)
        assert (box is not None) != primary and strip is None
        return obs(primary, edge=672 if primary else 768)

    monkeypatch.setattr(inference, "_slot", slot)
    monkeypatch.setattr(fused, "query", query)
    monkeypatch.setattr(review_banner, "scan", scan)
    result = inference.on_demand(screen(True), lambda keys: None, search=True)
    assert result["search_state"] == "active" and result["modal_active"]
    assert "secret-text" not in json.dumps(result)
    assert history == [
        ("start", "qwen4"),
        ("ocr", None),
        ("stop", "qwen4"),
        ("start", "qwen8"),
        ("stop", "qwen8"),
    ]
    for key in ["fused", "evidence", "calibrated", "compact", "banner", "enhanced"]:
        with pytest.raises(ValueError):
            inference.on_demand(screen(), lambda keys: None, search=True, **{key: True})


@pytest.mark.parametrize(
    "signal,layer,page,overlay,answer,expected",
    [
        ("suggestions", "page", "peers", "none", "목록", "목록"),
        ("drawer", "modal", "intro", "peers", "목록", "목록"),
        ("drawer", "page", "peers", "none", "목록", "기타"),
        ("suggestions", "page", "peers", "none", "랜딩", "기타"),
        ("suggestions", "page", "intro", "none", "목록", "기타"),
    ],
)
def test_search_suggestions_need_a_supported_list_vote(
    signal, layer, page, overlay, answer, expected
):
    first = s.prepare(
        screen(), obs(), (("none", None, None), signal, [0.0, 0.0, 1.0, 0.4])
    )
    first.update(scan_ms=300, scan_overlap_ms=299)
    result = s.finish(
        first,
        lambda: obs(
            False, layer=layer, page=page, overlay=overlay, category=answer, edge=768
        ),
    )
    assert result["predicted"] == result["foreground"] == expected
    assert result["modal_active"] and result["search_state"] == "active"
    model_metrics.validate_route([result], fused.THRESHOLD, search=True)
    if expected == "목록":
        with pytest.raises(ValueError):
            model_metrics.validate_route(
                [result], fused.THRESHOLD, search=True, original_search=True
            )

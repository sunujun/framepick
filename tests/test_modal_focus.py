"""Only a supported foreground may replace the full 8B image."""
import base64
import copy
import io

import pytest
from PIL import Image, ImageDraw

import modal_focus


def screen(*, bright=False, bottom=False, blank=False, shadow=False):
    image = Image.new("L", (800, 500), 252 if bright else 121)
    brush = ImageDraw.Draw(image)
    brush.rectangle((0, 0, 799, 75), fill=65)
    for x in (20, 420):
        for y in (110, 170, 230, 350, 450):
            brush.rectangle((x, y, x + 345, y + 17), fill=58)
    if shadow:
        brush.rectangle((131, 91, 670, 410), fill=187)
    x, y, w, h = (0, 404, 800, 96) if bottom else (140, 100, 520, 300)
    brush.rectangle((x, y, x + w - 1, y + h - 1), fill=255)
    if not blank:
        for i in range(3):
            top = y + 10 + i * h // 7
            brush.rectangle((x + 25, top, x + w // 2, top + 7), fill=61)
        for i in (1, 5):
            left = x + i * w // 9
            brush.rectangle((left, y + h * 0.6, left + 0.33 * w, y + h * 0.9), fill=69)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=92)
    return buf.getvalue()


@pytest.mark.parametrize("bright", [False, True])
def test_inner_box_uses_full_panel_and_not_one_button(bright):
    raw = screen(bright=bright, shadow=bright)
    box = modal_focus.detect(raw, {"layer": "modal"})
    assert box == pytest.approx([0.175, 0.2, 0.65, 0.6], abs=0.028)
    assert box == modal_focus.detect(raw, {"layer4": "modal"})
    assert modal_focus.detect(raw, {"layer": "modal", "search_state": "active"}) is None


def test_only_a_veiled_edge_is_allowed():
    assert modal_focus.detect(screen(bottom=True), {"layer": "modal"}) == pytest.approx(
        [0, 0.808, 1, 0.192], abs=0.028
    )
    assert modal_focus.detect(screen(bottom=True, bright=True), {"layer": "modal"}) is None
    assert modal_focus.detect(screen(), {"layer": "modal", "visual": "banner"}) is None


def test_invalid_or_uninformative_input_falls_back():
    assert modal_focus.detect(b"bad", {"layer": "modal"}) is None
    assert modal_focus.detect(screen(blank=True), {"layer": "modal"}) is None
    assert modal_focus.detect(screen(bright=True), {"layer":"page"}) is None


def test_imaged_request_is_copied_and_contains_only_the_dialog():
    raw = screen()
    body = {"messages": [{"content": [
        {"image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(raw).decode()}},
        {"text": "unchanged"},
    ]}], "temperature": 0}
    saved = copy.deepcopy(body)
    result = modal_focus.crop(body, [0.175, 0.2, 0.65, 0.6])
    assert saved == body
    img, text = result["messages"][0]["content"]
    assert text == {"text": "unchanged"} and result["temperature"] == 0
    with Image.open(io.BytesIO(base64.b64decode(img["image_url"]["url"].split(",")[1]))) as panel:
        assert panel.width == pytest.approx(520, abs=10)
        assert panel.height == pytest.approx(300, abs=10)
        assert panel.convert("L").getpixel((0, 0)) > 248
    for invalid in ([0.5, 0.25, 0.6, 0.5], [0.1, 0.1, float("nan"), 1], [0, 0, 0.1, 0]):
        with pytest.raises(ValueError):
            modal_focus.crop(body, invalid)


def test_a_form_on_a_plain_gradient_is_not_a_blocking_dialog():
    image = Image.new("L", (800, 500))
    brush = ImageDraw.Draw(image)
    for y in range(500):
        brush.line((0, y, 799, y), fill=116 + y // 10)
    brush.rectangle((0, 470, 799, 499), fill=255)
    brush.rectangle((220, 80, 580, 420), fill=250)
    for y in (160, 220, 280):
        brush.rectangle((250, y, 550, y + 32), fill=90)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=92)
    assert modal_focus.detect(buf.getvalue(), {
        "layer": "modal", "visual": "panel", "modal_box": [0.275, 0.16, 0.45, 0.68],
    }) is None


def test_do_not_accept_a_proposal_merely_because_4b_suggested_a_panel():
    invalid = {"layer": "modal", "modal_box": [0.1, 0.5, 0.7, 0.3]}
    assert modal_focus.detect(screen(blank=True), invalid) is None
    assert modal_focus.detect(screen(), invalid) == pytest.approx(
        [0.175, 0.2, 0.65, 0.6], abs=0.028
    )


def test_frontmost_surface_may_have_a_dark_theme_and_touch_the_edge():
    # Dark veil and similarly dark sheet. The sheet's bright text is
    # legible against the compressed background brightness range.
    image = Image.new("L", (800, 500), 22)
    brush = ImageDraw.Draw(image)
    for y in (10, 70, 130, 210):
        brush.rectangle((12, y, 255, y + 23), fill=107)
    brush.rectangle((0, 310, 799, 404), fill=140)
    brush.rectangle((0, 405, 799, 499), fill=26)
    for y in (422, 440, 458):
        brush.rectangle((30, y, 430, y + 6), fill=254)
    brush.rectangle((540, 422, 700, 469), outline=255, width=4)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=92)
    assert modal_focus.detect(buf.getvalue(), {"layer": "modal"}) == pytest.approx(
        [0, 0.81, 1, 0.19], abs=0.03
    )

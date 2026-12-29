"""Raster-only priors should leave undecidable layouts to the models."""

import io

import pytest
from PIL import Image, ImageDraw

from banner_geometry import inspect_layers


def encode(image):
    output = io.BytesIO()
    image.save(output, "JPEG", quality=91)
    return output.getvalue()


def notice(size, *, dim=False, floating=False, top=False):
    """Same edge strip, either on a darkened page or on an accessible body."""
    w, h = size
    image = Image.new("L", size, 96 if dim else 255)
    brush = ImageDraw.Draw(image)
    for y in range(h // 12, h * 3 // 4, h // 10):
        brush.rectangle((0, y, w * 0.8, y + h // 40), fill=42)
    brush.rectangle((0, int(h * 0.45), w, h), fill=52)
    x = w // 9 if floating else 0
    y = round(h * 0.78)
    brush.rectangle((x, y, w - x, h), fill=254)
    for line in range(4):
        ty = y + int(h * (0.044 + line * 0.033))
        brush.rectangle((x + 8, ty, int(w * 0.56), ty + h // 82), fill=45)
    brush.rectangle((w * .65, h * .84, w * .86, h * .94), fill=20)
    return image.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if top else image


@pytest.mark.parametrize("size", [(864, 540), (414, 896)])
@pytest.mark.parametrize("floating,top", [(False, False), (True, False), (True, True)])
def test_nonblocking_notice(size, floating, top):
    raw = encode(notice(size, floating=floating, top=top))
    assert inspect_layers(raw) == ("banner", None)


@pytest.mark.parametrize("size", [(864, 540), (414, 896)])
@pytest.mark.parametrize("top", [False, True])
def test_blocking_sheet(size, top):
    raw = encode(notice(size, dim=True, top=top))
    kind, box = inspect_layers(raw)
    assert kind == "panel"
    assert box == pytest.approx([0, 0 if top else 0.78, 1, 0.22], abs=0.03)


@pytest.mark.parametrize("left", [True, False])
def test_sparse_drawer(left):
    image = Image.new("L", (864, 540), 114)
    brush = ImageDraw.Draw(image)
    for y in range(0, 540, 80):
        brush.rectangle((30, y, 534, y + 24), fill=61)
    brush.rectangle((576, 0, 864, 540), fill=255)
    brush.rectangle((614, 17, 775, 24), fill=41)
    if left:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    kind, box = inspect_layers(encode(image))
    assert kind == "panel"
    assert box == pytest.approx([0 if left else 2 / 3, 0, 1 / 3, 1], abs=0.015)


def test_photo_dialog():
    image = Image.new("L", (864, 540), 104)
    brush = ImageDraw.Draw(image)
    brush.rectangle((0, 0, 863, 75), fill=66)
    brush.rectangle((196, 80, 668, 460), fill=254)
    brush.rectangle((196, 80, 429, 460), fill=27)
    brush.rectangle((460, 260, 628, 280), fill=123)
    kind, box = inspect_layers(encode(image))
    assert kind == "panel"
    assert box == pytest.approx([196/864, 80/540, 472/864, 380/540], abs=0.02)


def test_background_header_and_footer_without_actions():
    image = Image.new("L", (1024, 700), 72)
    brush = ImageDraw.Draw(image)
    brush.rectangle((0, 0, 1023, 101), fill=255)
    brush.rectangle((0, 575, 1023, 699), fill=255)
    assert inspect_layers(encode(image)) == ("unknown", None)


def test_bad_inputs():
    assert inspect_layers(b"") == ("unknown", None)
    assert inspect_layers(encode(Image.new("L", (80, 12000)))) == ("unknown", None)


def test_small_bottom_dialog_still_blocks_a_veiled_page():
    image = Image.new("L", (864, 540), 118)
    brush = ImageDraw.Draw(image)
    brush.rectangle((0, 0, 863, 90), fill=62)
    brush.rectangle((216, 392, 648, 539), fill=251)
    for y in (414, 436, 458):
        brush.rectangle((232, y, 589, y + 6), fill=67)
    brush.rectangle((502, 486, 621, 520), fill=20)
    kind, box = inspect_layers(encode(image))
    assert kind == "panel"
    assert box == pytest.approx([0.25, 0.725, 0.5, 0.275], abs=0.025)


def test_thin_notice_with_actions_over_undimmed_body():
    image = Image.new("L", (864, 540), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 240, 863, 539), fill=105)
    draw.rectangle((0, 502, 863, 539), fill=244)
    for offset in (0, 9):
        for x in range(20, 556, 10):
            draw.rectangle((x, 515+offset, x+6, 518+offset), fill=20)
    draw.rectangle((612, 510, 716, 531), fill=0)
    draw.rectangle((734, 510, 844, 531), fill=30)
    kind, strip = inspect_layers(encode(image), include_strip=True)
    assert kind == "banner" and strip == pytest.approx([0, .93, 1, .07], abs=.02)

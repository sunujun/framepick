"""Screenshot-only proposals need boundaries, contents and a visible backdrop."""

import io

import pytest
from PIL import Image, ImageDraw

from modal_geometry import propose


def encode(image, kind="JPEG"):
    stream = io.BytesIO()
    image.save(stream, kind, quality=90)
    return stream.getvalue()


def page(size, *, dimmed=True):
    w, h = size
    image = Image.new("L", size, color=136 if dimmed else 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, w, h // 10), fill=59)
    for y in range(h // 6, h, h // 12):
        draw.rectangle((w // 20, y, w // 2, y + 6), fill=94)
    return image


def dialog(image, box, dark=False):
    x, y, w, h = box
    draw = ImageDraw.Draw(image)
    draw.rectangle((x, y, x + w, y + h), fill=28 if dark else 250)
    for i, width in enumerate((0.5, 0.8, 0.6), 1):
        top = y + i * h // 6
        draw.rectangle((x + 20, top, x + int(width * w), top + 8), fill=192 if dark else 45)
    draw.rectangle((x + 15, y + h * 0.72, x + w - 15, y + h * 0.85), fill=105)


def assert_close(image, expected):
    raw = encode(image)
    result = propose(raw)
    assert result == propose(raw)
    assert result == pytest.approx(
        [v / d for v, d in zip(expected, image.size * 2)], abs=0.035
    )
    x, y, w, h = result
    assert 0 <= x < x + w <= 1 and 0 <= y < y + h <= 1


@pytest.mark.parametrize("size,box", [
    ((864, 540), (227, 110, 410, 320)),
    ((414, 896), (42, 250, 330, 365)),
    ((800, 540), (442, 302, 330, 214)),
])
def test_panel(size, box):
    image = page(size)
    dialog(image, box)
    assert_close(image, box)


@pytest.mark.parametrize("left", [0, 520])
def test_dark_drawer(left):
    image = page((864, 540))
    box = (left, 0, 344, 540)
    dialog(image, box, dark=True)
    assert_close(image, box)


def test_reject_flat_card_and_nonblocking_grid():
    image = Image.new("L", (864, 540), 120)
    dialog(image, (222, 120, 420, 300))
    assert propose(encode(image)) is None
    image = page((864, 540), dimmed=False)
    for x in (8, 298, 588):
        dialog(image, (x, 160, 260, 260))
    assert propose(encode(image)) is None


def test_no_proposal_for_unusable_input():
    assert propose(b"not an image") is None
    for size in ((30, 30), (500, 500), (100, 3200)):
        assert propose(encode(Image.new("L", size), "PNG")) is None

"""No real screenshots, external traffic or calls to the capture process."""

import io
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from visual_diff import compare


def encode(im, fmt="PNG", **options):
    out = io.BytesIO()
    im.save(out, fmt, **options)
    return out.getvalue()


def white(size=(200, 100)):
    return Image.new("RGB", size, "white")


def rgba(blob):
    with Image.open(io.BytesIO(blob)) as im:
        assert im.format == "PNG" and im.mode == "RGBA"
        return np.asarray(im)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_matching_images(fmt):
    report, overlay = compare(encode(white(), fmt), encode(white()), [])
    assert report["changedPixels"] == report["maskedPixels"] == 0
    assert report["regions"] == []
    assert report["comparedPixels"] == 20_000
    assert not rgba(overlay).any()


def test_transparent_pixels_compare_as_white_and_exif_applies_first():
    transparent = Image.new("RGBA", (100, 200), (220, 0, 0, 0))
    exif = Image.Exif()
    exif[274] = 6
    diff, _ = compare(encode(transparent, exif=exif), encode(white()), [])
    assert (diff["referenceWidth"], diff["referenceHeight"]) == (200, 100)
    assert diff["changePercent"] == 0


def test_threshold_boundary_and_thin_lines():
    actual = white()
    actual.paste((229, 255, 255), (0, 0, 40, 50))
    actual.paste((255, 228, 255), (65, 0, 66, 18))
    actual.paste((255, 255, 228), (197, 10, 200, 12))
    diff, overlay = compare(encode(white()), encode(actual), [])
    json.dumps(diff, allow_nan=False)
    assert diff["changedPixels"] == 24
    assert diff["regions"] == [
        {"x": 65, "y": 0, "w": 1, "h": 18, "changedPixels": 18},
        {"x": 197, "y": 10, "w": 3, "h": 2, "changedPixels": 6},
    ]
    pixels = rgba(overlay)
    assert (pixels[0, 0] == 0).all()
    assert pixels[17, 65, 0] > pixels[17, 65, 2]
    assert 0 < pixels[17, 65, 3] < 255
    assert np.count_nonzero(pixels[:, :, 3]) == 24


def test_fractional_mask_union_and_clipping_use_viewport_pixels():
    actual = Image.new("RGB", (200, 100), "black")
    masks = [
        {"x": -1, "y": -1, "w": 5.1, "h": 5.1},
        {"x": 2.9, "y": 2.9, "w": 3.4, "h": 3.4},
        {"x": -9, "y": 1, "w": 2, "h": 40},
        {"x": 199, "y": 99, "w": 3, "h": 40},
    ]
    diff, overlay = compare(encode(white((400, 200))), encode(actual), masks)
    assert diff["maskedPixels"] == 25 + 25 - 9 + 1
    assert diff["changedPixels"] == diff["comparedPixels"] == 20000 - 42
    assert diff["changePercent"] == 100
    assert np.count_nonzero(rgba(overlay)[:, :, 3]) == 20000 - 42


def test_short_reference_excludes_non_overlap_and_masks_from_denominator():
    actual = white()
    actual.paste("black", (0, 0, 200, 100))
    actual.paste("white", (100, 0, 200, 100))
    diff, overlay = compare(
        encode(white((100, 30))), encode(actual), [{"x": 0, "y": 40, "w": 50, "h": 50}]
    )
    assert diff["overlapHeight"] == diff["alignedHeight"] == 60
    assert diff["comparedPixels"] == 11000
    assert diff["maskedPixels"] == 1000
    assert diff["changedPixels"] == 5000
    assert diff["changePercent"] == pytest.approx(5000 / 110)
    pixels = rgba(overlay)
    assert pixels.shape == (100, 200, 4)
    assert not pixels[60:].any()


def test_tall_dpr_reference_never_shrinks_to_fit_height():
    ref = white((400, 800))
    ref.paste("red", (0, 200, 400, 800))
    ref.paste("black", (0, 0, 2, 2))
    diff, _ = compare(encode(ref), encode(white()), [])
    assert diff["alignedHeight"] == 400 and diff["overlapHeight"] == 100
    assert diff["changedPixels"] == 1


def test_near_aspect_snap():
    diff, _ = compare(encode(white((200, 101))), encode(white()), [])
    assert diff["alignedHeight"] == 100


def test_nested_changes_are_not_counted_twice():
    actual = white()
    draw = ImageDraw.Draw(actual)
    draw.rectangle((1, 1, 198, 98), outline="black")
    draw.rectangle((79, 41, 118, 62), fill="black")
    diff, _ = compare(encode(white()), encode(actual), [])
    assert len(diff["regions"]) == 2
    assert sum(r["changedPixels"] for r in diff["regions"]) == diff["changedPixels"]


def test_limit_does_not_hide_changes_in_overlay_or_stats():
    size = (401, 651)
    actual = white(size)
    for i in range(25):
        actual.paste("black", (7, i * 25, 8 + i, i * 25 + 1))
    diff, overlay = compare(encode(white(size)), encode(actual), [])
    assert [r["changedPixels"] for r in diff["regions"]] == list(range(25, 5, -1))
    assert (
        diff["changedPixels"]
        == np.count_nonzero(rgba(overlay)[:, :, 3])
        == sum(range(26))
    )


@pytest.mark.parametrize("threshold", [-1, 256, False, 0.5])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError):
        compare(encode(white()), encode(white()), [], threshold)


@pytest.mark.parametrize(
    "mask",
    [
        None,
        {},
        {"x": 0, "y": 0, "w": 200, "h": 100},
        {"x": 3, "y": 4, "w": -20, "h": 5},
        {"x": 0, "y": float("nan"), "w": 1, "h": 2},
    ],
)
def test_invalid_or_complete_mask(mask):
    with pytest.raises(ValueError):
        compare(encode(white()), encode(white()), [mask])


def test_bad_image():
    with pytest.raises(ValueError):
        compare(b"no", encode(white()), [])


def test_random_differences_and_masks_match_independent_numpy_calculation():
    rng = np.random.default_rng(330)
    source = rng.integers(0, 256, (263, 145, 3), dtype=np.uint8)
    actual = source.copy()
    actual[::3, ::5] = 255
    delta = np.abs(source.astype(int) - actual).max(axis=2)
    excluded = np.zeros(delta.shape, dtype=bool)
    excluded[41:151, 113:] = True
    for threshold in [0, 26, 127, 255]:
        expected = (delta > threshold) & ~excluded
        report, overlay = compare(
            encode(Image.fromarray(source)),
            encode(Image.fromarray(actual)),
            [{"x": 113, "y": 41, "w": 60, "h": 110}],
            threshold,
        )
        assert report["changedPixels"] == np.count_nonzero(expected)
        np.testing.assert_array_equal(rgba(overlay)[:, :, 3] > 0, expected)
        assert (
            sum(r["changedPixels"] for r in report["regions"])
            <= report["changedPixels"]
        )

"""Structural image features and conservative review routing."""
import io
import math

import numpy as np
import pytest
from PIL import Image

import repeat_structure as repeat


def encode(image):
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_detects_periodic_alignment_without_matching_borders():
    stripes = np.zeros((1, 10, 96))
    stripes[:, :, ::20] = 1.
    flat = np.full_like(stripes, .35)
    assert np.allclose(repeat._periodicity(flat), 0.)
    assert repeat._periodicity(stripes)[0, 0] > .5
    rng = np.random.default_rng(seed=42)
    for row in stripes[0]:
        rng.shuffle(row)
    assert repeat._periodicity(stripes)[0, 0] < .3


@pytest.mark.parametrize("size", [(1280, 800), (48, 48), (320, 720)])
def test_pixel_only_inference_is_stable(size):
    raw = encode(Image.new("L", size, 255))
    score = repeat.score(raw)
    assert math.isfinite(score) and 0 <= score <= 1
    assert repeat.score(raw) == score
    assert len(repeat.signature()) == 64


def test_no_image_or_too_few_pixels_cannot_trigger_review():
    for raw in (b"bad", encode(Image.new("RGB", (20, 80)))):
        assert repeat.score(raw) == 0.
        assert not repeat.request("랜딩", repeat.score(raw))


def test_only_landing_votes_at_or_above_threshold_are_candidates():
    cut = repeat.load()[2]
    assert repeat.request("랜딩", cut)
    assert not repeat.request("랜딩", cut - 1e-6)
    for label in (None, "설정", "목록", "상세", "로그인"):
        assert not repeat.request(label, 1.)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, 1.1, None, True])
def test_invalid_repeat_scores_rejected(value):
    with pytest.raises(ValueError):
        repeat.request("랜딩", value)

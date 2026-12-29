import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

import banner_objects as detector


def test_anchors_use_a_lower_edge_not_a_height_for_bottom_strips():
    for edge in (np.zeros(detector.H), np.ones(detector.H), np.arange(detector.H)%7):
        boxes = detector.anchors(edge)
        x, y, right, bottom = boxes.T
        assert (x >= 0).all() and (y >= 0).all()
        assert (right <= detector.W).all() and (bottom <= detector.H).all()
        assert (x < right).all() and (y < bottom).all()
        assert [0,detector.H - 10,detector.W,detector.H] in boxes.tolist()


@pytest.mark.parametrize("size", [(1280,800), (360,780), (80,80)])
def test_detection_has_finite_normalized_box_and_reproducible_scores(size):
    im = Image.new("RGB",size,"white")
    ImageDraw.Draw(im).rectangle((0, int(im.height*.91), im.width, im.height), fill="#134085")
    buffer = io.BytesIO()
    im.save(buffer, "JPEG")
    raw = buffer.getvalue()
    p = detector.detect(raw)
    assert p == detector.detect(raw)
    assert 0 <= p["score"] <= 1
    x,y,w,h = p["box"]
    assert x >= 0 and y >= 0 and w > 0 and h > 0 and max(x+w, y+h) <= 1.000001
    assert len(detector.signature()) == 64
    model = detector.load()
    assert 0 < model["threshold"] <= model["strict"] <= 1
    _, features = detector.extract(raw)
    assert np.isfinite(features).all()
    assert model["width"] == features.shape[1]


def test_tiny_inputs_are_not_distorted_into_banners():
    buffer=io.BytesIO()
    Image.new("RGB", (20,20)).save(buffer, "PNG")
    assert detector.detect(buffer.getvalue()) == {"score": 0., "box": None}


def test_mining_excludes_positives_and_validation_even_if_scores_are_high():
    pytest.importorskip("sklearn")
    from train_banner_objects import mine
    ids=np.repeat(np.arange(3),4)
    p=np.array([1.,.8,.9,.7,.3,.9,.1,.5,.95,.8,.9,.7])
    picked=mine(p, ids, [True,False,False], [0,1], limit=2)
    assert np.flatnonzero(picked).tolist() == [5,7]

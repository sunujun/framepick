"""Temporal verification must fail closed when either frame cannot be trusted."""

import hashlib
import io
import json

import numpy as np
import pytest
from PIL import Image

import site_objects as obj

BOX = {"box": [0.25, 0.25, 0.50, 0.50]}


def frame(fill=255, dimensions=(180, 140), form="PNG"):
    data = io.BytesIO()
    im = Image.new("RGB", dimensions, "white")
    im.paste((fill, fill, fill), (45, 35, 135, 105))
    im.save(data, format=form)
    return data.getvalue()


def evidence(previous=None, current=None, **kw):
    previous = frame() if previous is None else previous
    current = frame(0) if current is None else current
    return {
        "beforePng": previous,
        "transition": {
            "available": True,
            "reason": "matched",
            "ms": 254,
            "gapMs": 327,
            "anchors": 20,
            "matched": 13,
            "sha": hashlib.sha256(previous).hexdigest(),
            "afterSha": hashlib.sha256(current).hexdigest(),
            **kw,
        },
    }


def test_same_document_pair_matches_and_change_is_scoped_to_focus():
    data = evidence()
    prior, v = obj.transition(data, frame(0), BOX)
    assert v["available"] and v["changed"] > 0.99
    assert prior == frame() and not v["compared"]
    assert "beforePng" not in json.dumps(v)
    # The changed content elsewhere in the page must not count.
    assert obj.transition(data, frame(0), {"box": [0, 0, 0.1, 0.1]})[0] is None


@pytest.mark.parametrize(
    "change",
    [
        {"sha": "0" * 64},
        {"afterSha": "0" * 64},
        {"available": False},
        {"anchors": 81},
        {"matched": 12},
        {"matched": 21},
        {"matched": -1},
        {"gapMs": 0},
        {"gapMs": True},
        {"gapMs": 15001},
        {"reason": "unverified"},
        {"reason": "url_changed"},
        {"reason": "layout_changed"},
        {"reason": "sensitive?x=secret"},
    ],
)
def test_invalid_pair_is_not_exposed_or_used(change):
    prior, v = obj.transition(evidence(**change), frame(0), BOX)
    assert prior is None and not v["compared"] and not v["available"]
    assert "secret" not in json.dumps(v)


@pytest.mark.parametrize(
    "prior",
    [frame(0), frame(0, (181, 140)), frame(255, form="JPEG"), b"not-a-png", b""],
)
def test_rejects_invalid_or_identical_png(prior):
    assert obj.transition(evidence(previous=prior), frame(0), BOX)[0] is None


def test_only_load_the_ephemeral_image_on_request(tmp_path):
    first = tmp_path / "before.png"
    first.write_bytes(frame())
    result = {"evidence": {"objects": {"transition": {"available": False}}}}
    obj.read_early(tmp_path, result)
    assert "beforePng" not in result["evidence"]["objects"]
    result["evidence"]["objects"]["transition"]["available"] = True
    obj.read_early(tmp_path, result)
    assert result["evidence"]["objects"]["beforePng"] == frame()


def test_detector_votes_and_depth_guard():
    v = np.eye(len(obj.ROLES), dtype="f")[:3]
    tree = obj.Detector(
        np.array([0]),
        np.array([1, 1, 2]),
        np.array([2, 1, 2]),
        np.array([0, -1, -1]),
        np.array([0.5, 0, 0]),
        v,
        np.zeros(len(obj.ROLES)),
    )
    x = np.zeros((2, obj.WIDTH))
    x[1, 0] = 1
    assert np.array_equal(tree.scores(x), v[1:])
    tree.feature[1] = 0
    with pytest.raises(ValueError):
        tree.scores(x)

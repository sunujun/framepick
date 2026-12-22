import io

import numpy as np
import pytest
from PIL import Image

import site_fields as f
import site_interactions as actions
import site_siglip as vision


def example():
    return {
        "version": 1,
        "items": [
            {
                "kind": "disclosure",
                "tags": [3],
                "box": [80, 200, 155, 40],
                "panel": False,
                "hint": True,
                "edge": False,
                "shadow": False,
            }
        ],
    }


def test_bounded_controls_and_no_private_data():
    raw = example()
    raw["items"][0].update(secret="private", value="anything", name="username")
    items = f.sanitize(raw)
    assert len(items) == 1
    vec, hints = f.features(items)
    assert hints["facets"] == ["날짜·시간"] and "private" not in repr(items)
    assert len(vec) == f.DIM and np.isfinite(vec).all()
    raw["items"][0]["edge"] = True
    assert f.sanitize(raw) == []


@pytest.mark.parametrize(
    "key,value",
    [
        ("box", [-1, 0, 10, 20]),
        ("tags", [0, 2, 85]),
        ("shadow", 1),
        ("kind", "unknown"),
        ("tags", None),
    ],
)
def test_invalid_metadata_is_ignored(key, value):
    raw = example()
    raw["items"][0][key] = value
    assert f.sanitize(raw) is None


def test_missing_groups_do_not_change_score():
    model = (np.zeros(f.DIM), np.array([0, 0.5, 0.4, 0.285]))
    assert f.combine(model, [], 0.19)[0] == 0.19
    with pytest.raises(ValueError):
        f.load(
            {
                "field_coef": np.zeros(f.DIM),
                "field_calibration": np.array([0, 1, 0, np.nan]),
            }
        )


def test_png_round_trip_can_be_eliminated():
    img = Image.fromarray(
        np.random.default_rng(32).integers(0, 255, (168, 425, 3), dtype=np.uint8)
    )
    data = io.BytesIO()
    img.save(data, "PNG")
    rows = [{"box": [0.11, 0.37, 0.21, 0.11]}, {"box": [0.73, 0.84, 0.24, 0.11]}]
    a, b = [actions.crops(data.getvalue(), rows, decoded=k) for k in (False, True)]
    assert all(
        np.array_equal(vision._pixels(i), vision._pixels(j))
        for i, j in zip(a, b, strict=True)
    )


def test_new_model_retains_v4_when_old_record_has_no_observations():
    if not actions.MODEL.is_file():
        pytest.skip("optional model missing")
    active = actions.current()
    if "fields" in active.params:
        assert not active.params["enabled"]
        assert active.params["fields"][0].shape == (f.DIM,)


def test_diagnostic_only_counts_are_bounded_and_do_not_change_model_features():
    raw = example()
    vec, _ = f.features(f.sanitize(raw))
    raw.update(truncated=True, hints={"pointer": 12, "focusable": 3, "free": "private"})
    assert f.inspection(raw) == {
        "truncated": True,
        "unverified": {"pointer": 12, "focusable": 3, "collapsed": 0},
    }
    assert np.array_equal(vec, f.features(f.sanitize(raw))[0])
    for invalid in [True, -1, 46, 3.5, "private"]:
        raw["hints"]["pointer"] = invalid
        assert f.inspection(raw) == {"truncated": True}
    assert not f.inspection(example())


def test_invalid_field_weights_cannot_be_loaded():
    data = {
        "field_coef": np.zeros(f.DIM, dtype=float),
        "field_calibration": np.array([0, 0.25, 0.5, 0.3]),
        "field_pair": np.array([0.8, 0.75]),
    }
    assert f.load(data)[0].shape == (f.DIM,)
    for key, bad in [
        ("field_coef", np.ones(f.DIM + 1)),
        ("field_coef", np.full(f.DIM, np.nan)),
        ("field_calibration", np.ones(4)),
        ("field_pair", np.array([0.2, 1.2])),
        ("field_pair", np.array([0.2, np.inf])),
    ]:
        with pytest.raises(ValueError):
            f.load({**data, key: bad})


def test_radio_group_counts_preserve_pretrained_inputs():
    raw = example()
    first = dict(raw["items"][0], kind="toggle", edge=False)
    raw["items"] = [dict(first) for _ in range(6)]
    before = f.sanitize(raw)
    for item, g in zip(raw["items"], [1, 1, 1, 2, 2, 3]):
        item["choiceGroup"] = g
    assert f.inspection(raw)["choices"] == {"groups": 2, "options": 5}
    assert f.sanitize(raw) == before
    for item, g in zip(raw["items"], [True, 1, False, 0, 97, "private"]):
        item["choiceGroup"] = g
    assert "choices" not in f.inspection(raw)

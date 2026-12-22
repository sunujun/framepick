"""Object features and postprocessing on generated images, without trained models."""

import io

import numpy as np
import pytest
from PIL import Image, UnidentifiedImageError

import site_objects as obj

FULL = [0, 0, 1, 1]
LEFT = [0, 0, 0.5, 1]
RIGHT = [0.5, 0, 0.5, 1]
STYLE = [0, 1, 24, 12.5, 100000]
K = len(obj.ROLES)


def proposal(box=FULL, **kw):
    return {"box": list(box), "style": STYLE.copy(), "modal": False, **kw}


def png(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def scores(*values):
    """Build rows with all remaining probability assigned to the catch-all."""
    rows = np.zeros((len(values), K))
    for i, (role, confidence) in enumerate(values):
        rows[i, obj.ROLES.index(role)] = confidence
        rows[i, -1] = 1.0 - confidence
    return rows


def test_proposals_ignore_roles_text_user_input_and_non_boolean_modal_flags():
    source = proposal(role="link", text="private", id="user-id", values=["secret"])
    modal = dict(source, modal=True, role="toggle")
    items = [source, modal, dict(modal, modal="true"), dict(modal, modal=1)]
    clean = obj.proposals({"items": items, "role": "fake"})
    assert clean == [proposal(), proposal(modal=True), proposal(), proposal()]
    assert source["role"] == "link" and modal["modal"] is True
    # Changing the DOM label or modal membership cannot change the class features.
    x = obj.features(png(Image.new("RGB", (1, 1))), clean)
    np.testing.assert_array_equal(x, np.repeat(x[:1], 4, axis=0))


def test_proposals_reject_malformed_boxes_and_style_without_losing_neighbors():
    for data in [None, 42, [], {"items": "text"}, {"items": {}}, {"items": None}]:
        assert obj.proposals(data) == []
    invalid = [None, "text", [0, 0, 1, 1], {}, {"box": FULL}, {"style": STYLE}]
    for box in [
        (),
        {},
        "abcd",
        None,
        [0, 0, 1],
        FULL + [1],
        [0, 0, 0, 1],
        [0, 0, 1, 0],
        [0.9, 0, 0.2, 1],
        [0, 0.5, 1, 0.51],
        [0, 0, -1, 1],
    ]:
        invalid.append(dict(proposal(), box=box))
    for style in [None, "12345", (), [], {}, STYLE[:-1], STYLE + [1]]:
        invalid.append(proposal(style=style))
    for bad in [
        False,
        True,
        None,
        -1,
        10**300,
        float("inf"),
        -float("inf"),
        float("nan"),
        "1",
        {},
        [],
    ]:
        invalid.append(proposal([bad, 0, 1, 1]))
        invalid.append(proposal(style=[0, 0, 0, 0, bad]))
    invalid.append(proposal(style=[100000.01, 0, 0, 0, 0]))
    items = [proposal(LEFT), *invalid, proposal(RIGHT)]
    assert obj.proposals({"items": items}) == [items[0], items[-1]]


def test_proposal_budget_applies_before_filtering():
    items = [proposal(LEFT)] * 119 + [None, proposal(RIGHT)] * 1000
    assert obj.proposals({"items": items}) == items[:119]
    assert len(obj.proposals({"items": [proposal()] * 500})) == 120


def test_empty_batch_avoids_decoder_and_corrupt_or_oversized_images_fail():
    empty = obj.features(b"not an image", [])
    assert empty.shape == (0, obj.WIDTH) and empty.dtype == np.float32
    with pytest.raises(UnidentifiedImageError):
        obj.features(b"not an image", [proposal()])
    oversized = png(Image.new("1", (3000, 2001)))
    with pytest.raises(ValueError, match="너무 큽니다"):
        obj.features(oversized, [proposal()])


def test_feature_coordinates_color_channels_and_nesting_are_in_input_order():
    image = Image.new("RGB", (48, 24), "red")
    image.paste("blue", (24, 0, 48, 24))
    rows = [proposal(LEFT), proposal(), proposal(RIGHT)]
    features = obj.features(png(image), rows)
    assert features.shape == (3, obj.WIDTH) and features.dtype == np.float32
    assert np.isfinite(features).all()
    np.testing.assert_allclose(features[:, :4], [LEFT, FULL, RIGHT])
    np.testing.assert_allclose(features[:, 4:6], [[0.5, 0.5], [1, 1], [0.5, 0.5]])
    # A box contains itself. Only the full viewport contains both halves.
    np.testing.assert_array_equal(features[:, 6:8], [[1, 2], [3, 1], [1, 2]])
    np.testing.assert_allclose(features[:, 8:13], [STYLE] * 3)
    np.testing.assert_allclose(
        features[:, 13:16], [[1, 0, 0], [0.5, 0, 0.5], [0, 0, 1]]
    )
    np.testing.assert_array_equal(features[::-1], obj.features(png(image), rows[::-1]))


@pytest.mark.parametrize("mode", ["1", "L", "RGBA"])
def test_single_pixel_image_and_fractional_edge_boxes_stay_finite(mode):
    pixels = png(Image.new(mode, (1, 1)))
    items = obj.proposals(
        {"items": [proposal(), proposal([0.999999, 0.5, 0.000001, 1e-7])]}
    )
    assert len(items) == 2
    with np.errstate(divide="raise", invalid="raise", over="raise"):
        x = obj.features(pixels, items)
    assert np.isfinite(x).all()
    # Only pixel features coincide. Relative dimensions and context can differ.
    np.testing.assert_array_equal(x[0, 13:31], x[1, 13:31])


@pytest.mark.parametrize(
    "a,b,expected",
    [
        (FULL, FULL, 1),
        (LEFT, RIGHT, 0),
        (LEFT, FULL, 0.5),
        (LEFT, [0.25, 0, 0.5, 1], 1 / 3),
        (FULL, [0, 0, 0, 0], 0),
        ([0, 0, 0, 0], [0, 0, 0, 0], 0),
        ([0.2, 0.2, 1e-7, 1e-7], [0.2, 0.2, 1e-7, 1e-7], 1),
    ],
)
def test_intersection_over_union_is_symmetric_even_for_tiny_boxes(a, b, expected):
    assert obj.overlap(a, b) == pytest.approx(expected)
    assert obj.overlap(b, a) == pytest.approx(expected)


def test_selection_suppresses_only_same_role_duplicates_and_keeps_winner_metadata():
    rows = [proposal(), proposal(modal=True), proposal(), proposal(LEFT)]
    p = scores(("button", 0.6), ("button", 0.95), ("link", 0.9), ("button", 0.72))
    assert obj.select(rows, p, np.full(K, 0.5)) == [
        {"role": "button", "box": FULL, "score": 0.95, "modal": True},
        {"role": "link", "box": FULL, "score": 0.9, "modal": False},
        {"role": "button", "box": LEFT, "score": 0.72, "modal": False},
    ]


def test_iou_threshold_and_stable_ties():
    # At IoU 0.55, a tie is resolved in favor of the first input.
    p = scores(("card", 0.7), ("card", 0.7))
    rows = [proposal(), proposal([0, 0, 0.55, 1])]
    assert [r["box"] for r in obj.select(rows, p, np.zeros(K))] == [FULL]
    assert [r["box"] for r in obj.select(rows[::-1], p, np.zeros(K))] == [
        rows[1]["box"]
    ]
    rows[1]["box"][2] = 0.5499
    assert len(obj.select(rows, p, np.zeros(K))) == 2


def test_class_cutoffs_abstention_and_empty_predictions():
    cut = np.full(K, 0.5)
    cut[obj.ROLES.index("button")] = 0.75
    rows = [proposal(LEFT), proposal(RIGHT), proposal(), proposal()]
    p = scores(("button", 0.7499999), ("button", 0.75), ("input", 0.6), ("image", 0.1))
    results = obj.select(rows, p, cut)
    assert [(r["role"], r["score"]) for r in results] == [
        ("button", 0.75),
        ("input", 0.6),
    ]
    assert obj.select([], np.empty((0, K)), cut) == []


@pytest.mark.parametrize("invalid", [np.nan, np.inf, -np.inf, 1.001, -0.1])
def test_untrusted_scores_are_rejected(invalid):
    p = scores(("button", 0.7))
    p[0, 0] = invalid
    with pytest.raises(ValueError):
        obj.select([proposal()], p, np.full(K, 0.5))


@pytest.mark.parametrize("shape", [(1,), (K,), (2, K), (1, K - 1), (1, K + 1)])
def test_score_rows_and_role_columns_must_match(shape):
    with pytest.raises(ValueError):
        obj.select([proposal()], np.zeros(shape), np.full(K, 0.5))


def test_rectangle_area_underflow_cannot_produce_nonfinite_features():
    tiny = proposal([0, 0, 1e-25, 1e-25])
    items = obj.proposals({"items": [proposal(), tiny]})
    with np.errstate(divide="raise", invalid="raise", over="raise", under="ignore"):
        x = obj.features(png(Image.new("RGB", (2, 2))), items)
    assert np.isfinite(x).all()

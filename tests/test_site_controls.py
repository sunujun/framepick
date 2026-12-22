"""Interaction learning on unseen domains, safe inference and compact routing."""

import io

import numpy as np
import pytest
from PIL import Image

import screen_search
import site_controls as ctrl
import site_interactions as act
import site_review as app
import site_roles as roles


def test_compact_keeps_narrow_and_small_views():
    for size, expected in [
        ((1440, 900), (768, 480)),
        ((390, 850), (390, 850)),
        ((320, 500), (320, 500)),
    ]:
        buf = io.BytesIO()
        Image.new("RGB", size, "white").save(buf, "PNG")
        raw = buf.getvalue()
        assert ctrl.compact(raw, 0) == raw
        output = ctrl.compact(raw, 768)
        assert Image.open(io.BytesIO(output)).size == expected
        if size == expected:
            assert raw == output


def test_control_families_count_repeated_selects_once():
    v = {
        "layout": ["select-one=4 checkbox=2"],
        "elements": ["select-one", "select-one"],
    }
    same = v | {
        "regions": {
            "items": [
                {"kind": "form", "dom": v},
                {"kind": "dialog", "dom": {"layout": ["select-one=70"]}},
            ]
        }
    }
    vec = ctrl.features(v, None, [], "목록")
    assert vec[0] == pytest.approx(np.log1p(4)) and vec[1] == pytest.approx(np.log1p(2))
    np.testing.assert_allclose(vec, ctrl.features(same, None, [], "목록"))
    assert ctrl.features({"elements": ["select-one"]}, None, [], "목록")[0] < vec[0]


def test_semantic_features_do_not_read_urls_or_private_values():
    a = {
        "fields": ["color", "channel", "size"],
        "url": "https://example.org",
        "value": "hidden",
    }
    assert np.array_equal(
        roles.features(a),
        roles.features(
            a | {"url": "https://other.org/filter", "value": "custom filter"}
        ),
    )
    assert not np.array_equal(roles.features(a), roles.features({}))
    assert np.isfinite(roles.joint(np.zeros(9), np.ones(4))).all()


def test_stable_vote_checks_every_possible_answer():
    n = act.K
    state = {"y": [0], "prior": np.eye(n), "boost": 1}
    p = screen_search.Prediction(np.eye(n)[0] * 1.01, state, [], False)
    assert roles.invariant(p)
    state["prior"][-1, -1] = 2
    assert not roles.invariant(screen_search.Prediction(p.values, state, [], False))


def test_settings_is_its_own_decision_and_cannot_leak_through_modal():
    low = np.zeros(act.K)
    signal = low.copy()
    signal[ctrl.SETTING] = 0.51
    config = {
        "control_limits": np.full(act.K, 0.5),
        "policy": np.array([1.1, 0.04, 0.4]),
    }
    scores, cuts = ctrl.merge(low, np.full(act.K, 0.9), ["목록"], signal, config)
    assert act.suggestions("목록", ["목록"], True, scores, cuts) == ([], [])
    assert (
        act.suggestions("목록", ["목록"], False, scores, cuts)[0][0]["category"]
        == "설정"
    )
    assert act.suggestions("설정", ["설정"], False, scores, cuts)[0] == []


def test_role_bundle_errors():
    if not act.MODEL.exists():
        pytest.skip("optional role model")
    with np.load(act.MODEL, allow_pickle=False) as f:
        data = dict(f)
    if int(data["version"]) < 4:
        pytest.skip("legacy bundle")
    assert not bool(data["enabled"])
    assert np.isfinite(roles.load(data)["examples"]).all()
    for key, val in [
        ("compact", np.array(-2)),
        ("role_mean", np.full(act.K, np.nan)),
        ("role_cut", np.zeros(act.K)),
        ("role_examples", np.ones((1, roles.SIZE))),
        ("policy", np.ones(4)),
    ]:
        with pytest.raises(ValueError):
            roles.load(data | {key: val})


@pytest.mark.parametrize("port", [4833, 4835])
def test_private_tracking_ports_are_blocked(port):
    with pytest.raises(app.HTTPException):
        app.history_url(app.Target(url=f"http://127.0.0.1:{port}/", allowLocal=True))

"""Advisory relation model, routing and fallbacks without checkpoints or network."""

import io
import json
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest
import test_site_choices as choices

import site_interactions as actions
import site_joint as joint
import site_review as review


def params():
    w = np.zeros((joint.DIM, joint.OUTPUTS), dtype="f")
    # The intercept produces a deterministic list page with a calculator task.
    w[-1, joint.LABELS.index("목록")] = 0.75
    w[-1, joint.K + joint.ROLES.index("calculator")] = 0.8
    return {
        "joint_weights": w,
        "joint_policy": np.array([0.5, 0.25, 0.2, 0.8, 0.25, 0.25, 0.5]),
        "joint_roles": np.array(joint.ROLES),
    }


def visual():
    return np.ones(joint.VISUAL, dtype="f")


def evidence():
    return {
        "heading": ["filter"],
        "fieldGroups": choices.page(1, 1, 1),
        "objects": {"items": [{"role": "card", "box": [0.1, 0.4, 0.2, 0.2]}]},
        "interactions": {"items": [], "ms": 0, "mode": "offline-observe"},
    }


def test_normalized_blocks_have_no_page_ids_or_raw_field_values():
    ev = evidence()
    x, info, counts = joint.encode(ev, visual())
    assert x.shape == (joint.DIM,)
    assert x[-1] == 1 and np.isfinite(x).all()
    blocks = np.split(x[:-1], np.cumsum(joint.WIDTHS)[:-1])
    assert [len(b) for b in blocks] == list(joint.WIDTHS)
    np.testing.assert_allclose([np.linalg.norm(b) for b in blocks], 1, rtol=1e-5)
    assert info["choiceGroups"] == counts["groups"] == 1
    assert info["nearResults"] == 1 and info["resultChanges"] == 0
    ev.update(url="private", title="private", query="private")
    for item in ev["fieldGroups"]["items"]:
        item.update(name="secret", value="secret", choiceGroup=23)
    np.testing.assert_array_equal(joint.encode(ev, visual())[0], x)
    assert np.isfinite(joint.encode({}, np.zeros_like(visual()))[0]).all()


@pytest.mark.parametrize(
    "v", [np.zeros(10), visual()[None, :], visual() * np.nan, visual() * np.inf]
)
def test_invalid_visual_input_is_rejected(v):
    with pytest.raises(ValueError):
        joint.encode({}, v)


@pytest.mark.parametrize("key", ["joint_weights", "joint_policy"])
@pytest.mark.parametrize(
    "value", [np.nan, np.inf, -np.inf, 101, -101, "shape", "dtype"]
)
def test_joint_model_requires_finite_bounded_float_arrays(key, value):
    data = params()
    if value == "shape":
        data[key] = data[key][:-1]
    elif value == "dtype":
        data[key] = data[key].astype(int)
    else:
        data[key].flat[0] = value
    with pytest.raises(ValueError):
        joint.load(data)


@pytest.mark.parametrize(
    "index, bad",
    [(0, -0.001), (1, 1.01), (2, 0.8), (3, 0.15), (4, 1.1), (5, -1), (6, 1.001)],
)
def test_invalid_threshold_or_unordered_window(index, bad):
    data = params()
    data["joint_policy"][index] = bad
    with pytest.raises(ValueError):
        joint.load(data)


def test_reject_nested_role_names():
    data = params()
    data["joint_roles"] = data["joint_roles"].reshape(-1, 1)
    with pytest.raises(ValueError):
        joint.load(data)


def test_role_order_is_part_of_the_model():
    data = params()
    data["joint_roles"] = data["joint_roles"][::-1]
    with pytest.raises(ValueError):
        joint.load(data)


@pytest.mark.parametrize("mix, expected", [(0, 0.2), (0.5, 0.45), (1, 0.7)])
def test_role_description_and_setting_score_have_distinct_meanings(mix, expected):
    data = params()
    data["joint_weights"][-1, joint.K : joint.K + 2] = [0.3, 0.4]
    data["joint_weights"][-1, -1] = 0.2
    data["joint_policy"][-1] = mix
    pred = joint.predict(joint.load(data), evidence(), visual())
    assert pred["primary"] == "목록"
    assert pred["role"] == "calculator"
    assert pred["description"] == "계산값 입력"
    assert pred["setting"] == pytest.approx(expected)
    assert pred["groups"] == 1 and pred["options"] == 3 and not pred["observed"]
    assert "secret" not in json.dumps(pred, allow_nan=False)


@pytest.mark.parametrize("value, target", [(-100, 0), (100, 1)])
def test_setting_clamps_but_primary_margin_is_a_ranking_difference(value, target):
    data = params()
    data["joint_weights"][-1, -1] = value
    data["joint_weights"][-1, joint.LABELS.index("목록")] = 3
    pred = joint.predict(joint.load(data), {}, visual())
    assert pred["setting"] == target
    assert pred["margin"] == 3


@pytest.mark.parametrize(
    "prior, label, margin, expected, skip",
    [
        ("랜딩", "목록", 0.5, "목록", True),
        ("랜딩", "목록", 0.49, "랜딩", False),
        ("목록", "목록", 0.25, "목록", True),
        ("목록", "목록", 0.24, "목록", False),
        ("설정", "목록", 1, "설정", False),
        ("로그인", "목록", 1, "로그인", False),
        ("기타", "도구", 0.75, "도구", True),
        ("랜딩", "캘린더", 1, "랜딩", False),
        ("편집", "기타", 1, "편집", False),
    ],
)
def test_primary_confirmation_and_replacement_are_separate(
    prior, label, margin, expected, skip
):
    category, stable = joint.primary(
        {"primary": label, "margin": margin}, params()["joint_policy"], prior
    )
    assert category == expected and bool(stable) == skip


@pytest.mark.parametrize(
    "prior,signal,observed,action",
    [
        (0.6, 0.1, False, "remove"),
        (0.6, 0.1, True, "keep"),
        (0.9, 0.1, False, "keep"),
        (0.4, 0.9, False, "add"),
        (0.1, 0.9, False, "keep"),
        (0.5, 0.5, False, "keep"),
    ],
)
def test_setting_near_boundary_respects_observation_and_records_prior(
    prior, signal, observed, action
):
    task = {"role": "editor", "score": 0.37}
    info = {"setting": signal, "observed": observed, "role": "filter"}
    score, details = joint.refine(info, params()["joint_policy"], prior, 0.5, task)
    assert details["action"] == action and details["prior"] == prior
    assert details["signal"] == signal
    assert 0 <= score <= 1
    if action == "keep":
        assert score == prior and "beforeChoice" not in task
    else:
        assert task["beforeChoice"] == prior and (score > prior) == (action == "add")
    assert task["role"] == "editor" and task["score"] == 0.37


def test_proximity_does_not_override_a_valid_inspected_control_effect():
    ev = evidence()
    ev["fieldGroups"]["effect"] = {
        "kind": "collapsed",
        **dict.fromkeys(actions.purpose.DELTAS, 0),
        **dict.fromkeys(actions.purpose.STATES, False),
        "selected": True,
    }
    model = joint.load(params())
    pred = joint.predict(model, ev, visual())
    assert pred["observed"] and pred["nearResults"] == 1 and pred["resultChanges"] == 0
    assert joint.refine(pred, model[1], 0.6, 0.5, {})[1]["action"] == "keep"
    ev["fieldGroups"]["effect"]["rows"] = True
    pred = joint.predict(model, ev, visual())
    assert not pred["observed"]
    assert joint.refine(pred, model[1], 0.6, 0.5, {})[1]["action"] == "remove"


def bundle(monkeypatch, *, enabled=False, arrays=None):
    """Reuse the existing synthetic one-leaf model to exercise the real NPZ loader."""
    load = actions.load

    def with_joint(raw, parent):
        with np.load(io.BytesIO(raw), allow_pickle=False) as f:
            buf = io.BytesIO()
            np.savez(buf, **dict(f), **(params() if arrays is None else arrays))
        return load(buf.getvalue(), parent)

    with monkeypatch.context() as m:
        m.setattr(actions, "load", with_joint)
        return choices.bundle(9, enabled)


@pytest.fixture
def offline(monkeypatch):
    import site_demonstrations

    monkeypatch.setattr(site_demonstrations, "suggest", lambda *_: (0, []))
    monkeypatch.setattr(
        actions.vision,
        "encode_batch",
        lambda batch: np.zeros((len(batch), joint.VISUAL), "f"),
    )
    return bundle(monkeypatch)


def test_v9_loader_requires_joint_fields_and_disables_automatic_labels(
    monkeypatch, offline
):
    assert "joint" in offline.params and not offline.params["enabled"]
    assert "choices" not in offline.params
    assert "joint" not in choices.bundle(8).params
    with pytest.raises(ValueError):
        bundle(monkeypatch, enabled=True)
    for key in params():
        data = params()
        del data[key]
        with pytest.raises((ValueError, KeyError)):
            bundle(monkeypatch, arrays=data)


def evaluate(model, modal=False, category="목록", **kwargs):
    ev = evidence()
    obs = ev.pop("interactions")
    obj = ev.pop("objects")
    fields = ev.pop("fieldGroups")
    details, selected = model.evaluate(
        b"",
        ev,
        obj,
        obs,
        category,
        [category],
        modal,
        None,
        field_groups=fields,
        full_vector=visual(),
        **kwargs,
    )
    json.dumps(details, allow_nan=False)
    assert not selected and not details["enabled"] and not details["applied"]
    return details


def test_joint_predictions_do_not_replace_legacy_task_metadata(offline):
    old = evaluate(choices.bundle(7))
    new = evaluate(offline)
    fg = new["fieldGroups"]
    assert new["reusedImage"] and new["relations"]["nearResults"] == 1
    assert fg["choiceAnalysis"]["role"] == "calculator"
    assert fg["choiceAnalysis"]["action"] == "remove"
    assert not new["settings"]["candidate"] and old["settings"]["candidate"]
    for key in ("role", "score", "description"):
        assert fg["purpose"][key] == old["fieldGroups"]["purpose"][key]
    assert "설정" not in new["reviewCandidates"]


@pytest.mark.parametrize(
    "category,modal", [("목록", True), ("설정", False), ("기타", False)]
)
def test_do_not_rescore_background_or_ineligible_pages(
    offline, monkeypatch, category, modal
):
    monkeypatch.setattr(
        joint, "predict", lambda *_: pytest.fail("unexpected joint inference")
    )
    details = evaluate(offline, modal, category)
    assert "relations" not in details and "settings" not in details
    assert "choiceAnalysis" not in details.get("fieldGroups", {})


def test_malformed_joint_preserves_independent_task_and_setting(offline, monkeypatch):
    def bad(*args):
        raise ValueError("invalid relationship")

    monkeypatch.setattr(joint, "predict", bad)
    legacy = evaluate(choices.bundle(7))
    for details in (evaluate(offline), evaluate(offline, relation={"bad": True})):
        assert details["fieldGroups"] == legacy["fieldGroups"]
        assert details["settings"] == legacy["settings"]
        assert "relations" not in details


def analyze(monkeypatch, model, *, modal=False, verify=False):
    """Run routing and label application using tiny stand-ins for vision and Qwen."""
    calls = []
    pred = SimpleNamespace(
        category="랜딩",
        decisive=False,
        index=None,
        features=(),
        display=lambda mode, qwen: {"mode": mode},
        combine=lambda qwen: qwen,
    )
    head = SimpleNamespace(
        model_id="fixture",
        labels=lambda category, *_: [category],
        secondary=lambda *_: [],
    )

    def detect(p, vector, png, ev, stop, obj, **kwargs):
        kwargs["full_vectors"].append(visual())
        return (
            p,
            None,
            {"stub": True},
            {"modal": modal},
            png,
            ev,
            {"items": [{}]},
            None,
            {"transition": {"compared": True}},
        )

    def classify(*args):
        calls.append("qwen")
        return "상세", None

    def current():
        if isinstance(model, Exception):
            raise model
        return model

    monkeypatch.setattr(
        review,
        "browser",
        lambda *_: ({"evidence": evidence(), "warning": "", "timings": {}}, b""),
    )
    monkeypatch.setattr(review, "AUTO_LEARNED", True)
    monkeypatch.setattr(review, "learning_ready", lambda: True)
    monkeypatch.setattr(review.screen_search, "classify", lambda *_: pred)
    monkeypatch.setattr(review.site_training, "project", lambda *_: ())
    monkeypatch.setattr(review.site_training, "signature", lambda *_: "test")
    monkeypatch.setattr(review.site_training, "encode", lambda *_: b"")
    monkeypatch.setattr(
        review.detection,
        "current",
        lambda *_: SimpleNamespace(head=head, predict=detect),
    )
    monkeypatch.setattr(review.default_classifier, "available", lambda: True)
    monkeypatch.setattr(review.default_classifier, "classify", classify)
    monkeypatch.setattr(
        review.viewport_classifier, "classify", lambda *_: ("상세", None)
    )
    monkeypatch.setattr(actions, "current", current)
    monkeypatch.setattr(actions.roles, "invariant", lambda *_: False)
    req = SimpleNamespace(
        useAI=True,
        learnedOnly=False,
        verifyAI=verify,
        multiLabel=True,
        siglip=True,
        focus=True,
        semantic=True,
        objects=True,
        intent=True,
        regions=True,
        interactions=True,
    )
    result, _ = review.analyze(req, Event(), lambda *_: None)
    json.dumps(result, allow_nan=False)
    return result, calls


def test_primary_route_uses_full_context_once_and_keeps_advisory_labels_out(
    monkeypatch, offline
):
    predict = joint.predict
    predictions = []

    def capture(model, ev, image):
        predictions.append(ev)
        return predict(model, ev, image)

    monkeypatch.setattr(joint, "predict", capture)
    result, calls = analyze(monkeypatch, offline)
    assert not calls and predictions == [evidence()]
    assert result["category"] == "목록" and result["categories"] == ["목록"]
    learning = result["learning"]
    assert learning["category"] == result["category"]
    assert learning["preRelationCategory"] == "랜딩"
    assert learning["objects"]["transition"]["after"] == "목록"
    assert learning["regions"]["items"][0]["category"] == "목록"
    relation = learning["interactions"]["relations"]
    assert relation["previous"] == "랜딩" and relation["final"] == "목록"
    assert relation["changed"] and relation["skippedQwen"]


@pytest.mark.parametrize(
    "mode", ["missing", "invalid", "old", "modal", "verify", "weak"]
)
def test_unavailable_or_ineligible_primary_keeps_qwen_path(monkeypatch, offline, mode):
    model = offline
    if mode == "missing":
        model = FileNotFoundError()
    elif mode == "invalid":
        model = ValueError()
    elif mode == "old":
        model = choices.bundle(8)
    elif mode == "weak":
        model.params["joint"][0][-1, joint.LABELS.index("목록")] = 0.1
    result, calls = analyze(
        monkeypatch, model, modal=mode == "modal", verify=mode == "verify"
    )
    assert calls == ["qwen"] and result["category"] == "상세"
    info = result["learning"].get("interactions", {})
    if mode in {"missing", "invalid"}:
        assert result["warning"] and not info
    if mode == "modal":
        assert "settings" not in info
    if mode == "verify":
        assert result["crossCheck"]["status"] == "agree"
    if mode == "weak":
        assert not info["relations"]["skippedQwen"] and not info["relations"]["changed"]
    if mode in {"modal", "old"}:
        assert "relations" not in info


def test_keep_review_on_unresolved_agreement(monkeypatch, offline):
    original = joint.predict

    def agreement(*args):
        return {**original(*args), "primary": "랜딩", "margin": 0.8}

    monkeypatch.setattr(joint, "predict", agreement)
    evaluated, calls = analyze(monkeypatch, offline)
    assert calls == [] and evaluated["category"] == "랜딩"
    offline.params["keep_review"] = True
    evaluated, calls = analyze(monkeypatch, offline)
    assert calls == ["qwen"] and evaluated["category"] == "상세"
    assert evaluated["categories"] == ["상세"]
    evidence = evaluated["learning"]["interactions"]["relations"]
    assert evidence["retainedReview"] and not evidence["skippedQwen"]


@pytest.mark.parametrize("invalid", [np.array(1), np.array([True]), np.array("yes")])
def test_reject_invalid_recheck_policy(monkeypatch, invalid):
    with pytest.raises(ValueError):
        bundle(monkeypatch, arrays={**params(), "joint_keep_review": invalid})

"""Exercise active-state inference independently of the private archives."""

import hashlib
from pathlib import Path

import pytest

import active_state as state


def example():
    return dict(
        search_state="active", modal_active=True, is_banner=False, task_signal="empty",
        visual_layer="panel", region_kind="search", region_score=0.99,
        field_score=0.99, relation_score=0.1, search_signal="drawer",
        modal_box=[0.21, 0.07, 0.58, 0.51], field_box=[0.25, 0.12, 0.50, 0.08],
        layer4="page", page4="intro", overlay4="none", first="랜딩",
        layer8="modal", page8="intro", overlay8="empty_search", reviewer="기타",
        pixel_cue="dialog", surface_kind="dialog", element_role="query",
        element_score=0.80,
    )


@pytest.mark.parametrize("row", [
    {},
    {"layer4": "page", "search_state": "unknown", "reviewer": None},
    example(),
])
def test_normalized_scores_with_and_without_second_observation(row):
    p = state.predict(row)
    assert tuple(p) == ("search", "modal", "inline", "other")
    assert sum(p.values()) == pytest.approx(1)
    assert all(0 <= v <= 1 for v in p.values())


def test_only_pre_guard_layer_and_initial_observations_are_features():
    raw = example()
    saved = {k: raw[k] for k in ("modal_active", "is_banner", "search_state")}
    after = dict(
        raw, pre_guard_layer=saved, modal_active=False, is_banner=True,
        search_state="inline", id=42, sample="042", url="site.invalid",
        host="site.invalid", label="목록", predicted="목록", correct=True,
        search_reference="inline", modal_reference=False, banner_reference=True,
        search_task="results", owner_score=0.9, pre_guard="상세",
        guard_action="retain", protect_veto=True, retry_evidence="results",
        retry_status="changed", first_ms=2, reviewed=True, filename="name",
    )
    assert state.features(raw) == state.features(after)
    assert state.predict(raw) == state.predict(after)
    assert state.predict(raw)["search"] > 0.8


def test_ordinary_field_and_foreground_dialog_receive_distinct_votes():
    base = dict(
        search_signal="field", search_state="inline", visual_layer="unknown",
        layer4="page", overlay4="none", pixel_cue="none", element_role="inline",
        element_score=0.80,
    )
    dialog = dict(
        base, modal_active=True, visual_layer="panel", layer4="modal",
        layer8="modal", overlay4="preferences", overlay8="preferences",
        element_role="settings", interior_box=[.17,.20,.60,.67],
    )
    assert state.predict(base)["inline"] > 0.5
    assert state.predict(dialog)["modal"] > 0.5


@pytest.mark.parametrize("invalid", [
    {"modal_box": [0, 0, 0, 1]},
    {"field_box": [0.5, 0.2, 0.9, 0.3]},
    {"result_box": [0.4, 0.1, 0.2]},
    {"element_score": float("nan")},
    {"region_score": 1.1},
    {"relation_score": True},
])
def test_malformed_input_fails(invalid):
    with pytest.raises(ValueError):
        state.predict(invalid)


def test_signature_binds_code_and_weights():
    raw = Path(state.__file__).read_bytes() + b"\0" + state.WEIGHTS.read_bytes()
    assert state.signature() == hashlib.sha256(raw).hexdigest()

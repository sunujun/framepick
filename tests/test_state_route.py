"""First-pass routing invariants. No private comparison artifacts required."""
import io
import math

from PIL import Image
import pytest

import active_state
import state_route as route


def test_archive_and_primary_aliases_ignore_second_pass_and_truth():
    raw = dict(category="랜딩", layer="page", page="intro", overlay="none",
               visual="unknown", search_state="inline", search_signal="field",
               pixel_icon=True, pixel_field=True, element_role="query", element_score=.53,
               route_pixel_search=.92, route_pixel_modal=.02)
    archived = {k: v for k, v in raw.items() if k not in route.ALIASES.values()}
    archived.update({k: raw[alias] for k, alias in route.ALIASES.items()})
    archived.update(search_state="active", pre_guard_layer={"search_state": "inline",
                    "modal_active": True, "is_banner": True},
                    layer8="modal", overlay8="preferences", page8="peers", reviewer="설정",
                    state_search=.1, state_modal=.9, state_choice="modal",
                    predicted="설정", label="설정", reviewed=True, first_ms=123,
                    review_ms=41, is_banner=True, modal_active=True, id="sample",
                    review_view="interior")
    assert route.observation(raw) == route.observation(archived)
    assert route.predict(raw) == route.predict(archived)
    assert route.predict(raw)["reason"] == "search"
    assert not {"reviewer", "page8", "overlay8", "layer8", "is_banner", "modal_active"}.intersection(
        route.observation(archived))
    weights = route.load()[0]["weights"]
    assert not any(k.startswith(("reviewer=", "page8=", "overlay8=", "layer8=")) for k in weights)
    assert set(route.load()[0]["classes"]) == set(active_state.CLASSES)
    assert len(route.signature()) == 64


def test_agreement_or_one_sided_evidence_does_not_trigger_a_review():
    mixed = {"search": .8, "modal": .03}
    assert not route.combine("기타", mixed, (.7, .01))["request"]
    assert not route.combine("목록", mixed, (.7, .01))["request"]
    assert not route.combine("랜딩", mixed, (.01, .01))["request"]
    assert not route.combine(None, mixed, (.8, .1))["request"]
    assert route.combine("랜딩", mixed, (.7, .01))["request"]
    modal = {"search": .02, "modal": .9}
    assert route.combine("랜딩", modal, (.1, .6))["reason"] == "modal"
    assert not route.combine("설정", modal, (.1, .6))["request"]
    assert not route.combine("로그인", modal, (.1, .6))["request"]
    # Missing pixel evidence falls back to the semantic route alone.
    assert route.combine("랜딩", mixed, (0., 0.))["search"] == .8
    assert not route.combine("랜딩", {"search": .1, "modal": .05}, (.2, .1))["request"]


@pytest.mark.parametrize("bad", [(.7, .4), (float("nan"), .2), (True, .0), (-.1, .5)])
def test_invalid_pixel_distribution(bad):
    with pytest.raises(ValueError):
        route.combine("랜딩", {"search": .4, "modal": .4}, bad)


@pytest.mark.parametrize("size", [(1280, 800), (375, 768), (49, 50)])
def test_pixel_scores_are_bounded_and_repeatable(size):
    buf = io.BytesIO()
    Image.new("RGB", size, "#fbfbfb").save(buf, format="JPEG")
    scores = route.pixels(buf.getvalue())
    assert scores == route.pixels(buf.getvalue())
    assert set(scores) == {"route_pixel_search", "route_pixel_modal"}
    assert all(math.isfinite(x) and 0 <= x <= 1 for x in scores.values())
    assert sum(scores.values()) <= 1.000001


def test_invalid_or_tiny_images_have_no_pixel_evidence():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buf, format="PNG")
    assert route.pixels(buf.getvalue()) == route.pixels(b"") == {
        "route_pixel_search": 0., "route_pixel_modal": 0.}

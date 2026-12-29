"""Check role prediction, cue boundaries, and privacy independently of Qwen."""

import hashlib
import json
import math

import numpy as np
import pytest

import semantic_elements as se


def token(text, y, *, x=0.16, confidence=0.98):
    return {
        "text": text,
        "y": y,
        "x": x,
        "w": 0.18,
        "h": 0.03,
        "confidence": confidence,
    }


@pytest.mark.parametrize("shape", [(540, 864), (864, 320), (2, 2)])
@pytest.mark.parametrize(
    "regions", [None, [], [token("Search", 0.10), token("$15", 0.22)]]
)
def test_five_bounded_roles_when_input_or_ocr_is_missing(shape, regions):
    gray = np.full(shape, 240, np.int16)
    result = se.predict(gray, {}, regions)
    scores = result["scores"]
    assert tuple(scores) == se.ROLES
    assert all(0 <= n <= 1 for n in scores.values())
    assert result["score"] == max(scores.values()) == scores[result["role"]]
    assert math.isclose(sum(scores.values()), 1, abs_tol=3e-6)
    assert not any(result["inside"].values())


def test_inside_cues_ignore_menu_behind_and_consent_below_search():
    gray = np.zeros((144, 256), np.int16)
    found = {"search": (0.83, [0.10, 0.08, 0.7, 0.4])}
    regions = [
        token("Search", 0.10),
        token("Products $15", 0.22),
        token("Cookies", 0.25, confidence=0.05),
        token("Choose a region", 0.69),
        token("Account", 0.02),
    ]
    r = se.predict(gray, found, regions)
    assert r["inside"] == {
        "query": True,
        "results": True,
        "menu": True,
        "settings": False,
    }
    regions[1] = token("$15", 0.22)
    r = se.predict(gray, found, regions)
    assert r["inside"]["results"] and not r["inside"]["menu"]
    swapped = se.predict(gray, {"search": (0.99, [0, 0.62, 1, 0.35])}, regions)
    assert swapped["inside"] == {
        "settings": True,
        "menu": False,
        "query": False,
        "results": False,
    }
    # Detector scores are never used in the independently validated role head.
    assert swapped["scores"] == r["scores"]


def test_text_and_screen_identifiers_cannot_escape():
    secret = "test_person_12843@example.invalid"
    region = token(secret, 0.4)
    line = se.tokens([{**region, "url": "https://example.invalid"}])
    result = se.predict(np.zeros((170, 180)), {}, [region])
    assert secret not in json.dumps([line, result])
    assert line == se.tokens([token("x" * len(secret), 0.4)])
    assert set(result) == {"role", "score", "scores", "inside"}


def test_fingerprint_feature_width_and_model_contract():
    m, sha = se.load()
    assert sha == hashlib.sha256(se.WEIGHTS.read_bytes()).hexdigest()
    x = se.features(np.zeros((200, 200)), None)
    assert len(x) == m["width"]
    with pytest.raises(ValueError):
        se.predict_proba(m, x[:-1])
    with pytest.raises(ValueError):
        se.unpack(json.dumps({**m, "version": 0}))


def test_forest_mixes_leaf_votes_across_exact_thresholds():
    model = {
        "width": 1,
        "trees": [
            [[0, 0.5, 1, 2], [-1, 0, 0, 0, 1, 0], [-1, 1, 0, 0, 0, 0]],
            [[-1, 0, 1, 0, 0, 0]],
        ],
    }
    assert np.allclose(se.predict_proba(model, [0.5]), [0, 0.5, 0, 0.5, 0])
    assert np.allclose(se.predict_proba(model, [0.501]), [0.5, 0.5, 0, 0, 0])

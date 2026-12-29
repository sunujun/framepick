"""The guard scores only a proposed change before another question is asked."""

import json

import pytest

import protect_model as guard


def sample(**updates):
    row = dict(
        first="설정", reviewer="기타", layer4="modal", layer8="modal",
        page4="notice", page8="intro", overlay4="none", overlay8="preferences",
        search_state="active", modal_active=True, visual_layer="panel", confidence=1.0,
    )
    return dict(row, **updates)


def test_real_coefficients_protect_supported_first_and_allow_correction():
    model, checksum = guard.load()
    assert model["batches"] == 13 and model["screens"] == 650
    assert model["decisive"] == 174 < model["changes"] == 214
    assert len(checksum) == len(guard.signature()) == 64
    protect = sample()
    change = sample(first="랜딩", overlay4="preferences", search_state="unknown")
    assert 0 < guard.predict(change, "설정") < model["threshold"]
    assert guard.predict(protect, "기타") >= model["threshold"] > 0.5
    assert guard.veto(protect, "기타")
    assert not guard.veto(change, "설정")


def test_no_reference_or_extra_question_in_features():
    a = sample()
    b = dict(a, label="기타", predicted="설정", pre_retry="기타", retry_status="changed",
             retry_evidence="results", retry_label="목록", error_risk=0.97,
             host="host.invalid", id="007", url="hidden", decision="ignored", ms=1)
    assert guard.features(a, "목록") == guard.features(b, "목록")
    assert guard.predict(a, "목록") == guard.predict(b, "목록")


def test_normalized_geometry_changes_input_without_using_coordinates_as_ids():
    row = sample(modal_box=[0.15, 0.1, 0.6, 0.25], pixel_cue="none")
    x = guard.features(row, "기타")
    assert x["area"] == pytest.approx(0.15)
    assert x["no_pixel_support"] == pytest.approx(0.85)
    assert x == guard.features(dict(row, modal_box=[0.1, 0.2, 0.6, 0.25]), "기타")
    assert "no_pixel_support" not in guard.features(dict(row, pixel_cue="close"), "기타")


@pytest.mark.parametrize("delta", [
    {"reviewer": None}, {"first": None}, {"first": "기타"}, {"confidence": None},
])
def test_missing_votes_and_agreement_do_not_trigger_veto(delta):
    assert guard.predict(sample(**delta), "기타") == 0
    assert not guard.veto(sample(**delta), "기타")


@pytest.mark.parametrize("delta", [
    {"confidence": float("nan")}, {"confidence": 1.1}, {"modal_box": [0, 0, 1.2, 1]},
])
def test_invalid_observations_fail(delta):
    with pytest.raises(ValueError):
        guard.predict(sample(**delta), "기타")


def test_reject_invalid_threshold_and_restore_cache(tmp_path, monkeypatch):
    model, _ = guard.load()
    corrupt = tmp_path / "guard.json"
    corrupt.write_text(json.dumps(dict(model, threshold=0.5)))
    monkeypatch.setattr(guard, "WEIGHTS", corrupt)
    guard.load.cache_clear()
    with pytest.raises(ValueError):
        guard.load()


def test_trainer_uses_only_pre_retry_candidates_and_rejects_duplicates(monkeypatch, tmp_path):
    pytest.importorskip("sklearn")
    import train_protect_model as train

    batch = "fixture"
    monkeypatch.setattr(train, "BATCHES", ((batch, "focus"),))
    samples = [
        dict(id=str(n), label="목록", host=f"h{n}.invalid", sha256=f"{n:064x}")
        for n in range(50)
    ]
    rows = [sample(id=str(n), label="목록", pre_retry="목록", predicted="설정")
            for n in range(50)]
    report = dict(id=batch, status="complete", samples=samples, models=[dict(id="focus", rows=rows)])
    path = tmp_path / batch / "report.json"
    path.parent.mkdir()
    path.write_text(json.dumps(report))
    records, _ = train.history(tmp_path)
    assert len(records) == 50 and all(c == "목록" and y == 0 for _, _, c, y in records)
    samples[1]["sha256"] = samples[0]["sha256"]
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="중복"):
        train.history(tmp_path)

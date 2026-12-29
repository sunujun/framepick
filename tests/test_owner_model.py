"""Run without training libraries or private benchmark files."""

import csv
import hashlib
from pathlib import Path

import pytest

import owner_model as owner


@pytest.fixture
def linked():
    return dict(
        element_role="results",
        element_score=0.76,
        modal_box=[0.2, 0.02, 0.6, 0.8],
        field_box=[0.24, 0.07, 0.5, 0.06],
        result_box=[0.24, 0.2, 0.5, 0.5],
        relation_score=0.85,
        field_score=0.91,
        page8="peers",
        overlay8="peers",
        overlay4="none",
        task_signal="items",
        surface_kind="dialog",
    )


def test_conflicting_locations_and_content(linked):
    # Moving a similar list below the panel changes the geometric evidence
    # even with identical text and model observations.
    outside = dict(linked, modal_box=[0.2, 0.02, 0.6, 0.15])
    assert owner.features(linked)["items_in_panel"] == pytest.approx(1)
    assert owner.features(outside)["items_outside_panel"] == pytest.approx(1)
    assert owner.features(linked)["items_under_field"] == pytest.approx(1)
    assert owner.predict(linked) > owner.predict(outside)
    # Empty overlay over a page of items must not count as foreground votes.
    empty = dict(
        outside,
        task_signal="empty", overlay8="empty_search", overlay4="empty_search",
        relation_score=0.06, element_role="query", result_box=None,
    )
    assert owner.features(empty)["behind_8"] == 1
    assert "front_8" not in owner.features(empty)
    assert owner.predict(empty) < 0.2 < 0.8 < owner.predict(linked)


def test_no_annotations_host_timing_final_or_retry_features(linked):
    contaminated = dict(
        linked,
        host="site.invalid", id=55, label="목록", search_reference="active",
        foreground="목록", background="목록", background_reference="목록",
        search_task="results", search_state="active", predicted="목록",
        retry_evidence="results", retry_label="목록", guard_action="results",
        pre_retry="목록", pre_guard="목록", correct=True, ms=0, retry_ms=1,
    )
    assert owner.features(linked) == owner.features(contaminated)
    assert owner.predict(linked) == owner.predict(contaminated)


def test_sparse_observations_and_archival_boxes(linked):
    assert 0 <= owner.predict({}) <= 1
    assert owner.features(dict(linked, field_box=str(linked["field_box"]))) == owner.features(linked)
    path = Path(__file__).parents[1] / "evaluation" / "benchmarks" / "utility.csv"
    with path.open(encoding="utf-8-sig") as src:
        records = [r for r in csv.DictReader(src) if r["model"] == "utility"]
    assert len(records) == 50
    assert all(0 <= owner.predict(x) <= 1 for x in records)


@pytest.mark.parametrize(
    "invalid",
    [
        dict(relation_score=float("nan")), dict(field_score=1.2),
        dict(modal_box=[0, 0, 1.0]), dict(field_box=[0, 0, 0, 1]),
        dict(result_box=[0.5, 0.5, 0.1, 0.6]),
        dict(result_box=[0, 0, float("inf"), 0.1]),
    ],
)
def test_invalid_evidence_rejected(linked, invalid):
    with pytest.raises(ValueError):
        owner.predict(dict(linked, **invalid))


def test_signature_binds_code_and_weights():
    raw = Path(owner.__file__).read_bytes() + b"\0" + owner.WEIGHTS.read_bytes()
    assert owner.signature() == hashlib.sha256(raw).hexdigest()

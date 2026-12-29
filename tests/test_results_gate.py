"""Search contents, first-vote protection and queue policy without OCR or Qwen."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

import results_gate as gate
import review_results as policy


def line(text, x=.24, y=.18, **kw):
    return dict(text=text, x=x, y=y, h=.02, **kw)


def active(**overrides):
    return dict(dict(first="기타", predicted="기타", search_task="query", foreground="기타",
                     decision="first", search_state="active", confidence=.999), **overrides)


def test_local_repeat_structure_does_not_project_sidebar_prices_onto_search_terms():
    items = [line("Search", y=.05), line("Popular searches", y=.12)]
    items.extend(line("Term", y=.20 + i*.05) for i in range(5))
    items.extend(line("$12", x=.88, y=.20 + i*.05) for i in range(5))
    features = gate.content_inputs(gate.layout(items))
    assert features["panel_pitch"] > 0 and features["panel_column"] > 0
    assert features["panel_short_terms_only"] > 0
    assert features["panel_items_with_terms"] == features["panel_price_rows"] == 0
    assert features["side_price_rows"] == 1 and features["side_item_sequence"] > 0
    # A result grid may coexist with a popular-keywords heading.
    items.extend(line("$12", x=.54, y=.20 + i*.05) for i in range(5))
    features = gate.content_inputs(gate.layout(items))
    assert features["panel_items_with_terms"] > 0 and features["panel_grid"] > 0
    assert features["panel_short_terms_only"] == 0


@pytest.mark.parametrize("message", ["검색 결과가 없습니다", "ＮＯ  ＲＥＳＵＬＴＳ", "Aucun résultat", "没有找到"])
def test_localized_no_matches_ignore_low_confidence_text(message):
    regions = [line("Search", y=.04), line(message), line("상품 $19", confidence=.21)]
    features = gate.content_inputs(gate.layout(regions))
    assert features["panel_miss"] == 1
    assert features["panel_money"] == features["panel_cards"] == 0


def test_no_matches_can_still_be_read_when_korean_heading_is_the_only_search_text():
    # A typed query can hide the placeholder. The heading itself contains "검색",
    # so the panel anchor may skip it. The independent centre view must retain it.
    features = gate.content_inputs(gate.layout([line("검색 결과가 없습니다")]))
    assert features["miss"] == features["center_miss"] == 1


def test_ocr_is_consumed_once_and_only_aggregate_numbers_survive(monkeypatch):
    private = "person_173@example.invalid"
    regions = [line(private), line("API documentation", y=.24)]
    reader = Mock(return_value=regions, attempts=1, recovered=False)
    monkeypatch.setattr(policy.stable_ocr, "Reader", lambda: reader)

    def primary(raw, query, observe, *, ocr):
        assert ocr(raw, observe) is regions
        return active()

    monkeypatch.setattr(policy.prior.prior, "primary", primary)
    first = policy.primary(b"frame", lambda: None)
    reader.assert_called_once()
    assert first["list_features"] == gate.layout(regions)
    assert len(first["list_features"]) == len(gate.NAMES)
    assert all(type(v) in (int, float) and 0 <= v <= 1 for v in first["list_features"])
    row = policy.resolve(first, first["list_features"])
    assert private not in json.dumps(row)
    assert set(row["kind_scores"]) == set(gate.KINDS)
    assert sum(row["kind_scores"].values()) == pytest.approx(1)
    assert 0 <= row["list_error_score"] <= 1


def test_training_export_uses_opaque_groups_and_first_pass_fields_only():
    data = json.loads((Path(__file__).parents[1] / "evaluation/training/search_contents.json").read_text())
    assert data["names"] == list(gate.NAMES)
    groups = {kind: set() for kind in gate.KINDS}
    for group, vector, kind, first in data["rows"]:
        assert type(group) is int
        groups[kind].add(group)
        assert len(vector) == len(gate.NAMES)
        assert all(type(v) in (int, float) and 0 <= v <= 1 for v in vector)
        if first is not None:
            assert set(first) <= {"first", "first_error", "confidence", "layer4", "page4", "overlay4"}
            assert not first.get("first_error")
    assert all(len(ids) >= 5 for ids in groups.values())


def test_error_head_uses_conflict_direction_without_truth_and_reviewer_leakage():
    scores = dict(results=.82, popular=.15, empty=.02, none=.01)
    row = active(confidence=.95)
    features = gate.error_inputs(row, scores)
    assert features["conflicts"] == pytest.approx(.82)
    assert features["confident_conflict"] == pytest.approx(.82*.95)
    assert gate.error_inputs(dict(row, first="목록"), scores)["conflicts"] == pytest.approx(.18)
    later = dict(row, label="목록", predicted="목록", search_task="results", reviewer="목록",
                 state_choice="search", host="do-not-use.example", retry_status="changed")
    assert gate.error_inputs(later, scores) == features


@pytest.mark.parametrize("first,before,support,risk,expected", [
    ("기타", "기타", .90, .95, "목록"),  # Disagree with a likely incorrect first vote.
    ("기타", "기타", .90, .05, "기타"),
    ("목록", "목록", .10, .95, "기타"),
    ("목록", "목록", .10, .05, "목록"),
    ("목록", "기타", .90, .05, "목록"),  # Reinstating the first vote requires the other direction.
    ("목록", "기타", .90, .95, "기타"),
    ("기타", "목록", .10, .05, "기타"),
    ("기타", "목록", .10, .95, "목록"),
    ("기타", "기타", .55, .95, "기타"),  # Weak semantic support must abstain.
    ("목록", "목록", .45, .95, "목록"),
])
def test_correction_direction_and_original_evidence(monkeypatch, first, before, support, risk, expected):
    scores = dict(results=support, popular=1-support, empty=0., none=0.)
    monkeypatch.setattr(gate, "classify", lambda *args: scores)
    monkeypatch.setattr(gate, "error_score", lambda *args: risk)
    row = active(first=first, predicted=before, foreground=before,
                 search_task="results" if before == "목록" else "query")
    saved = {key: row[key] for key in policy.DETAIL}
    final = policy.resolve(row, gate.layout([line("Search")]))
    assert final["first"] == first and final["before_list"] == before
    assert final["before_list_detail"] == saved
    assert final["list_changed"] == (before != expected)
    assert final["predicted"] == final["foreground"] == expected
    assert final["search_task"] == ("results" if expected == "목록" else "query")


@pytest.mark.parametrize("override", [
    {"retry_status": "changed"}, {"review_error": "timeout"}, {"predicted": "로그인"},
])
def test_strong_alternative_cannot_override_extra_probe_failed_review_or_other_task(monkeypatch, override):
    monkeypatch.setattr(gate, "classify", lambda *args: dict(results=1., empty=0., none=0., popular=0.))
    monkeypatch.setattr(gate, "error_score", lambda *args: 1.)
    row = active(**override)
    saved = row.copy()
    final = policy.resolve(row, gate.layout([line("Search")]))
    assert not final["list_changed"] and final["result_kind"] == "results"
    assert all(final[k] == v for k, v in saved.items())


@pytest.mark.parametrize("override,regions,expected", [
    ({"search_state": "inline"}, [line("Search")], "inactive"),
    ({"first_error": "timeout"}, [line("Search")], "inactive"),
    ({"error": "failed"}, [line("Search")], "inactive"),
    ({"first": None}, [line("Search")], "inactive"),
    ({"search_task": "results"}, [], "results"),
    ({"search_task": "query"}, None, "empty"),
])
def test_unavailable_ocr_or_unusable_vote_cannot_create_a_score(monkeypatch, override, regions, expected):
    monkeypatch.setattr(gate, "load", lambda: pytest.fail("no model required"))
    assert gate.decide(active(**override), gate.layout(regions)) == (expected, None, None, None)


@pytest.mark.parametrize("count,age,recent,last,expected", [
    (3, 0, [], 0, (True, False)),
    (1, 5000, [], 0, (True, False)),
    (1, 4999, [], 0, (False, False)),
    (1, 3800, [950, 1200, 800], 0, (True, True)),
    (1, 3800, [4000, 950, 1100, 800], 0, (False, False)),
    (2, 100, [], 2500, (True, True)),
    (2, 3000, [500], 2000, (True, True)),
    (1, 3000, [500], 2000, (False, False)),
])
def test_queue_distinguishes_hard_triggers_and_projected_delay(count, age, recent, last, expected):
    assert policy.flush(count, age, recent, last) == expected


def test_validation_replays_the_saved_task_and_rejects_tampered_corrections(monkeypatch):
    # Isolate the new stage. The stable policy owns validation of its input.
    original = dict.fromkeys(policy.prior.FIELDS)
    original.update(active())
    def validate_prior(row, classes):
        if row != original:
            raise ValueError("corrupt prior decision")
        return False

    monkeypatch.setattr(policy.prior, "validate", validate_prior)
    monkeypatch.setattr(gate, "classify", lambda *args: dict(results=1., empty=0., none=0., popular=0.))
    monkeypatch.setattr(gate, "error_score", lambda *args: .99)
    row = policy.resolve(original.copy(), gate.layout([line("Search")]))
    assert row["list_changed"]
    assert policy.validate(row, ()) is False
    for change in (dict(list_changed=False), dict(list_error_score=.12), dict(before_list="목록"),
                   dict(before_list_detail=dict(row["before_list_detail"], foreground="설정")),
                   dict(list_features=[float("nan")]*len(gate.NAMES)), dict(list_features=[])):
        with pytest.raises(ValueError):
            policy.validate(dict(row, **change), ())

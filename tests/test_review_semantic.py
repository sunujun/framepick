"""Candidate recovery, retry integrity, evidence boundaries and selective zoom."""

import json
from types import SimpleNamespace

import pytest
from test_review_pixel import screen, vote
from test_review_spatial import FIELD, PANEL, RESULT

import candidate_gap as gap
import compare_inference
import compare_models
import compare_run
import model_metrics
import review_semantic as policy


def test_no_evaluation_data_and_no_review_no_retry(monkeypatch):
    row = {
        "first": "목록",
        "reviewer": "기타",
        "predicted": "기타",
        "confidence": 0.8,
        "search_state": "active",
    }
    assert gap.features(row) == gap.features(
        dict(
            row,
            id=2,
            url="private",
            label="설정",
            search_reference="active",
            correct=False,
        )
    )
    assert gap.risk(dict(row, reviewer=None)) is None
    assert gap.reason(dict(row, reviewer=None), "results", 1.0) == "none"
    monkeypatch.setattr(gap, "risk", lambda row: 0.02)
    assert gap.reason(row, "results", 0.90) == "role_conflict"
    assert gap.reason(row, "inline", 0.99) == "none"
    assert gap.reason(dict(row, conflict_score=0.1), "inline", 0.99) == "weak_consensus"
    assert gap.reason(dict(row, predicted="목록"), "results", 0.91) == "none"
    assert gap.reason(row, "settings", 0.73) == "role_conflict"
    assert compare_models.dependencies(["refined", "semantic"]) == ["qwen4", "qwen8"]
    a, b = [compare_run.entry(k, 1)["params"] for k in ("refined", "semantic")]
    for key in [
        "weights_sha256",
        "review_weights_sha256",
        "first_prompt_sha256",
        "review_prompt_sha256",
        "region_weights_sha256",
    ]:
        assert a[key] == b[key]


@pytest.mark.parametrize(
    "action,label,want",
    [
        ("read_one", "상세", "kept"),
        ("set_preferences", "설정", "changed"),
        ("browse", "설정", "kept"),
        ("other", "기타", "kept"),
        (None, None, "failed"),
    ],
)
def test_second_look_must_corroborate_task_and_not_choose_background(
    monkeypatch, action, label, want
):
    row = {
        "first": "목록",
        "reviewer": "기타",
        "predicted": "목록",
        "search_state": "active",
    }
    monkeypatch.setattr(gap, "risk", lambda _: 1.0)
    new, reason, status = policy.adjudicate(row, "query", 0.8, action, label)
    assert reason == "low_support" and status == want
    assert new == (label if status == "changed" else "목록")


@pytest.mark.parametrize(
    "retrying,timeout", [(False, False), (True, False), (True, True)]
)
def test_one_call_budget_timing_and_replay(monkeypatch, retrying, timeout):
    monkeypatch.setattr(policy.prior.detector, "detect", lambda gray, *, audit: {})
    monkeypatch.setattr(
        policy.elements, "predict", lambda *a: {"role": "background", "score": 0.6}
    )
    monkeypatch.setattr(gap, "reason", lambda *a: "low_support" if retrying else "none")
    monkeypatch.setattr(policy.prior, "review", lambda *a: {**vote(True), "edge": 576})
    calls = []

    def retry(slot, raw):
        calls.append(slot)
        if timeout:
            raise TimeoutError()
        return "set_preferences", "설정"

    monkeypatch.setattr(policy, "retry", retry)
    raw = screen()
    first = policy.primary(raw, vote, ocr=False)
    assert first["reviewed"]
    slot = object()
    row = policy.finish(first, lambda: policy.review(slot, raw, first))
    assert calls == [slot] * int(retrying)
    assert row["retry_status"] == (
        "failed" if timeout else "changed" if retrying else "skip"
    )
    assert row["review_ms"] == pytest.approx(1990 + row["retry_ms"])
    assert row["predicted"] == (
        "설정" if retrying and not timeout else row["pre_retry"]
    )
    model_metrics.validate_route([row], 0.998, semantic=True)
    for edit in [
        {"retry_ms": -1},
        {"retry_status": "untrusted"},
        {"element_score": float("nan")},
        {"gap_score": -1},
        {"pre_retry": "untrusted"},
        {"element_role": "private"},
    ]:
        with pytest.raises(ValueError):
            model_metrics.validate_route([{**row, **edit}], 0.998, semantic=True)


def test_unanchored_second_look_schema(monkeypatch):
    def post(address, request, timeout):
        assert request["messages"][0]["content"][1]["text"] == policy.PROMPT
        schema = request["response_format"]["json_schema"]["schema"]
        assert schema["required"] == ["action", "category"]
        assert len(schema["properties"]["category"]["enum"]) == 10
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"action": "read_one", "category": "detail"}
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(policy, "_post", post)
    assert policy.retry(
        SimpleNamespace(address="test"), compare_inference.request_body(screen())
    ) == ("read_one", "상세")


def test_settings_and_corroborated_menu_can_suppress_but_ordinary_inline_cannot(
    monkeypatch,
):
    def detect(gray, *, audit):
        audit["search"] = PANEL
        return {
            "search": (0.98, PANEL),
            "field": (0.97, FIELD),
            "result": (0.95, RESULT),
            "relation": 0.9,
        }

    monkeypatch.setattr(policy.prior.detector, "detect", detect)
    for role, inside, promote in [
        ("settings", {}, False),
        ("inline", {}, True),
        ("background", {"menu": True}, False),
        ("inline", {"menu": True, "query": True}, True),
    ]:
        monkeypatch.setattr(
            policy.elements,
            "predict",
            lambda *args, role=role, inside=inside: {
                "role": role,
                "score": 0.9,
                "inside": inside,
            },
        )
        first = policy.primary(screen(close=False), vote, ocr=False)
        assert (first["region_kind"] == "search") == promote

import json
import threading

import pytest
from test_verify_pass import original
from test_vl_engine import png

import adaptive_review as auto
import vl_engine as v


def timed_reply(obj, uncertain=()):
    body = json.dumps(obj, ensure_ascii=False)
    tokens = []
    for i, c in enumerate(body):
        weak = any(body[:i].endswith('"' + key + '": "') for key in uncertain)
        tokens.append(
            {
                "bytes": list(c.encode()),
                "logprob": -1 if weak else -0.01,
                "top_logprobs": [{"token": "편", "logprob": -1.2}] if weak else [],
            }
        )
    return {
        "choices": [
            {
                "message": {"content": body},
                "finish_reason": "stop",
                "logprobs": {"content": tokens},
            }
        ],
        "usage": {"prompt_tokens": 200, "completion_tokens": 99},
    }


def context():
    return {
        "regions": [
            {"text": t, "x": x, "y": 0.2, "w": 0.2, "h": 0.03, "confidence": 0.99}
            for t, x in [("안내", 0.1), ("저장", 0.7), ("삭제", 0.45)]
        ]
    }


def draft():
    return {
        **original(),
        "category": "설정",
        "findings": [
            {
                "goal": "새 이름을 저장해 주세요.",
                "evidence": "저장",
                "role": "버튼",
                "related": "삭제",
                "related_role": "버튼",
                "experiment": "동작 구별",
            }
        ],
    }


def second(**kw):
    return timed_reply(
        {
            "category": "편집",
            "purpose": "=",
            "cue": "=",
            "option": {
                "target": "저장",
                "other": "삭제",
                "risk": "작업을 저장할 때 두 버튼의 모양 때문에 삭제를 먼저 누를까요?",
                "change": "삭제를 왼쪽 메뉴로 옮기고 저장은 오른쪽에 둡니다.",
                "goal": "바꾼 이름을 저장해 주세요.",
                "metric": "오선택",
                "design": original()["design"],
                "decision": "수정",
                **kw,
            },
        }
    )


def run(monkeypatch, first, review=None):
    calls = []

    def request(addr, body, cancel):
        calls.append(body)
        return first if len(calls) == 1 else review

    monkeypatch.setattr(v, "_launch", lambda stop: "test")
    monkeypatch.setattr(v, "_release", lambda: None)
    monkeypatch.setattr(v, "_request", request)
    monkeypatch.setattr(v, "_previous_image", None)
    out = v.analyze(png(), "overview", "", threading.Event(), context(), verify="auto")
    v.CheckedReview.model_validate(out["result"])
    return calls, out


def test_confident_skips(monkeypatch):
    calls, out = run(monkeypatch, timed_reply(draft()))
    assert len(calls) == 1 and calls[0]["logprobs"]
    assert not out["result"]["triage"]["reasons"]
    assert "verification" not in out["result"] and out["input_tokens"] == 200


def test_doubtful_category_can_change_and_replace(monkeypatch):
    calls, out = run(monkeypatch, timed_reply(draft(), ["category"]), second())
    r = out["result"]
    assert len(calls) == 2 and not calls[1]["cache_prompt"]
    assert r["category"] == "편집" and r["triage"]["recheck_category"]
    assert r["verification"]["finding"] == "수정"
    assert "여백" in r["verification"]["original_fix"]
    assert r["findings"][0]["fix"] == r["layout"] and "왼쪽 메뉴" in r["layout"]
    assert "첫 선택" in r["findings"][0]["check"]
    assert out["input_tokens"] == 400 and out["output_tokens"] == 198


def test_unknown_wording_cannot_change_confident_label(monkeypatch):
    calls, out = run(monkeypatch, timed_reply(draft(), ["experiment"]), second())
    assert len(calls) == 2
    assert out["result"]["category"] == "설정"
    assert not out["result"]["triage"]["recheck_category"]


@pytest.mark.parametrize(
    "change",
    [
        {"target": "없는 것"},
        {"change": '["저장",22,14,6,3]'},
        {"change": "저장 → 저장"},
        {"metric": "임의의 지표"},
        {"other": "저장"},
        {"change": "저장을 80px 이동"},
        {"risk": "클릭할 수 없는 저장 버튼"},
        {"decision": "보류"},
        {"change": "저장 john@example.com"},
    ],
)
def test_discard_unsupported_revision(monkeypatch, change):
    _, out = run(monkeypatch, timed_reply(draft(), ["category"]), second(**change))
    assert not out["result"]["findings"]
    assert out["result"]["verification"]["finding"] != "수정"


def test_missing_token_scores_do_not_falsely_confirm(monkeypatch):
    response = timed_reply(draft())
    del response["choices"][0]["logprobs"]
    calls, out = run(monkeypatch, response, second(decision="유지"))
    assert len(calls) == 2 and out["result"]["triage"]["reasons"]
    assert out["result"]["verification"]["finding"] == "유지"


def test_weak_roles_can_recover_rejected_candidate(monkeypatch):
    d = draft()
    d["findings"][0]["role"] = "정보"
    calls, out = run(monkeypatch, timed_reply(d), second())
    assert len(calls) == 2 and out["result"]["verification"]["finding"] == "수정"
    assert (
        out["result"]["findings"]
        and "original_fix" not in out["result"]["verification"]
    )


def test_split_bytes_and_alternative_must_be_real_choices():
    text = '{"purpose":"한글", "category":"설정"}'
    data = text.encode()
    tokens = [{"bytes": [b], "token": "", "logprob": -0.2} for b in data]
    pos = data.index("설".encode())
    choice = {"message": {"content": text}, "logprobs": {"content": tokens}}
    token = auto.first_tokens(choice)["category"]
    assert token is tokens[pos]
    token["top_logprobs"] = [{"logprob": -0.4, "token": "하"}]
    assert not auto.weak(token, "설정", v.CATEGORIES, 0.65)
    token["top_logprobs"] = [{"logprob": -0.4, "token": "목"}]
    assert auto.weak(token, "설정", v.CATEGORIES, 0.65)


def test_insufficient_ocr_does_not_fabricate_correction(monkeypatch):
    first = timed_reply(original())
    replies = iter((first, second()))
    monkeypatch.setattr(v, "_launch", lambda stop: "test")
    monkeypatch.setattr(v, "_release", lambda: None)
    monkeypatch.setattr(v, "_request", lambda addr, body, stop: next(replies))
    monkeypatch.setattr(v, "_previous_image", None)
    out = v.analyze(
        png(), "overview", "", threading.Event(), {"regions": []}, verify="auto"
    )
    r = out["result"]
    assert r["verification"]["finding"] == "근거 부족"
    assert r["held_hypothesis"] and not r["findings"]


def test_incomplete_second_never_confirmed(monkeypatch):
    incomplete = second()
    incomplete["choices"][0]["finish_reason"] = "length"
    with pytest.raises(RuntimeError):
        run(monkeypatch, timed_reply(draft(), ["category"]), incomplete)

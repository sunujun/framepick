import json
import threading

import pytest
from test_ai_review import response
from test_vl_engine import png

import verify_pass as checker
import vl_engine as v


def reply(**patch):
    answer = {"category": "설정", "purpose": "=", "cue": "=", "finding": "유지"}
    answer.update(patch)
    return {
        "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(answer)}}
        ],
        "usage": {"prompt_tokens": 111, "completion_tokens": 45},
    }


def original():
    return {
        **response()["result"],
        "category": "도구",
        "cue": "화면 위에 날짜가 있다.",
        "scope": "선택 옵션",
        "purpose": "현재 날짜를 확인한다.",
    }


def test_new_look_is_blind_to_prior_label_and_private_context():
    params = checker.body(
        v, png(), original(), {"note": "PRIVATE_VALUE", "regions": []}
    )
    assert not params["cache_prompt"]
    assert params["messages"][0]["content"][0]["image_url"]["url"].startswith(
        "data:image/png"
    )
    text = params["messages"][0]["content"][1]["text"]
    assert original()["cue"] in text and "PRIVATE_VALUE" not in text
    other = {**original(), "category": "기타"}
    assert params == checker.body(v, png(), other, {})


def test_structured_verdict_corrects_without_mutating_source():
    before = original()
    changed = checker.apply(
        v, before, reply(cue="아래쪽에 설정 버튼이 있다.", finding="근거 부족"), 345, {}
    )
    d = changed["result"]
    assert d["category"] == "설정" and d["purpose"] == before["purpose"]
    assert d["cue"] == "아래쪽에 설정 버튼이 있다." and not d["findings"]
    assert d["verification"]["initial_category"] == "도구"
    assert d["verification"]["original_cue"] == before["cue"]
    assert d["verification"]["elapsed_ms"] == 345
    assert before == original()
    assert changed["input_tokens"] == 111 and changed["output_tokens"] == 45
    assert v.CheckedReview.model_validate(d).verification.finding == "근거 부족"


def test_no_new_unsupported_metrics_no_invented_suggestions():
    d = original()
    d["findings"] = []
    after = checker.apply(
        v, d, reply(cue="응답이 99초 지연된다.", purpose="999개 품목을 고른다."), 10, {}
    )["result"]
    assert after["cue"] == d["cue"] and after["purpose"] == d["purpose"]
    assert after["findings"] == [] and after["verification"]["finding"] == "해당 없음"


def test_bad_verification_does_not_claim_success():
    for invalid in (
        reply(category="비밀"),
        reply(finding="응"),
        reply(purpose=""),
        {},
        reply(cue="x\ny"),
    ):
        with pytest.raises(RuntimeError):
            checker.apply(v, original(), invalid, 10, {})
    invalid = reply()
    invalid["choices"][0]["finish_reason"] = "length"
    with pytest.raises(RuntimeError):
        checker.apply(v, original(), invalid, 10, {})


@pytest.mark.parametrize("cue", [None, "화면 위에 날짜가 있다."])
def test_both_stages_keep_original_and_count_all_tokens(monkeypatch, cue):
    calls = []

    def respond(addr, body, cancel):
        calls.append(body)
        if len(calls) == 1:
            return {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps({**original(), "cue": cue})},
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 55},
            }
        return reply(
            category="로그인",
            purpose="암호를 입력한다.",
            cue="암호 입력란이 상단에 있다.",
            finding="관련성 부족",
        )

    monkeypatch.setattr(v, "_launch", lambda stop: "test")
    monkeypatch.setattr(v, "_request", respond)
    monkeypatch.setattr(v, "_release", lambda: None)
    v.shutdown()
    try:
        out = v.analyze(png(), "overview", "", threading.Event(), {}, verify=True)
        assert len(calls) == 2
        text = calls[1]["messages"][0]["content"][1]["text"]
        draft = json.loads(text.split("대조할 초안\n", 1)[1].split("\n", 1)[0])
        # Replaying a stored first pass must produce the same input sequence.
        fields = list(draft["findings"][0])
        assert fields == sorted(fields)
        assert out["input_tokens"] == 211 and out["output_tokens"] == 100
        assert out["result"]["category"] == "로그인"
        doc = v.CheckedReview.model_validate(out["result"])
        assert doc.findings == []
        assert doc.verification.original_cue == (cue or "")
        assert doc.held_hypothesis == original()["findings"][0]["problem"]
        assert original()["findings"][0]["fix"] not in doc.held_hypothesis
        assert (
            out["result"]["verification"]["original_purpose"] == original()["purpose"]
        )
        assert out["elapsed_ms"] >= out["result"]["verification"]["elapsed_ms"]
    finally:
        v.shutdown()


def test_cancellation_between_steps_never_publishes_half_result(monkeypatch):
    stop = threading.Event()

    def respond(addr, body, cancel):
        stop.set()
        return {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps(original())},
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 55},
        }

    monkeypatch.setattr(v, "_launch", lambda stop: "test")
    monkeypatch.setattr(v, "_request", respond)
    with pytest.raises(RuntimeError, match="취소"):
        v.analyze(png(), "overview", "", stop, {}, verify=True)


def test_verified_job_counts_display_suppression(monkeypatch):
    source = original()
    source["findings"][0]["fix"] = "녹색으로 강조"
    source["findings"][0]["evidence"] = "카드 목록"
    ctx = {
        "regions": [
            {"text": label, "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "confidence": 1.0}
            for label in ("카드 목록", "내 정보")
        ]
    }

    def respond(addr, body, cancel):
        if body["response_format"]["json_schema"]["name"] == "verification":
            return reply(finding="해당 없음")
        return {
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(source)}}
            ],
            "usage": {"prompt_tokens": 80, "completion_tokens": 11},
        }

    monkeypatch.setattr(v, "_launch", lambda cancel: "local")
    monkeypatch.setattr(v, "_request", respond)
    try:
        result = v.analyze(png(), "overview", "", threading.Event(), ctx, verify=True)
        assert not result["result"]["findings"]
        assert result["result"]["filtered"] == 1
    finally:
        v.shutdown()

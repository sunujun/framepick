"""Synthetic layouts, deliberately unrelated to the local library."""

import threading
from types import SimpleNamespace

from test_vl_engine import png

import vl_engine as v
from screen_intent import structure


def hint(rows):
    return structure(rows)[0]


def box(text, x, y):
    return {"text": text, "x": x, "y": y, "w": 0.11, "h": 0.04, "confidence": 0.9}


def test_layout_needs_more_than_a_progress_label_or_a_menu():
    board = [
        box("할 일 6", 0.2, 0.24),
        box("진행 중 1", 0.45, 0.24),
        box("완료 8", 0.7, 0.25),
    ]
    tasks = [
        box("재고 확인", 0.22, 0.4),
        box("택배 준비", 0.45, 0.55),
        box("발송", 0.7, 0.42),
    ]
    assert "칸반" in hint(board + tasks)
    assert not hint(board)
    assert not hint(
        [
            box("프로젝트 보드", 0.1, 0.1),
            box("보드 목록 타임라인", 0.1, 0.2),
            box("완료 65%", 0.3, 0.1),
        ]
    )
    assert not hint(
        [box(t["text"], 0.1, i * 0.12) for i, t in enumerate(board + tasks)]
    )
    assert "일정" in hint(
        [box("오늘", 0, 0), *[box(str(i + 1), i / 10, 0.2) for i in range(7)]]
    )


def test_mode_specific_part_comes_after_the_ocr():
    ctx = {"regions": [box("저장", 0.1, 0.1), box("취소", 0.7, 0.1)]}

    def instruction(mode):
        return v._body(png(), mode, "", ctx)["messages"][0]["content"][1]["text"]

    a, b = map(instruction, ["overview", "usability"])
    assert a != b and "저장" in a
    assert a.split("저장")[0] == b.split("저장")[0]
    assert "‘ ’" not in a


def test_single_slot_cache_only_reuses_identical_pixels(monkeypatch):
    switches = []
    monkeypatch.setattr(v, "_launch", lambda cancel: "local")
    monkeypatch.setattr(v, "_release", lambda: None)
    monkeypatch.setattr(
        v, "_request", lambda addr, b, cancel: switches.append(b["cache_prompt"])
    )
    monkeypatch.setattr(v, "_parse", lambda *a: SimpleNamespace())
    v.shutdown()
    for i in [360, 360, 370, 370, 360]:
        v.analyze(png((i, 620)), "overview", "", threading.Event())
    v.shutdown()
    v.analyze(png(), "usability", "", threading.Event())
    assert switches == [False, True, False, True, False, False]
    v.shutdown()


def test_issue_numbers_are_not_markdown():
    assert not hint([box(s, 0.1, 0.1) for s in ("#1", "#5", "문서")])


def test_filter_duplicated_claims_and_false_metrics():
    from test_ai_review import response

    r = response()["result"]
    base = r["findings"][0]
    base["evidence"] = "지원 내역"
    r["findings"].extend(
        [
            dict(base, area="두 번째"),
            dict(base, evidence="기록 보기", problem="검색 결과가 바로 나타나지 않음"),
        ]
    )
    r["design"]["sections"][0]["items"] = [
        "프로젝트 15개 이상",
        "팀 리더 경험 3회",
        "기존 5개",
    ]
    rows = [box(s, 0.2, 0.4) for s in ("지원 내역", "기록 보기", "기존 5개", "15개월")]
    result = v.ground(v.Review.model_validate(r), {"regions": rows})
    assert len(result["findings"]) == 1
    assert result["design"]["sections"][0]["items"] == ["기존 5개"]
    assert result["filtered"] == 4


def test_no_fabricated_replacement_when_all_findings_fail():
    from test_ai_review import response

    r = response()["result"]
    r["findings"][0]["fix"] = "15개 프로젝트 경험을 기재"
    out = v.ground(v.Review.model_validate(r), {})
    assert out["findings"] == []
    assert out["filtered"] == 1
    v.CheckedReview.model_validate(out)


def test_production_schema_uses_coordinates_and_validates_original_strings():
    import json

    import pytest
    from test_ai_review import response

    rows = [box("담당자 찾기", 0.1, 0.08), box("담당자 변경", 0.8, 0.7)]
    ctx = {"regions": rows}
    req = v._body(png(), "usability", "", ctx)
    finding = req["response_format"]["json_schema"]["schema"]["$defs"]["Finding"]
    assert finding["required"] == [
        "goal",
        "evidence",
        "role",
        "related",
        "related_role",
        "experiment",
    ]
    assert finding["properties"]["evidence"] == finding["properties"]["related"]
    content = response()["result"]
    content["findings"] = [
        {
            "evidence": r["text"],
            "question": r["text"] + " 위치는?",
            "alternative": r["text"] + " 이동",
        }
        for r in rows
    ]

    def parse(mode):
        return v._parse(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(content)},
                    }
                ],
                "usage": {"prompt_tokens": 30, "completion_tokens": 20},
            },
            1200,
            ctx,
            mode,
        )["result"]

    a = parse("overview")
    b = parse("usability")
    assert a["anchored"]
    assert a["findings"][0]["area"] == "왼쪽 상단 · 담당자 찾기"
    assert a["findings"][1]["area"] == "오른쪽 하단 · 담당자 변경"
    assert a["findings"][0]["check"] != b["findings"][0]["check"]
    assert a["findings"][0]["problem"] == "담당자 찾기 위치는?"
    content["findings"] = [
        {
            "evidence": "담당자 찾기",
            "related": "담당자 변경",
            "observation": "찾기와 변경이 서로 다른 줄에 있다.",
            "risk": "담당자를 바꾸려다 찾기를 먼저 누를 수 있다.",
            "change": "두 동작을 같은 줄에 나란히 둔다.",
            "task": "담당자 교체 시 처음 누른 버튼을 비교한다.",
            "decision": "제안",
        }
    ]
    finding = parse("overview")["findings"][0]
    assert finding["check"] == content["findings"][0]["task"]
    assert finding["observation"] == content["findings"][0]["observation"]
    assert finding["related"] == "담당자 변경"
    content["findings"][0]["related"] = "담당자 찾기"
    assert parse("overview")["findings"] == []
    content["findings"][0]["related"] = "담당자 변경"
    content["findings"][0]["decision"] = "보류"
    assert parse("overview")["findings"] == []
    content["findings"][0]["decision"] = "제안"
    content["findings"][0]["observation"] = "응답이 30초 지연된다."
    assert parse("overview")["findings"] == []
    content["findings"][0]["evidence"] = "화면 밖의 문구"
    with pytest.raises(RuntimeError, match="완성"):
        parse("overview")
    case = {
        "goal": "새 담당자 지정하기",
        "evidence": "담당자 변경",
        "related": "담당자 찾기",
        "role": "버튼",
        "related_role": "버튼",
        "experiment": "동작 구별",
    }
    content["findings"] = [case]
    f = parse("overview")["findings"][0]
    assert case["goal"] in f["check"]
    assert "선택지 이름 없이" in f["check"] and "비교 방법" in f["check"]
    assert "담당자 변경" in f["observation"] and "오른쪽 하단" in f["observation"]
    assert "담당자 찾기" in f["observation"] and "왼쪽 상단" in f["observation"]
    for trial in req["response_format"]["json_schema"]["schema"]["$defs"]["Finding"][
        "properties"
    ]["experiment"]["enum"]:
        case["experiment"] = trial
        case["role"] = case["related_role"] = "정보" if trial == "정보 대조" else "버튼"
        fs = parse("overview")["findings"]
        assert len(fs) == (0 if trial == "보류" else 1)
    case["experiment"] = "항목 구별"
    case["related"] = case["evidence"]
    assert parse("overview")["findings"] == []
    content["findings"] = []
    assert parse("overview")["findings"] == []


def test_no_ocr_does_not_make_up_location_or_claim_highlight():
    import json

    from test_ai_review import response

    req = v._body(png(), "overview", "")
    fields = req["response_format"]["json_schema"]["schema"]["$defs"]["Finding"][
        "required"
    ]
    assert "area" in fields and "task" in fields
    r = response()["result"]
    validated = v._anchored_review(json.dumps(r), {}, "overview")
    out = v.ground(validated, {})
    assert "anchored" not in out and out["findings"] == r["findings"]


def test_grounding_catches_unobserved_behavior_on_its_own():
    from test_ai_review import response

    for claim in (
        "검색 결과가 바로 나타나지 않음",
        "미리보기가 동기화되지 않아 수정이 보이지 않는다",
        "실패 수를 표시하지 않음",
    ):
        r = response()["result"]
        r["findings"][0]["problem"] = claim
        assert not v.ground(v.Review.model_validate(r), {})["findings"]


def test_same_dimensions_different_content_cannot_share_image_slot(monkeypatch):
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (360, 620), "teal").save(out, "PNG")
    reuse = []
    monkeypatch.setattr(v, "_launch", lambda cancel: "local")
    monkeypatch.setattr(v, "_release", lambda: None)
    monkeypatch.setattr(
        v, "_request", lambda addr, b, cancel: reuse.append(b["cache_prompt"])
    )
    monkeypatch.setattr(v, "_parse", lambda *a: None)
    v.shutdown()
    try:
        for raw in (png(), out.getvalue(), out.getvalue()):
            v.analyze(raw, "overview", "", threading.Event())
        assert reuse == [False, False, True]
    finally:
        v.shutdown()


def test_trial_rejects_incompatible_roles_without_changing_the_screen_type():
    import json

    from test_ai_review import response

    content = response()["result"]
    ctx = {"regions": [box("유료 전환", 0.2, 0.15), box("현재 요금", 0.3, 0.5)]}
    case = {
        "goal": "유료 플랜 선택하기",
        "evidence": "유료 전환",
        "related": "현재 요금",
        "role": "버튼",
        "related_role": "정보",
        "experiment": "동작 구별",
    }
    content["findings"] = [case]

    def result():
        return v._anchored_review(json.dumps(content), ctx, "overview")

    invalid = result()
    assert invalid.category == content["category"] and not invalid.findings
    case["experiment"] = "조건 확인"
    assert result().findings[0].related == case["related"]
    case["related_role"] = "불확실"
    assert not result().findings

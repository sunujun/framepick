import json

import numpy as np
import pytest
from PIL import Image

import vision


@pytest.fixture
def screenshot(tmp_path):
    def make(name, color):
        path = tmp_path / f"{name}.png"
        Image.new("RGBA", (400, 1000), color).save(path)
        return path

    return make


def _region(text, index):
    return {
        "x": 0.002,
        "y": 0.11 + index * 0.011,
        "w": 0.2,
        "h": 0.01,
        "text": text,
        "confidence": 0.94,
    }


def test_fallback_is_local_and_color_sensitive(monkeypatch, screenshot):
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    white = vision.analyze(screenshot("transparent", (0, 0, 0, 0)))
    dark = vision.analyze(screenshot("dark", "#11191A"))
    assert white["colors"] == ["#FFFFFF"]
    assert white["category"] == "기타"
    assert white["engine"] == "색상·레이아웃"
    assert "세로형" in white["tags"]
    assert white["regions"] == []
    assert dark["theme"] == "다크"
    assert vision.similarity(white["embedding"], white["embedding"]) == 1
    assert vision.similarity(white["embedding"], dark["embedding"]) < 0.3
    assert vision.similarity([], dark["embedding"]) == 0
    assert vision.similarity(np.full(192, np.nan), dark["embedding"]) == 0
    json.dumps(white, allow_nan=False)


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("로그인 이메일 비밀번호 계정찾기", "로그인"),
        ("Dashboard Analytics 실행기록", "대시보드"),
        ("할일 진행중 완료 보드", "목록"),
        ("상품정보 구매하기 장바구니담기", "상세"),
        ("계정관리 알림 언어 보안", "설정"),
        ("캘린더 월요일 화요일", "캘린더"),
        ("편집기 제목 임시저장", "편집"),
        ("보드 목록 #업무기록 ##목표 ##참고", "편집"),
        ("타임라인 목록 보드 12월11일-28일 작업명", "캘린더"),
        ("포트폴리오 개발자 연락처", "랜딩"),
    ],
)
def test_labels(words, expected):
    rows = [_region(word, i) for i, word in enumerate(words.split())]
    assert vision._labels(rows, False, "라이트", "세로형")[0] == expected


def test_measurements_and_personal_feedback(monkeypatch, screenshot):
    regions = [
        _region(word, i)
        for i, word in enumerate(["로그인", "비밀번호", "이메일", "회원가입"])
    ]
    monkeypatch.setattr(vision, "_vision", lambda img: ([0.1] * 768, regions, True))
    result = vision.analyze(screenshot("sign-in", "#000"))
    assert result["category"] == "로그인"
    assert len(result["embedding"]) == 960
    assert "입력 폼" in result["tags"]
    assert result["text"].splitlines() == [r["text"] for r in regions]
    titles = {s["title"] for s in result["suggestions"]}
    assert {
        "가장자리 글자 확인",
        "작은 글자의 가독성",
        "좁은 세로 간격",
        "키보드가 열렸을 때",
    } <= titles
    vec = result["embedding"]
    assert vision.personalize(result, [(vec, "편집"), (vec, "상세")]) == result
    changed = vision.personalize(result, [(vec, "편집")])
    assert changed["personalized"] and changed["category"] == "편집"
    assert result["category"] == "로그인"
    assert "편집 내용 복구" in [s["title"] for s in changed["suggestions"]]
    assert "키보드가 열렸을 때" not in [s["title"] for s in changed["suggestions"]]
    json.dumps(changed, allow_nan=False)


def test_scroll_ocr_maps_boxes_but_keeps_whole_image_print(monkeypatch, tmp_path):
    path = tmp_path / "scroll.png"
    Image.new("RGB", (400, 4000), "white").save(path)
    calls = []

    def fake(image):
        calls.append(image.size)
        if len(calls) == 1:
            return [1.0, 0.0], [_region("목욕", 1)], True

        # Four 400x1000 leaves with a 35px overlap at each end. Include a
        # second copy of a word in the previous leaf's lower bleed.
        def box(page, top, word):
            return {
                **_region(word, 0),
                "x": (432 * page + 40) / image.width,
                "y": (35 + top) / image.height,
                "w": 120 / image.width,
                "h": 20 / image.height,
            }

        return (
            [0.0, 1.0],
            [
                box(0, 100, "프로젝트 목록"),
                box(0, 1005, "작업 검색"),
                box(1, 5, "작업 검색"),
                box(3, 900, "마지막 행"),
            ],
            True,
        )

    monkeypatch.setattr(vision, "_vision", fake)
    report = vision.analyze(path)
    assert report["embedding"][-2:] == [1.0, 0.0]
    assert report["text"].splitlines() == ["프로젝트 목록", "작업 검색", "마지막 행"]
    assert report["category"] == "목록"
    last = report["regions"][-1]
    assert (last["x"], last["y"], last["w"], last["h"]) == pytest.approx(
        (0.1, 0.975, 0.3, 0.005)
    )
    assert len(calls) == 2 and max(calls[1]) <= 2600


def test_account_settings_are_not_a_sign_in_form():
    labels = [
        "Settings",
        "Apple Account",
        "Notifications",
        "Security",
        "Language",
        "Password",
        "Sign In & Security",
        "Dark Mode",
    ]
    rows = [_region(t, i) for i, t in enumerate(labels)]
    rows[0]["h"] = 0.06
    category, tags, _ = vision._labels(rows, False, "다크", "세로형")
    assert category == "설정" and "입력 폼" not in tags
    assert (
        "카드"
        not in vision._labels([_region("Dashboard", 0)], False, "다크", "가로형")[1]
    )


def test_blank_dark_capture_does_not_infer_text_visibility(monkeypatch, screenshot):
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    report = vision.analyze(screenshot("empty", "black"))
    assert report["category"] == "기타" and report["theme"] == "다크"
    assert [s["title"] for s in report["suggestions"]] == ["화면 범위 확인"]

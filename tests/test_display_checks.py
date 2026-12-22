import copy

from review_checks import check_display


def result(fix):
    return {
        "anchored": True,
        "category": "목록",
        "flow": "화면 → 목록",
        "findings": [
            {
                "area": "본문",
                "evidence": "샘플 제목",
                "problem": "제목 주변에 분류가 보이나요?",
                "fix": fix,
                "check": "제목을 찾는다",
            }
        ],
        "design": {
            "sections": [
                {"kind": "tabs", "title": "보기", "items": ["검토중", "완료", "옹류"]}
            ]
        },
    }


def context(*lines):
    return {
        "regions": [
            {"text": s, "x": (i % 4) * 0.22, "y": 0.12 + (i // 4) * 0.02}
            for i, s in enumerate(lines)
        ]
    }


def test_existing_and_unrelated_labels():
    x = result("‘영업’ 태그를 붙여서 구분")
    original = copy.deepcopy(x)
    out = check_display(x, context("영업", "보기", "담당자", "내용", "샘플 제목"))
    assert out["findings"] == [] and out["filtered"] == 1
    assert x == original
    assert check_display(x, context("고객", "샘플 제목"))["findings"]
    assert check_display(x, context("영업", "고객", "더미", "샘플 제목"))["findings"]


def test_counter_and_color_suggestions_not_repeated():
    x = result("오류 개수를 별도 카운터로 표시")
    assert not check_display(x, context("오류 7건"))["findings"]
    assert check_display(x, context("오류"))["findings"]
    assert not check_display(result("녹색으로 강조"), context())["findings"]


def test_board_uses_visible_statuses():
    x = result("두 줄로 배치")
    y = check_display(x, context("할 일 1", "진행 중 2", "검토 중 1", "완료 3"))
    assert y["design"]["sections"][0]["items"] == [
        "할 일",
        "진행 중",
        "검토 중",
        "완료",
    ]
    assert x["design"]["sections"][0]["items"][-1] == "옹류"


def test_unchanged_for_old_reviews():
    x = result("빨간색으로 강조")
    x.pop("anchored")
    assert check_display(x, context()) == x


def test_copy_only_reconciled_for_unique_near_match_no_numbers():
    x = result("같은 줄에 배치")
    section = x["design"]["sections"][0]
    section["kind"] = "list"
    section["items"] = ["파일로 업로두 하기", "신규 80개", "작업 담당자 권한 확인"]
    src = context(
        "✓ 파일로 업로드 하기",
        "신규 81개",
        "작업 담당자 권한 승인",
        "작업 담당자 권한 확정",
    )
    y = check_display(x, src)
    assert y["design"]["sections"][0]["items"] == [
        "파일로 업로드 하기",
        "신규 80개",
        "작업 담당자 권한 확인",
    ]
    assert y["matched_copy"] == 1


def test_expandable_rows_require_matching_titles_and_upper_body():
    from review_checks import layout_hint

    def row(t, x, y):
        return {"text": t, "x": x, "y": y}

    body = [
        row(t, 0.22, i * 0.05)
        for i, t in enumerate(
            ("프로젝트", "주문 흐름", "사용 방법", "테스트 결과", "분석 내용")
        )
    ]
    plus = [row("+", 0.9, 0.4), row("+", 0.9, 0.62)]
    titles = [row("사용 설명", 0.22, 0.4), row("배송 관리", 0.22, 0.62)]
    assert not layout_hint(body + plus)
    assert not layout_hint(titles + plus)
    assert not layout_hint(body + titles + plus[:1])
    assert "목록" in layout_hint(body + titles + plus)


def test_generic_category_chain_is_not_ui_navigation():
    x = result("같은 줄로 정렬")
    x["flow"] = "로그인 → 대시보드 → 설정"
    assert "경로" in check_display(x, context("메뉴"))["flow"]
    assert check_display(x, context("로그인", "대시보드", "설정"))["flow"] == x["flow"]


def test_existing_action_label_is_not_itself_a_request_to_add_a_badge():
    x = result("‘추가’와 ‘취소’ 사이 여백을 넓힙니다.")
    x["findings"][0]["evidence"] = "추가"
    assert check_display(x, context("추가", "취소"))["findings"]
    x["findings"][0]["fix"] = "‘추가’ 배지를 추가합니다."
    assert not check_display(x, context("추가", "취소"))["findings"]

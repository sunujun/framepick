"""Counterexamples for structural signals (not screenshots or benchmark labels)."""

from test_vl_engine import png
from test_vl_quality import box

import vl_engine as v
from screen_intent import structure
from vision import CATEGORIES


def test_repeated_identity_needs_two_regions_and_a_record():
    rows = [
        box("예약 #351", 0.22, 0.14),
        box("#351", 0.85, 0.21),
        box("좌석", 0.62, 0.34),
        box("D13", 0.85, 0.34),
        box("수령 방법", 0.62, 0.48),
        box("현장", 0.85, 0.48),
    ]
    assert "상세" in structure(rows)[1]
    assert "상세" not in structure(rows[2:])[1]
    assert "상세" not in structure(rows[:2])[1]
    assert (
        "상세"
        not in structure(
            [box("배송 #123", 0.2, 0.2), box("#123", 0.2, 0.4)] + rows[2:]
        )[1]
    )


def test_action_needs_a_control_group_not_a_marketing_sentence():
    how = [box("아래에서 배송 단계를 변경하세요", 0.4, 0.15)]
    controls = [
        box(label, 0.2 + i * 0.17, 0.7)
        for i, label in enumerate(["보류", "포장", "완료"])
    ]
    assert "편집" in structure(how + controls)[1]
    assert "편집" not in structure(how)[1]
    assert "편집" not in structure(controls)[1]
    assert (
        "편집"
        not in structure([box("색상을 바꿀 수 있는 도구입니다", 0.1, 0.1), *controls])[
            1
        ]
    )


def test_all_types_available_for_all_scenes_and_modes():
    row = [box(str(i + 1), i / 10, 0.5) for i in range(7)]
    for ctx in [
        {},
        {"regions": [*row, box("일정", 0, 0)]},
        {"layout_hint": "여러 항목이 있음"},
    ]:
        for mode in ("overview", "usability"):
            data = v._body(png(), mode, "", ctx)
            schema = data["response_format"]["json_schema"]["schema"]
            assert set(schema["properties"]["category"]["enum"]) == set(CATEGORIES)
            assert schema["required"].index("purpose") < schema["required"].index(
                "category"
            )


def test_axis_is_not_just_a_group_of_numbers():
    values = [box(str(x), n * 0.12, 0.35) for n, x in enumerate((2, 10, 2, 14, 7, 5))]
    assert not structure(values + [box("오늘", 0.4, 0.1)])[1]


def test_multiple_cards_competing_with_an_auth_form_keep_primary_label():
    from test_ai_review import response

    board = [
        box(s, x, 0.2)
        for s, x in zip(["To do 4", "In progress 1", "Done 8"], (0.1, 0.38, 0.73))
    ]
    rows = board + [box("Ticket", 0.1, 0.4), box("Draft", 0.44, 0.44)]
    assert "목록" in structure(rows)[1]
    output = v.ground(
        v.Review.model_validate(response("로그인")["result"]), {"regions": rows}
    )
    assert output["category"] == "로그인"


def test_short_menus_do_not_override_browsing():
    labels = [
        box("상품을 선택하세요", 0.3, 0.1),
        *[box(s, 0.1 + 0.25 * i, 0.4) for i, s in enumerate(["신발", "시계", "가방"])],
    ]
    assert "편집" not in structure(labels)[1]


def test_ocr_budget_does_not_starve_small_text_below_fold():
    rows = [dict(box(f"헤더 항목 {i}", 0.15, 0.14), h=0.09) for i in range(55)]
    rows.append(box("마지막 입력", 0.7, 0.93))
    anchors = v.anchors({"regions": rows})
    assert len(anchors) == 40 and "마지막 입력" in {a[0] for a in anchors}


def test_conflict_retains_original_for_review():
    from test_ai_review import response

    rows = [
        box("아래에서 배송 단계를 변경하세요", 0.4, 0.15),
        *[
            box(label, 0.2 + i * 0.17, 0.7)
            for i, label in enumerate(["보류", "포장", "완료"])
        ],
    ]
    out = v.ground(
        v.Review.model_validate(response("상세")["result"]), {"regions": rows}
    )
    assert (
        out["model_category"] == "상세" and out["category"] == "편집" and out["basis"]
    )


def test_editor_has_controls_not_just_terms_in_a_document():
    palette = [
        box("Font", 0.82, 0.3),
        box("Text size", 0.83, 0.45),
        box("Color", 0.84, 0.62),
    ]
    assert "편집" in structure([box("Save draft", 0.7, 0.04), *palette])[1]
    assert not structure(palette)[1]
    assert not structure(
        [box("Save draft", 0.7, 0.04), box("Font and Color", 0.25, 0.5)]
    )[1]


def test_dismiss_and_change_must_be_in_same_toolbar():
    title = box("주소 수정", 0.4, 0.05)
    cancel = box("취소", 0.06, 0.05)
    assert (
        "편집"
        in structure([title, cancel, box("도로명", 0.1, 0.32), box("건물", 0.1, 0.52)])[
            1
        ]
    )
    assert "편집" not in structure([title, box("취소", 0.06, 0.7)])[1]


def test_search_above_repeated_distinct_rows():
    ids = [box(f"AC-{n}", 0.2, 0.25 + n * 0.12) for n in range(5)]
    fields = [box(f"작가 {n}", 0.5, 0.25 + n * 0.12) for n in range(5)]
    assert "목록" in structure([box("검색", 0.2, 0.1), *ids, *fields])[1]
    assert not structure([*ids, *fields])[1]
    same = [dict(item, text="AC-1") for item in ids]
    assert not structure([box("검색", 0.2, 0.1), *same, *fields])[1]


def test_numeric_grid_alone_is_not_a_calculator():
    keys = [
        box(str(i + 1), 0.2 + 0.25 * (i % 3), 0.48 + 0.12 * (i // 3)) for i in range(9)
    ]
    assert not structure(keys)[1]
    measurements = [box("0.125", 0.6, 0.1), box("64.102", 0.7, 0.22)]
    assert "기타" in structure(keys + measurements)[1]
    assert (
        "기타" not in structure(keys + measurements + [box("Enter PIN", 0.1, 0.2)])[1]
    )


def test_shortcut_phrases_do_not_lock_a_screen_type():
    rows = [
        box(t, 0.1, 0.25)
        for t in [
            "성능 비교",
            "기능 테스트",
            "전송량",
            "실행 정보",
            "실패",
            "Error",
            "작업 상세",
            "작업 목록",
        ]
    ]
    assert not structure(rows)[1]


def test_horizontal_editor_strip_survives_joined_ocr():
    from test_ai_review import response

    header = [box("✓ 임시 저장됨", 0.58, 0.04), box("게시하기", 0.86, 0.04)]
    body = [box("작업 일지", 0.1, 0.38), box("회고를 남깁니다", 0.1, 0.46)]
    strip = [dict(box("≡  본문 v | B I ~ | + 삽입", 0.2, 0.11), w=0.55)]
    rows = header + strip + body
    assert structure(rows)[1] == ("편집",)
    r = v.ground(v.Review.model_validate(response("상세")["result"]), {"regions": rows})
    assert (r["model_category"], r["category"]) == ("상세", "편집")
    for group in [
        header,
        strip,
        header + [box("본문에 이미지를 삽입할 수 있습니다", 0.2, 0.12)],
    ]:
        assert not structure(group + body)[1]


def test_formatting_needs_aligned_controls_above_content_and_active_write_state():
    header = [box("Saved", 0.47, 0.05), box("Publish", 0.8, 0.05)]
    strip = [
        box("Heading", 0.06, 0.14),
        box("Bold", 0.24, 0.14),
        box("Insert", 0.42, 0.14),
    ]
    body = [box("Field notes", 0.2, 0.41), box("Annual report", 0.2, 0.56)]
    assert structure(header + strip + body)[1] == ("편집",)
    for rows in [
        header + strip,
        header + body,
        strip + body,
        [box("Read only", 0.07, 0.05)] + header + strip + body,
        header + strip + [box("읽기 전용", 0.07, 0.21)] + body,
        header + strip + [box("View-only", 0.07, 0.1)] + body,
        [box("Saved", 0.2, 0.82), header[1]] + strip + body,
        [box("Save", 0.47, 0.05), box("Share", 0.8, 0.05)] + strip + body,
        header + [dict(r, y=0.8) for r in strip] + body,
    ]:
        assert not structure(rows)[1]


def test_article_tabs_and_saved_bookmark_are_not_authoring():
    tabs = [box("본문", 0.1, 0.14), box("댓글", 0.36, 0.14), box("목록", 0.62, 0.14)]
    body = [box("건축의 미래", 0.1, 0.4), box("기획 연재", 0.1, 0.6)]
    for label in ("공유하기", "게시글"):
        assert not structure(
            [box("저장됨", 0.6, 0.06), box(label, 0.8, 0.06), *tabs, *body]
        )[1]
    assert not structure(
        [
            box("Read only", 0.1, 0.21),
            box("Save draft", 0.5, 0.06),
            box("Font", 0.8, 0.3),
            box("Size", 0.8, 0.45),
            box("Color", 0.8, 0.5),
            *body,
        ]
    )[1]


def test_login_form_uses_aligned_credentials_and_later_action():
    fields = [box("이메일", 0.32, 0.28), box("비밀번호", 0.32, 0.43)]
    action = box("로그인", 0.42, 0.57)
    for rows in (
        fields + [action],
        [
            box("Username", 0.15, 0.11),
            box("Password", 0.16, 0.32),
            box("Sign in", 0.27, 0.52),
        ],
    ):
        assert structure(rows)[1] == ("로그인",)
    assert not structure([box("로그인", 0.88, 0.04), *fields])[1]
    assert not structure([box("비밀번호를 변경합니다", 0.35, 0.3), action])[1]
    assert not structure(
        [box("Email", 0.12, 0.21), box("Password", 0.72, 0.31), box("Next", 0.44, 0.71)]
    )[1]


def test_verification_requires_code_prompt_and_sign_in_or_verification_action():
    prompt = box("문자로 받은 인증번호를 입력해 주세요", 0.06, 0.18)
    controls = [box("인증 후 로그인", 0.39, 0.65), box("인증번호 재전송", 0.34, 0.72)]
    assert structure([prompt, *controls])[1] == ("로그인",)
    for rows in [
        [prompt],
        controls,
        [box("인증번호 사용", 0.12, 0.3), box("저장", 0.48, 0.62)],
        [box("Enter the discount code", 0.12, 0.3), box("Apply", 0.3, 0.55)],
        [box("Sign in", 0.7, 0.02), box("Enter your verification code", 0.2, 0.66)],
    ]:
        assert not structure(rows)[1]


def test_elapsed_time_control_needs_dominant_timer_and_paired_transport_buttons():
    time = dict(box("12:47", 0.34, 0.4), h=0.12, w=0.32)
    controls = [box("Pause", 0.32, 0.75), box("Reset", 0.6, 0.75)]
    assert structure([time, *controls])[1] == ("기타",)
    assert not structure([time, controls[0]])[1]
    assert not structure([dict(time, h=0.018, y=0.02), *controls])[1]
    assert not structure([time, controls[0], dict(controls[1], y=0.25)])[1]
    assert not structure([time, box("Controls", 0.1, 0.4), box("Dismiss", 0.65, 0.8)])[
        1
    ]


def test_bulk_selection_requires_a_real_table_and_no_active_edit_controls():
    from screen_intent import classify

    header = [box("4 selected", 0.1, 0.2), box("Download", 0.38, 0.2)]
    table = [
        box(f"{label} {i}", x, 0.32 + i * 0.1)
        for i in range(4)
        for x, label in zip((0.1, 0.4, 0.7), ("Artist", "Genre", "Plays"))
    ]

    def resolve(rows):
        result = {"category": "편집"}
        classify(result, {"regions": rows})
        return result

    answer = resolve(header + table)
    assert answer["category"] == "목록" and answer["model_category"] == "편집"
    for rows in [
        header,
        table,
        header + table[:6],
        header + table[::3],
        header + [box("Save changes", 0.77, 0.2)] + table,
        [box("3 items selected", 0.1, 0.2)] + table,
        [box("3 selected albums", 0.1, 0.2), header[1]] + table,
        header + [dict(cell, text="같은 값") for cell in table],
    ]:
        assert resolve(rows)["category"] == "편집"


def test_preferences_require_both_explicit_intent_and_repeated_choices():
    from screen_intent import classify

    rows = [
        box("허용 범위", 0.1, 0.3),
        box("친구만 〉", 0.72, 0.3),
        box("기본 언어", 0.1, 0.5),
        box("한국어 >", 0.72, 0.5),
    ]

    def result(purpose, data):
        r = {"category": "편집", "purpose": purpose}
        classify(r, {"regions": data})
        return r

    assert result("계정 설정을 변경한다", rows)["category"] == "설정"
    assert result("계정 설정을 변경한다", rows[:2])["category"] == "편집"
    assert result("기본 배송지를 설정한다", rows)["category"] == "편집"
    assert result("설정을 설명하는 문서를 작성한다", rows)["category"] == "편집"
    assert (
        result("표시 설정을 조정한다", [dict(r, y=0.3) for r in rows])["category"]
        == "편집"
    )


def test_sign_in_needs_active_intent_and_multiple_independent_access_elements():
    from screen_intent import classify

    def run(goal, rows):
        r = {"purpose": goal, "category": "랜딩"}
        classify(r, {"regions": rows})
        return r["category"]

    methods = [
        box("Log in to continue", 0.2, 0.28),
        box("Log in with your account", 0.3, 0.48),
        box("Sign in via email", 0.23, 0.6),
    ]
    assert run("계정에 로그인한다", methods) == "로그인"
    assert run("서비스 요금제를 확인한다", methods) == "랜딩"
    assert run("로그인 통계를 확인한다", methods) == "랜딩"
    assert run("계정에 로그인한다", methods[:1]) == "랜딩"
    assert (
        run(
            "계정에 로그인한다", [box("로그인", 0.75, 0.04), box("시작하기", 0.4, 0.31)]
        )
        == "랜딩"
    )


def test_group_preferences_need_an_explicit_task_and_heading():
    from screen_intent import classify

    def handle(text, goal):
        r = {"purpose": goal, "category": "편집"}
        classify(
            r,
            {
                "regions": [
                    dict(box(text, 0.1, 0.13), h=0.07),
                    box("알림", 0.1, 0.41),
                    box("언어", 0.1, 0.56),
                ]
            },
        )
        return r["category"]

    assert handle("Display settings", "화면 설정을 변경한다") == "설정"
    assert handle("기기 환경 설정", "프로필 정보를 수정한다") == "편집"
    assert handle("기사 쓰기", "기기 설정을 변경하는 글을 작성한다") == "편집"


def test_live_readout_requires_supported_action_not_a_statistic():
    from screen_intent import classify

    def handle(headline, control, purpose):
        r = {"purpose": purpose, "category": "상세"}
        classify(
            r,
            {
                "regions": [
                    dict(box(headline, 0.33, 0.39), h=0.10, w=0.30),
                    box(control, 0.41, 0.69),
                    box("Menu", 0.1, 0.1),
                ]
            },
        )
        return r["category"]

    assert handle("15:31.2", "측정 중", "측정 중인 기록을 중지한다") == "기타"
    assert handle("14.3", "Stop monitoring", "값을 측정한다") == "기타"
    assert handle("06:31", "더 보기", "기록을 확인한다") == "상세"
    assert handle("09:30", "진행 중", "전체 현황을 비교한다") == "상세"
    assert handle("공연 정보", "Stop monitoring", "현황을 확인한다") == "상세"

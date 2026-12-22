"""Small OCR contracts only. Evaluation uses real product screenshots separately."""

import pytest
from test_vl_quality import box

from screen_intent import classify


def prediction(category, purpose, rows):
    result = {"category": category, "purpose": purpose}
    classify(result, {"regions": rows})
    return result


@pytest.mark.parametrize(
    "fields",
    [
        ["인증 수단 관리", "보안 키", "사용 중", "+ 보안 키 추가", "삭제"],
        [
            "Two-factor authentication",
            "Security keys",
            "Enabled",
            "Add security key",
            "Remove",
        ],
        [
            "Sign-in options",
            "Passkeys",
            "Last used yesterday",
            "Add a passkey",
            "Rename",
        ],
    ],
)
def test_account_management_is_not_browsing_registered_items(fields):
    rows = [box(t, 0.1, 0.12 + i * 0.16) for i, t in enumerate(fields)]
    for cat in ["목록", "상세", "편집", "로그인"]:
        r = prediction(cat, "계정 인증 방법을 관리한다", rows)
        assert r["category"] == "설정" and r["model_category"] == cat and r["basis"]


@pytest.mark.parametrize(
    "purpose,labels,cat",
    [
        (
            "계정에 로그인한다",
            [
                "Choose a sign-in method",
                "Use a passkey",
                "Security key",
                "Try another way",
            ],
            "로그인",
        ),
        (
            "저장한 비밀번호를 검색한다",
            ["Passkeys", "Bank", "Personal", "Rename", "Delete"],
            "목록",
        ),
        ("인증 방법을 관리한다", ["인증 방법 관리", "검색", "결과", "패스키"], "목록"),
        (
            "인증 방법의 설정 절차를 읽는다",
            ["보안 키 추가 방법", "계정 설정", "보안 키 추가", "사용 중", "삭제"],
            "상세",
        ),
        (
            "로그인 기록을 비교한다",
            ["보안 설정", "2단계 인증", "사용 중", "삭제", "로그인 기록"],
            "대시보드",
        ),
        (
            "로그인한다",
            [
                "Security settings",
                "Passkey",
                "Enabled",
                "Add a passkey",
                "Email",
                "Password",
                "Sign in",
            ],
            "로그인",
        ),
    ],
)
def test_account_counterexamples(purpose, labels, cat):
    r = prediction(
        cat, purpose, [box(t, 0.24, 0.08 + i * 0.12) for i, t in enumerate(labels)]
    )
    assert r["category"] == cat and "model_category" not in r


@pytest.mark.parametrize(
    "status,control,value,unit",
    [
        ("● 마이크 입력 중", "Ⅱ 측정 일시 정지", "G♯3", "207.65 Hz"),
        ("Receiving signal", "⏸ Pause measurement", "-24.2", "dB"),
        ("소리 감지 중", "| 녹음 중지", "C₄", "261 Hz"),
    ],
)
def test_measurement_session_needs_a_reading_and_controls(status, control, value, unit):
    meter = dict(box(value, 0.28, 0.36), w=0.42, h=0.105)
    rows = [
        box(status, 0.33, 0.15),
        meter,
        box(unit, 0.42, 0.53),
        box(control, 0.36, 0.91),
    ]
    result = prediction("상세", "소리를 측정하고 조절한다", rows)
    assert result["category"] == "기타" and result["model_category"] == "상세"
    assert (
        prediction("상세", "저장한 측정 기록을 읽는다", rows[1:3])["category"] == "상세"
    )


def test_tuning_start_needs_explicit_action_or_pitch_evidence():
    rows = [
        box("Tuner", 0.25, 0.22),
        box("Start tuning", 0.25, 0.35),
        box("How to tune", 0.25, 0.74),
    ]
    assert prediction("상세", "음높이를 측정한다", rows)["category"] == "기타"
    assert (
        prediction("상세", "조율 방법을 읽는다", rows[:1] + rows[-1:])["category"]
        == "상세"
    )
    notes = [
        box(name, 0.1 + i * 0.135, 0.53)
        for i, name in enumerate(["E2", "A2", "D3", "G3", "B3", "E4"])
    ]
    assert prediction("상세", "음계를 조정한다", notes)["category"] == "상세"


def test_stopwatch_before_start_still_needs_paired_session_controls():
    time = dict(box("00:00:00.0.0", 0.03, 0.45), w=0.65, h=0.13)
    controls = [
        box("Start", 0.05, 0.75),
        box("Split", 0.23, 0.75),
        box("Reset", 0.43, 0.75),
    ]
    assert (
        prediction("편집", "시간 측정을 시작한다", [time, *controls])["category"]
        == "기타"
    )
    assert (
        prediction("편집", "시작 시간을 지정한다", [time, controls[0]])["category"]
        == "편집"
    )


def result_for(category, purpose, labels):
    return prediction(
        category, purpose, [box(t, 0.13, 0.12 + i * 0.1) for i, t in enumerate(labels)]
    )


@pytest.mark.parametrize(
    "labels",
    [
        [
            "Choose your second factor",
            "Authenticator app",
            "Use a backup code",
            "Cancel sign in",
        ],
        [
            "Select the device containing your",
            "passkey",
            "USB security key",
            "Use a different phone",
            "Cancel",
        ],
        ["인증 수단을 선택하세요", "보안 키", "인증 앱", "로그인 취소"],
    ],
)
def test_one_time_challenge_not_a_saved_preference(labels):
    for category in ("설정", "목록"):
        r = result_for(category, "인증 방법을 설정한다", labels)
        assert r["category"] == "로그인" and r["model_category"] == category


@pytest.mark.parametrize(
    "labels,original",
    [
        (
            [
                "Choose a device to save your passkey",
                "NFC security key",
                "USB security key",
                "Cancel",
            ],
            "설정",
        ),
        (
            [
                "Select a preferred sign-in method",
                "Security key",
                "Authenticator app",
                "Save",
                "Cancel",
            ],
            "설정",
        ),
        (["Devices", "Last active", "Android", "Remove device"], "목록"),
        (["연결된 기기", "최근 활동", "검색", "장치 이름"], "목록"),
        (["Select a device", "Passkeys", "Security keys", "Delete", "Cancel"], "설정"),
    ],
)
def test_do_not_override_enrollment_or_inventory(labels, original):
    assert result_for(original, "장치를 관리한다", labels)["category"] == original


@pytest.mark.parametrize(
    "labels",
    [
        ["Linked devices", "Last active", "Android", "Revoke access"],
        ["연결된 기기", "최근 활동", "기기 이름", "앱 비밀번호 생성"],
    ],
)
def test_linked_device_access_controls(labels):
    assert result_for("상세", "연결 장치를 관리한다", labels)["category"] == "설정"


def test_tuner_supports_vertical_notes_and_ocr_missing_the_note():
    scale = ["Chromatic tuner", "B♭₃", "A3", "−9 cents", "G#3", "A4", "442 Hz"]
    assert result_for("설정", "기본 설정을 확인한다", scale)["category"] == "기타"
    frequency = [
        box("Tuner", 0.1, 0.04),
        box("+6.5¢", 0.55, 0.35),
        box("220 Hz", 0.1, 0.5),
        box("220.8 Hz", 0.6, 0.5),
    ]
    assert prediction("대시보드", "주파수를 측정한다", frequency)["category"] == "기타"
    assert (
        prediction("대시보드", "주파수를 비교한다", frequency)["category"] == "대시보드"
    )
    for labels in (
        ["Tuner", "Reference", "A4", "440 Hz", "Tolerance", "±5 cents"],
        ["Tuner", "Theme", "A4", "B3", "G#3", "Theme settings", "440 Hz"],
        ["Tuner", "A3", "C4", "B4", "-5 cents", "Save tuning"],
    ):
        assert result_for("설정", "설정을 확인한다", labels)["category"] == "설정"


@pytest.mark.parametrize(
    "note,reading,guide",
    [
        ("F♯₃", "186,6 Hz", "Too high"),
        ("Bb2", "118.4hz", "음이 높아요"),
        ("E5", "658 Hz", "In tune"),
        ("D₃", "146.0 Hz", "튜닝 올리기"),
    ],
)
def test_relative_pitch_feedback_forms_a_local_readout(note, reading, guide):
    for y in (0.17, 0.58):
        rows = [
            box(guide, 0.39, y + 0.10),
            box(note, 0.40, y),
            box(reading, 0.38, y + 0.05),
        ]
        result = prediction("상세", "소리를 확인한다", rows)
        assert result["category"] == "기타" and result["model_category"] == "상세"
        assert result["basis"]


def test_joined_pitch_instruction_and_hz_need_noisy_ocr_fallback():
    fields = ["−11", "Tune down · 331.8 Hz"]
    assert result_for("설정", "악기를 조정한다", fields)["category"] == "기타"
    assert (
        result_for("설정", "배경음 설정을 확인한다", fields[1:])["category"] == "설정"
    )


@pytest.mark.parametrize(
    "purpose,rows",
    [
        (
            "과거 기록을 확인한다",
            [box("G2", 0.2, 0.35), box("98 Hz", 0.2, 0.40), box("Too low", 0.2, 0.45)],
        ),
        (
            "음을 확인한다",
            [box("G2", 0.2, 0.35), box("98 Hz", 0.2, 0.40), box("Too high", 0.2, 0.84)],
        ),
        (
            "음을 확인한다",
            [
                box("G2", 0.2, 0.35),
                box("98 Hz", 0.2, 0.40),
                box("Too high", 0.75, 0.45),
            ],
        ),
        (
            "음원을 확인한다",
            [
                box("G2", 0.2, 0.35),
                box("98 Hz", 0.2, 0.40),
                box("If pitch is too low, try again", 0.2, 0.45),
            ],
        ),
        (
            "기준을 설정한다",
            [
                box("F4", 0.2, 0.35),
                box("348 Hz", 0.2, 0.40),
                box("Too low", 0.2, 0.45),
                box("Save", 0.2, 0.91),
            ],
        ),
        (
            "소리를 확인한다",
            [box("Too high", 0.3, 0.35), box("48 Hz", 0.3, 0.40), box("-2", 0.3, 0.43)],
        ),
    ],
)
def test_pitch_readout_rejects_reports_unrelated_words_and_settings(purpose, rows):
    assert prediction("상세", purpose, rows)["category"] == "상세"


def entry(action, metadata, x=0.11, y=0.10):
    return [
        dict(box("Paper clock", x, y), h=0.054),
        dict(box("Blue Studio", x, y + 0.07), h=0.024),
        box(metadata, x + 0.05, y + 0.10),
        box(action, x + 0.45, y + 0.02),
    ]


@pytest.mark.parametrize(
    "action,metadata",
    [
        ("Get", "★ 4.8 (3.2K)"),
        ("설치", "리뷰 86개"),
        ("Install", "☷ (93)"),
        ("Update", "4.6 stars"),
    ],
)
def test_primary_catalog_header(action, metadata):
    fields = entry(action, metadata, y=0.21)
    for category in ("랜딩", "목록"):
        r = prediction(category, "앱의 설치를 유도한다", list(reversed(fields)))
        assert (
            r["category"] == "상세" and r["model_category"] == category and r["basis"]
        )


def test_product_header_layout_can_stack_the_action():
    rows = entry("설치", "평가 275개")
    rows[-1].update(x=0.1, y=0.31, w=0.74)
    assert prediction("랜딩", "앱을 설치한다", rows)["category"] == "상세"


def test_product_identity_is_not_just_an_install_link():
    good = entry("Install", "(99)")
    for rows, category in [
        (entry("Download", "Free trial"), "랜딩"),
        (entry("Sign up", "(12)"), "랜딩"),
        (good + entry("Install", "(22)", y=0.45), "목록"),
        (good[:2] + [good[3], box("Reviews (320)", 0.72, 0.82)], "랜딩"),
        (good[1:], "랜딩"),
        (good, "로그인"),
        (good, "설정"),
        (entry("Install", "(2025)"), "랜딩"),
    ]:
        assert (
            prediction(category, "설치 방법을 확인한다", rows)["category"] == category
        )


@pytest.mark.parametrize(
    "labels",
    [
        [
            "Two-step verification",
            "Touch the security key linked to your account",
            "Verify",
        ],
        ["보안 키 인증", "기존에 등록된 보안 키를 연결하세요", "인증하기"],
        ["Security key", "Connect your registered security key", "Sign in"],
    ],
)
def test_presenting_existing_hardware_key_is_a_challenge(labels):
    r = result_for("설정", "두 단계 인증을 설정한다", labels)
    assert r["category"] == "로그인" and r["model_category"] == "설정"


@pytest.mark.parametrize(
    "labels",
    [
        ["Security key", "Insert your security key", "Next"],
        ["Add a security key", "Connect your new security key", "Verify"],
        ["Register a security key", "Touch your linked security key", "Verify"],
        ["보안 키 등록", "등록된 보안 키를 연결하세요", "인증하기"],
        ["Security key", "Touch your linked security key", "Read how to verify"],
    ],
)
def test_challenge_requires_existing_key_and_dedicated_submit(labels):
    assert result_for("설정", "보안 키를 등록한다", labels)["category"] == "설정"


def test_unrelated_info_does_not_form_an_instruction():
    mixed = ["Security key", "Linked accounts", "Tap to change your email", "Verify"]
    assert result_for("설정", "계정을 설정한다", mixed)["category"] == "설정"
    saved = ["Add security key", "Touch your linked security key", "Verify"]
    assert result_for("설정", "인증 방법을 등록한다", saved)["category"] == "설정"
    edit = ["Change tuning", "Save", "Tune down · 228 Hz", "-12"]
    assert result_for("설정", "음정 설정을 선택한다", edit)["category"] == "설정"
    split = [box("Tune down • 260 Hz", 0.08, 0.25), box("-33", 0.84, 0.71)]
    assert prediction("상세", "설명을 읽는다", split)["category"] == "상세"


def test_download_banner_and_preferences_are_not_item_details():
    assert (
        prediction("랜딩", "가입을 유도한다", entry("Download", "4.8 stars"))[
            "category"
        ]
        == "랜딩"
    )
    assert (
        prediction("목록", "목록을 둘러본다", entry("Install", "Files (9)"))["category"]
        == "목록"
    )


@pytest.mark.parametrize(
    "labels,expected",
    [
        (["Sensor open", "Pressure", "-- kPa", "Stop measuring"], "기타"),
        (["Microphone active", "Pitch", "– Hz", "Stop listening"], "기타"),
        (["마이크 입력 대기", "-- dB", "측정 중지"], "기타"),
        (["Microphone permission", "– Hz", "Stop listening"], "설정"),
        (["Audio input", "-- Hz", "Start measuring"], "설정"),
        (["Input connected", "Stop recording", "Save settings"], "설정"),
    ],
)
def test_pending_input_requires_stop_status_and_an_empty_measurement(labels, expected):
    assert result_for("설정", "기본 설정을 확인한다", labels)["category"] == expected


def test_setup_action_only_does_not_imply_live_session():
    fields = ["Select mode", "Custom", "Chromatic", "Start listening"]
    assert result_for("설정", "튜닝을 설정한다", fields)["category"] == "설정"
    assert (
        result_for("랜딩", "기타 조율을 시작한다", ["Pitch meter", "Start listening"])[
            "category"
        ]
        == "기타"
    )


def test_one_reading_plus_adjustment_purpose_in_a_sparse_meter():
    data = [box("Custom", 0.2, 0.06), box("198,2 Hz", 0.46, 0.33)]
    assert prediction("대시보드", "현악기의 음을 조율한다", data)["category"] == "기타"
    assert (
        prediction("대시보드", "기타 지표를 확인한다", data)["category"] == "대시보드"
    )
    assert (
        prediction("대시보드", "악기를 조율한다", data + [box("220 Hz", 0.78, 0.6)])[
            "category"
        ]
        == "대시보드"
    )
    assert (
        prediction("상세", "기타를 맞추는 설명서를 읽는다", data)["category"] == "상세"
    )


def test_sparse_signal_view_requires_physical_waveform_axis_and_tick():
    rows = [box("Scope", 0.1, 0.03), box("0.25", 0.7, 0.92)]

    def run(purpose, flow, regions=rows):
        result = {"category": "대시보드", "purpose": purpose, "flow": flow}
        classify(result, {"regions": regions})
        return result["category"]

    assert run("전압 파형을 관찰한다", "그래프 → 시간 축") == "기타"
    assert run("매출 추이를 관찰한다", "그래프 → 시간 축") == "대시보드"
    assert run("과거의 파형을 조회한다", "그래프 → 시간 축") == "대시보드"
    assert run("파형을 관찰한다", "시간 축") == "대시보드"
    assert run("파형을 관찰한다", "그래프 → 시간축", rows[:1]) == "대시보드"

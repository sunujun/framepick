"""Cross-check action, state and layout *after* prediction, with no app metadata.

A screen showing stored credentials and a screen requesting a credential can
contain the same words. Likewise a gauge and a saved measurement can show
the same number. Independent controls are more useful than a keyword vote.
"""

import itertools
import re
import unicodedata
from statistics import median


def _clean(text):
    # Normalise subscript digits and OCR fragments left by leading UI icons.
    folded = unicodedata.normalize("NFKC", text).strip()
    # OCR may also spell out the pause glyph as two vertical strokes.
    return re.sub(r"^(?:\W|[Il]{2}\s)+|\W+$", "", folded).strip()


_FACTOR = re.compile(
    r"(?:로그인|인증)\s*(?:수단|옵션|방식|방법)|패스키|보안\s*키|[2이]\s*단계\s*인증|인증\s*앱|복구\s*코드|"
    r"\b(?:passkeys?|security keys?|(?:two|2)[ -]?(?:step|factor)(?: authentication| verification)?|"
    r"2fa|mfa|authenticator app|recovery codes?|(?:login|sign[- ]in|authentication) (?:methods?|options?))\b",
    re.IGNORECASE,
)
_ADMIN = re.compile(
    r"추가|삭제|해제|변경|제거|설정|재설정|등록|관리|활성화|\b(?:add|set up|remove|delete|rename|manage|change|configure|enable|disable|turn (?:on|off)|regenerate)\b",
    re.IGNORECASE,
)
_STATE = re.compile(
    r"사용\s*중|활성화됨|비활성화됨|미등록|등록됨|마지막\s*사용|\b(?:enabled|disabled|last used|configured|not set up|registered)\b",
    re.IGNORECASE,
)
_MANAGE = re.compile(
    r"(?:인증|로그인|계정|보안|패스키|비밀번호|암호|키).{0,18}(?:관리|추가|등록|설정|변경|제거|활성화)|\b(?:manage|configure|update|set up)\b",
    re.IGNORECASE,
)


def _labels(rows):
    # Read adjacent fragments as one instruction, not three unrelated tokens.
    labels = (
        _clean(r.get("text", "")).casefold()
        for r in sorted(rows, key=lambda r: (r.get("y", 0), r.get("x", 0)))
    )
    return " ".join(s for s in labels if 0 < len(s) <= 64)


def access_challenge(rows):
    """A one-time choice of an existing credential, not enrollment."""
    text = _labels(rows)
    if not _FACTOR.search(text) or re.search(
        r"\b(?:preferred|default|save|store|enroll|create|register|set up|rename|delete)\b|등록(?!된)|저장|새로 만들|기본값|기본\s*인증",
        text,
    ):
        return None
    # Hardware-key prompts can present one active method with no chooser.
    # Enrollment has the same diagram, so require ownership and a submit control.
    if (
        not re.search(r"\badd (?:a |new )?security key|보안\s*키\s*추가", text)
        and re.search(
            r"\b(?:insert|touch|connect|tap|plug in)\b.{0,25}\b(?:(?:registered|existing|linked|associated) security key|security key (?:linked|registered|associated))\b"
            r"|(?:등록된|연결된|사용 중인)\s*보안\s*키.{0,10}(?:연결|삽입|터치|누르)",
            text,
        )
        and any(
            re.fullmatch(
                r"authenticate|verify|sign in|log in|인증(?:하기)?|로그인",
                _clean(r.get("text", "")),
                re.IGNORECASE,
            )
            for r in rows
        )
    ):
        return "기존에 연결한 보안 키를 사용하라는 안내와 인증 버튼이 함께 보임"
    choose = re.search(
        r"\b(?:select|choose)\b.{0,24}\b(?:factor|authentication|sign.in|verification|login|passkey)\b|"
        r"(?:인증|로그인)\s*(?:방법|방식|수단).{0,6}선택",
        text,
    )
    if choose and re.search(
        r"cancel (?:sign|log)[ -]?in|(?:sign|log)[ -]?in (?:with|using)|authenticate (?:with|using)|"
        r"(?:로그인|인증)\s*취소|(?:으?로|사용하여)\s*(?:로그인|인증)",
        text,
    ):
        return "인증 수단을 고르는 안내와 이번 로그인에 사용할 인증 또는 취소 동작이 함께 보임"
    if (
        re.search(
            r"(?:select|choose).{0,24}device.{0,26}passkey|패스키.{0,15}기기.{0,7}선택",
            text,
        )
        and re.search(r"security key|보안\s*키", text)
        and re.search(
            r"(?:different|another) (?:device|phone)|다른 (?:기기|휴대폰)", text
        )
    ):
        return "패스키가 있는 기기를 묻고 보안 키나 다른 기기를 선택하도록 안내함"
    return None


def _linked_devices(purpose, rows):
    if not re.search(
        r"(?:기기|장치|세션|연결|접근|액세스).{0,12}(?:관리|해제)|manage.{0,12}(?:device|session)",
        purpose,
        re.IGNORECASE,
    ):
        return False
    text = _labels(rows)
    return (
        re.search(
            r"(?:linked|connected|trusted)(?: these)? devices|active sessions|(?:연결된|신뢰하는)\s*(?:기기|장치)|활성 세션",
            text,
        )
        and re.search(
            r"(?:recent|last) activ|last (?:used|seen)|최근 (?:활동|사용|접속)|마지막 (?:활동|접속)",
            text,
        )
        and re.search(
            r"revoke (?:access|session)|sign out|(?:create|generate).{0,14}(?:device|app) password|로그아웃|접근 권한 삭제|(?:앱|기기) 비밀번호 (?:생성|발급)",
            text,
        )
    )


def access_preferences(purpose, rows):
    """Require a settings task (or heading) and control(s) for saved factors."""
    if re.search(
        r"통계|추이|가이드|설명|읽는다|절차|로그인한다|접속한다|인증한다|입력한다",
        purpose,
    ):
        return None
    if _linked_devices(purpose, rows):
        return (
            "연결된 기기의 최근 활동과 접근 권한을 발급하거나 해제하는 동작이 함께 보임"
        )
    methods, actions, state = set(), set(), False
    heading = False
    for r in rows:
        text = _clean(r.get("text", ""))
        if not text or len(text) > 54:
            continue
        # A login challenge takes precedence over settings in the background.
        if re.search(
            r"(?:인증\s*(?:번호|코드)|비밀번호).{0,8}입력|(?:enter|type) (?:your |the )?.{0,12}(?:code|password)",
            text,
            re.IGNORECASE,
        ):
            return None
        method = _FACTOR.search(text)
        if method:
            methods.add(method.group().casefold())
        if r.get("y", 1) < 0.45 and (
            method or re.search(r"보안|security|authentication", text, re.IGNORECASE)
        ):
            heading |= bool(
                re.search(r"설정|관리|settings|preferences|manage", text, re.IGNORECASE)
            )
        if len(text) <= 36:
            if action := _ADMIN.search(text):
                actions.add(action.group().casefold())
            state |= bool(_STATE.search(text))
    if not methods or not actions or not (heading or _MANAGE.search(purpose)):
        return None
    # A heading like "인증 방법 관리" is not itself proof of a control.
    concrete = actions - {"관리", "설정", "manage"}
    if (
        (state and (concrete or (heading and len(methods) >= 2)))
        or len(concrete) >= 2
        or (concrete and len(methods) >= 2 and heading)
    ):
        return "인증 수단과 등록 상태 또는 관리 동작이 함께 보여 이후 접속 방법을 바꾸는 화면에 가까움"
    return None


_PITCH = re.compile(r"[A-G][#♯♭b]?\s?[0-9][#♯♭b]?")
_NUMBER = re.compile(r"[-+−]?[A-Za-z]{0,2}\d+(?:[:.,]\d+){0,3}(?:\s*[a-zA-Z°%]{1,4})?")
_INSTRUMENT = re.compile(
    r"(?:^|\W)(?:튜너|조율기|tuner|pitch meter|accordeur|stimmgerät)(?:$|\W)",
    re.IGNORECASE,
)
_MEASURE = re.compile(
    r"측정|조율|튜닝|음계|주파수|음높이|기록|녹음|녹화|타이머|소리|조정|모니터|체크|점검|확인|조절|시간"
)
_ACTIVE = re.compile(
    r"(?:(?:마이크|센서|오디오|음성|소리|자동)\s*)?(?:녹음|녹화|입력|측정|기록|추적|계측|감지|수집)\s*중|recording|listening|measuring|receiving signal",
    re.IGNORECASE,
)
_PAUSE = re.compile(
    r"(?:(?:stop|pause)\s+(?:\w+ing|measurement|timer)|(?:녹음|녹화|측정|기록|추적|수집)\s*(?:중지|일시\s*정지|종료))",
    re.IGNORECASE,
)
_START = re.compile(
    r"(?:start (?:tuning|measuring|listening|monitoring|recording)|(?:튜닝|측정|조율|녹음|감지)\s*시작)",
    re.IGNORECASE,
)
_TIME = re.compile(r"(?:\d{1,2}:)?\d{1,3}:[0-5]\d(?:[.,:]\d{1,3}){0,2}")


_HZ = re.compile(r"\d+(?:[.,]\d+)?\s*Hz", re.IGNORECASE)
_ADJUST = re.compile(
    r"(?:too (?:low|high|sharp|flat)|in tune|tune (?:up|down)|raise pitch|lower pitch|"
    r"(?:음(?:정)?이\s*)?(?:너무\s*)?(?:낮|높)(?:음|아요|습니다)|정음|(?:음정|튜닝)\s*(?:올리기|내리기))",
    re.IGNORECASE,
)
_OFFSET = re.compile(r"[+−-]\s*\d+(?:[.,]\d+)?(?:\s*(?:¢|cents?|센트))?", re.IGNORECASE)


def _aligned(a, b, tolerance):
    return abs(a["x"] + a["w"] / 2 - b["x"] - b["w"] / 2) <= tolerance


def _near(a, b):
    # A small block, independent of its absolute position on a phone or desktop.
    return abs(a["y"] - b["y"]) <= 0.12 and _aligned(a, b, 0.17)


def _pitch_feedback(advice, notes, frequencies, offsets):
    """Check the location of a reading relative to its adjustment advice.

    OCR may combine the advice with the value and miss the large stylised
    note. In that case insist on a separate signed gauge reading as well.
    """
    for r, text, hz in advice:
        readings = [r] if hz else (f for f in frequencies if _near(r, f))
        for f in readings:
            if any(_near(f, n) for n in notes):
                return (
                    "음 이름과 주파수 근처에 현재 음의 높낮이를 알려 주는 표시가 있음"
                )
            if (
                hz
                and re.search(r"tune (?:up|down)|올리기|내리기", text, re.IGNORECASE)
                and len(offsets) == 1
                and _aligned(f, offsets[0], 0.28)
                and abs(f["y"] - offsets[0]["y"]) < 0.48
            ):
                return "주파수 옆에 조율 방향이 있고 별도로 부호가 있는 편차가 표시됨"
    return None


_INPUT_STATE = re.compile(
    r"(?:(?:mic(?:rophone)?|sensor|input) (?:open|active|connected|listening)\b|"
    r"(?:마이크|센서)\s*(?:입력\s*대기|켜짐|연결됨))",
    re.IGNORECASE,
)
_EMPTY_READING = re.compile(
    r"[-–—−]+\s*(?:Hz|dB|cents?|mV|V|mA|k?Pa|°C|bpm|센트)", re.IGNORECASE
)
_TUNE_TASK = re.compile(
    r"(?:기타|우쿨렐레|악기|현악기|피아노|바이올린|음정|주파수|음높이).{0,14}(?:조율|튜닝|맞춘|맞추|조정)"
    r"|(?:음|줄)을\s*(?:조율|튜닝)"
)


def _single_trace(purpose, rows, description):
    """A sparse physical waveform is different from a dashboard of trends."""
    if not (
        re.search("파형|파동|신호", purpose)
        and re.search("그래프|차트|곡선", description)
        and re.search(r"(?:시간|가로|주파수)\s*축", description)
    ):
        return False
    return any(
        (r["y"] > 0.84 or r["x"] < 0.1)
        and re.fullmatch(
            r"[−+-]?\d+(?:[.,]\d+)?\s*(?:ms|s|Hz|V)?", r["text"].strip(), re.IGNORECASE
        )
        for r in rows
    )


def instrument_evidence(purpose, rows, *, category=None, description=""):
    """Distinguish standby and active instruments from their guides or history."""
    if not rows or re.search(
        r"통계|평균|종합|전체|비교|추이|기록을\s*읽|설명서|이력|과거", purpose
    ):
        return None
    typical = median(r.get("h", 0) for r in rows)
    values, notes, frequencies = [], [], []
    advice, offsets = [], []
    signed_offset = False
    active = paused = start = instrument = deviation = False
    input_open = empty = False
    clock = reset = begin = None
    for r in rows:
        x, y, h = r.get("x", 0), r.get("y", 0), r.get("h", 0)
        original = unicodedata.normalize("NFKC", r.get("text", "")).strip()
        text = _clean(original)
        if len(text) < 36:
            instrument |= bool(_INSTRUMENT.search(text))
        if not 0.075 < y < 0.97:
            continue
        if _PITCH.fullmatch(original):
            notes.append(r)
        if _OFFSET.fullmatch(original):
            offsets.append(r)
        if len(original) <= 44:
            label, has_hz = _HZ.subn("", original, count=1)
            if _ADJUST.fullmatch(_clean(label) if has_hz else text):
                advice.append((r, text, has_hz))
        if _HZ.fullmatch(text):
            frequencies.append(r)
        signed_offset |= bool(
            re.fullmatch(
                r"[+−-]\s*\d+(?:[.,]\d+)?\s*(?:¢|cents?|센트)", original, re.IGNORECASE
            )
        )
        deviation |= bool(
            re.search(r"\d+\s*(?:cents?|센트|¢)", original, re.IGNORECASE)
        )
        input_open |= bool(_INPUT_STATE.match(text))
        empty |= bool(_EMPTY_READING.fullmatch(original))
        active |= bool(_ACTIVE.fullmatch(text))
        paused |= bool(_PAUSE.fullmatch(text))
        start |= bool(_START.fullmatch(text))
        if re.fullmatch("시작|start", text, re.IGNORECASE):
            begin = r
        if re.fullmatch("초기화|reset", text, re.IGNORECASE):
            reset = r
        if h >= max(0.045, 1.6 * typical) and 0.2 < x + r.get("w", 0) / 2 < 0.8:
            if _TIME.fullmatch(original):
                clock = r
            if _NUMBER.fullmatch(original) or _PITCH.fullmatch(original):
                values.append(r)
    if (instrument or notes or frequencies or advice) and re.search(
        r"\b(?:save|edit|add note|delete note|settings|preferences|theme|tolerance)\b|편집|저장|테마|허용\s*오차",
        _labels(rows),
    ):
        return None
    if input_open and empty and paused:
        return "입력이 열려 있고 측정값은 아직 비어 있으며 수신을 중단하는 동작이 있음"
    # When the instrument is mostly graphical, allow a single reading only
    # if Qwen also describes adjustment rather than a label or comparison.
    if category == "대시보드" and len(rows) <= 8:
        if len(frequencies) == 1 and _TUNE_TASK.search(purpose):
            return "여러 지표 대신 주파수 한 값이 보이고 모델이 해석한 동작도 음을 맞추는 작업임"
        if _single_trace(purpose, rows, description):
            return "화면 가장자리에 눈금 값이 보이고 모델은 한 축에서 파형을 관찰하는 작업으로 해석함"
    if feedback := _pitch_feedback(advice, notes, frequencies, offsets):
        return feedback
    if instrument and signed_offset:
        if (
            len({r["text"] for r in notes}) >= 3
            and max(r["y"] for r in notes) - min(r["y"] for r in notes) >= 0.18
        ):
            return "조율 도구에 여러 음이 세로로 펼쳐져 있고 음정 차이가 부호와 함께 표시됨"
        if any(
            abs(a["y"] - b["y"]) < 0.045 and abs(a["x"] - b["x"]) > 0.08
            for a, b in itertools.combinations(frequencies, 2)
        ):
            return "조율 도구에 나란히 놓인 두 주파수와 음정 차이가 함께 표시됨"
    if len(values) == 1 and (
        (active and (paused or re.search("중지|멈추|정지|종료|재개", purpose)))
        or (paused and _MEASURE.search(purpose))
    ):
        return "가운데 큰 측정값과 입력 상태 또는 측정 제어 동작이 함께 보임"
    if (
        clock
        and begin
        and reset
        and begin["y"] > clock["y"]
        and abs(begin["y"] - reset["y"]) < 0.05
        and abs(begin["x"] - reset["x"]) > 0.05
    ):
        return "큰 시간 표시 아래 시작과 초기화 버튼이 같은 줄에 있음"
    # A start action also appears on pre-session setup screens. It cannot
    # overrule a settings prediction unless there is a live signal.
    if start and category != "설정" and (instrument or _MEASURE.search(purpose)):
        return "측정 도구의 이름이나 사용 목적과 직접 측정을 시작하는 동작이 일치함"
    if (
        instrument
        and any(
            abs(a["y"] - b["y"]) < 0.045 and abs(a["x"] - b["x"]) > 0.08
            for a, b in itertools.pairwise(notes)
        )
        and (
            frequencies
            or deviation
            or any(r.get("h", 0) > 1.12 * typical for r in notes)
        )
    ):
        return "조율 도구의 이름과 높이가 다른 음 표시가 같은 줄에 보임"
    if notes and frequencies and (deviation or active or paused):
        return "음 이름과 주파수, 입력 상태나 음정 차이가 함께 표시됨"
    return None


# Catalog pages and acquisition pages often share the same primary action.
# Look for one item identity (title and byline) with adjacent rating metadata.
_ITEM_ACTION = re.compile(
    r"(?:install|get|update|uninstall|download|add to (?:cart|basket)|buy now|"
    r"설치|받기|업데이트|다운로드|구매|장바구니에 담기|바로 구매)(?:하기)?",
    re.IGNORECASE,
)
_RATING = re.compile(
    r"(?:(?:reviews?|ratings?|평가|리뷰)\s*[\[(]?\s*[\d.,]+|"
    r"\d[\d.,]*\s*(?:[kKmM천만]\s*)?(?:reviews?|ratings?|stars?|개(?:의)?\s*(?:리뷰|평가))|"
    r"[★☆⭐]\s*[0-5](?:[,.]\d+)?|[0-5][,.]\d+\s*[★☆⭐])",
    re.IGNORECASE,
)
# OCR sometimes sees a row of star icons as punctuation or letters.
_COUNT = re.compile(
    r"(?!\w{3,}\s*\().{0,6}\(\s*(?!(?:19|20)\d{2}\s*\))\d[\d.,]*\s*[kKmM천만]?\s*\)"
)


def catalog_item(purpose, rows):
    """Find a single, rated item rather than a wall of cards or a hero CTA."""
    if re.search("가입|구독|홍보|서비스 소개|뉴스레터", purpose):
        return None
    actions = [r for r in rows if _ITEM_ACTION.fullmatch(_clean(r["text"]))]
    if len(actions) != 1 or actions[0]["y"] > 0.60:
        return None
    action = actions[0]
    top = [
        r
        for r in rows
        if r["y"] < 0.55 and r is not action and 0 < len(r["text"]) <= 70
    ]
    ratings = [
        r
        for r in top
        if _RATING.search(r["text"]) or _COUNT.fullmatch(r["text"].strip())
    ]
    if not ratings:
        return None
    labels = [
        r for r in top if r not in ratings and any(c.isalpha() for c in r["text"])
    ]
    for t in labels:
        # The action may sit beside the title or below a mobile header.
        beside = action["x"] >= t["x"] + t["w"] and abs(action["y"] - t["y"]) < 0.10
        below = (
            0.04 < action["y"] - t["y"] < 0.32
            and action["x"] <= t["x"] + t["w"] + 0.08
            and action["x"] + action["w"] >= t["x"] - 0.08
        )
        if not (beside or below):
            continue
        if not any(
            0.01 < r["y"] - t["y"] < 0.20 and -0.09 < r["x"] - t["x"] < t["w"] + 0.12
            for r in ratings
        ):
            continue
        if any(
            0.65 * t["h"] <= s["y"] - t["y"] <= min(0.11, 2.5 * t["h"])
            and abs(s["x"] - t["x"]) < 0.065
            and t["h"] >= 1.20 * s["h"]
            for s in labels
        ):
            return "한 항목의 제목과 부가 정보 아래에 평가 표시나 건수가 있고 해당 항목의 동작 버튼이 하나임"
    return None

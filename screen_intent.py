"""Structural evidence independent of app, library, filenames and review mode.

These observations never restrict the model's output vocabulary. In ambiguous
read-only views we can corroborate the model's choice or identify another
primary task. No scores purport to be calibrated probabilities.
"""

import itertools
import re
from dataclasses import dataclass
from statistics import median

from task_evidence import (
    access_challenge,
    access_preferences,
    catalog_item,
    instrument_evidence,
)


@dataclass(frozen=True)
class Signal:
    category: str
    observation: str
    # Only resolve conflicts within the indicated set of visually similar
    # generic screens. Specialized forms, dialogs and unknowns remain open.
    competes_with: tuple[str, ...] = ()


def _lines(rows):
    """Group OCR boxes relative to type size, including on long captures."""
    lines = []
    for r in sorted(rows, key=lambda a: a["y"] + a["h"] * 0.5):
        center = r["y"] + r["h"] * 0.5
        if lines:
            prev = lines[-1][0]
            if (
                abs(center - prev["y"] - prev["h"] * 0.5)
                <= min(prev["h"], r["h"]) * 0.74
            ):
                lines[-1].append(r)
                continue
        lines.append([r])
    return [sorted(line, key=lambda r: r["x"]) for line in lines]


def _row(lines, pattern, minimum, span):
    for line in lines:
        hits = [
            r for r in line if re.fullmatch(pattern, r["text"].strip(), re.IGNORECASE)
        ]
        if len(hits) >= minimum and hits[-1]["x"] - hits[0]["x"] >= span:
            yield hits


def _dated_axis(lines, text):
    if not re.search(
        r"오늘|일정|월\s*\d+\s*일|날짜|주간|today|timeline|calendar|week",
        text,
        re.IGNORECASE,
    ):
        return False
    for day in _row(lines, r"(?:[012]?\d|3[01])", 6, 0.24):
        values = [int(r["text"]) for r in day]
        if (
            sum(
                b == a + 1 or (a >= 28 and b == 1)
                for a, b in itertools.pairwise(values)
            )
            >= 5
        ):
            return True
    return False


# A cross-panel identifier together with aligned field/value rows is stronger
# than a chart, bookmark, table row number or a lone "#" in the body.
_CODE = re.compile(r"(?<!\w)(?:#\s*\d{1,12}|[A-Z]{2,10}-\d{1,12})\b", re.IGNORECASE)


def _one_record(lines):
    ids = {}
    for line in lines:
        for r in line:
            if r["y"] > 0.4:
                continue
            for code in _CODE.findall(r["text"]):
                ids.setdefault(code.replace(" ", "").lower(), []).append(r)
    for matches in ids.values():
        right = max(matches, key=lambda r: r["x"])
        if right["x"] - min(r["x"] for r in matches) < 0.26:
            continue
        pairs = []
        for line in lines:
            panel = [
                r
                for r in line
                if r["y"] > right["y"] + r["h"]
                and right["x"] - 0.38 <= r["x"] <= right["x"] + 0.09
            ]
            if (
                len(panel) >= 2
                and abs(panel[-1]["x"] - right["x"]) < 0.1
                and panel[-1]["x"] - panel[0]["x"] > 0.08
            ):
                pairs.append(panel[0]["x"])
        if len(pairs) >= 2 and any(
            abs(x - y) < 0.04 for x, y in itertools.pairwise(pairs)
        ):
            return True
    return False


_INSTRUCTION = re.compile(
    r"(?:바꾸|변경|(?:상태|단계|담당자)[을를]?\s*선택|수정|작성|지정|배정|편집|드래그).{0,26}(?:세요|십시오|해주세요|해\s*보기)"
    r"|\b(?:change|modify|assign|move|update|drag|set|edit)\s+(?:the |this |an? |your )?(?:stage|status|state|assignee|priority|field|value|record|item)\b",
    re.IGNORECASE,
)
_BOARD = r"[^\w]*(?:할\s*일|진행\s*중|검토\s*중|완료|대기|보류|예정|반려|to\s*do|in\s*progress|review|done|backlog|ready|pending|approved|blocked)\s*[\[(]?\d+[\])]?"
_VALUE = (
    r"[^\w]*\d[\d.,]*\s*(?:ms|mg|kg|[kmgt]b|초|건|명|원|USD|days?|hrs?|users?|orders?)"
)


_DRAFT = re.compile(
    r"초안|임시\s*저장|저장(?:됨|중|완료)|\b(?:draft|saved|saving|autosaved)\b",
    re.IGNORECASE,
)
_COMMIT = re.compile(
    r"^(?:(?:발행|게시|전송|등록|저장)(?:하기)?|보내기|publish(?: now)?|post|send|save(?: changes)?)$",
    re.IGNORECASE,
)
_STYLE = re.compile(
    r"(?:^|\W)(?:본문|문단|제목|서식|글꼴|굵게|heading|paragraph|font|bold|italic|normal text)(?:$|\W)",
    re.IGNORECASE,
)
_INSERT = re.compile(
    r"(?:^|\W)(?:삽입|링크|인용|목록|정렬|밑줄|insert|underline|link|align|quote|list)(?:$|\W)",
    re.IGNORECASE,
)


def _writing_strip(lines):
    """OCR may concatenate a horizontal rich-text toolbar into a single box."""
    for i, line in enumerate(lines):
        if line[0]["y"] >= 0.2:
            break
        commits = [r for r in line if _COMMIT.fullmatch(r["text"].strip())]
        if not any(
            abs(r["x"] - c["x"]) > 0.1 and _DRAFT.search(r["text"])
            for c in commits
            for r in line
        ):
            continue
        for tools in lines[i + 1 :]:
            if tools[0]["y"] > 0.32:
                break
            bar = " ".join(r["text"] for r in tools)
            # Exclude sentences in the article itself and isolated button labels.
            span = max(r["x"] + r.get("w", 0) for r in tools) - tools[0]["x"]
            if (
                span >= 0.21
                and _STYLE.search(bar)
                and _INSERT.search(bar)
                and (len(tools) >= 3 or len(re.findall(r"[|+=•~·≡]", bar)) >= 2)
                and sum(r["y"] > tools[0]["y"] + 0.08 for row in lines for r in row)
                >= 2
            ):
                return True
    return False


_ACCOUNT = re.compile(
    r"(?:이메일(?:\s*주소)?|아이디|사용자명|e-?mail(?: address)?|user\s*name|phone number|휴대폰 번호)",
    re.IGNORECASE,
)
_PASSWORD = re.compile(r"(?:비밀\s*번호|password|패스워드)", re.IGNORECASE)
_LOGIN = re.compile(
    r"(?:(?:인증\s*후\s*)?로그인(?:하기)?|회원가입|sign[ -]?(?:in|up)|log[ -]?in|verify\s*(?:&|and)\s*sign in|create account)",
    re.IGNORECASE,
)
_CODE_PROMPT = re.compile(
    r"(?:인증\s*(?:번호|코드)|일회용\s*(?:번호|비밀번호)).{0,18}입력|(?:enter|type|input|confirm).{0,42}\b(?:code|otp)\b",
    re.IGNORECASE,
)
_AUTH_ACTION = re.compile(
    r"(?:본인\s*)?인증(?:하기|완료)?|(?:인증\s*)?(?:번호|코드)\s*확인|verify(?: code)?",
    re.IGNORECASE,
)
_TIMER = re.compile(r"(?:\d{1,2}:)?\d{1,3}:[0-5]\d(?:[.,:]\d{1,3})?")


def _account_form(rows):
    """Account access requires an active form, not just navigation or a PIN pad."""
    identity = [r for r in rows if _ACCOUNT.fullmatch(r["text"].strip())]
    passwords = [r for r in rows if _PASSWORD.fullmatch(r["text"].strip())]
    for submit in rows:
        label = submit["text"].strip()
        login = _LOGIN.fullmatch(label)
        if not (
            login
            or _AUTH_ACTION.fullmatch(label)
            or re.fullmatch(r"계속하기|continue", label, re.IGNORECASE)
        ):
            continue

        def above(r, submit=submit):
            return (
                0.035 < submit["y"] - r["y"] < 0.65 and abs(submit["x"] - r["x"]) < 0.46
            )

        if any(
            above(first)
            and above(second)
            and first["y"] + 0.025 < second["y"]
            and abs(first["x"] - second["x"]) < 0.12
            for first in identity
            for second in passwords
        ):
            return "계정과 비밀번호 입력란이 세로로 정렬되고 그 아래에 인증 동작이 있음"
        if not (login or _AUTH_ACTION.fullmatch(label)):
            continue
        if any(above(r) and _CODE_PROMPT.search(r["text"]) for r in rows):
            return "인증번호 입력 안내 아래에 인증을 진행하는 동작이 있음"
    return ""


def _timer_controls(lines):
    """A prominent elapsed/remaining time and a row of transport controls."""
    large = [
        r
        for line in lines
        for r in line
        if 0.10 < r["y"] < 0.78
        and r["h"] >= 0.045
        and _TIMER.fullmatch(r["text"].strip())
    ]
    if len(large) != 1:
        return False
    for line in lines:
        if line[0]["y"] <= large[0]["y"] + large[0]["h"]:
            continue
        pause = [
            r
            for r in line
            if re.fullmatch(
                r"\W*(?:일시\s*정지|계속|재개|pause|resume)\W*",
                r["text"],
                re.IGNORECASE,
            )
        ]
        stop = [
            r
            for r in line
            if re.fullmatch(
                r"(?:\S\s+)?(?:다시\s*시작|재시작|종료|정지|초기화|중단|랩|stop|end|reset|restart|lap|finish)",
                r["text"].strip(),
                re.IGNORECASE,
            )
        ]
        if any(abs(a["x"] - b["x"]) > 0.07 for a in pause for b in stop):
            return True
    return False


def _controls(rows, lines, text):
    """Use toolbar grouping and positioning, not e.g. a 'Save' in article text."""
    toolbar = [r for r in rows if r["y"] < 0.18]
    if form := _account_form(rows):
        yield Signal("로그인", form, ("상세", "편집", "설정", "랜딩", "기타"))
    if _timer_controls(lines):
        yield Signal(
            "기타",
            "큰 시간 표시 아래에 일시 정지와 종료 또는 초기화 동작이 한 줄에 있음",
            ("상세", "대시보드", "편집"),
        )
    if _writing_strip(lines):
        yield Signal(
            "편집",
            "상단에 초안이나 저장 상태와 완료 동작이 나란히 있고 본문 위에 서식 도구가 있음",
            ("상세", "랜딩"),
        )
    cancel = [
        r
        for r in toolbar
        if re.fullmatch(
            r"(취소|닫기|cancel|discard|annuler|取消)", r["text"].strip(), re.IGNORECASE
        )
    ]
    for left in cancel:
        for field in toolbar:
            if (
                abs(left["y"] - field["y"]) < max(left["h"], field["h"])
                and abs(left["x"] - field["x"]) > 0.16
                and re.search(
                    r"(수정|변경|작성|편집|만들기)$|^(edit|modify|compose|create)\b",
                    field["text"].strip(),
                    re.IGNORECASE,
                )
                and sum(r["y"] > field["y"] + 0.1 for r in rows) >= 2
            ):
                yield Signal(
                    "편집",
                    "취소와 변경 동작이 같은 상단 영역에 있고 아래에 입력할 항목이 있음",
                    ("상세", "목록", "랜딩"),
                )
                break
    if any(
        re.search(
            r"\b(?:undo|redo|publish|saved?|draft|export)\b|저장|실행 취소|발행",
            r["text"],
            re.IGNORECASE,
        )
        for r in toolbar
    ):
        tools = [
            r
            for r in rows
            if re.fullmatch(
                r"\W*(font|text size|font size|typ[e]?face|size|(?:text )?color|styles?|heading|paragraph|layers?|align|spacing|글꼴|크기|색상|정렬|문단|레이어)\W*",
                r["text"].strip(),
                re.IGNORECASE,
            )
        ]
        if any(
            len({t["text"] for t in tools if abs(t["x"] - r["x"]) < 0.08}) >= 3
            for r in tools
        ):
            yield Signal(
                "편집",
                "상단의 작성 도구와 서식 조절 항목들이 한쪽에 모여 있어 안쪽 화면은 미리보기일 수 있음",
                ("상세", "목록", "랜딩", "대시보드"),
            )
    # Different IDs, each beside other fields, in a vertical set under a filter.
    search = [
        r["y"]
        for r in rows
        if re.search(
            r"검색|찾기|필터|\b(search|filter|find|buscar|rechercher)\b",
            r["text"],
            re.IGNORECASE,
        )
    ]
    if search:
        records = [
            r
            for line in lines
            if len(line) > 1
            for r in line
            if r["y"] > min(search) and _CODE.fullmatch(r["text"].strip())
        ]
        for item in records:
            siblings = [r for r in records if abs(r["x"] - item["x"]) < 0.045]
            if (
                len({r["text"] for r in siblings}) >= 4
                and siblings[-1]["y"] - siblings[0]["y"] > 0.22
            ):
                yield Signal(
                    "목록",
                    "검색·필터 아래에 서로 다른 식별자와 값이 여러 행에 걸쳐 반복됨",
                    ("대시보드", "상세"),
                )
                break
    # A value-entry keypad is not a date axis, table or authentication PIN.
    digits = [line for line in _row(lines, r"\d", 2, 0.16) if line[0]["y"] > 0.32]
    if (
        len(digits) >= 3
        and len({r["text"] for line in digits for r in line}) >= 6
        and not re.search(
            r"\b(?:code|pin|password|otp|passcode|verify)\b|인증|비밀번호|암호",
            text,
            re.IGNORECASE,
        )
        and sum(
            bool(re.fullmatch(r"[-+]?\d+[.,]\d+", r["text"].strip()))
            and r["y"] < digits[0][0]["y"]
            for r in rows
        )
        >= 2
    ):
        yield Signal(
            "기타",
            "여러 줄의 숫자 키와 소수 입력·결과 값이 함께 있어 수치 입력 도구에 가까움",
            ("대시보드", "상세", "편집"),
        )


def signals(rows, layout_hint=""):
    rows = [r for r in rows if r.get("text") and all(k in r for k in ("x", "y", "h"))]
    if not rows:
        return []
    text = "\n".join(r["text"] for r in rows)
    lines = _lines(rows)
    out = list(_controls(rows, lines, text))
    if _dated_axis(lines, text):
        out.append(
            Signal(
                "캘린더",
                "연속된 날짜가 일정 축으로 나열됨",
                ("목록", "대시보드", "상세"),
            )
        )
    if len(re.findall(r"(?m)^#{1,4}\s*[^\W\d_]", text)) >= 2 and re.search(
        r"\[[ xX]?\]|문서|markdown|preview", text, re.IGNORECASE
    ):
        out.append(
            Signal(
                "편집",
                "마크다운 원문과 문서 서식 단서가 함께 보임",
                ("상세", "목록", "대시보드"),
            )
        )
    instructions = [r["y"] for r in rows if _INSTRUCTION.search(r["text"])]
    if instructions:
        groups = _row(lines, r"\W*[^\W\d_][\w\s]{0,10}\W*", 3, 0.23)
        if any(
            group[0]["y"] > max(0.13, min(instructions))
            and group[-1]["x"] - group[0]["x"] < 0.89
            for group in groups
        ):
            out.append(
                Signal(
                    "편집",
                    "사용자에게 변경을 요청하는 문장과 나란히 놓인 선택지가 있음",
                    ("목록", "상세", "대시보드"),
                )
            )
    if _one_record(lines):
        out.append(
            Signal(
                "상세",
                "한 식별자가 본문과 별도 패널에 반복되고 그 아래 속성 값들이 정렬됨",
                ("목록", "대시보드"),
            )
        )
    for headers in _row(lines, _BOARD, 3, 0.28):
        filled = sum(
            any(abs(r["x"] - h["x"]) < 0.11 and r["y"] > h["y"] + h["h"] for r in rows)
            for h in headers
        )
        if filled >= 2:
            out.append(
                Signal(
                    "목록",
                    "상태별 열과 그 아래 항목이 반복되는 칸반 구조",
                    ("대시보드", "상세"),
                )
            )
            break
    # In a narrow viewport only one column of a board may be visible.
    else:
        if (
            any(re.fullmatch(_BOARD, r["text"].strip(), re.IGNORECASE) for r in rows)
            and re.search(r"\bboard\b|보드", text, re.IGNORECASE)
            and len(re.findall(r"\d+월\s*\d+일|\b\d{1,2}/\d{1,2}\b", text)) >= 2
        ):
            out.append(
                Signal(
                    "목록",
                    "항목 수가 적힌 상태 제목과 기한이 반복되는 보드",
                    ("대시보드",),
                )
            )
    if (
        any(_row(lines, _VALUE, 3, 0.28))
        and len(re.findall(r"\d[\d.]*\s*%", text)) >= 2
    ):
        out.append(
            Signal(
                "대시보드",
                "단위가 붙은 여러 측정값이 가로로 정렬되고 변화율이 함께 보임",
                ("목록", "상세"),
            )
        )
    if layout_hint:
        out.append(Signal("목록", layout_hint, ("랜딩",)))
    # A view-only banner can appear below a disabled toolbar. It vetoes
    # inferred write access but does not itself force an alternative type.
    if any(
        r["y"] < 0.33
        and re.search(
            r"읽기\s*전용|보기\s*전용|\b(?:read|view)[\s‐‑–-]*only\b",
            r["text"],
            re.IGNORECASE,
        )
        for r in rows
    ):
        out = [cue for cue in out if cue.category != "편집"]
    return out


def structure(rows):
    hints = signals(rows)
    return " · ".join(h.observation for h in hints), tuple(
        dict.fromkeys(h.category for h in hints)
    )


_SELECTED = re.compile(
    r"(?:\d[\d,]*\s*(?:[가-힣]{0,3}\s*선택(?:됨)?|(?:[a-z]+\s+)?selected)|선택(?:됨)?\s*\d+)",
    re.IGNORECASE,
)
_EDIT_ACTION = re.compile(
    r"(?:저장|변경사항\s*저장|취소|변경\s*취소|편집\s*중|수정\s*중|save(?: changes)?|cancel|editing|discard(?: changes)?)",
    re.IGNORECASE,
)


def _bulk_selection(rows):
    """An action on selected rows does not by itself make the table an editor."""
    if not any(_SELECTED.fullmatch(r.get("text", "").strip()) for r in rows):
        return False
    lines = _lines([r for r in rows if all(k in r for k in ("x", "y", "h", "text"))])
    if any(_EDIT_ACTION.fullmatch(r["text"].strip()) for line in lines for r in line):
        return False
    for i, line in enumerate(lines):
        if not any(
            _SELECTED.fullmatch(r["text"].strip())
            and any(
                abs(r["x"] - a["x"]) > 0.07 and len(a["text"].strip()) >= 2
                for a in line
            )
            for r in line
        ):
            continue
        # Multiple distinct values in at least two of three aligned columns.
        table = [r for r in lines[i + 1 :] if len(r) >= 3]
        for row in table[:2]:
            if len(table) < 3 or row[-1]["x"] - row[0]["x"] < 0.32:
                continue
            columns = []
            for cell in row:
                values = [
                    next(
                        (r["text"] for r in other if abs(r["x"] - cell["x"]) < 0.035),
                        None,
                    )
                    for other in table
                ]
                if len([x for x in values if x]) >= 3:
                    columns.append(len(set(values) - {None}))
            if len(columns) >= 3 and sum(n >= 3 for n in columns) >= 2:
                return True
    return False


def _preferences(purpose, rows):
    # Changing a preference is more specific than generic editing. "Setting"
    # a value on one record or a lone disclosure arrow is not enough.
    if not re.search(
        r"(?:설정|환경설정|환경 설정)(?:을|을\s*직접)?\s*(?:편집|변경|조정|관리|수정)"
        r"|\b(?:edit|manage|adjust|change)\b.{0,30}\b(?:preferences|settings)\b",
        purpose,
        re.IGNORECASE,
    ):
        return False
    typical = median(r.get("h", 0) for r in rows) if rows else 0
    if any(
        r.get("y", 1) < 0.32
        and r.get("h", 0) > 1.25 * typical
        and re.search(
            r"(?:설정|\bsettings|\bpreferences)\s*$", r.get("text", ""), re.IGNORECASE
        )
        for r in rows
    ):
        return "설정을 조정한다는 설명과 화면 상단의 설정 제목이 일치함"
    choices = [
        r
        for r in rows
        if r.get("x", 0) > 0.5
        and "y" in r
        and re.fullmatch(r"[^<>]{1,24}\s*[>〉›❯⌄]", r.get("text", "").strip())
    ]
    if any(
        abs(a["x"] - b["x"]) < 0.16
        and abs(a["y"] - b["y"]) > 0.05
        and a["text"] != b["text"]
        for a, b in itertools.combinations(choices, 2)
    ):
        return "설정을 조정한다는 설명과 여러 줄에 걸쳐 정렬된 현재 선택값이 일치함"
    return None


def _account_entry(purpose, rows):
    """Sign-in methods without input fields. A navigation link alone is weak."""
    if not re.search(
        r"(?:로그인|본인\s*인증)(?:을\s*(?:위|통해|진행|시도)|하(?:기|려|는)|한다|$)",
        purpose,
    ):
        return False
    attempts = []
    for r in rows:
        text = r.get("text", "").strip()
        if not 0.1 < r.get("y", 0) < 0.95 or len(text) > 60:
            continue
        if re.search(
            r"(?:로그인(?:하기)?[^\w]*$|(?:log|sign)[\s-]?in\b)", text, re.IGNORECASE
        ):
            attempts.append((r["y"], text))
    return any(
        abs(y - z) > 0.06 and t != u
        for (y, t), (z, u) in itertools.combinations(attempts, 2)
    )


def classify(result, context):
    """Apply only unambiguous, corroborated signals. Keep the original choice."""
    cues = signals(context.get("regions", []), context.get("layout_hint", ""))
    # Resolve the broader "edit" category only after an independent model
    # response. Do not put these conclusions into its prompt.
    purpose = result.get("purpose", "")
    rows = context.get("regions", [])
    if result["category"] == "편집" and (basis := _preferences(purpose, rows)):
        cues.append(Signal("설정", basis, ("편집",)))
    if result["category"] in ("랜딩", "상세") and _account_entry(purpose, rows):
        cues.append(
            Signal(
                "로그인",
                "로그인 목적이 확인되고 본문 여러 위치에 서로 다른 로그인 안내나 동작이 있음",
                ("랜딩", "상세"),
            )
        )
    if result["category"] in ("랜딩", "목록") and (
        basis := catalog_item(purpose, rows)
    ):
        cues.append(Signal("상세", basis, ("랜딩", "목록")))
    access_types = ("목록", "상세", "편집", "로그인", "랜딩")
    challenge_types = ("설정", "목록", "상세", "편집", "랜딩")
    if result["category"] in challenge_types and (basis := access_challenge(rows)):
        cues.append(Signal("로그인", basis, challenge_types))
    elif result["category"] in access_types and (
        basis := access_preferences(purpose, rows)
    ):
        cues.append(Signal("설정", basis, access_types))
    tool_types = ("상세", "대시보드", "랜딩", "편집", "목록", "설정")
    if result["category"] in tool_types and (
        basis := instrument_evidence(
            purpose,
            rows,
            category=result["category"],
            description=f"{result.get('flow', '')} {result.get('layout', '')}",
        )
    ):
        cues.append(Signal("기타", basis, tool_types))
    if result["category"] == "편집" and _bulk_selection(context.get("regions", [])):
        cues.append(
            Signal(
                "목록",
                "선택 수와 작업 버튼 아래에 값이 다른 여러 행이 같은 열에 정렬됨",
                ("편집",),
            )
        )
    if not cues:
        return
    result["basis"] = " · ".join(h.observation for h in cues)[:340]
    raw = result["category"]
    options = {h.category for h in cues}
    if len(options) == 1 and any(raw in h.competes_with for h in cues):
        result["model_category"] = raw
        result["category"] = cues[0].category
    elif len(options) > 1 or raw not in options:
        result["ambiguous"] = True

"""Reconcile a view with its matching OCR without altering stored model output."""

import copy
import re

from vision import CATEGORIES

_COLOR = re.compile(r"빨간색|붉은색|파란색|노란색|녹색|초록색|적색|빨강|#[\da-fA-F]{6}")
_STATUS = re.compile(
    r"^\W*(할\s*일|진행\s*중|검토\s*중|완료|대기\s*중|보류|승인|반려)\s*\d+\s*$"
)
_COUNT = r"(오류|성공|통과|실패|완료|대기|반려)"
_QUOTE = re.compile(r"""['‘"“]([^'’"”]{2,36})['’"”]""")


def _redundant(finding, rows, text):
    fix = finding["fix"]
    # Text recognition cannot validate a specific replacement colour.
    if _COLOR.search(fix) or re.search(
        r"(?:편집|삭제|결제|가입)\s*버튼을?\s*추가", fix
    ):
        return True
    count = re.search(_COUNT + r".{0,10}(개수|건수|카운터|숫자)", fix)
    if count and re.search("표시|추가|붙이", fix):
        label = count[1]
        if re.search(rf"\d+\s*(?:개|건)\s*{label}|{label}\s*[:·]?\s*\d+", text):
            return True
    # Only suppress a proposed badge if the same text is *near this anchor*.
    # “추가” may be the name of an existing action, not an insertion verb.
    if not re.search("추가|붙여|붙이|삽입", _QUOTE.sub("", fix)):
        return False
    target = next(
        (r for r in rows if " ".join(r["text"].split()) == finding["evidence"]), None
    )
    if not target:
        return False
    quoted = set(_QUOTE.findall(fix))
    return any(
        r["text"].strip() in quoted
        and abs(r["x"] - target["x"]) < 0.14
        and abs(r["y"] - target["y"]) < 0.1
        for r in rows
    )


def _columns(rows):
    names = []
    for r in sorted(rows, key=lambda a: a["x"]):
        label = _STATUS.fullmatch(r["text"])
        if label:
            names.append((label[1], r["y"]))
    if (
        3 <= len(names) <= 5
        and max(y for _, y in names) - min(y for _, y in names) < 0.03
    ):
        return list(dict.fromkeys(t for t, _ in names))
    return []


def _match_copy(label, originals):
    # Only long Korean labels, never change a number, unit, code or short name.
    # Ambiguous matches and deliberate rewordings stay as generated.
    if not re.fullmatch(r"[가-힣 ]{9,44}", label) or label in originals:
        return label
    words = label.split()
    candidates = []
    for source in originals:
        other = source.split()
        if len(source) != len(label) or len(words) != len(other) or len(words) < 3:
            continue
        diff = sum(x != y for x, y in zip(source, label, strict=True))
        shared = sum(x == y for x, y in zip(words, other, strict=True))
        if (diff == 1 and shared >= 2) or (
            diff <= 3 and len(words) >= 5 and shared >= 3
        ):
            candidates.append(source)
    return candidates[0] if len(candidates) == 1 else label


def check_display(result, context):
    if not result or not result.get("anchored"):
        return result
    rows = context["regions"]
    text = "\n".join(r["text"] for r in rows)
    out = copy.deepcopy(result)
    # Model taxonomy sometimes leaks into the output as an invented navigation path.
    path = [s.strip() for s in result["flow"].split("→")]
    if (
        len(path) > 1
        and all(s in CATEGORIES for s in path)
        and any(s not in text for s in path)
    ):
        out["flow"] = "화면에 표시된 문구만으로는 이동 경로를 확인하기 어렵습니다."
        out["filtered"] = out.get("filtered", 0) + 1
    keep = [f for f in out["findings"] if not _redundant(f, rows, text)]
    removed = len(out["findings"]) - len(keep)
    if removed:
        out["filtered"] = out.get("filtered", 0) + removed
        out["findings"] = keep
    originals = {re.sub(r"^[\W_]+", "", r["text"]).strip() for r in rows}
    originals = {t for t in originals if re.fullmatch(r"[가-힣 ]{9,44}", t)}
    for part in out["design"]["sections"]:
        if part["kind"] != "list":
            continue
        for i, label in enumerate(part["items"]):
            matched = _match_copy(label, originals)
            if matched != label:
                part["items"][i] = matched
                out["matched_copy"] = out.get("matched_copy", 0) + 1
    columns = _columns(rows) if result["category"] == "목록" else []

    def normalize(s):
        return re.sub(r"\s+", "", s)

    if len(columns) >= 3:
        for part in out["design"]["sections"]:
            if (
                part["kind"] == "tabs"
                and len(
                    set(map(normalize, columns)) & set(map(normalize, part["items"]))
                )
                >= 2
            ):
                part["items"] = columns
                out["matched_tabs"] = True
    return out


def layout_hint(rows):
    """An expanded block above multiple aligned rows with right side + icons."""
    buttons = [
        r
        for r in rows
        if r.get("x", 0) > 0.74 and r.get("text", "").strip() in {"+", "＋"}
    ]
    if len(buttons) < 2:
        return ""
    titles = []
    for icon in sorted(buttons, key=lambda r: r["y"]):
        nearby = [
            r
            for r in rows
            if abs(r["y"] - icon["y"]) < 0.022
            and r["x"] < icon["x"] - 0.2
            and len(r["text"]) >= 4
        ]
        if nearby:
            titles.append(min(nearby, key=lambda r: r["x"]))
    if len(titles) < 2 or titles[-1]["y"] - titles[0]["y"] < 0.06:
        return ""
    if max(r["x"] for r in titles) - min(r["x"] for r in titles) > 0.05:
        return ""
    first = titles[0]
    if (
        sum(
            r["y"] < first["y"] - 0.04 and abs(r["x"] - first["x"]) < 0.05 for r in rows
        )
        >= 5
    ):
        return "긴 설명 아래에 오른쪽 + 기호가 달린 제목 행들이 반복됩니다. 여러 항목의 목록과 한 항목의 상세를 구분하세요."
    return ""

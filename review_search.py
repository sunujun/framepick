"""Confirm expanded search from local screenshot evidence, independent of page identity.

An input's keyboard focus cannot be read from a still image. Look for a separate
surface or suggestion list around the field. Never keep strings from Vision.
"""

import hashlib
import io
import re
from pathlib import Path

import numpy as np
from PIL import Image

import review_banner as banner
import review_fused as fused

FIELDS = ("search_state", "search_signal")
STATES = {
    "dismiss": "active",
    "suggestions": "active",
    "drawer": "active",
    "field": "inline",
    "none": "unknown",
    "unavailable": "unknown",
}
QUERY = re.compile(
    r"\b(?:search(?:ing)?|suche[n]?|rechercher?|buscar|cerca|zoeken|pesquisar|find (?:a|your|products?))\b|검색|찾으세요|検索|搜索|what are you looking for|what (?:can|would) .{1,22} find"
)
CLOSE = re.compile(r"(?:[x×✕✖╳⨯]|close(?: search)?|cancel|esc(?:ape)?|닫기|취소)")
SUGGEST = re.compile(
    r"(?:recent|popular|suggested|top|trending|previous|your|no recent) (?:search|quer|keyword)|search (?:suggestions|history|recommendations)|(?:추천|최근|인기|실시간)\s*검색|검색어\s*자동"
)
INPUT = re.compile(
    r"(?:\b(?:e-?mail(?: address)?|password|user ?name|phone number|enter .+|type .+|first name|last name)\b|이메일|비밀번호|입력하세요)"
)
PANEL = re.compile(
    r"\b(?:cookies?|privacy|consent|subscribe|password|sign in|select country)\b|동의|개인정보|구독"
)


# The first experiment used the same inputs but treated every open panel
# as empty. Preserve validation of recorded data including its source hash.
FIRST_POLICY = "qwen-search-surface-v1"
FIRST_DIGEST = "6606bb347830ac6adecdfd114e100561c2bc6d10fc8dd4e236b95005aa302ea8"


def settings(*, original=False):
    return {
        **banner.settings(),
        "policy": FIRST_POLICY if original else "qwen-search-surface-v2",
        "trigger": "local query surface, dismissal or suggestions, banner and queue age",
        "search_sha256": FIRST_DIGEST
        if original
        else hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def _field_edges(gray, cx, cy):
    """Two parallel long edges enclosing a narrow row, including rounded outlines."""
    h, w = gray.shape
    y = round(cy * h)
    span = max(2, round(0.085 * h))
    start, end = max(0, y - span), min(h, y + span + 1)
    left, right = max(0, round((cx - 0.13) * w)), min(w, round((cx + 0.50) * w))
    if end - start < 4 or right - left < 8:
        return False
    # Contiguous segments, not the total number of edges in a line of text.
    a = np.abs(np.diff(gray[start:end, left:right], axis=0)) > 21
    cols = max(8, round(w * 0.21))
    if a.shape[1] < cols:
        return False
    count = np.pad(np.cumsum(a, axis=1), ((0, 0), (1, 0)))
    lines = count[:, cols:] - count[:, :-cols] > 0.91 * cols
    offset = y - start
    pad = max(1, round(0.014 * h))
    return bool(
        (
            lines[: max(0, offset - pad)].any(axis=0)
            & lines[offset + pad :].any(axis=0)
        ).any()
    )


def _shade(part):
    # Large dark regions provide context only in combination with a field.
    return part.size > 0 and np.mean(part > 237) < 0.012


def _cross(gray, x, y):
    """An isolated × can be invisible to text recognition. Match both diagonals."""
    h, w = gray.shape
    patch = gray[
        max(0, round((y - 0.04) * h)) : round((y + 0.04) * h), round((x + 0.2) * w) :
    ]
    if min(patch.shape) < 8:
        return False
    mask = np.abs(patch - np.median(patch)) > 56
    edges = np.diff(np.r_[False, mask.any(axis=0), False].astype(np.int8))
    for left, right in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
        width = right - left
        if not 6 <= width <= min(28, 0.055 * h):
            continue
        tile = mask[:, left:right]
        occupied = np.flatnonzero(tile.any(axis=1))
        tile = tile[occupied[0] : occupied[-1] + 1]
        if abs(len(tile) - width) > 2 or tile.mean() > 0.55:
            continue
        a, b = np.indices(tile.shape)
        along = np.abs(a - b) <= 1
        across = np.abs(a + b - width + 1) <= 1
        # Leave one pixel of margin for anti-aliased, thick strokes.
        outside = (np.abs(a - b) > 2) & (np.abs(a + b - width + 1) > 2)
        if (
            tile[along].mean() > 0.30
            and tile[across].mean() > 0.30
            and outside.any()
            and tile[outside].mean() < 0.13
        ):
            return True
    return False


def _locate(gray, lines):
    """Input rows plus spatially related controls. A word in the header is insufficient."""
    h, w = gray.shape
    queries = [r for r in lines if QUERY.search(r[0]) and not SUGGEST.search(r[0])]
    dismiss = [r for r in lines if CLOSE.fullmatch(r[0].strip("[]() "))]
    suggests = [r for r in lines if SUGGEST.search(r[0])]
    field = any(INPUT.fullmatch(t.strip(" *:")) for t, *_ in lines)
    # Prefer a placeholder next to the expanded panel over a menu icon labelled Search.
    for text, x, y, width in sorted(queries, key=lambda r: -r[2]):
        if y > 0.8 or len(text) > 72:
            continue
        same = [
            t
            for t, a, b, _ in lines
            if abs(b - y) < 0.028
            and abs(x - a) > 0.04
            and len(t) > 2
            and not CLOSE.fullmatch(t)
        ]
        outlined = _field_edges(gray, x, y)
        field |= (
            outlined or len(text) > 8 or text.endswith(("...", "…")) or len(same) < 2
        )
        related = [
            b for _, a, b, _ in suggests if 0.025 < b - y < 0.34 and abs(a - x) < 0.3
        ]
        near_close = any(
            abs(b - y) < 0.065 and (a > x + 0.14 or a < x - 0.035)
            for _, a, b, _ in dismiss
        )
        if related and (outlined or near_close or len(same) < 2):
            end = min(1.0, max(related) + 0.26)
            return "suggestions", [
                0.0,
                max(0.0, y - 0.085),
                1.0,
                end - max(0.0, y - 0.085),
            ]
        if len(same) > 1 or y > 0.62:
            continue
        # A placeholder and a close control sharing an isolated toolbar.
        if (
            not near_close
            and not same
            and y < 0.37
            and _shade(gray[int((y + 0.13) * h) :])
            and _cross(gray, x, y)
        ):
            near_close = True
        if near_close and (outlined or width > 0.055 or len(same) == 0):
            return "dismiss", [0.0, max(0.0, y - 0.105), 1.0, 0.25]
        if y > 0.42:
            continue
        # Side sheets have a mostly uniform surface and a continuous vertical
        # boundary. Require a contrasting, obscured page outside the sheet.
        if x > 0.5 or x < 0.32:
            side = gray if x > 0.5 else gray[:, ::-1]
            px = x if x > 0.5 else 1 - x - width
            lo, hi = int(0.4 * w), min(int(0.88 * w), int(px * w))
            if hi > lo:
                delta = np.abs(side[:, lo:hi] - side[:, lo - 1 : hi - 1])
                edge = lo + int(np.argmax((delta > 22).mean(axis=0)))
                inside = side[:, edge + 1 :]
                if (
                    (delta[:, edge - lo] > 22).mean() > 0.62
                    and _shade(side[:, :edge])
                    and (inside > 235).mean() > 0.57
                    and (outlined or x > 0.5 and px > edge / w)
                ):
                    return "drawer", [
                        edge / w if x > 0.5 else 0.0,
                        0.0,
                        1 - edge / w,
                        1.0,
                    ]
        # A full-width search row above a dimmed page. Reject a normal
        # navigation bar, a clear icon alone, or a bare search submit button.
        if (
            outlined
            and len(same) == 0
            and y < 0.32
            and _shade(gray[int((y + 0.16) * h) :])
            and (gray[round(y * h), :] > 228).mean() > 0.65
        ):
            return "drawer", [0.0, max(0.0, y - 0.095), 1.0, 0.26]
    # The placeholder is sometimes too small to read. In that case require
    # all three cues, including an outlined input directly left of dismissal.
    for _, x, y, _ in dismiss:
        if (
            x > 0.54
            and y < 0.3
            and _shade(gray[int((y + 0.13) * h) :])
            and not any(abs(b - y) < 0.06 and len(t) > 2 for t, a, b, _ in lines)
            and _field_edges(gray, x - 0.41, y)
        ):
            return "dismiss", [0.0, max(0.0, y - 0.09), 1.0, 0.24]
    return ("field" if field else "none"), None


def extract(raw, regions):
    edge = banner.identify(regions)
    lines = [
        (r["text"].casefold().strip(), r["x"], r["y"] + r["h"] / 2, r["w"])
        for r in regions
        if r["confidence"] >= 0.30 and 0 < r["h"] < 0.092
    ]
    with Image.open(io.BytesIO(raw)) as image:
        gray = np.asarray(image.convert("L"), dtype=np.int16)
    if min(gray.shape) < 48:
        return edge, "none", None
    signal, box = _locate(gray, lines)
    if box and any(
        PANEL.search(t)
        and box[1] < y < box[1] + box[3]
        and box[0] <= x < box[0] + box[2]
        for t, x, y, _ in lines
    ):
        # A dismissal button on a login or consent card belongs to that card.
        signal, box = "none", None
    return edge, signal, box


def prepare(raw, prediction, observation):
    if observation[0] == "unavailable":
        observation = observation, "unavailable", None
    edge, signal, box = observation
    first = banner.prepare(raw, prediction, edge, check_search=signal != "unavailable")
    if box:
        reason = fused.gate(
            first["confidence"],
            "panel",
            first["layer"],
            first["category"],
            first["overlay"],
        )
        first.update(
            visual="panel", modal_box=box, banner_box=None, reviewed=True, reason=reason
        )
    first.update(search_state=STATES[signal], search_signal=signal)
    return first


def primary(raw, query, observe=lambda pid: None):
    def reader(data, watch):
        return banner.scan(data, watch, extract=lambda regions: extract(data, regions))

    return banner.primary(raw, query, observe, reader=reader, prepare_result=prepare)


def has_results(row):
    """An open search may itself contain browsable results.
    Require both a peer cue and an independent list vote from the reviewer.
    """
    return row["reviewer"] == "목록" and (
        (row["layer8"] == "modal" and row["overlay8"] == "peers")
        or (row["search_signal"] == "suggestions" and row["page8"] == "peers")
    )


def _resolve(row, *, original=False):
    if not row["reviewer"]:
        return {}
    state = row["search_state"]
    if state == "active":
        if not original and has_results(row):
            # When the reviewer used the page cue for products in a search
            # panel, do not recycle that same cue as its hidden background.
            page = row["page8"] if row["overlay8"] == "peers" else row["page4"]
            return {
                "predicted": "목록",
                "foreground": "목록",
                "is_banner": False,
                "modal_active": True,
                "background": fused.CUES.get(page, (None,))[0]
                if page != "peers"
                else None,
                "decision": "검색창이 열린 상태에서 8B가 여러 항목을 확인해 목록으로 판정했습니다.",
            }
        body = fused.CUES[row["page8"]][0] or fused.CUES.get(row["page4"], (None,))[0]
        return {
            "predicted": "기타",
            "is_banner": False,
            "modal_active": True,
            "foreground": "기타",
            "background": body,
            "decision": "검색 입력과 함께 열린 영역을 확인해 전면 검색 작업을 우선했습니다.",
        }
    if state == "inline" and row["visual_layer"] == "unknown":
        layers = [row["layer4"], row["layer8"]]
        adjusted = [
            "page"
            if layer == "modal" and row["overlay" + i] == "empty_search"
            else layer
            for layer, i in zip(layers, "48")
        ]
        if adjusted != layers:
            result = fused.decision(
                row["first"],
                row["reviewer"],
                "unknown",
                *adjusted,
                row["page4"],
                row["page8"],
                row["overlay4"],
                row["overlay8"],
            )
            result["decision"] = (
                "본문 입력란을 전면 검색창에서 제외했습니다. " + result["decision"]
            )
            return result
    return {}


def finish(first, review):
    row = banner.finish(first, review)
    row.update({k: first[k] for k in FIELDS})
    row.update(_resolve(row))
    return row


def validate(row, classes, *, original=False):
    # Replay the original votes first. Only the final arbitration may change.
    signal = row.get("search_signal")
    if (
        not isinstance(signal, str)
        or signal not in STATES
        or row.get("search_state") != STATES[signal]
        or (signal == "unavailable") != (row["banner_signal"] == "unavailable")
        or STATES[signal] == "active"
        and row["visual_layer"] != "panel"
    ):
        raise ValueError("검색 상태와 화면 근거가 다릅니다.")
    base = fused.decision(
        row["first"],
        row["reviewer"],
        row["visual_layer"],
        row["layer4"],
        row["layer8"],
        row["page4"],
        row["page8"],
        row["overlay4"],
        row["overlay8"],
    )
    if row["review_error"]:
        base["decision"] = "8B의 응답을 확인할 수 없어 첫 판정을 유지했습니다."
    high = banner.validate({**row, **base}, classes)
    expected = {**base, **_resolve(row, original=original)}
    if any(row.get(k) != v for k, v in expected.items()):
        raise ValueError("검색창 재검토 결과가 일치하지 않습니다.")
    return high

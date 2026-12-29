"""Detect an expanded search surface, then classify work within its bounds.

The detector never sees the labels, clicked controls or task predictions.
Only categorical evidence and normalized coordinates leave this module.
"""

import hashlib
import io
import re
from pathlib import Path

import numpy as np
from PIL import Image

import review_banner as banner
import review_fused as fused
import review_search as search

FIELDS = ("surface_kind", "task_signal", "search_task")
KINDS = ("bar", "side", "dialog", "expanded")
TASKS = ("items", "terms", "empty", "unclear")
HINT = re.compile(
    r"^(?:(?:q\s+)?(?:type here|start typing|type to search|what can we help you with)|검색어를 입력|찾고 계신)"
)
TERMS = re.compile(
    r"^(?:suggestions?|search terms?|keywords?|trending now|recommended searches|quick searches|추천어|인기 키워드)\b"
)
RESULT_LINK = re.compile(
    r"^(?:(?:view|show|see) (?:all )?(?:search )?results|전체 결과 보기|검색 결과 보기)"
)
ACTION = re.compile(
    r"\b(?:add to (?:bag|cart|basket)|shop now|quick (?:shop|view)|buy now|read more)\b|장바구니|바로 구매"
)
PRICE = re.compile(r"(?:[$£€¥₩]\s*\d|\d\s*(?:원|円|usd|eur|gbp|krw)\b)")
CREDENTIAL = re.compile(
    r"\b(?:password|enter (?:your )?e-?mail|subscribe|sign up for|select country)\b|비밀번호|이메일 주소"
)
NO_ITEMS = re.compile(
    r"\b(?:no (?:recent )?(?:results|matches|searches)|nothing found|start typing)\b|검색 결과가 없"
)


# Version 1 used the full candidate for task evidence. Replay its saved signals.
INITIAL_DIGEST = "55f6a1a3c4f5f61b041f46366cc4ade49a62cc22f68db5985eb31837a15f0967"


def settings(*, original=False):
    return {
        **search.settings(),
        "policy": "qwen-search-task-v1" if original else "qwen-search-task-v2",
        "trigger": "separate expanded surface from panel-local item and term evidence",
        "surface_sha256": INITIAL_DIGEST
        if original
        else hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def _side(gray, x):
    """Require a vertical divider with a header cut or dimming on the outside."""
    _h, w = gray.shape
    right = x > 0.53
    if not right and x > 0.32:
        return None
    side = gray if right else gray[:, ::-1]
    lo, hi = int(0.4 * w), int(min(0.9, x if right else 1 - x) * w)
    if hi <= lo:
        return None
    delta = np.abs(side[:, lo:hi] - side[:, lo - 1 : hi - 1])
    strengths = (delta > 19).mean(axis=0)
    col = int(np.argmax(strengths))
    edge = lo + col
    inside = side[:, edge + 1 :]
    if (
        strengths[col] > 0.55
        and search._shade(side[:, :edge])
        and (inside > 230).mean() > 0.54
    ):
        return [edge / w if right else 0.0, 0.0, 1 - edge / w, 1.0]
    return None


def _panel(gray, x, y):
    """Find a contrasting rectangular card enclosing the field, not the page header."""
    h, w = gray.shape
    idx = int(y * h)
    lo, hi = max(0, idx - int(0.10 * h)), min(h, idx + int(0.09 * h))
    delta = np.abs(np.diff(gray, axis=0)) > 25
    candidates = np.flatnonzero(delta[lo:idx].mean(axis=1) > 0.28) + lo
    for candidate in candidates:
        # Use native coordinates for validation before JSON conversion too.
        top = int(candidate)
        cols = np.flatnonzero(delta[top])
        left, right = int(cols[0]), int(cols[-1] + 1)
        width = right - left
        if (
            left < 0.035 * w
            or right > 0.965 * w
            or not left <= x * w < right
            or len(cols) < 0.89 * width
            or abs(x * w - left) > 0.22 * width
        ):
            continue
        end = np.flatnonzero(delta[hi:, left:right].mean(axis=1) > 0.88)
        if not len(end):
            continue
        bottom = int(hi + end[0])
        if bottom - top < 0.17 * h:
            continue
        # Both long borders must continue past the input itself.
        sides = np.abs(np.diff(gray[top + 1 : bottom], axis=1)) > 22
        if all(
            sides[:, max(0, c - 4) : c + 3].any(axis=1).mean() > 0.68
            for c in (left, right)
        ):
            return [left / w, top / h, width / w, (bottom - top) / h]
    return None


def _band(gray, y, extended):
    """Stop at the transition back to the page, below the field's own outline."""
    h, _w = gray.shape
    top = max(0.0, y - 0.066)
    start = int((y + (0.125 if extended else 0.074)) * h)
    cut = np.abs(np.diff(gray[start:], axis=0)) > 12
    edges = np.flatnonzero(cut.mean(axis=1) > 0.81)
    bottom = (int(edges[0]) + start + 1) / h if len(edges) else 1.0
    if not extended and bottom > y + 0.24:
        bottom = min(1.0, y + 0.15)
    return [0.0, top, 1.0, bottom - top]


def _locate(gray, lines):
    """Search for spatially related controls even when a glyph was lost by OCR."""
    queries = [
        r
        for r in lines
        if (search.QUERY.search(r[0]) or HINT.search(r[0]))
        and not search.SUGGEST.search(r[0])
        and not search.PANEL.search(r[0])
        and len(r[0]) < 75
        and r[2] < 0.57
    ]
    hints = [
        (a, b) for t, a, b, _ in lines if search.SUGGEST.search(t) or TERMS.search(t)
    ]
    # A low-contrast placeholder may disappear while both a results control
    # and the search history heading remain.
    for t, x, y, w in lines:
        if (
            RESULT_LINK.search(t)
            and y < 0.34
            and any(0.03 < b - y < 0.24 for _, b in hints)
        ):
            queries.append((t, x, y, w))
    for t, x, y, width in sorted(queries, key=lambda v: -v[2]):
        if t.startswith(("powered by", "search by ")):
            continue
        row = [
            (u, a)
            for u, a, b, _ in lines
            if abs(y - b) < 0.032
            and abs(x - a) > 0.032
            and len(u) > 2
            and not search.CLOSE.fullmatch(u)
        ]
        term = any(
            0.026 < b - y < 0.28 and (abs(a - x) < 0.36 or RESULT_LINK.search(t))
            for a, b in hints
        )
        outlined = search._field_edges(gray, x, y)
        side = _side(gray, x)
        if side and (outlined or term):
            return "drawer", side, "side", y
        panel = _panel(gray, x, y)
        if panel and (outlined or term or not row):
            return "suggestions" if term else "drawer", panel, "dialog", y
        # A second, outlined field in a separate column beyond a dark
        # navigation header indicates a side sheet even on a white page.
        if (
            x > 0.57
            and outlined
            and any(
                abs(y - b) < 0.044 and x - a > 0.16 and search.QUERY.search(u)
                for u, a, b, _ in queries
            )
        ):
            h, w = gray.shape
            start = int(max(0.35, x - 0.2) * w)
            strip = gray[: max(2, int((y + 0.03) * h)), start : int(x * w)]
            seams = (np.abs(np.diff(strip, axis=1)) > 70).mean(axis=0)
            if len(seams) and seams.max() > 0.82:
                left = (start + int(seams.argmax()) + 1) / w
                return "drawer", [left, 0.0, 1 - left, 1.0], "side", y
        close = any(
            search.CLOSE.fullmatch(u.strip(" ()[]"))
            and abs(b - y) < 0.052
            and (a > x + 0.14 or a < x - 0.04)
            for u, a, b, _ in lines
        )
        if len(row) > 1 or y > 0.42:
            continue
        if not close and (not row or term):
            close = any(
                search._cross(gray, min(0.65, x), y + shift)
                for shift in (0, -0.025, 0.025, -0.05, 0.05)
                if y + shift > 0
            )
        if not (close or (term and (outlined or not row))):
            continue
        if not search.QUERY.search(t) and not (
            term or (close and outlined and not row)
        ):
            continue
        if row and not (outlined or term or width > 0.12):
            continue
        # Long horizontal divisions after the toolbar delimit the panel.
        # An isolated dimmed page immediately under a bar belongs outside it.
        band = _band(gray, y, term)
        if not term and band[1] + band[3] >= y + 0.14 and outlined and close:
            long = _band(gray, y, True)
            if long[1] + long[3] < 1 and long[1] + long[3] > y + 0.32:
                region = gray[
                    int((y + 0.09) * gray.shape[0]) : int((y + 0.16) * gray.shape[0])
                ]
                if region.size and (region > 225).mean() > 0.72:
                    band = long
        kind = "expanded" if band[3] > 0.31 else "bar"
        return "suggestions" if term else "dismiss", band, kind, y
    signal, box = search._locate(gray, lines)
    if not box:
        return signal, None, "none", 0.0
    return (
        signal,
        box,
        "side" if box[2] < 1 else "expanded" if box[3] > 0.31 else "bar",
        box[1] + 0.09,
    )


def _inside(lines, box):
    x, y, w, h = box
    return [r for r in lines if x <= r[1] + r[3] / 2 <= x + w and y <= r[2] < y + h]


def _cards(gray, lines, box, y):
    """Require adjacent captions with distinct media above, separated by gutters."""
    height, width = gray.shape
    for _, x, b, _ in lines:
        if b - y < 0.23:
            continue
        peers = sorted(a for t, a, c, _ in lines if abs(c - b) < 0.017 and len(t) >= 3)
        if len(peers) < 3:
            continue
        band = gray[round((b - 0.17) * height) : round((b - 0.043) * height)]
        for i in range(len(peers) - 2):
            first, second, third = peers[i : i + 3]
            pitch = second - first
            if pitch < 0.1 * box[2] or abs(third - second - pitch) > 0.28 * pitch:
                continue

            def tile(left, right, band=band):
                return band[
                    :, round(left * width) : round(min(right, box[0] + box[2]) * width)
                ]

            if all(
                (im := tile(a, a + 0.65 * pitch)).size and np.std(im) > 13
                for a in (first, second, third)
            ) and all(
                (gap := tile(a - 0.22 * pitch, a)).size
                and np.min(np.std(gap, axis=0)) < 6
                for a in (second, third)
            ):
                return True
    return False


def _task_region(gray, box, field_y):
    """Exclude a page resuming under a floating toolbar, without changing the crop.

    A shelf of cards generally retains some of the panel background at its
    margins or between columns. Look for a sustained loss across nearly the
    full width, following a band of continuous panel background.
    """
    x, y, width, height = box
    h, w = gray.shape
    top, bottom = round(field_y * h), round((y + height) * h)
    span = max(3, round(0.037 * h))
    patch = gray[top:bottom, round(x * w) : round((x + width) * w)]
    if len(patch) < 4 * span or patch.shape[1] < 8:
        return box
    tone = np.median(patch[:span])
    match = (np.abs(patch - tone) < 14).mean(axis=1)
    rolling = np.convolve(match, np.ones(span) / span, mode="valid")
    # A single line, text or small thumbnail does not separate surfaces.
    boundary = (
        (rolling[: -3 * span] > 0.74)
        & (rolling[span : -2 * span] < 0.05)
        & (rolling[2 * span : -span] < 0.05)
        & (rolling[3 * span :] < 0.05)
    )
    cuts = np.flatnonzero(boundary)
    if len(cuts):
        end = (top + int(cuts[0]) + span) / h
        return [x, y, width, end - y]
    return box


def _task(gray, lines, box, field_y):
    box = _task_region(gray, box, field_y)
    lines = _inside(lines, box)
    body = [r for r in lines if r[2] > field_y + 0.025]
    if any(NO_ITEMS.search(t) for t, *_ in body):
        return "empty"
    for cue in (PRICE, ACTION):
        hits = [(x, b) for t, x, b, _ in body if cue.search(t)]
        if any(
            abs(x - a) > 0.07 * box[2] or abs(b - c) > 0.055
            for x, b in hits
            for a, c in hits
        ):
            return "items"
    if _cards(gray, body, box, field_y):
        return "items"
    if any(search.SUGGEST.search(t) or TERMS.search(t) for t, *_ in body):
        return "terms"
    if not body or box[3] < 0.22:
        return "empty"
    return "unclear"


def extract(raw, regions):
    edge = banner.identify(regions)
    lines = [
        (r["text"].casefold().strip(), r["x"], r["y"] + r["h"] / 2, r["w"])
        for r in regions
        if r["confidence"] >= 0.30 and 0 < r["h"] < 0.092
    ]
    with Image.open(io.BytesIO(raw)) as img:
        gray = np.asarray(img.convert("L"), dtype=np.int16)
    if min(gray.shape) < 48:
        return edge, "none", None, "none", "none"
    signal, box, kind, y = _locate(gray, lines)
    if not box:
        return edge, signal, None, "none", "none"
    internal = _inside(lines, box)
    if any(
        (CREDENTIAL.search(t) or search.PANEL.search(t)) and abs(b - y) < 0.092
        for t, a, b, w in internal
    ):
        return edge, "none", None, "none", "none"
    return edge, signal, box, kind, _task(gray, internal, box, y)


def prepare(raw, prediction, observation):
    if observation[0] == "unavailable":
        observation = observation, "unavailable", None, "none", "none"
    first = search.prepare(raw, prediction, observation[:3])
    first.update(surface_kind=observation[3], task_signal=observation[4])
    return first


def primary(raw, query, observe=lambda pid: None):
    def reader(data, watch):
        return banner.scan(data, watch, extract=lambda regions: extract(data, regions))

    return banner.primary(raw, query, observe, reader=reader, prepare_result=prepare)


def _resolve(row):
    if row["search_state"] != "active" or not row["reviewer"]:
        return {"search_task": "unknown"}
    items = row["task_signal"] == "items" or (
        row["task_signal"] == "unclear"
        and row["reviewer"] == "목록"
        and row["layer8"] == "modal"
        and row["overlay8"] == "peers"
    )
    if items:
        page = row["page8"] if row["overlay8"] == "peers" else row["page4"]
        background = fused.CUES.get(page, (None,))[0] if page != "peers" else None
        why = "검색창 안에서 개별 항목을 탐색할 수 있어 목록으로 판정했습니다."
    else:
        background = (
            fused.CUES[row["page8"]][0] or fused.CUES.get(row["page4"], (None,))[0]
        )
        why = "검색창 안에서 독립된 결과 목록을 확인하지 못해 검색어 입력으로 판정했습니다."
    label = "목록" if items else "기타"
    return {
        "search_task": "results" if items else "query",
        "predicted": label,
        "foreground": label,
        "background": background,
        "modal_active": True,
        "is_banner": False,
        "decision": why,
    }


def finish(first, review):
    row = search.finish(first, review)
    row.update(surface_kind=first["surface_kind"], task_signal=first["task_signal"])
    row.update(_resolve(row))
    return row


def validate(row, classes):
    active = row.get("search_state") == "active"
    if row.get("surface_kind") not in (KINDS if active else ("none",)) or row.get(
        "task_signal"
    ) not in (TASKS if active else ("none",)):
        raise ValueError("검색창 형태와 내부 작업 단서가 일치하지 않습니다.")
    # Reuse the gate and original model vote checks. Only the final decision
    # is replaced when a panel was found and its review succeeded.
    previous = {**row, **search._resolve(row)} if active and row["reviewer"] else row
    high = search.validate(previous, classes)
    if any(row.get(k) != v for k, v in _resolve(row).items()):
        raise ValueError("검색창 내부 작업 판정이 일치하지 않습니다.")
    return high

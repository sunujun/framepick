"""Conditional functional evidence from independent control regions."""

import re
import unicodedata

import numpy as np

# Generic control affordances. No URL, host or site name is read.
VOCAB = (
    "search find browse result sort view 탐색 검색 정렬",
    "manage settings option preferences controls adjust filter configure advanced 설정 필터 선택 조절",
    "min max range volume size speed color theme display duration units date time category",
    "edit write document format upload paste clear save compose export download 작성 저장 편집",
    "start play run generate create calculate convert check test submit apply 실행 시작 계산 변환 적용",
    "stats data total count price chart trend performance change rate report reports status 분석 지표 통계",
    "calendar date schedule upcoming event events month week day 일정 달력",
    "features try free benefits welcome started pricing solutions learn 소개 서비스",
    "about overview description details instructions information guide manual help documentation read 설명 안내",
    "sign log login account register signup password email 로그인 가입",
)
TAGS = (
    "checkbox radio range color select-one select-multiple combobox tablist switch",
    "number date month datetime-local time week",
    "text search url",
    "editor textarea editable textbox",
    "file submit form",
    "password email tel",
    "table row",
    "h1 h2 h3 p",
    "li link article",
    "video audio iframe canvas",
    "action button",
)


def features(ev, obj, items, primary, labels):
    def tokens(lines):
        return re.findall(
            r"[^\W\d_]+",
            unicodedata.normalize(
                "NFKC", " ".join(s[:96] for s in lines[:60] if isinstance(s, str))
            ).casefold(),
        )

    opts = [set(v.split()) for v in VOCAB]
    result = []

    def lex(lines):
        terms = tokens(lines)
        found = [sum(w in words for w in terms) for words in opts]
        return found + [len(terms), len(set(terms)), sum(t > 0 for t in found)]

    layout = ev.get("layout") or [""]
    hist = {
        k: int(v) for k, v in re.findall(r"([a-z0-9_-]+)=(\d{1,4})", layout[0][:750])
    }
    terms = ev.get("elements", [])[:80]
    fields = ev.get("fields", [])
    buttons = ev.get("actions", [])
    for counts in [hist, {t: terms.count(t) for t in terms}]:
        for family in TAGS:
            values = [counts.get(k, 0) for k in family.split()]
            result.extend((sum(values), sum(k > 0 for k in values)))
    for scope in (
        fields,
        buttons,
        ev.get("heading", []),
        layout[1:] + ev.get("samples", []),
    ):
        result.extend(lex(scope))

    def region(k):
        return [it for it in (obj or {}).get("items", [])[:120] if it.get("role") in k]

    groups = []
    for family in (
        ("toggle", "input"),
        ("button",),
        ("link",),
        ("heading", "list", "card"),
    ):
        boxes = np.asarray([it["box"] for it in region(family)], dtype=float).reshape(
            -1, 4
        )
        x, y, w, h = boxes.T
        n = len(x)
        body = (y + h / 2 > 0.16) & (x + w / 2 > 0.15) & (x + w / 2 < 0.85)
        result.extend(
            [
                n,
                sum(body),
                sum(y > 0.55),
                sum(w > 0.2),
                len(set(np.round(x, 1))),
                len(set(np.round(y, 1))),
            ]
        )
        groups.append(set(zip(np.floor((x + w / 2) * 3), np.floor((y + h / 2) * 3))))
    for i, grid in enumerate(groups):
        for other in groups[:i]:
            result.extend([len(grid & other), len(grid - other), len(other - grid)])
    for family in (
        ("header", "nav", "footer"),
        ("form", "main", "body"),
        ("aside", "dialog"),
    ):
        members = [s for s in items if s["scope"] in family]
        result.extend(
            [
                len(members),
                len({s["role"] for s in members}),
                sum(s["delta"]["changed"] for s in members),
                sum(s["delta"]["hidden"] + s["delta"]["revealed"] for s in members),
            ]
        )
    return np.r_[np.log1p(result), [float(primary == k) for k in labels]].astype("f")

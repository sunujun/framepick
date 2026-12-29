"""Local UI-role inference on contrast, text-line layout and intent tokens."""

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

TOKENS = {
    "search": r"\b(search|find|zoeken|suchen|buscar|recherch\w*|cerca)\b|검색|찾기|検索|搜索",
    "query": r"recent|popular|trending|suggestions?|queries|keywords?|history|type (?:to|at least)|no result|no search|추천 검색|인기 검색|최근 검색|검색어|입력|찾을 수 없",
    "keys": r"\b(?:esc|cancel|ctrl|cmd|navigate|select|close)\b|취소|닫기|키워드|닫아",
    "list": r"\b(?:results?|matches|collections?|products?|articles?|recommend\w*|suggested|categories|documents?|quick links?|related|all items|pages|best[ -]?seller|top picks)\b|관련|결과|추천 상품|상품|제품",
    "price": r"[$₩¥€£]|\d[,.]\d\d\b|\d원|\b(?:usd|eur|gbp|cad|aud)\b",
    "settings": r"cook[iıl1]e|consent|tracking|preferences|personaliz|necessary|statistics|advertis|choices|personal data|privacy|customi[zs]e|쿠키|개인정보|설정|추적|동의",
    "locale": r"country|region|language|location|geograph|currency|shipping to|deliver to|where (?:are|do)|국가|지역|배송지|언어|통화",
    "actions": r"accept|deny|reject|decline|manage|agree|allow|confirm|save|continue|permissions|동의|저장|허용|확인|거절|거부|선택",
    "form": r"e-?mail|newsletter|subscribe|sign[ -]?(?:up|in)|password|username|join|계정|이메일|구독|로그인",
    "menu": r"\b(?:shop|products|home|sale|store|about|contact|help|cart|bag|support|account|login|men|women|kids|blog|docs|more)\b|장바구니|고객센터|쇼핑|회원가입",
    "cta": r"\b(?:shop now|buy now|get started|discover|learn more|sign up|explore|try now|start free|read more)\b|자세히|시작하기|바로가기",
}
PATTERNS = tuple(re.compile(value) for value in TOKENS.values())


def tokens(regions):
    if regions is None:
        return None
    output = []
    for r in regions:
        if r["confidence"] < 0.25 or not 0 < r["h"] < 0.16:
            continue
        text = r["text"].strip().casefold()
        flags = [i for i, p in enumerate(PATTERNS) if p.search(text)]
        output.append([r["x"], r["y"], r["w"], r["h"], min(len(text), 120), flags])
    return output


VERSION = 1
WEIGHTS = Path(__file__).with_name("models") / "semantic_elements.json"
ROLES = ("settings", "results", "query", "inline", "background")


def _intent(lines, key):
    return [r for r in lines if tuple(TOKENS).index(key) in r[5]]


def _patch_features(patch):
    """Capture texture, flat runs, horizontal boundaries and text-like edges."""
    vertical = np.abs(np.diff(patch, axis=0))
    horizontal = np.abs(np.diff(patch, axis=1))
    edges = vertical > 22
    strokes = horizontal > 22
    return [
        patch.mean(),
        patch.std(),
        (patch > 225).mean(),
        (patch < 52).mean(),
        edges.mean(),
        strokes.mean(),
        (edges.mean(axis=1) > 0.60).sum(),
        (strokes.mean(axis=0) > 0.5).sum(),
        (np.ptp(patch, axis=0) < 24).mean(),
        (np.ptp(patch, axis=1) < 24).mean(),
        (np.mean(strokes, axis=1) > 0.16).mean(),
    ]


def _clusters(lines):
    """Greatest number of short aligned fragments, typical of tab and button rows."""
    short = [r for r in lines if r[4] < 26 and r[2] < 0.25]
    if not short:
        return 0
    ys = np.array([y + h / 2 for _, y, _, h, _, _ in short])
    return int((np.abs(ys[:, None] - ys) < 0.018).sum(0).max())


def features(gray, encoded):
    """Independent pixels and anonymous token positions, never learned proposal scores."""
    lines = (encoded or [])[:128]
    # Prefer search labels isolated from adjacent menu links in the top half.
    query = [r for r in _intent(lines, "search") if r[1] < 0.6]

    def neighbors(r):
        return (
            sum(abs(r[1] + r[3] / 2 - y - h / 2) < 0.03 for _, y, _, h, _, _ in lines)
            - 1
        )

    anchor = min(query, key=lambda r: (neighbors(r), r[1])) if query else None
    x, y, w, h = anchor[:4] if anchor else (0.4, 0.08, 0.2, 0.04)
    cy = y + h / 2
    band = [r for r in lines if abs(r[1] + r[3] / 2 - cy) < 0.035]
    lower = [r for r in lines if 0.04 < r[1] + r[3] / 2 - cy < 0.43]
    middle = [
        r
        for r in lines
        if 0.19 < r[1] + r[3] / 2 < 0.75 and 0.13 < r[0] + r[2] / 2 < 0.87
    ]
    out = [
        bool(anchor),
        len(query),
        neighbors(anchor) if anchor else -1,
        x if anchor else -1,
        y if anchor else -1,
        w if anchor else -1,
        h if anchor else -1,
        len(lines),
        len(band),
        len(lower),
        len(middle),
        _clusters(band),
        _clusters(lower),
        _clusters(middle),
    ]
    for block in (lines, band, lower, middle):
        out += [sum(z in r[5] for r in block) for z in range(len(TOKENS))]
        out += [
            sum(r[4] for r in block),
            sum(r[2] for r in block),
            max([r[3] for r in block] + [0]),
        ]
    # Relative location of currency, settings controls, names and navigation.
    for key in ("price", "query", "settings", "actions", "locale", "keys", "list"):
        group = _intent(lines, key)
        out += [min((r[1] for r in group), default=-1), _clusters(group)]
    # Resolve a local toolbar against the scene *behind* it. Downsampling bounds cost.
    height, width = gray.shape
    iy = ((np.arange(150) + 0.5) * height / 150).astype(int)
    ix = ((np.arange(240) + 0.5) * width / 240).astype(int)
    image = gray[np.ix_(iy, ix)].astype(np.int16)
    start = min(94, max(4, round(150 * cy)))
    entry = image[start - 4 : start + 5]
    body = image[start + 5 : start + 54]
    side = np.concatenate((image[22:118, :34], image[22:118, -34:]), axis=1)
    center = image[22:118, 68:172]
    for patch in (entry, body, image[:30], center, side, image[90:]):
        out.extend(_patch_features(patch))
    out += [
        center.mean() - side.mean(),
        (center > 225).mean() - (side > 225).mean(),
        entry.mean() - body.mean(),
        entry.std() - body.std(),
    ]
    # Horizontal distribution of repeated high-contrast items under a search label.
    for block in (entry, body, center):
        histogram = (np.abs(np.diff(block, axis=0)) > 30).mean(axis=0)
        out.extend((histogram.max(), histogram.std(), np.mean(histogram < 0.05)))
    return np.asarray(out, dtype=np.float32)


def _inside(found, lines):
    # Descriptive flags only. Do not allow scores of a previously trained detector
    # to influence out-of-fold validation of this independent role classifier.
    box = found.get("search", (0, None))[1]
    inside = []
    if box is not None:
        l, t, w, h = box
        inside = [
            r
            for r in (lines or [])
            if l <= r[0] + r[2] / 2 <= l + w and t <= r[1] + r[3] / 2 <= t + h
        ]
    return {
        "settings": bool(_intent(inside, "settings") or _intent(inside, "locale")),
        "query": bool(_intent(inside, "search") or _intent(inside, "query")),
        "results": bool(_intent(inside, "price") or _intent(inside, "list")),
        "menu": bool(_intent(inside, "menu")),
    }


def unpack(raw):
    model = json.loads(raw)
    if (
        model.get("version") != VERSION
        or model.get("roles") != list(ROLES)
        or not model.get("trees")
    ):
        raise ValueError("영역 의미 모델의 버전과 유형을 확인하세요.")
    return model


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    return unpack(raw), hashlib.sha256(raw).hexdigest()


def predict_proba(model, x):
    if len(x) != model["width"]:
        raise ValueError("영역 의미 모델의 입력 수가 다릅니다.")
    votes = []
    for tree in model["trees"]:
        node = tree[0]
        while node[0] >= 0:
            node = tree[node[2] if float(x[node[0]]) <= node[1] else node[3]]
        votes.append(node[1:])
    return np.mean(votes, axis=0)


def predict(gray, found, regions):
    """Estimate the visible UI's role. Scores rank alternatives, not calibrated odds."""
    encoded = tokens(regions)
    model, _ = load()
    probs = predict_proba(model, features(gray, encoded))
    scores = {role: round(float(v), 6) for role, v in zip(ROLES, probs, strict=True)}
    role = max(scores, key=scores.get)
    return {
        "role": role,
        "score": scores[role],
        "scores": scores,
        "inside": _inside(found, encoded),
    }

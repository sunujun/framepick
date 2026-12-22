"""Local screenshot features, candidate labels and layout checks.

The Vision helper sees only the normalized screenshot, via stdin. It returns
Korean/English OCR rectangles and Apple's image feature print. A deterministic
layout/color fallback keeps the library usable on machines without Vision.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from threading import Lock, Semaphore

import numpy as np
from PIL import Image, ImageOps

_COMPILE = Lock()
_INFERENCE = Semaphore(2)
_HELPER = Path(__file__).with_suffix(".swift")
CATEGORIES = (
    "대시보드",
    "목록",
    "상세",
    "로그인",
    "설정",
    "편집",
    "캘린더",
    "랜딩",
    "도구",
    "기타",
)


def _binary() -> Path:
    digest = hashlib.sha256(_HELPER.read_bytes()).hexdigest()[:16]
    cache = Path.home() / "Library" / "Caches" / "Framepick"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    binary = cache / ("vision-" + digest)
    with _COMPILE:
        if not binary.is_file():
            with tempfile.TemporaryDirectory(dir=cache) as scratch:
                dest = Path(scratch) / "helper"
                subprocess.run(
                    ["/usr/bin/swiftc", str(_HELPER), "-o", str(dest)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=60,
                )
                dest.replace(binary)
    return binary


def _vision(image):
    if sys.platform != "darwin" or os.environ.get("FRAMEPICK_VISION") == "off":
        return [], [], False
    try:
        binary = _binary()
        buf = io.BytesIO()
        image.save(buf, format="PNG", compress_level=1)
        with _INFERENCE:
            run = subprocess.run(
                [str(binary)],
                input=buf.getvalue(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=55,
                check=True,
            )
        obj = json.loads(run.stdout)
        return obj["vector"], obj["regions"], obj["recognized"]
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, ValueError):
        return [], [], False


def _luma(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def _palette(image):
    q = image.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
    values = q.getpalette()
    ordered = sorted(q.getcolors(), reverse=True)
    colors = []
    for gap in (43, 16, 1):
        for count, i in ordered:
            candidate = values[3 * i : 3 * i + 3]
            if all(math.dist(candidate, c) >= gap for c in colors):
                colors.append(candidate)
            if len(colors) >= 5:
                break
        if len(colors) >= 5:
            break
    return [f"#{c[0]:02X}{c[1]:02X}{c[2]:02X}" for c in colors]


def _unit(v):
    v = np.asarray(v, dtype=np.float32).reshape(-1)
    return v / max(float(np.linalg.norm(v)), 1e-8)


# 4×4 mean RGB + luminance with their complements, 8×8 edges, visual model vector.
# Keep the fixed first 192 numbers available even without an Apple feature print.
def _vector(rgb, gray, features):
    y = (
        np.concatenate([rgb, gray[:, :, None]], axis=2)
        .reshape(4, 32, 4, 32, 4)
        .mean((1, 3))
    )
    edge = np.abs(np.diff(gray, axis=0, prepend=gray[:1])) + np.abs(
        np.diff(gray, axis=1, prepend=gray[:, :1])
    )
    layout = np.stack([y, 1 - y], axis=-1)
    contrast = edge.reshape(8, 16, 8, 16).mean((1, 3))
    return (
        np.concatenate([_unit(layout), _unit(contrast), _unit(features)])
        .round(6)
        .tolist()
    )


def similarity(a, b):
    """Visual-neighborhood score, not a calibrated probability."""
    if a is None or b is None or len(a) < 192 or len(b) < 192:
        return 0.0
    x, y = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    if (
        x.ndim != 1
        or y.ndim != 1
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
    ):
        return 0.0
    if np.array_equal(x, y):
        return 1.0
    light = float(x[:128] @ y[:128])
    edges = float(x[128:192] @ y[128:192])
    score = (
        0.45 * light + 0.55 * edges
        if np.any(x[128:192]) or np.any(y[128:192])
        else light
    )
    if x.size == y.size and x.size > 192:
        cosine = float(x[192:] @ y[192:])
        score = 0.36 * score + 0.64 * max(0.0, (cosine - 0.55) / 0.45)
    return round(min(1.0, max(0.0, score)), 5)


_GUIDANCE = {
    "대시보드": (
        "지표의 변화 방향 표시",
        "색상과 함께 증감 기호, 단위, 비교 기간을 표시하세요. 그래프 없이도 변화를 이해할 수 있는지 확인하세요.",
    ),
    "목록": (
        "검색 결과와 선택 유지",
        "상세 화면에서 돌아왔을 때 검색어, 필터, 목록 위치가 복원되는지 확인하세요.",
    ),
    "상세": (
        "다음 행동의 위치",
        "긴 본문을 읽고 나서 목록으로 돌아가거나 핵심 작업을 이어갈 수 있는지 확인하세요.",
    ),
    "로그인": (
        "키보드가 열렸을 때",
        "모바일에서 키보드가 열린 상태로 다음 입력란과 제출 버튼, 입력 오류 안내가 보이는지 확인하세요.",
    ),
    "설정": (
        "변경한 값의 저장 방식",
        "설정 변경이 즉시 반영되는지, 별도 저장이 필요한지 조작 직후 안내하세요.",
    ),
    "편집": (
        "편집 내용 복구",
        "변경한 내용이 있을 때 뒤로 가거나 창을 닫아도 작업을 복구할 수 있는지 점검하세요.",
    ),
    "캘린더": (
        "선택한 날짜 구분",
        "오늘, 선택한 날짜, 일정이 있는 날짜를 테두리와 기호로도 구분할 수 있게 해 보세요.",
    ),
    "랜딩": (
        "첫 화면의 핵심 동작",
        "좁은 화면과 큰 글씨 설정에서도 첫 행동을 안내하는 링크가 제목 다음에 자연스럽게 보이는지 확인하세요.",
    ),
}


def retarget(report, category):
    """Keep guidance relevant when human review or personal labels change the type."""
    result = {**report, "category": category}
    if category == report["category"] or "suggestions" not in report:
        return result
    titles = {t for t, _ in _GUIDANCE.values()} | {"화면 범위 확인"}
    items = [s for s in report["suggestions"] if s["title"] not in titles]
    if category in _GUIDANCE:
        title, detail = _GUIDANCE[category]
        items.append({"title": title, "detail": detail})
    return {**result, "suggestions": items[:5]}


def personalize(report, examples):
    """Apply distance-weighted nearest neighbors from verified labels only."""
    neighbors = sorted(
        (
            (similarity(report["embedding"], v), c)
            for v, c in examples
            if c in CATEGORIES
        ),
        reverse=True,
    )[:5]
    relevant = [(s, c) for s, c in neighbors if s >= 0.80]
    if not relevant:
        return report
    votes = Counter()
    for score, label in relevant:
        votes[label] += (score - 0.78) ** 2
    winner, strength = votes.most_common(1)[0]
    if strength < sum(votes.values()) * 0.7 or (
        len(relevant) < 2 and relevant[0][0] < 0.93
    ):
        return report
    note = f"직접 확인한 유사 화면 {len(relevant)}개의 분류를 반영했습니다."
    return {
        **retarget(report, winner),
        "evidence": [note, *report["evidence"]],
        "personalized": True,
    }


_PATTERNS = {
    "로그인": (
        r"로그인|회원가입|sign.?in|log.?in|register|인증번호",
        r"비밀번호|password|이메일|e.?mail|계정찾기|소셜계정",
    ),
    "대시보드": (
        r"대시보드|dashboard|검증결과|성능비교|데이터분석|통계|analytics|overview|매출",
        r"소요시간|전송량|실행기록|통과|분석|증가|평균|그래프|차트|추이|누적|일간|월간|매출",
    ),
    "목록": (
        r"목록|리스트|할일|진행중|내작업|검색결과|장바구니|라이브러리|갤러리|library|inbox|(?<!dash)board|보드|전체보기",
        r"검색|필터|정렬|모아보기|결과|항목|검토중|작업|프로젝트|sort|filter",
    ),
    "캘린더": (
        r"캘린더|calendar|시간표|월간일정|주간일정|일정표",
        r"월요일|화요일|일요일|월화수목금|일월화수목|today|tue|wed|목요일|토요일",
    ),
    "편집": (
        r"글쓰기|편집기|수정하기|새글|새문서|작성하기|새작업|editor|compose|제목입력|회의노트|회의록",
        r"제목|내용|작성|임시저장|저장|취소|미리보기|publish|save|cancel",
    ),
    "설정": (
        r"설정|settings|환경설정|계정관리|preferences",
        r"알림|프로필|보안|비밀번호|권한|계정|언어|개인정보|테마|notifications|account|security|language|darkmode|preferences",
    ),
    "랜딩": (
        r"시작하기|무료체험|포트폴리오|이력서|개발자|portfolio|developer|getstarted|tryfree|welcometo|시작해",
        r"자세히보기|다운로드|공식|문의|연락처|소개|안녕하세요|경력|about|contact|explore|가입",
    ),
    "상세": (
        r"상세|상품정보|주문정보|상세보기|detail|구매하기|프로젝트소개|장바구니담기",
        r"설명|리뷰|후기|배송|판매자|옵션|공유|링크|제작|작성일|개인프로젝트|수정일",
    ),
}


def _labels(regions, sidebar, theme, shape):
    rows = [re.sub(r"\s+", "", r["text"].lower()) for r in regions]
    full = "\n".join(rows)
    # Headings matter more than the same word in a side menu or body copy.
    largest = sorted(range(len(regions)), key=lambda i: regions[i]["h"], reverse=True)[
        :5
    ]
    heading = "\n".join(rows[i] for i in largest)
    scores = {}
    for name, (title, signs) in _PATTERNS.items():
        hits = {m.group() for m in re.finditer(title, full)}
        hints = {m.group() for m in re.finditer(signs, full)}
        scores[name] = (
            (
                2 * bool(hits)
                + min(2, max(0, len(hits) - 1))
                + min(3, len(hints))
                + 3 * bool(re.search(title, heading))
            )
            if hits
            else 0
        )
    kanban = len(re.findall(r"할일|진행중|검토중|완료", full)) >= 3 and "보드" in full
    markdown = len(re.findall(r"(?m)^#{1,4}[가-힣a-z]", full)) >= 2
    date_range = bool(re.search(r"\d+월\d+일[-~–](?:\d+월)?\d+일", full))
    if markdown:
        scores["편집"] += 9
    if date_range and re.search(r"타임라인|월간|주간|일정", full):
        scores["캘린더"] += 9
    if kanban:
        scores["목록"] += 6
    # Account settings often contain both "Password" and "Sign In & Security".
    auth_form = any(
        re.fullmatch(r"로그인|회원가입|sign.?in|log.?in|register|인증번호", row)
        for row in rows
    )
    if re.search("비밀번호|password", full) and auth_form:
        scores["로그인"] += 4
    if re.search(
        r"개인프로젝트|프로젝트개요|상세설명|담당업무|구매하기|장바구니담기", full
    ):
        scores["상세"] += 6
    if re.search(r"시간표|캘린더|calendar", heading):
        scores["캘린더"] += 3
    if (
        re.search(r"차트|검증결과|성능비교|통계|대시보드", full)
        and scores["대시보드"] >= 4
    ):
        scores["대시보드"] += 3
    category = max(scores, key=scores.get)
    if scores[category] < 3:
        category = "목록" if len(rows) >= 25 else "기타"
    components = []
    if markdown:
        components.append("마크다운")
    if date_range and category == "캘린더":
        components.append("일정표")
    if kanban:
        components.append("칸반 보드")
    if sidebar:
        components.append("사이드바")
    for label, pattern in [
        ("차트", r"소요시간|성능비교|전송량|차트|그래프|추이|증감|chart"),
        ("검색", r"검색|search"),
        ("필터", r"필터|filter|정렬|sort"),
        ("카드", r"카드|할일|진행중|(?<!dash)board|상품목록"),
        ("탭", r"탭|타임라인|변경파일|상세정보|최근기록"),
        ("드롭다운", r"전체결과|기본순|정렬기준|선택하세요"),
        ("입력 폼", r"입력하|이메일주소|emailaddress|(?m:^password$|^비밀번호$)"),
        (
            "버튼",
            r"저장|다음|시작하기|가입|(?m:^로그인$|^signin$|^login$)|실행|다운로드|구매|취소",
        ),
        ("테이블", r"행선택|열선택|파일명|테이블|표시할열"),
        ("가격", r"[\d,]{3,}원|[$€₩]\d"),
        ("알림", r"알림|notification"),
        ("내비게이션", r"연락처|웹프로젝트|home|뒤로가기|내작업"),
    ]:
        if label == "입력 폼" and category == "설정":
            continue
        if re.search(pattern, full):
            components.append(label)
    labels = components[:7] + [theme, shape]
    reason = (
        ""
        if category == "기타"
        else next((s.group() for s in re.finditer(_PATTERNS[category][0], full)), "")
    )
    if category == "편집" and markdown:
        reason = "마크다운 제목"
    if category == "캘린더" and date_range:
        reason = "날짜 범위"
    return category, labels, reason


def _suggestions(regions, width, height, category, theme, sidebar):
    # A screenshot has no CSS scale, role information or actual hit targets.
    # Report observable geometry, never inferred font sizes or WCAG failures.
    signals = [
        r for r in regions if len(r["text"].strip()) >= 2 and r["confidence"] >= 0.5
    ]
    issues = []

    def add(title, detail):
        issues.append({"title": title, "detail": detail})

    close = [
        r
        for r in signals
        if min(r["x"], 1 - r["x"] - r["w"]) * width < max(3, 0.006 * width)
    ]
    if close:
        proximity = math.ceil(max(3, 0.006 * width))
        add(
            "가장자리 글자 확인",
            f"‘{close[0]['text'][:16]}’ 등 문자 영역 {len(close)}개가 화면 좌우 끝에서 {proximity}px 이내에 있습니다. 긴 제목과 번역 문구도 잘리지 않는지 확인하세요.",
        )
    if signals:
        sizes = np.array([r["h"] * height for r in signals])
        # Restrict this signal to rendered image pixels to avoid relying on guessed DPR.
        tiny = [r for r, size in zip(signals, sizes) if size < 13]
        if len(tiny) >= 2:
            add(
                "작은 글자의 가독성",
                f"‘{tiny[0]['text'][:16]}’ 등 문자 영역 {len(tiny)}개가 원본 이미지에서 높이 13px 미만입니다. 실제 기기의 글자 확대 설정에서도 보조 문구를 읽을 수 있는지 확인하세요.",
            )
        tight = []
        for i, a in enumerate(signals):
            for b in signals[:i]:
                overlap = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
                if overlap < min(a["w"], b["w"]) * 0.62:
                    continue
                gap = max(a["y"], b["y"]) - min(a["y"] + a["h"], b["y"] + b["h"])
                if 0 <= gap < min(a["h"], b["h"]) * 0.16:
                    tight.append((a, b))
        if len(tight) >= 3:
            add(
                "좁은 세로 간격",
                f"‘{tight[0][0]['text'][:12]}’ 주변을 포함해 {len(tight)}곳의 세로 간격이 글자 영역 높이의 16% 미만입니다. 행을 선택하는 목록이라면 터치 영역이 겹치지 않는지 확인하세요.",
            )
        # A scrolling capture may span many viewports.
        if len(signals) > 55 * max(1, height / (width * 2.3)):
            add(
                "정보가 많은 화면",
                f"문자 영역 {len(signals)}개가 인식됐습니다. 주요 작업 한 가지와 핵심 수치를 먼저 찾을 수 있도록 보조 정보의 크기와 위치를 조정해 보세요.",
            )
    if sidebar:
        add(
            "좁은 화면에서 메뉴 전환",
            "왼쪽에 메뉴로 보이는 세로 영역이 있습니다. 메뉴를 접어도 본문에서 선택한 항목과 스크롤 위치가 유지되는지 확인하세요.",
        )
    if category in _GUIDANCE:
        add(*_GUIDANCE[category])
    if theme == "다크" and signals:
        add(
            "어두운 배경의 보조 정보",
            "보조 문구와 비활성 상태가 구분되는지 낮은 밝기와 밝은 실외에서 점검해 보세요.",
        )
    if not issues:
        add(
            "화면 범위 확인",
            "식별할 수 있는 화면 단서가 적습니다. 본문과 내비게이션이 함께 보이는 캡처로 비교해 보세요.",
        )
    return issues[:5]


def _rgb(source):
    if "A" not in source.getbands() and "transparency" not in source.info:
        result = source.convert("RGB")
    else:
        rgba = source.convert("RGBA")
        result = Image.new("RGB", source.size, "white")
        result.paste(rgba, mask=rgba.getchannel("A"))
    result.info.clear()
    return result


def _scroll_text(path, width, height):
    """Fit a tall screenshot into one bounded OCR pass, keeping page order.

    Small overlap lets a line straddle the page break. Only retain boxes whose
    centers belong to that page; map them back to the original vertical view.
    """
    count = min(12, math.ceil(math.sqrt(height / width)))
    gutter = 32
    page_width = min(
        width,
        (2600 - gutter * (count - 1)) // count,
        int(2400 * count * width / height),
    )
    if page_width < 96:
        return []
    scaled_height = math.ceil(height * page_width / width)
    page_height = math.ceil(scaled_height / count)
    margin = min(72, max(12, round(page_height * 0.035)))
    stride = page_width + gutter
    with Image.open(path) as original:
        ImageOps.exif_transpose(original, in_place=True)
        scaled = _rgb(
            original.resize((page_width, scaled_height), Image.Resampling.LANCZOS)
        )
    sheet = Image.new(
        "RGB",
        (stride * count - gutter, page_height + 2 * margin),
        scaled.getpixel((0, 0)),
    )
    for i in range(count):
        start = max(0, i * page_height - margin)
        stop = min(scaled_height, (i + 1) * page_height + margin)
        sheet.paste(
            scaled.crop((0, start, page_width, stop)),
            (i * stride, margin if not i else 0),
        )
    _, boxes, _ = _vision(sheet)
    pages = [[] for _ in range(count)]
    for box in boxes:
        x, y = box["x"] * sheet.width, box["y"] * sheet.height
        w, h = box["w"] * sheet.width, box["h"] * sheet.height
        page = int(x // stride)
        if (
            x + w > page * stride + page_width + 1
            or not margin <= y + h * 0.5 < margin + page_height
        ):
            continue
        left = (x - page * stride) / page_width
        top = max(0, (page * page_height + y - margin) / scaled_height)
        if left >= 1 or top >= 1:
            continue
        pages[page].append(
            {
                **box,
                "x": left,
                "y": top,
                "w": min(1 - left, w / page_width),
                "h": min(1 - top, h / scaled_height),
            }
        )
    return [box for page in pages for box in page]


def analyze(path: Path):
    """Return a JSON-compatible report. The caller owns storage and feedback."""
    with Image.open(path) as original:
        width, height = original.size
        if width * height > 40_000_000:
            raise ValueError("이미지는 4천만 화소까지 분석할 수 있습니다.")
        original.thumbnail((2600, 2600), Image.Resampling.LANCZOS)
        source = ImageOps.exif_transpose(original)
        rotated = source.size != original.size
        if rotated:
            width, height = height, width
        rgb = _rgb(source)
    features, regions, recognized = _vision(rgb)
    scroll_text = False
    # Use the original full-screen print and pixel grid for similarity. Only
    # the text pass changes on long screenshots that would lose small glyphs.
    if recognized and height > 2600 and height >= 3 * width and len(regions) < 300:
        boxes = _scroll_text(path, width, height)
        if len(boxes) > len(regions):
            regions = boxes
            scroll_text = True
    palette = _palette(rgb.resize((256, 256), Image.Resampling.NEAREST))
    samples = (
        np.asarray(rgb.resize((128, 128), Image.Resampling.BOX), dtype=np.float32)
        / 255.0
    )
    gray = _luma(samples)
    dark, light = float((gray < 0.34).mean()), float((gray > 0.79).mean())
    theme = "다크" if dark > 0.55 else "라이트" if light > 0.55 else "혼합"
    shape = (
        "세로형"
        if height > 1.15 * width
        else "가로형"
        if width > 1.15 * height
        else "정방형"
    )
    diff = np.abs(np.diff(gray, axis=1))
    boundaries = (diff[:, 12:39] > 0.028).mean(axis=0)
    sidebar = bool(
        width >= height
        and boundaries.max() > 0.65
        and sum(r["x"] < 0.23 and r["x"] + r["w"] < 0.3 for r in regions) >= 3
    )
    category, tags, reason = _labels(regions, sidebar, theme, shape)
    evidence = []
    if reason:
        evidence.append(f"‘{reason}’ 등 화면 문구로 유형을 추정했습니다.")
    if recognized:
        source_note = "긴 화면을 나눠 " if scroll_text else ""
        evidence.append(f"{source_note}문자 영역 {len(regions)}개를 인식했습니다.")
    else:
        evidence.append(
            "문자 인식을 사용할 수 없어 이미지의 색상과 배치 정보만 활용했습니다."
        )
    if max(dark, light) > 0.55:
        bg = "어두운" if dark > light else "밝은"
        evidence.append(
            f"{bg} 색상 영역이 화면의 약 {round(100 * max(dark, light))}%입니다."
        )
    if sidebar:
        evidence.append("왼쪽 메뉴와 본문 사이에 세로 경계가 감지됐습니다.")
    return {
        "category": category,
        "tags": tags,
        "colors": palette,
        "text": "\n".join(r["text"] for r in regions)[:18000],
        "embedding": _vector(samples, gray, features),
        "suggestions": _suggestions(regions, width, height, category, theme, sidebar),
        "engine": "Apple Vision · OCR"
        if recognized and features
        else "Apple Vision"
        if recognized or features
        else "색상·레이아웃",
        "evidence": evidence,
        "regions": regions,
        "theme": theme,
    }

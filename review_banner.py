"""Local edge text, image structure and bounded review latency for integrated Qwen.

The text is ephemeral. Only the kind and region of a corroborated notice
enter the decision. No recognized strings are sent to Qwen or the tracker.
"""
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import banner_geometry
import review_fused as fused
import vision

MAX_REVIEWS = 3
TARGET_MS = 8000
OCR_TIMEOUT = 2.5
SLOW_MS = 8000
FIELDS = ("banner_signal", "banner_position", "scan_ms", "scan_overlap_ms", "wait_guard")
SIGNALS = ("consent", "notice", "offer")

# Look for meaningful phrases and corroborating controls. A link labelled
# "privacy policy" in a footer or one "accept" button is insufficient.
COOKIES = re.compile(r"cook[iıl1]es?|쿠키|🍪|browser storage|tracking technologies|consent choices|collect.{1,20}personal data|개인정보.{0,10}동의")
CHOICE = re.compile(r"accept|decline|reject|deny|allow|consent|preferences|manage|agree|got it|opt out|ok\b|customi[sz]e|동의|거부|허용|설정|확인|akzeptier|ablehnen|accepter|refuser|aceptar|rechazar")
CONTEXT = re.compile(r"we\s*use|uses?\b|website|experience|analy[sz]|personaliz|privacy|necessary|consent|advertis|browsing|stored|device|사용|분석|개인화|저장|사용자|wir verwenden|utilisons|utilizamos")
OFFER = re.compile(r"free (?:shipping|delivery)|\d+\s*%\s*(off|할인)|promo code|무료\s*배송|쿠폰|use code|save \d+%")
NOTICE = re.compile(r"temporary|scheduled maintenance|will (?:be |remain )?(?:closed|open|unavailable)|service disruption|browser.+support|점검 안내|일시 중단|임시 휴|운영시간 변경")


def settings():
    return {
        **fused.settings(), "policy": "qwen-banner-review-v1",
        "window_target_ms": TARGET_MS, "window_max_reviews": MAX_REVIEWS,
        "trigger": "fused with local edge text, contrast and predicted queue age",
        "ocr_sha256": hashlib.sha256(vision._HELPER.read_bytes()).hexdigest(),
        "edge_policy_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "ocr_timeout_ms": int(OCR_TIMEOUT * 1000),
        "memory_scope": "peak concurrent Qwen + local Vision helper, 25ms",
    }


def identify(regions):
    """Find an edge-localized announcement. Return no recognized text."""
    lines = [(r["text"].casefold(), r["x"], r["y"], r["w"], r["h"]) for r in regions
             if r["confidence"] >= 0.30 and 0 < r["h"] < 0.105]
    # A central consent panel can have a bottom row of choices too.
    central = any(COOKIES.search(t) and 0.25 < y < 0.63 and x < 0.55 and x+w > 0.45
                  for t, x, y, w, _ in lines)
    for top in (False, True):
        edge = [r for r in lines if (r[2] < 0.18 if top else r[2] > 0.66)]
        text = " ".join(r[0] for r in edge)
        matches = [r for r in edge if COOKIES.search(r[0]) or CHOICE.search(r[0])]
        # A small card can leave only its button in the bottom third.
        # Require a separate, aligned consent explanation on the same side.
        if not top and not central and len(matches) == 1:
            action, left, _, width, _ = matches[0]
            if CHOICE.search(action) and (left + width < .46 or left > .54):
                for title, x, y, w, _ in lines:
                    if (.44 < y <= .66 and min(x+w, left+width) > max(x, left)
                            and (x > .52 if left > .54 else x+w < .48)
                            and COOKIES.search(title) and CONTEXT.search(title)):
                        return "consent", "corner", None
        if (matches and not central and COOKIES.search(text) and (CHOICE.search(text) or CONTEXT.search(text))
                and (len(matches) > 1 or len(text) > 42 and len(matches[0][0]) > 24)):
            x1 = min(r[1] for r in matches)
            x2 = max(r[1]+r[3] for r in matches)
            corner = x2 < 0.46 or x1 > 0.54
            if corner and not top:
                # A narrow floating card can begin closer to the middle.
                nearby = [r for r in lines if r[2] > 0.44
                          and (r[1] > .52 if x1 > .54 else r[1]+r[3] < .48)]
                if any(COOKIES.search(r[0]) or CHOICE.search(r[0]) for r in nearby if r[2] < .66):
                    return "consent", "corner", None
            extent = max(r[2]+r[4] for r in matches) if top else 1-min(r[2] for r in matches)
            return "consent", "top" if top else "bottom", min(.35, extent+.045)
    for text, x, y, w, h in lines:
        if h <= .052 and (y < .065 or y > .915) and w >= .21 and len(text) >= 16:
            signal = "notice" if NOTICE.search(text) else "offer" if OFFER.search(text) else None
            if signal:
                return signal, "top" if y < .5 else "bottom", min(.15, (y+h if y < .5 else 1-y)+.025)
    return "none", None, None


def warmup():
    """Initialize the recognizer once for a batch. No screenshot is used."""
    image = Image.new("RGB", (864, 540), "white")
    ImageDraw.Draw(image).text((24, 464), "Framepick local recognition", fill="black")
    data = io.BytesIO()
    image.save(data, format="JPEG")
    start = time.perf_counter()
    signal, _, _ = scan(data.getvalue(), lambda pid: None, timeout=30)
    return round((time.perf_counter()-start)*1000, 2), signal != "unavailable"


def scan(raw, observe, *, timeout=OCR_TIMEOUT, extract=None):
    if sys.platform != "darwin" or os.getenv("FRAMEPICK_VISION") == "off":
        return "unavailable", None, None
    try:
        with subprocess.Popen([str(vision._binary()), "--edges"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            try:
                observe(process.pid)
                reply, _ = process.communicate(input=raw, timeout=timeout)
            except BaseException:
                process.kill()
                process.wait()
                raise
            finally:
                observe(None)
        obj = json.loads(reply)
        if not process.returncode and obj["recognized"]:
            return (extract or identify)(obj["regions"])
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, ValueError, IndexError):
        pass
    return "unavailable", None, None


def _body_visible(raw, position):
    # Dimmed or washed-out pages and full-height drawers need the entire
    # scene. Do not confuse a consent footer behind a dialog with the task.
    with Image.open(io.BytesIO(raw)) as image:
        image.thumbnail((256, 256))
        gray = np.asarray(image.convert("L"))
    h, w = gray.shape
    body = gray[int(h*.3):] if position == "top" else gray[:int(h*.62)]
    bright = (body > 232).mean()
    if np.std(body) < 14 or (bright < .004 and position != 'top'):
        return False
    sides = [(part > 232).mean() for part in (body[:, :w//5], body[:, -w//5:])]
    if min(sides) < .005 and max(sides) > .92:
        return False
    if max(sides) < .08 and bright > .25:
        return False
    return True


def prepare(raw, prediction, observation, *, check_search=False):
    first = fused.prepare(raw, prediction)
    signal, position, extent = observation
    box = first["modal_box"]
    # A central dialog outranks a notice at the edge. Only panels confined
    # to that edge can be reclassified by text and contrast together.
    same_edge = not box or (box[1] >= .65 if position != "top" else box[1]+box[3] <= .28)
    other_task = (first["layer"] == "modal" and first["overlay"] in
                  {"credentials", "transaction", "subscription", "empty_search"}
                  and not ((check_search or position == "corner") and first["overlay"] == "empty_search"))
    if (signal in SIGNALS and same_edge and not other_task
            and _body_visible(raw, position)):
        strip = None if position == "corner" else [
            0., 0. if position == "top" else 1-extent, 1., extent
        ]
        reason = fused.gate(first["confidence"], "banner", first["layer"],
                            first["category"], first["overlay"])
        first.update(visual="banner", modal_box=None, banner_box=strip,
                     reason=reason, reviewed=bool(reason))
    first.update(banner_signal=signal, banner_position=position)
    return first


def primary(raw, query, observe=lambda pid: None, *, reader=None, prepare_result=None):
    """Overlap the local helper with one 4B request, never another Qwen."""
    def check():
        start = time.perf_counter()
        observation = (reader or scan)(raw, observe)
        return observation, start, time.perf_counter()

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(check)
        start = time.perf_counter()
        answer = query()
        end = time.perf_counter()
        observation, left, right = future.result()
    result = (prepare_result or prepare)(raw, answer, observation)
    result.update(scan_ms=round((right-left)*1000, 2),
                  scan_overlap_ms=round(max(0, min(end, right)-max(start, left))*1000, 2))
    return result


def finish(first, review):
    return dict(**fused.finish(first, review), **{k: first.get(k) for k in FIELDS[:-1]},
                wait_guard=first.get("wait_guard", False))


def flush(count, age, recent, last_review):
    """Predict if one more request would push a waiting batch past its target."""
    if count >= MAX_REVIEWS or age >= TARGET_MS:
        return True, False
    predicted = max(recent[-3:], default=0)
    early = age + predicted >= TARGET_MS or last_review >= SLOW_MS
    return early, early


def validate(row, classes):
    if any(k not in row for k in FIELDS):
        raise ValueError("배너 측정 누락")
    signal, position = row["banner_signal"], row["banner_position"]
    active = row["scan_ms"]
    overlap = row["scan_overlap_ms"]
    if (signal not in (*SIGNALS, "none", "unavailable")
            or (position not in ("top", "bottom", "corner") if signal in SIGNALS else position is not None)
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in (active, overlap))
            or not 0 <= overlap <= active or overlap > row["first_ms"] + 2
            or type(row["wait_guard"]) is not bool or row["wait_guard"] and not row["reviewed"]):
        raise ValueError("배너 신호 또는 재검토 시간 오류")
    return fused.validate(row, classes, corner=position == "corner" and row["visual_layer"] == "banner")

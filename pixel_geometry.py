"""Search geometry on normalized screenshot pixels, independent of recognized text."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import ndimage


@dataclass(frozen=True)
class Field:
    left: int
    top: int
    right: int
    bottom: int
    bounded: bool

    @property
    def y(self):
        return (self.top + self.bottom) // 2


@dataclass(frozen=True)
class Evidence:
    icon: bool
    field: bool
    cue: str = "none"
    kind: str = "none"
    box: tuple | None = None
    y: float = 0.0
    linked_icon: bool = False


@lru_cache(maxsize=128)
def _patterns(height, width):
    """A hollow lens and short handle, versus a symmetric close control."""
    y, x = np.indices((height, width))
    x = (x + 0.5) / width
    y = (y + 0.5) / height
    cross = np.minimum(abs(x - y), abs(x + y - 1)) / 2**0.5
    patterns = []
    for stroke in (0.055, 0.105, 0.15, 0.20):
        for center in (0.38, 0.415, 0.45):
            ring = abs(np.hypot(x - center, y - center) - (center - stroke * 0.5))
            handle = np.hypot(
                x - np.clip((x + y) / 2, center * 1.67, 0.96),
                y - np.clip((x + y) / 2, center * 1.67, 0.96),
            )
            patterns.append(np.minimum(ring, handle) - stroke * 0.5)
        patterns.append(cross - stroke * 0.5)
    densities = np.clip(0.5 - np.stack(patterns) * min(height, width), 0, 1).reshape(
        len(patterns), -1
    )
    densities -= densities.mean(axis=1, keepdims=True)
    return densities / np.maximum(0.001, np.linalg.norm(densities, axis=1)[:, None])


def _symbols(gray):
    """Find isolated strokes of either polarity, ignoring letters within words."""
    h, w = gray.shape
    band = gray[: int(0.47 * h)]
    delta = ndimage.uniform_filter(band, size=11) - band
    lenses, closes = [], []
    # Dense repeated textures can yield thousands of plausible components.
    # Bound work before doing template comparisons on decorative patterns.
    candidates = 0
    for sign in (1, -1):
        parts, _ = ndimage.label(sign * delta > 30, structure=np.ones((3, 3)))
        for sy, sx in ndimage.find_objects(parts):
            a, b = sy.stop - sy.start, sx.stop - sx.start
            if not 5 <= min(a, b) <= max(a, b) <= min(32, 0.085 * h) or abs(
                a - b
            ) > 0.22 * max(a, b):
                continue
            y, x = sy.start, sx.start
            # Tight input controls have very little vertical padding. Sample
            # the empty ring just outside the glyph, away from the border.
            pad = max(2, round(0.19 * b))
            if min(x, y) < pad or x + b + pad > w:
                continue
            candidates += 1
            if candidates > 400:
                return lenses, closes
            patch = gray[y - pad : y + a + pad, x - pad : x + b + pad]
            border = np.r_[
                patch[:1].ravel(), patch[-1:].ravel(), patch[:, 0], patch[:, -1]
            ]
            if np.ptp(border) > 47:
                continue
            ink = sign * (np.median(border) - patch[pad : pad + a, pad : pad + b])
            if ink.max() < 42:
                continue
            vector = ink.ravel() - ink.mean()
            scores = (_patterns(a, b) @ vector) / max(np.linalg.norm(vector), 0.001)
            i = int(scores.argmax())
            if scores[i] < (0.69 if i % 4 == 3 else 0.70):
                continue
            point = (x + b // 2, y + a // 2)
            if i % 4 == 3:
                closes.append(point)
            elif (
                ink[a // 2, b // 2] < ink.max() * 0.36
                and ink[-max(2, a // 4) :, -max(2, b // 4) :].max() > ink.max() * 0.39
            ):
                lenses.append(point)
    return lenses, closes


def _runs(mask, minimum):
    marks = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return [(int(l), int(r)) for l, r in marks.reshape(-1, 2) if r - l >= minimum]


def _fields(gray):
    """Pair long parallel edges enclosing an input-height, mostly blank row."""
    h, w = gray.shape
    upper = gray[: int(0.50 * h)]
    edges = np.abs(np.diff(upper, axis=0)) >= 11
    ys = np.flatnonzero(edges.mean(axis=1) > 0.125)
    lines = []
    for y in ys:
        row = edges[y]
        for l, r in _runs(ndimage.maximum_filter1d(row, size=5), w * 0.13):
            if row[l:r].mean() > 0.82:
                lines.append((int(y) + 1, l, r))
    # A raster texture can create a boundary on every row.
    if len(lines) > 144:
        return []
    fields = []
    for j, (top, l1, r1) in enumerate(lines):
        for bottom, l2, r2 in lines[j + 1 :]:
            if bottom - top > min(0.13 * h, 0.165 * w):
                break
            if bottom - top < max(10, 0.022 * h):
                continue
            l, r = max(l1, l2), min(r1, r2)
            if r - l < max(0.125 * w, (bottom - top) * 3.4):
                continue
            if (
                abs(l1 - l2) + abs(r1 - r2) > 0.085 * w
                and min(r1 - l1, r2 - l2) < 0.87 * w
            ):
                continue
            body = gray[top + 3 : bottom - 3, l + 3 : r - 3]
            flat = np.ptp(body, axis=0) < 24
            if flat.mean() < 0.52 or not _runs(flat, (r - l) * 0.32):
                continue
            bounded = l > 0.008 * w and r < 0.992 * w
            if bounded:
                inset = min(int(0.045 * w), bottom - top)
                borders = [
                    gray[top + 3 : bottom - 3, max(0, x - inset) : x + inset]
                    for x in (l, r)
                ]
                bounded = all(
                    (np.abs(np.diff(edge, axis=1)) > 9).any(axis=1).mean() > 0.58
                    for edge in borders
                )
            if not bounded and r - l < 0.8 * w:
                continue
            if not any(
                abs(f.y - (top + bottom) // 2) < 4 and abs(f.left - l) < 5
                for f in fields
            ):
                fields.append(Field(l, top, r, bottom, bounded))
    return fields


def _isolated(gray, x1, x2, y):
    """An open toolbar leaves room for typing, unlike a row of navigation links."""
    h, w = gray.shape
    radius = max(4, int(0.017 * h))
    strip = gray[max(0, y - radius) : y + radius, max(round(x1), 0) : min(w, round(x2))]
    if strip.shape[1] < 0.20 * w:
        return False
    return bool(_runs(np.ptp(strip, axis=0) < 28, max(0.18 * w, 0.44 * strip.shape[1])))


def _obscured(gray, f):
    """Look for a long continuous edge between a bright toolbar and a dimmed page."""
    h, _w = gray.shape
    part = gray[f.top + 3 : f.bottom - 3, f.left : f.right]
    if not part.size or np.mean(part > 220) < 0.7:
        return False
    start = max(0, f.bottom - 3)
    diff = np.diff(gray[start : start + round(0.076 * h)], axis=0)
    if not len(diff):
        return False
    cuts = np.flatnonzero((diff < -32).mean(axis=1) > 0.76)
    for i in cuts:
        rest = gray[start + i + 3 :]
        if rest.size and np.mean(rest > 236) < 0.02:
            return True
    return False


def _extent(gray, y):
    """Stop at a broad change of surface or a continuous border below the input."""
    h, _w = gray.shape
    top = max(0.0, y / h - 0.064)
    start = y + int(0.04 * h)
    below = gray[start:]
    split = (np.abs(np.diff(below, axis=0)) > 15).mean(axis=1)
    cuts = np.flatnonzero(split > 0.79)
    # An underline on the input does not imply that its suggestions end there.
    for cut in cuts:
        bottom = start + int(cut) + 1
        if bottom - y < 0.105 * h:
            strip = gray[bottom + 3 : bottom + 3 + int(0.04 * h)]
            if (
                strip.size
                and abs(float(np.median(strip)) - float(np.median(gray[y]))) < 32
            ):
                continue
        return (0.0, top, 1.0, bottom / h - top)
    return (0.0, top, 1.0, 1.0 - top)


def _raised(gray, x, y):
    """Identify side sheets and floating cards using paired contrasting flanks."""
    h, w = gray.shape
    row = gray[max(0, y - int(0.022 * h)) : y + int(0.022 * h)]
    if not row.size or np.median(row[:, max(0, x - 7) : x + 7]) < 190:
        return None
    # Work in normalized coordinates. A vertical separator that ends near
    # the field can just be an input border, so require it to continue below.
    strip = gray[y : min(h, y + int(0.23 * h))]
    strength = (np.abs(np.diff(strip, axis=1)) > 20).mean(axis=0)
    edges = np.flatnonzero(strength > 0.67) + 1
    left = max((int(v) for v in edges if v < x), default=0)
    right = min((int(v) for v in edges if v > x), default=w)
    if not 0.22 * w < right - left < 0.88 * w or min(x - left, right - x) > 0.12 * w:
        return None
    shell = gray[y : y + int(0.07 * h), left:right]
    if (shell > 225).mean() < 0.60:
        return None
    outside = np.hstack([strip[:, :left], strip[:, right:]])
    if not outside.size or (outside > 230).mean() > 0.05:
        return None
    if min(left, w - right) < 0.015 * w:
        return "drawer", "side", (left / w, 0.0, (right - left) / w, 1.0)
    top = max(0.0, y / h - 0.06)
    edges = np.flatnonzero(
        (np.abs(np.diff(gray[y:, left:right], axis=0)) > 24).mean(axis=1) > 0.82
    )
    end = next((y + int(v) + 1 for v in edges if v > 0.21 * h), h)
    return "dialog", "dialog", (left / w, top, (right - left) / w, end / h - top)


def _floating_field(gray, field, linked):
    """Find a compact input on an isolated surface, regardless of panel height."""
    h, w = gray.shape
    left, right, y = field.left, field.right, field.y
    if not field.bounded or left < 0.035 * w or right > 0.965 * w:
        return None
    if not linked and (right - left < 0.42 * w or abs(left + right - w) > 0.16 * w):
        return None
    # Estimate the backdrop from the outer sides of the screen. A dark
    # webpage can have a light toolbar too, so require separation above,
    # below and on both sides of the field, not just a horizontal edge.
    border = max(2, int(0.026 * w))
    rim = np.hstack((gray[::4, :border:3], gray[::4, -border::3]))
    panel = np.median(
        gray[field.top + 2 : field.bottom - 2 : 2, left + 3 : right - 3 : 3]
    )
    polarity = 1 if panel >= 200 else -1
    if 55 < panel < 200:
        return None
    gap = polarity * panel - np.percentile(polarity * rim, 98)
    if gap < 26:
        return None
    threshold = polarity * panel - min(38, 0.60 * gap)
    inside = (polarity * gray[:, left + 5 : right - 5] >= threshold).mean(axis=1)
    strong = ndimage.maximum_filter1d(inside > 0.52, size=5)
    spans = [(top, bottom) for top, bottom in _runs(strong, 10) if top <= y < bottom]
    if not spans:
        return None
    top, bottom = spans[0]
    if top < 0.012 * h or bottom > 0.967 * h or y - top > 0.10 * h:
        return None
    # Text under the field may be part of the panel. With no magnifier
    # require the input to be the main content, not part of a form.
    if not linked and bottom - top > max(3 * (field.bottom - field.top), 0.12 * h):
        return None
    if max(inside[:top].mean(), inside[bottom:].mean()) > 0.025:
        return None
    strip = gray[top + 2 : bottom - 2]
    coverage = (polarity * strip >= threshold).mean(axis=0)
    columns = np.flatnonzero(coverage > 0.5)
    if not len(columns):
        return None
    a, b = int(columns[0]), int(columns[-1]) + 1
    if a < border or b > w - border or abs(a - left) + abs(b - right) > 0.15 * w:
        return None
    return "dialog", "dialog", (a / w, top / h, (b - a) / w, (bottom - top) / h)


def detect(gray):
    """Geometry never receives OCR text, browser metadata or model predictions."""
    h, w = gray.shape
    if min(h, w) < 80:
        return Evidence(False, False)
    lenses, closes = _symbols(gray)
    fields = _fields(gray)

    def opened(cue, y, region=None, *, outlined=False, linked=True):
        if region:
            cue, kind, box = region
        else:
            box = _extent(gray, y)
            kind = "bar" if box[3] < 0.31 else "expanded"
        return Evidence(bool(lenses), outlined, cue, kind, box, y / h, linked)

    for f in fields:
        if f.y > 0.36 * h:
            continue
        matched = [
            (x, y)
            for x, y in lenses
            if abs(y - f.y) < 0.028 * h
            and f.left - 0.045 * w < x < f.right + 0.045 * w
            and min(abs(x - f.left), abs(f.right - x)) < 0.065 * w
        ]
        floating = _floating_field(gray, f, bool(matched))
        if floating:
            return opened("dialog", f.y, floating, outlined=True, linked=bool(matched))
        for x, y in matched:
            panel = _raised(gray, x, y)
            if panel:
                return opened(panel[0], y, panel, outlined=True)
        for x, y in closes:
            # Clear icons inside a normal field and dismissals in an
            # unrelated corner do not establish an expanded surface.
            if not f.bounded and not matched:
                continue
            outer = x > f.right + 0.006 * w or x < f.left - 0.006 * w
            adjacent = (
                abs(y - f.y) < 0.047 * h
                and min(abs(x - f.left), abs(f.right - x)) < 0.17 * w
            )
            previous = 0 < f.top - y < 0.062 * h and (
                (f.right - f.left > 0.76 * w and x > 0.89 * w)
                or (
                    f.bounded
                    and abs(f.right - x) < 0.025 * w
                    and f.right > 0.85 * w
                    and f.left > 0.5 * w
                    and f.bottom - f.top > 0.04 * h
                )
            )
            if (outer and adjacent) or previous:
                return opened("close", f.y, outlined=True, linked=bool(matched))
        if (
            f.bounded
            and (matched or f.right - f.left > 0.46 * w)
            and _obscured(gray, f)
        ):
            return opened("shade", f.y, outlined=True, linked=bool(matched))
        if (
            matched
            and f.right - f.left > 0.75 * w
            and any(abs(f.y - y) > 0.055 * h and y < f.y for x, y in lenses)
        ):
            return opened("shade", f.y, outlined=True, linked=bool(matched))
    for x, y in sorted(lenses, key=lambda p: -p[1]):
        if y > 0.36 * h:
            continue
        for a, b in closes:
            if abs(a - x) < 0.235 * w or abs(y - b) > 0.033 * h:
                continue
            if not _isolated(gray, min(x, a), max(x, a), y):
                continue
            # Do not promote an inline clear button without a separate panel.
            if any(
                f.bounded
                and f.left < x < f.right
                and f.left < a < f.right
                and f.top < y < f.bottom
                for f in fields
            ):
                continue
            return opened("close", y, _raised(gray, x, y))
        if not _isolated(gray, x, x + 0.43 * w, y):
            continue
        panel = _raised(gray, x, y)
        if panel:
            return opened(panel[0], y, panel)
        if (
            x < 0.15 * w
            and any(ly < y - 0.057 * h and lx > 0.5 * w for lx, ly in lenses)
            and _isolated(gray, x + 0.26 * w, w, y)
        ):
            return opened("shade", y)
    return Evidence(bool(lenses), any(f.bounded for f in fields))

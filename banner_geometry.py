"""Image-only priors for blocking sheets and nonblocking edge notices.

These are proposed shapes. Even a perfect rectangle cannot establish whether
the browser actually trapped focus. Leave ambiguous cases to semantic review.
"""

import io

import numpy as np
from PIL import Image

import modal_geometry


def _with_action(strip, tone):
    """A notice usually has fine print as well as at least one larger control."""
    h, w = strip.shape
    delta = np.abs(strip - tone)
    ink = delta > 23
    if not 0.03 < ink.mean() < 0.46:
        return False
    # A filled button is interrupted by only a few text strokes. Require a
    # compact run of columns with both a leading and trailing margin. Ignore
    # page-wide bars and unrelated blocks clipped by the screen edge.
    width = max(8, round(w * 0.055))
    height = max(5, round(h * 0.19))
    filled = delta > 34
    count = np.pad(filled.cumsum(axis=0), ((1, 0), (0, 0)))
    strong = count[height:] - count[:-height] >= height * 0.84
    strong &= (delta[:2].min(axis=0) < 14) & (delta[-4:].min(axis=0) < 14)
    run = np.pad(np.any(strong, axis=0), 1).astype(int)
    spans = np.where(np.diff(run))[0].reshape(-1, 2)
    buttons = sum(width <= right - left <= w * 0.48 for left, right in spans)
    if not buttons:
        return False
    # Require multiple columns of thin strokes apart from the filled area.
    changes = (np.abs(np.diff(strip, axis=0)) > 13).sum(axis=0)
    across = np.mean(ink[:, :w // 4]) > 0.025 and np.mean(ink[:, -w // 4:]) > 0.025
    # A one- or two-line notice may not have six vertical transitions.
    # Require two separate filled controls in place of the extra text.
    if across and buttons >= 2 and np.mean(changes >= 3) > 0.25:
        return True
    return across and np.mean(changes >= 4) > 0.32 and np.mean(changes >= 6) > 0.19


def _edge(gray, top):
    """Look inward from a viewport edge for a wide, thin, flat strip."""
    h, w = gray.shape
    # Only the edge search is mirrored. Returned boxes use the original axes.
    scan = gray[::-1] if top else gray
    start = int(h * (0.68 if h > w else 0.71))
    end = int(h * (0.92 if top else 0.95))
    before = scan[start - 2:end - 2]
    after = scan[start + 2:end + 2]
    # A shadow on a light panel can have low contrast but spans many columns.
    support = (np.abs(after - before) >= 9).mean(axis=1)
    candidates = np.flatnonzero(support >= 0.64)
    if not len(candidates):
        return None
    for k in candidates[np.argsort(-support[candidates])[:6]]:
        y = int(k) + start
        seam = scan[y + 2:y + 4]
        tone = np.median(seam)
        uniform = (np.abs(seam - tone) < 12).all(axis=0)
        if uniform.mean() < 0.64:
            continue
        mid = slice(w // 4, w - w // 4)
        if uniform[mid].mean() < 0.92:
            continue
        # The strip must extend to the edge or leave only a small margin.
        # Keep the bottom margin of compact notices or the buttons look clipped.
        margin = 0 if h - y < h / 8 else max(1, h // 48)
        strip = scan[y + 2:h - margin]
        # On floating notices, side gutters belong to the page. Remove
        # symmetric margins only when the seam marks both ends.
        indices = np.flatnonzero(uniform)
        a, b = int(indices[0]), int(indices[-1]) + 1
        if a > 2 and w - b > 2 and abs(a + b - w) < 0.05 * w:
            strip = strip[:, a:b]
        if np.mean(abs(strip - tone) < 15) < 0.54:
            continue
        if np.mean(np.abs(before[k] - tone) > 8) < 0.54:
            continue
        # A horizontal divider inside a list is often just a single rule
        # and returns immediately to the same canvas on both sides.
        if np.mean(abs(scan[y - 6:y - 3] - tone) > 10) < 0.18:
            continue
        if not _with_action(strip, tone):
            continue
        outside = scan[:y - 3]
        # A full-width bright sheet with a dim, textured page behind it.
        if (tone > 223 and uniform.mean() > 0.93
                and np.mean(outside > 215) < 0.002
                and np.mean(outside > 185) < 0.04
                and outside.std() > 9):
            return "panel", [0.0, 0.0 if top else y / h, 1.0, (h - y) / h]
        # Bright content still visible elsewhere argues against a dark veil.
        # Most navigational headers occupy the whole top edge.
        if (np.mean(outside > 234) > 0.04 and np.mean(outside < 135) > 0.06
                and (not top or uniform.mean() < 0.92)):
            return "banner", [0.0, 0.0 if top else y / h, 1.0, (h - y) / h]
    return None


def _veiled(gray):
    # A veil compresses the luminance range over the entire background.
    return (np.mean(gray > 238) < 0.01 and gray.std() > 5
            and (np.mean(gray > 200) < 0.03 or np.mean(gray < 150) < 0.01))


def _mixed_panel(gray):
    """Handle sparse edge drawers and centered dialogs with a photo half."""
    h, w = gray.shape
    xs, vertical = modal_geometry._lines(gray.T)
    for x in xs:
        if vertical[x, -1] < 0.85 * h or not 0.22 * w < min(x, w - x) < 0.46 * w:
            continue
        left, right = (0, x) if x < w / 2 else (x, w)
        inside = gray[:, left + 2:right - 2]
        outside = gray[:, right + 2:] if left == 0 else gray[:, :left - 2]
        # Search panels can have only one field and be otherwise empty.
        if (np.mean(inside > 245) > 0.86
                and np.mean(inside[:h // 3] < 230) > 0.01
                and np.mean(inside[h // 3:] < 230) < 0.02 and _veiled(outside)):
            return [left / w, 0.0, (right - left) / w, 1.0]
    for (left, top, right, bottom), support in modal_geometry._panels(gray, xs, vertical):
        if (support < 0.84 or abs(left + right - w) > w * 0.045
                or abs(top + bottom - h) > h * 0.065
                or right - left < w * 0.3 or bottom - top < h * 0.35 or bottom >= h):
            continue
        inside = gray[top:bottom, left:right]
        if np.mean(inside > 231) < 0.24 or np.mean(inside < 110) < 0.07:
            continue
        outer = np.ones_like(gray, dtype=bool)
        outer[max(top - 2, 0):bottom + 2, max(left - 2, 0):right + 2] = False
        if _veiled(gray[outer]):
            return [left / w, top / h, (right - left) / w, (bottom - top) / h]


def inspect_layers(raw: bytes, *, include_strip=False) -> tuple[str, list[float] | None]:
    """Return layer and normalized x/y/w/h for panels and requested strips."""
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 24_000_000 or min(image.size) < 64:
                return "unknown", None
            image.draft("L", (384, 240))
            image.thumbnail((384, 384), Image.Resampling.BILINEAR)
            gray = np.asarray(image.convert("L"), dtype=np.float32)
    except (OSError, Image.DecompressionBombError):
        return "unknown", None
    if min(gray.shape) < 80:
        return "unknown", None
    box = modal_geometry.propose(raw)
    mixed = _mixed_panel(gray)
    if mixed:
        return "panel", mixed
    if box is not None:
        _, y, _, height = box
        # The top of a product mockup clipped at the bottom of the viewport
        # is a weak proposal. Check for an edge strip instead.
        if y < 0.65 or y + height < 0.99 or _veiled(gray[:int(y * gray.shape[0]) - 2]):
            return "panel", box
    kind, bounds = _edge(gray, False) or _edge(gray, True) or ("unknown", None)
    return kind, None if kind == "banner" and not include_strip else bounds

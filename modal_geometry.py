"""Propose one dialog crop from pixels, independently of page or model labels.

The crop is a candidate, not evidence that the page is blocked. For example,
a sign-in card on a photo can look like a dialog. Ask the model about context
before treating the contents as foreground. Never reconstruct occluded pixels.
"""

import io

import numpy as np
from PIL import Image


def _lines(pixels):
    """Use one- and three-pixel edges to tolerate JPEG blur and rounded corners."""
    edge = np.zeros_like(pixels)
    edge[1:] = np.abs(np.diff(pixels, axis=0))
    edge[2:-1] = np.maximum(edge[2:-1], np.abs(pixels[3:] - pixels[:-3]))
    weight = np.clip((edge - 10) / 22, 0, 1)
    coverage = weight.mean(axis=1)
    positions = []
    # Bound the number of combinations even on dense tables and calendars.
    for i in np.argsort(-coverage):
        if coverage[i] < 0.10 or len(positions) == 24:
            break
        if all(abs(i - j) >= 4 for j in positions):
            positions.append(int(i))
    return positions, np.pad(weight.cumsum(axis=1), ((0, 0), (1, 0)))


def _panels(gray, xs, vertical):
    h, w = gray.shape
    ys, horizontal = _lines(gray)
    spans = [(a, b) for a in xs for b in xs if 0.22 * w <= b - a <= 0.91 * w]
    heights = [(a, b) for a in ys for b in [*ys, h] if b - a >= 0.155 * h]
    if not spans or not heights:
        return
    # Prefix sums give each side's supported fraction. Allow the lower edge
    # to be clipped by the viewport but penalize it relative to a real edge.
    left, right = np.asarray(spans).T[:, :, None]
    top, bottom = np.asarray(heights).T[:, None, :]
    horizontal = np.vstack([horizontal, np.arange(w + 1) * 0.75])
    support = np.array([
        (vertical[x, bottom] - vertical[x, top]) / (bottom - top)
        for x in (left, right)
    ] + [
        (horizontal[y, right] - horizontal[y, left]) / (right - left)
        for y in (top, bottom)
    ])
    centered = np.abs(left + right - w) < 0.08 * w
    size = (right - left) / w + (bottom - top) / h
    scores = support.mean(axis=0)
    # Prefer a complete panel over a button or text block inside it.
    quality = scores + 0.1 * centered + 0.18 * size
    matches = (scores >= 0.72) & (support.min(axis=0) > 0.38)
    order = np.argwhere(matches)
    rank = quality[matches].argsort()[::-1]
    for i, j in order[rank[:8]]:
        yield (spans[i][0], heights[j][0], spans[i][1], heights[j][1]), scores[i, j]


def _contrast(gray, box, score):
    h, w = gray.shape
    left, top, right, bottom = box
    centered = abs(left + right - w) < 0.08 * w
    if bottom == h and (not centered or right - left > 0.78 * w):
        return False
    # A solid margin around actual content is more plausible than an empty
    # rectangle, or a patch selected from a photograph or chart.
    inner = gray[top:bottom, left:right]
    rim = np.concatenate([inner[3], inner[-4], inner[:, 3], inner[:, -4]])
    color = np.median(rim)
    if np.mean(abs(rim - color) <= 16) < 0.67 or np.mean(abs(inner - color) > 26) < 0.025:
        return False
    mask = np.ones_like(gray, dtype=bool)
    mask[top:bottom, left:right] = False
    exterior = gray[mask]
    if np.mean(abs(exterior - np.median(exterior)) < 5) > 0.98:
        return False
    if np.mean(exterior > 230) < 0.05 and np.mean(abs(exterior - color) > 60) > 0.62:
        return color > 228 or color < 74
    # A pale veil over white content offers little luminance contrast.
    # Require a strong centered outline and dark controls localized inside.
    return (
        centered and right - left < 0.8 * w and color > 238 and score > 0.96
        and abs(top + bottom - h) < 0.12 * h and np.mean(exterior < 70) < 0.01
        and np.mean(abs(exterior - color) > 22) > 0.16 and np.min(inner) < 75
    )


def _drawer(gray, xs, vertical):
    """Check for full-height side sheets, tolerating a footer over the seam."""
    h, w = gray.shape
    for x in xs:
        if not 0.20 < min(x, w - x) / w < 0.48 or vertical[x, -1] / h < 0.70:
            continue
        left, right = (0, x) if x < w / 2 else (x, w)
        inner = gray[:, left:right]
        outer = gray[:, right:] if left == 0 else gray[:, :left]
        seam = inner[:, -4 if left == 0 else 3]
        color = np.median(seam)
        if (
            np.mean(abs(seam - color) < 16) > 0.68
            and np.mean(abs(inner - color) < 16) > 0.49
            and np.mean(abs(inner - color) > 25) > 0.025
            and np.mean(abs(outer - color) > 45) > 0.62
            and np.mean(outer[h // 8 : -(h // 5)] > 230) < 0.04
            and np.mean(abs(outer - np.median(outer)) > 7) > 0.045
        ):
            return left, 0, right, h


def propose(raw: bytes) -> list[float] | None:
    """Return normalized [x, y, width, height] for a prepared screen or None."""
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 24_000_000 or min(image.size) < 64:
                return None
            image.draft("L", (384, 240))
            image.thumbnail((384, 384), Image.Resampling.BILINEAR)
            gray = np.asarray(image.convert("L"), dtype=np.float32)
    except (OSError, Image.DecompressionBombError):
        return None
    h, w = gray.shape
    if min(h, w) < 64:
        return None
    # Reject ordinary cards on an empty canvas. Examine the page rim before
    # scoring candidates so a crop inside the card cannot fake a backdrop.
    dx, dy = w // 12, h // 12
    rim = np.concatenate([
        gray[:dy].ravel(), gray[-dy:].ravel(),
        gray[:, :dx].ravel(), gray[:, -dx:].ravel(),
    ])
    if np.mean(abs(rim - np.median(rim)) < 5) > 0.99:
        return None
    xs, vertical = _lines(gray.T)
    box = _drawer(gray, xs, vertical) or next(
        (b for b, score in _panels(gray, xs, vertical) if _contrast(gray, b, score)), None
    )
    if not box:
        return None
    left, top, right, bottom = box
    return [left / w, top / h, (right - left) / w, (bottom - top) / h]

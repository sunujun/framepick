"""Isolate a supported interaction surface before a single 8B review.

The first pass keeps the complete scene. Here we require a visible boundary,
a nonempty interior and either a veiled page or a raised card crossing
background content. The crop is not evidence for any particular task.
"""
import base64
import copy
import io
import math

import numpy as np
from PIL import Image

import modal_geometry


def _valid(box):
    return (
        isinstance(box, (list, tuple))
        and len(box) == 4
        and all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
        and min(box[2:]) > 0
        and max(box[0] + box[2], box[1] + box[3]) <= 1.000001
    )


def _bounds(box, width, height):
    x, y, w, h = box
    return (
        round(x * width), round(y * height),
        round((x + w) * width), round((y + h) * height),
    )


def _candidates(gray, prior):
    """Prefer a previously found panel. Recover centered cards on undimmed pages."""
    h, w = gray.shape
    if _valid(prior):
        yield _bounds(prior, w, h)
    xs, vertical = modal_geometry._lines(gray.T)
    for box, quality in modal_geometry._panels(gray, xs, vertical):
        left, top, right, bottom = box
        if quality < 0.83:
            continue
        if quality > 0.94 or abs(top + bottom - h) < 0.075 * h:
            yield box
        if abs(left + right - w) > 0.07 * w:
            continue
        # A low-contrast top shadow can be hidden amongst rows of text.
        # Mirror the bottom edge only as a proposal, then check the pixels.
        if 0.59 * h < bottom < 0.96 * h and top > h - bottom:
            yield left, h - bottom, right, bottom
    # Horizontal drawers often lack vertical sides. Do not project a
    # clipped heading into a dialog unless the rest of the page is dim.
    ys, spans = modal_geometry._lines(gray)
    for y in ys:
        if 0.11 < min(y, h - y) / h < 0.41 and spans[y, -1] > 0.86 * w:
            yield (0, 0, w, y) if y < h // 2 else (0, y, w, h)


def _supported(gray, box):
    h, w = gray.shape
    left, top, right, bottom = box
    if right - left < max(16, 0.2 * w) or bottom - top < max(16, 0.1 * h):
        return False
    # Sample strips parallel to each visible boundary, skipping corners.
    margins = [
        (p[y + 2:y + 4, x + 3:z - 3], p[y - 4:y - 2, x + 3:z - 3])
        for p, y, x, z in (
            (gray, top, left, right),
            (gray[::-1], h - bottom, left, right),
            (gray.T, left, top, bottom),
            (gray.T[::-1], w - right, top, bottom),
        )
        if y >= 4
    ]
    if not margins:
        return False
    paper = np.median(np.concatenate([inside.ravel() for inside, _ in margins]))
    # A flat margin and interior strokes distinguish a dialog from an image
    # or an empty rectangle. Rounded corners and controls may occlude one edge.
    inside = gray[top + 1:bottom - 1, left + 1:right - 1]
    ink = np.abs(inside - paper)
    if np.mean(ink < 18) < 0.55 or np.mean(ink > 32) < 0.03:
        return False
    flat = [np.mean(abs(i - paper) < 18) for i, _ in margins]
    contrast = [np.mean(abs(o - paper) > 10) for _, o in margins]
    if np.mean(flat) < 0.73 or np.mean(contrast) < 0.79:
        return False
    # An almost full-height central pane can just be part of a workspace.
    if bottom - top > 0.96 * h and left > 4 and right < w - 4:
        return False
    mask = np.ones(gray.shape, dtype=bool)
    mask[max(0, top - 4):bottom + 4, max(0, left - 4):right + 4] = False
    page = gray[mask]
    if page.size < 0.08 * gray.size or page.std() < 7:
        return False
    # A login form on a plain gradient with a footer is a page on its own.
    # Check for actual texture outside the form and away from page edges.
    margin = h // 12
    mask[:margin] = mask[-margin:] = False
    texture = (
        (np.abs(gray[2:, 1:-1] - gray[:-2, 1:-1]) > 8)
        | (np.abs(gray[1:-1, 2:] - gray[1:-1, :-2]) > 8)
    )
    if np.count_nonzero(texture & mask[1:-1, 1:-1]) < 0.004 * page.size:
        return False
    if np.mean(page > 222) < 0.01:
        if np.mean(abs(page - paper) > 38) > 0.63:
            return True
        # A dark sheet may match the darkened canvas. Check whether
        # bright lettering escapes the entire backdrop's intensity range.
        if paper < 65 and min(contrast) > 0.85:
            return np.mean(inside > page.max() + 15) > 0.003
    # Without a veil, require a centered overlay with strong evidence on
    # three sides and a discontinuity even at the weakest edge.
    return (
        len(margins) == 4
        and abs(left + right - w) < 0.07 * w
        and abs(top + bottom - h) < 0.075 * h
        and min(contrast) > 0.36
        and sorted(contrast)[1] > 0.86
        and np.mean(abs(page - paper) > 32) > 0.18
    )


def detect(raw: bytes, first: dict) -> list[float] | None:
    """Normalized [x, y, width, height], or None to retain the ordinary review."""
    visual = first.get("visual", first.get("visual_layer"))
    layer = first.get("layer", first.get("layer4"))
    if (
        first.get("search_state") == "active"
        or visual == "banner"
        or (layer != "modal" and visual != "panel")
    ):
        return None
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 24_000_000:
                return None
            image.draft("L", (384, 240))
            image.thumbnail((384, 384), Image.Resampling.BILINEAR)
            gray = np.asarray(image.convert("L"), dtype=np.float32)
    except (OSError, Image.DecompressionBombError):
        return None
    h, w = gray.shape
    if min(h, w) < 80:
        return None
    for box in _candidates(gray, first.get("modal_box")):
        if _supported(gray, box):
            left, top, right, bottom = box
            normalized = (left / w, top / h, (right - left) / w, (bottom - top) / h)
            return [round(v, 6) for v in normalized]
    return None


def crop(body: dict, box) -> dict:
    """Replace only the image in an independent copy of an inference request."""
    if not _valid(box):
        raise ValueError("Invalid dialog bounds")
    req = copy.deepcopy(body)
    photo = req["messages"][0]["content"][0]["image_url"]
    raw = base64.b64decode(photo["url"].split(",", 1)[1], validate=True)
    out = io.BytesIO()
    with Image.open(io.BytesIO(raw)) as image:
        if image.width * image.height > 24_000_000:
            raise ValueError("Image exceeds the review pixel limit")
        left, top, right, bottom = _bounds(box, *image.size)
        if min(right - left, bottom - top) < 8:
            raise ValueError("Dialog too small to crop")
        # Remove the detector's one-pixel boundary uncertainty. Preserve
        # actual viewport edges so a clipped action remains visible.
        inset = math.ceil(max(image.size) / 384)
        dx, dy = min(inset, (right - left) // 12), min(inset, (bottom - top) // 12)
        bounds = (
            left + dx if left else 0, top + dy if top else 0,
            right - dx if right < image.width else right,
            bottom - dy if bottom < image.height else bottom,
        )
        image.crop(bounds).convert("RGB").save(out, "JPEG", quality=94, subsampling=0)
    encoded = base64.b64encode(out.getvalue()).decode("ascii")
    photo["url"] = "data:image/jpeg;base64," + encoded
    return req

"""Compare a saved screen to a CSS-pixel viewport, aligned at the top left.

All reported coordinates, regions and masks use the *actual* viewport grid.
A change is a pixel with an absolute difference above the supplied threshold
in at least one RGB channel. This is visual evidence, not a defect score.
"""

import io
import math

import numpy as np
from PIL import Image, ImageChops, ImageOps
from scipy import ndimage


def _read(raw, viewport=False):
    try:
        image = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP"))
        if image.width * image.height > 24_000_000 or getattr(
            image, "is_animated", False
        ):
            raise ValueError("지원하지 않는 이미지입니다.")
        ImageOps.exif_transpose(image, in_place=True)
        if viewport and (image.width > 2560 or image.height > 3000):
            raise ValueError("캡처 크기가 너무 큽니다.")
        if image.mode == "RGBA" or image.has_transparency_data:
            if image.mode != "RGBA":
                image = image.convert("RGBA")
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image)
            return background
        return image if image.mode == "RGB" else image.convert("RGB")
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("비교할 이미지 파일을 확인하세요.") from exc


def _align(image, width, height):
    # Fit width. Snap almost-identical aspect ratios to absorb raster rounding.
    scaled = image.height * width / image.width
    aligned = height if abs(scaled - height) <= height * 0.01 else max(1, round(scaled))
    overlap = min(height, aligned)
    if image.size == (width, aligned):
        return image, aligned
    # Resize only the visible portion, even for an extremely tall full-page PNG.
    bottom = image.height if aligned == overlap else image.height * overlap / aligned
    factor, remainder = divmod(image.width, width)
    integer_dpr = not remainder and factor > 1 and image.height == factor * aligned
    resampling = Image.Resampling.BOX if integer_dpr else Image.Resampling.LANCZOS
    return image.resize(
        (width, overlap), resampling, box=(0, 0, image.width, bottom)
    ), aligned


def _difference(left, right, threshold):
    width = right.width
    height = min(left.height, right.height)
    changed = np.empty((height, width), dtype=bool)
    # Bound temporary image and array allocations independently of page height.
    for y in range(0, height, 128):
        box = (0, y, width, min(height, y + 128))
        rgb = np.asarray(ImageChops.difference(left.crop(box), right.crop(box)))
        changed[y : y + 128] = (
            (rgb[:, :, 0] > threshold)
            | (rgb[:, :, 1] > threshold)
            | (rgb[:, :, 2] > threshold)
        )
    return changed


def _exclude(changed, masks):
    if not masks:
        return 0
    height, width = changed.shape
    excluded = np.zeros_like(changed)
    for mask in masks:
        if not isinstance(mask, dict) or not {"x", "y", "w", "h"}.issubset(mask):
            raise ValueError("제외 영역을 확인하세요.")
        coords = [mask[field] for field in ("x", "y", "w", "h")]
        if not all(type(v) in (int, float) and -1e9 <= v <= 1e9 for v in coords):
            raise ValueError("제외 영역의 좌표를 확인하세요.")
        x, y, w, h = coords
        if w <= 0 or h <= 0:
            raise ValueError("제외 영역의 크기를 확인하세요.")
        # Cover every pixel touched by a fractional CSS rectangle. Rectangles
        # outside the overlap have no effect and intersections count only once.
        left, top = max(0, math.floor(x)), max(0, math.floor(y))
        right, bottom = min(width, math.ceil(x + w)), min(height, math.ceil(y + h))
        if left < right and top < bottom:
            excluded[top:bottom, left:right] = True
    masked = int(np.count_nonzero(excluded))
    if masked == changed.size:
        raise ValueError("비교할 영역이 남도록 제외 영역을 줄여 주세요.")
    changed[excluded] = False
    return masked


def _regions(changed):
    """Group nearby glyphs on a coarse grid without inflating their pixel count."""
    height, width = changed.shape
    tile = 6
    bands = np.add.reduceat(changed, np.arange(0, height, tile), axis=0, dtype=np.int32)
    counts = np.add.reduceat(bands, np.arange(0, width, tile), axis=1, dtype=np.int32)
    # Bridge small gaps within a line, keeping separate rows distinct.
    occupied = ndimage.maximum_filter1d(counts > 0, 3, axis=1)
    labels, _ = ndimage.label(occupied, structure=np.ones((3, 3), dtype=bool))
    totals = np.bincount(labels.ravel(), weights=counts.ravel())
    boxes = ndimage.find_objects(labels)
    result = []
    for index in np.argsort(-totals[1:], kind="stable")[:20]:
        sy, sx = boxes[index]
        x, y = sx.start * tile, sy.start * tile
        pixels = changed[y : sy.stop * tile, x : sx.stop * tile]
        # Nested/disjoint shapes can have overlapping bounding boxes. Only
        # tighten the bounds around pixels belonging to this component.
        local = (labels[sy, sx] == index + 1).repeat(tile, 0).repeat(tile, 1)
        local = local[: pixels.shape[0], : pixels.shape[1]]
        local &= pixels
        rows = np.flatnonzero(local.any(axis=1))
        cols = np.flatnonzero(local.any(axis=0))
        result.append(
            {
                "x": int(x + cols[0]),
                "y": int(y + rows[0]),
                "w": int(cols[-1] - cols[0] + 1),
                "h": int(rows[-1] - rows[0] + 1),
                "changedPixels": int(totals[index + 1]),
            }
        )
    return result


def compare(
    reference: bytes, actual: bytes, masks: list[dict], threshold: int = 26
) -> tuple[dict, bytes]:
    """Return visual differences and an RGBA PNG. The non-overlap stays transparent.

    changedPixels / comparedPixels is computed over the common top portion
    minus the union of masks. Only the largest 20 groups are listed. All
    changed pixels, including smaller groups, count and appear in the overlay.
    """
    if type(threshold) is not int or not 0 <= threshold <= 255:
        raise ValueError("비교 기준은 0부터 255 사이의 정수로 입력하세요.")
    right = _read(actual, viewport=True)
    width, height = right.size
    left = _read(reference)
    rw, rh = left.size
    left, aligned = _align(left, width, height)
    changed = _difference(left, right, threshold)
    left.close()
    right.close()
    masked = _exclude(changed, masks)
    compared = int(changed.size) - masked
    count = int(np.count_nonzero(changed))
    report = {
        "width": width,
        "height": height,
        "referenceWidth": rw,
        "referenceHeight": rh,
        "alignedHeight": aligned,
        "overlapHeight": changed.shape[0],
        "changedPixels": count,
        "comparedPixels": compared,
        "maskedPixels": masked,
        "changePercent": 100 * count / compared,
        "regions": _regions(changed) if count else [],
    }
    overlay = Image.new("RGBA", (width, height))
    if count:
        overlay.paste(
            (245, 65, 32, 182),
            (0, 0, width, changed.shape[0]),
            Image.fromarray(changed),
        )
    out = io.BytesIO()
    overlay.save(out, "PNG", compress_level=2)
    return report, out.getvalue()

"""Recover open search controls from pixels even if the OCR helper is offline."""

import hashlib
import io
import math
import time
from pathlib import Path

import numpy as np
from PIL import Image

import pixel_geometry as geometry
import review_banner as banner
import review_surface as surface

FIELDS = ("pixel_icon", "pixel_field", "pixel_cue", "pixel_ms")
CUES = ("none", "close", "shade", "dialog", "drawer")


# Revalidate archived v1 comparisons against their locked sources.
FIRST_POLICY = "qwen-pixel-search-v1"
INITIAL_DIGEST = "3a7fa9913e55fa2467b4e731ea07d2257857ae474b553859b1792ee8487d28ef"
INITIAL_GEOMETRY = "933d035bb720b60aef1eff4960ddd57e9620faf7710e79310bc59fac673d0bc7"


def settings(*, original=False):
    return {
        **surface.settings(),
        "policy": FIRST_POLICY if original else "qwen-pixel-search-v2",
        "trigger": "visual lens, entry and panel geometry plus surface task evidence",
        "pixel_sha256": INITIAL_DIGEST
        if original
        else hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "pixel_geometry_sha256": INITIAL_GEOMETRY
        if original
        else hashlib.sha256(Path(geometry.__file__).read_bytes()).hexdigest(),
    }


def visual(raw):
    start = time.perf_counter()
    with Image.open(io.BytesIO(raw)) as image:
        gray = np.asarray(image.convert("L"), dtype=np.int16)
    evidence = geometry.detect(gray)
    return gray, evidence, round(1000 * (time.perf_counter() - start), 2)


def extract(raw, regions, *, pixels=None):
    """None means that the OCR path failed. Its absence cannot imply an empty panel."""
    gray, ev, cost = pixels if pixels is not None else visual(raw)
    if regions is None:
        obs = (("unavailable", None, None), "unavailable", None, "none", "none")
    else:
        obs = surface.extract(raw, regions)
    flags = (ev.icon, ev.field, ev.cue, cost)
    if not ev.box or obs[2]:
        # Keep the existing, more specific crop when both detectors fire.
        return obs, flags
    box = list(ev.box)
    lines = [
        (r["text"].casefold().strip(), r["x"], r["y"] + r["h"] / 2, r["w"])
        for r in (regions or [])
        if r["confidence"] >= 0.30 and 0 < r["h"] < 0.092
    ]
    inside = surface._inside(lines, box)
    # A sign-up or consent dialog can also have a wide input and a cross.
    if not ev.linked_icon and any(
        surface.CREDENTIAL.search(t) or surface.search.PANEL.search(t)
        for t, _, b, _ in inside
        if abs(b - ev.y) < 0.12
    ):
        return obs, (ev.icon, ev.field, "none", cost)
    signal = "dismiss" if ev.cue == "close" else "drawer"
    task = surface._task(gray, inside, box, ev.y) if regions else "unclear"
    if (
        task == "empty"
        and box[3] > 0.36
        and not any(b > ev.y + 0.025 for _, _, b, _ in inside)
    ):
        task = "unclear"
    return (obs[0], signal, box, ev.kind, task), flags


def prepare(raw, prediction, observation):
    obs, flags = observation
    first = surface.prepare(raw, prediction, obs)
    first.update(zip(FIELDS, flags, strict=True))
    return first


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    def reader(data, watch):
        # Run in the existing worker overlapping 4B. No additional model or
        # OCR requests. Account for vision work even if OCR warm-up failed.
        pixels = visual(data)
        regions = banner.scan(data, watch, extract=lambda items: items) if ocr else None
        return extract(
            data, regions if isinstance(regions, list) else None, pixels=pixels
        )

    return banner.primary(raw, query, observe, reader=reader, prepare_result=prepare)


def finish(first, review):
    return {**surface.finish(first, review), **{k: first[k] for k in FIELDS}}


def validate(row, classes):
    cue = row.get("pixel_cue")
    ms = row.get("pixel_ms")
    if (
        cue not in CUES
        or any(type(row.get(k)) is not bool for k in FIELDS[:2])
        or type(ms) not in (float, int)
        or not math.isfinite(ms)
        or not 0 <= ms <= row["scan_ms"] + 0.01
        or cue != "none"
        and (
            not (row["pixel_icon"] or row["pixel_field"])
            or row["search_state"] != "active"
        )
    ):
        raise ValueError("이미지 검색창의 단서와 측정값이 일치하지 않습니다.")
    if row["banner_signal"] == "unavailable" and cue != "none":
        if row["banner_position"] is not None or row["search_signal"] not in (
            "drawer",
            "dismiss",
            "suggestions",
        ):
            raise ValueError("문자 판독 없이 확인한 검색창의 근거가 다릅니다.")
        # Older validators tie OCR availability to search availability.
        # Replay the same non-banner decision, preserving the actual status in storage.
        return surface.validate({**row, "banner_signal": "none"}, classes)
    return surface.validate(row, classes)

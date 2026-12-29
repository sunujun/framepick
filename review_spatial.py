"""Use learned field/result relationships, reserving zoom for useful regions."""

import hashlib
import math
import time
from pathlib import Path

import numpy as np

import review_banner as banner
import review_detector as prior
import review_fused as fused
import review_pixel as pixel
import spatial_detector as spatial
import ui_detector

FIELDS = ("field_box", "result_box", "field_score", "relation_score", "focus_reason")
MIN_RELATION = 0.68


def settings():
    model, weights = spatial.load()
    return {
        **pixel.settings(),
        "policy": "qwen-spatial-review-v1",
        "trigger": "joint input-panel and input-results scores, selective crop",
        "region_weights_sha256": weights,
        "region_detector_sha256": hashlib.sha256(
            Path(spatial.__file__).read_bytes()
        ).hexdigest(),
        "region_policy_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "region_prompt_sha256": hashlib.sha256(
            (fused.REVIEW_PROMPT + prior.HINT).encode()
        ).hexdigest(),
        "spatial_relation_min": MIN_RELATION,
        "spatial_focus_sha256": hashlib.sha256(
            Path(prior.__file__).read_bytes()
        ).hexdigest(),
        "spatial_numeric_sha256": hashlib.sha256(
            Path(ui_detector.__file__).read_bytes()
        ).hexdigest(),
        **{
            "region_" + k + "_" + t: head[t]
            for k, head in model["heads"].items()
            if k != "relation"
            for t in ("threshold", "strict")
        },
    }


def focus(reason, box, opened, task, relation):
    if not reason:
        return "skip"
    if not box:
        return "context"
    # Large panels are readable in context. An empty bar has no list to inspect.
    area = box[2] * box[3]
    if area > 0.48:
        return "context"
    if not opened:
        return "detail"
    if task in ("terms", "empty") and relation < 0.32:
        return "context"
    return (
        "detail" if area < 0.27 or task == "unclear" or relation >= 0.32 else "context"
    )


def prepare(raw, prediction, observation, *, heads=None):
    pixels, regions, found, ms = observation
    gray, ev, _ = pixels
    obs, flags = pixel.extract(raw, regions, pixels=pixels)
    first = pixel.prepare(raw, prediction, (obs, flags))
    if heads is None:
        heads = spatial.load()[0]["heads"]
    kind, score, box, used = "none", 0.0, None, False
    fs, field = found.get("field", (0.0, None))
    ss, panel = found.get("search", (0.0, None))
    bs, notice = found.get("banner", (0.0, None))
    rs, items = found.get("result", (0.0, None))
    joint = found.get("relation", 0.0)
    result = None
    if panel:
        paired = fs >= 0.6 and spatial.contains(panel, field)
        query, contrary, task = prior._evidence(gray, regions, panel)
        active = first["search_state"] == "active"
        strong = ss >= heads["search"]["strict"]
        supported = (
            query
            or first["search_signal"] == "field"
            or ev.icon
            or first["overlay"] == "empty_search"
        )
        plausible = ss >= heads["search"]["threshold"] or (
            paired and fs >= heads["field"]["threshold"] and ss >= 0.64
        )
        if plausible:
            kind, box, score = "search", panel, ss
            if active:
                used = bool(
                    ui_detector.iou(np.array([panel]), first["modal_box"])[0] >= 0.22
                    or paired
                    and strong
                )
            else:
                # Reject a whole-page proposal justified by a toolbar icon alone.
                used = bool(
                    not contrary
                    and (
                        paired
                        and (supported or strong)
                        or strong
                        and supported
                        and panel[2] * panel[3] < 0.38
                        and (query or first["overlay"] == "empty_search")
                    )
                )
            if used:
                x, y, w, h = panel
                if not active:
                    shape = (
                        "bar"
                        if h < 0.26
                        else "side"
                        if w < 0.65 and min(x, 1 - x - w) < 0.03
                        else "dialog"
                    )
                    first = pixel.prepare(
                        raw, prediction, ((obs[0], "drawer", panel, shape, task), flags)
                    )
                else:
                    first["modal_box"] = panel
                    first["task_signal"] = task
    active = first["search_state"] == "active"
    if active and field and fs >= 0.36 and spatial.contains(first["modal_box"], field):
        x, y, w, h = first["modal_box"]
        linked = items and spatial.contains(first["modal_box"], items)
        if linked and (
            joint >= MIN_RELATION
            or (rs >= heads["result"]["threshold"] and joint >= 0.44)
        ):
            result = items
            first["task_signal"] = "items"
        elif (
            first["task_signal"] == "items"
            and joint < 0.22
            and (not linked or h < 0.26)
        ):
            first["task_signal"] = "unclear"
    else:
        field = None
        fs = joint = 0.0
    if not active and notice and bs >= heads["banner"]["threshold"]:
        x, y, w, h = notice
        edge = "top" if y < 0.16 else "bottom" if y + h > 0.84 else None
        old = first["banner_position"]
        same = edge and (edge == old or edge == "bottom" and old == "corner")
        supported = (
            same or first["layer"] == "banner" or bs >= heads["banner"]["strict"]
        )
        accept = bool(
            edge
            and supported
            and h <= 0.34
            and first["visual"] != "panel"
            and first["overlay"] not in ("transaction", "credentials", "empty_search")
            and banner._body_visible(raw, edge)
        )
        if accept or bs > score:
            kind, box, score, used = "banner", notice, bs, accept
        if accept:
            reason = fused.gate(
                first["confidence"],
                "banner",
                first["layer"],
                first["category"],
                first["overlay"],
            )
            first.update(
                visual="banner", modal_box=None, reviewed=bool(reason), reason=reason
            )
    first.update(
        banner_box=None,
        region_kind=kind,
        region_box=box,
        region_score=score,
        region_used=used,
        region_ms=ms,
        field_box=field,
        result_box=result,
        field_score=fs,
        relation_score=joint,
        focus_reason=focus(
            first["reviewed"], first["modal_box"], active, first["task_signal"], joint
        ),
    )
    return first


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    def reader(data, watch):
        pixels = pixel.visual(data)
        start = time.perf_counter()
        found = spatial.detect(pixels[0])
        ms = round((time.perf_counter() - start) * 1000, 2)
        regions = banner.scan(data, watch, extract=lambda items: items) if ocr else None
        return pixels, regions if isinstance(regions, list) else None, found, ms

    return banner.primary(raw, query, observe, reader=reader, prepare_result=prepare)


def review(slot, body, first):
    if first["focus_reason"] == "detail":
        return prior.review(
            slot, body, {"region_used": True, "region_box": first["modal_box"]}
        )
    return fused.query(slot, body, None, primary=False)


def finish(first, review):
    row = pixel.finish(first, review)
    row.update({k: first[k] for k in (*prior.FIELDS, *FIELDS)})
    if row["review_edge"]:
        row["review_view"] = "focus" if first["focus_reason"] == "detail" else "compact"
    return row


def valid_box(box):
    return (
        isinstance(box, list)
        and len(box) == 4
        and all(type(n) in (int, float) and 0 <= n <= 1 for n in box)
        and min(box[2:]) > 0
        and max(box[0] + box[2], box[1] + box[3]) <= 1.000001
    )


def validate(row, classes):
    if any(k not in row for k in (*prior.FIELDS, *FIELDS)):
        raise ValueError("영역 관계 분석 누락")
    kind, box, used = row["region_kind"], row["region_box"], row["region_used"]
    field, result = row["field_box"], row["result_box"]
    opened = row["search_state"] == "active"
    error = ValueError("영역 관계와 관측 기록이 일치하지 않습니다.")
    if kind not in ("none", "search", "banner") or type(used) is not bool:
        raise error
    if any(
        type(row[k]) not in (float, int) or not 0 <= row[k] <= 1
        for k in ("region_score", "field_score", "relation_score")
    ):
        raise error
    if any(
        type(row.get(k)) not in (float, int) or not math.isfinite(row[k]) or row[k] < 0
        for k in ("pixel_ms", "region_ms", "scan_ms")
    ):
        raise error
    if (
        row["pixel_ms"] + row["region_ms"] > row["scan_ms"] + 0.02
        or row["banner_box"] is not None
    ):
        raise error
    if kind == "none":
        if box is not None or row["region_score"] or used:
            raise error
    elif not valid_box(box) or row["region_score"] <= 0:
        raise error
    if used and (
        kind == "search"
        and (not opened or row["modal_box"] != box)
        or kind == "banner"
        and row["visual_layer"] != "banner"
    ):
        raise error
    if field is not None:
        if not (
            opened
            and valid_box(field)
            and valid_box(row["modal_box"])
            and spatial.contains(row["modal_box"], field)
            and row["field_score"] >= 0.36
        ):
            raise error
    elif row["field_score"] or row["relation_score"]:
        raise error
    if result is not None and not (
        field
        and valid_box(result)
        and spatial.contains(row["modal_box"], result)
        and row["relation_score"] >= 0.44
        and row["task_signal"] == "items"
    ):
        raise error
    reason = focus(
        row["reviewed"],
        row["modal_box"],
        opened,
        row["task_signal"],
        row["relation_score"],
    )
    if reason != row["focus_reason"]:
        raise error
    if reason == "detail" and (
        row["review_view"] != "focus" or row["review_edge"] != 768
    ):
        raise error
    if reason == "context" and (
        row["review_view"] != "compact"
        or type(row["review_edge"]) is not int
        or not 0 < row["review_edge"] <= 576
    ):
        raise error
    # The older validator replays the decision assuming a panel is always
    # zoomed and a banner never uses the whole frame except in a corner.
    # Validate the real input above, then replay only the legacy vote on a copy.
    base = dict(row)
    if row["modal_box"] and reason == "context":
        base.update(review_edge=768, review_view="focus")
    if (
        opened
        and used
        and row["banner_signal"] == "unavailable"
        and row["pixel_cue"] == "none"
    ):
        if row["banner_position"] is not None:
            raise error
        base.update(banner_signal="none")
    if row["visual_layer"] == "banner":
        if row["banner_signal"] not in (*banner.SIGNALS, "none", "unavailable") or row[
            "banner_position"
        ] not in (None, "top", "bottom", "corner"):
            raise error
        if (row["banner_signal"] in banner.SIGNALS) != (
            row["banner_position"] is not None
        ):
            raise error
        if (row["banner_signal"] == "unavailable") != (
            row["search_signal"] == "unavailable"
        ):
            raise error
        if row["search_signal"] == "unavailable":
            base["search_signal"] = "none"
        base.update(banner_signal="consent", banner_position="corner")
    return pixel.validate(base, classes)

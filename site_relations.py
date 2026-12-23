"""Bounded spatial evidence for learning which controls affect which outputs.

All geometry is viewport-relative. Proximity is a hypothesis, not a recorded
interaction. Browser response deltas occupy separate feature channels.
"""

import re
from collections import Counter
from typing import NamedTuple

import numpy as np

import site_choices
import site_fields


class Box(NamedTuple):
    x: float
    y: float
    w: float
    h: float


def _dict(v):
    return v if isinstance(v, dict) else {}


def _items(v, n):
    rows = _dict(v).get("items")
    return (
        [i for i in rows[:n] if isinstance(i, dict)] if isinstance(rows, list) else []
    )


def _box(item, scale=1):
    b = item.get("box")
    if not (
        isinstance(b, (list, tuple))
        and len(b) == 4
        and all(type(t) in (int, float) and 0 <= t <= scale for t in b)
    ):
        return None
    x, y, w, h = (t / scale for t in b)
    if min(w, h) <= 0 or x + w > 1.001 or y + h > 1.001:
        return None
    return Box(x, y, w, h)


def _contains(a, b):
    return a.x <= b.x + b.w / 2 <= a.x + a.w and a.y <= b.y + b.h / 2 <= a.y + a.h


def _near(a, b):
    return (
        max(a.x - b.x - b.w, b.x - a.x - a.w) <= 0.10
        and max(a.y - b.y - b.h, b.y - a.y - a.h) <= 0.20
    )


def _relations(sources, targets):
    """Count sources with a nearby output, a downstream output or a side panel."""
    near = below = side = inside = many = 0
    for a in sources:
        close = [b for b in targets if _near(a, b)]
        near += bool(close)
        below += any(
            b.y >= a.y + a.h * 0.5 and b.x <= a.x + a.w and b.x + b.w >= a.x
            for b in close
        )
        side += any(
            (b.x >= a.x + a.w or a.x >= b.x + b.w)
            and b.y <= a.y + a.h
            and b.y + b.h >= a.y
            for b in close
        )
        inside += any(_contains(b, a) for b in close)
        many += len(close) > 1
    return [near, below, side, inside, many]


def _rows(boxes):
    # Use the first center in each band, not a transitive chain of overlaps.
    rows = []
    for y in sorted(b.y + b.h / 2 for b in boxes if b.h < 0.16):
        if not rows or y - rows[-1][0] > 0.024:
            rows.append([y, 1])
        else:
            rows[-1][1] += 1
    return [n for _, n in rows]


def _inventory(ev):
    # Only structural tokens from the browser, never field names or values.
    raw = ev.get("elements")
    kinds = (
        Counter(x for x in raw[:128] if isinstance(x, str) and len(x) < 32)
        if isinstance(raw, list)
        else Counter()
    )
    lines = ev.get("layout")
    line = (
        lines[0]
        if isinstance(lines, list) and lines and isinstance(lines[0], str)
        else ""
    )
    visible = {k: int(v) for k, v in re.findall(r"([a-z-]+)=([0-9]{1,4})", line[:1440])}

    def count(*types):
        return min(128, max(sum(d.get(k, 0) for k in types) for d in (kinds, visible)))

    return (
        count("article", "card", "list", "li"),
        count("table", "canvas", "output", "grid", "row"),
        count("text", "textbox", "textarea", "contenteditable"),
        count("number", "date", "time"),
        count("search", "searchbox"),
        count("select-one", "select-multiple", "checkbox", "combobox", "range"),
        count("radio"),
        count("form"),
        count("submit"),
    )


def _delta(v):
    return v if type(v) is int and -500 <= v <= 500 else 0


def _responses(ev, raw, results, controls):
    # A hover style or focus ring must not be counted as a changed result.
    counts = Counter()
    for obs in _items(ev.get("interactions"), 8):
        box = _box(obs)
        event = obs.get("event")
        if not isinstance(event, str) or event not in (
            "focus",
            "hover",
            "details",
            "click",
            "select",
            "toggle",
            "type",
        ):
            continue
        delta = _dict(obs.get("delta"))
        diffs = _dict(delta.get("counts"))
        before = _dict(_dict(obs.get("before")).get("counts"))
        after = _dict(_dict(obs.get("after")).get("counts"))

        def change(key, before=before, after=after, diffs=diffs):
            if key in before and key in after:
                return _delta(after[key]) - _delta(before[key])
            return _delta(diffs.get(key))

        output = sum(
            abs(change(k)) for k in ("card", "list", "image", "output", "table")
        )
        actions = sum(abs(change(k)) for k in ("toggle", "input", "button"))
        expanded = bool(_delta(delta.get("expanded")) or delta.get("expanded") is True)
        replica = obs.get("origin") == "replica" or event == "details"
        near = bool(box and any(_near(box, b) for b in results))
        on_control = bool(
            box and any(_contains(b, box) or _contains(box, b) for b in controls)
        )
        structural = bool(
            output
            or actions
            or expanded
            or change("link")
            or _delta(delta.get("hidden"))
            or _delta(delta.get("revealed"))
        )
        counts["events"] += 1
        counts["replicas"] += replica
        counts["styleOnly"] += not structural and (
            delta.get("style") is True or delta.get("changed") is True
        )
        counts["near"] += near
        counts["matched"] += on_control
        counts["structural"] += structural and not replica
        counts["expand"] += expanded and not replica
        counts["newControls"] += bool(actions) and not replica
        counts["output"] += bool(output) and not replica
        counts["nearOutput"] += bool(output) and near and not replica
        counts["matchedOutput"] += bool(output) and on_control and not replica
    # Separate offline menu probes have no target box. Do not invent a location.
    effect = _dict(raw.get("effect"))
    moved = _delta(effect.get("results"))
    evidence = [
        effect.get(k) is True for k in ("selected", "panel", "expanded", "removed")
    ]
    for k in ("controls", "options", "rows", "results"):
        v = _delta(effect.get(k))
        evidence.extend((max(0, v), max(0, -v)))
    return (
        [
            counts[k]
            for k in (
                "events",
                "replicas",
                "styleOnly",
                "near",
                "matched",
                "structural",
                "expand",
                "newControls",
                "output",
                "nearOutput",
                "matchedOutput",
            )
        ]
        + evidence,
        counts["events"] + int(bool(effect)),
        counts["output"] + int(bool(moved)),
    )


def features(ev):
    """Return a fixed float32 vector and non-identifying integer diagnostics."""
    ev = _dict(ev)
    raw = _dict(ev.get("fieldGroups"))
    fields = _items(raw, 96)
    points = {
        k: []
        for k in (
            "edit",
            "adjust",
            "button",
            "result",
            "output",
            "link",
            "image",
            "nav",
            "objectControl",
        )
    }
    tags = set()
    group_seen = set()
    grouped = Counter()
    count = Counter()
    for item in fields:
        b = _box(item, 1000)
        kind = item.get("kind")
        if b is None or kind not in site_fields.KINDS:
            continue
        if item.get("edge") is True:
            count["edge"] += 1
            continue
        if b.y + b.h > 0.99:
            count["bottom"] += 1
        topics = item.get("tags")
        if isinstance(topics, list):
            tags.update(t for t in topics[:4] if type(t) is int and 1 <= t <= 10)
        if kind == "caption":
            count["captions"] += 1
            continue
        g = item.get("choiceGroup")
        if kind == "toggle" and type(g) is int and 1 <= g <= 96:
            grouped[g] += 1
            if g in group_seen:
                continue
            group_seen.add(g)
        name = "edit" if kind == "input" else "button" if kind == "button" else "adjust"
        points[name].append(b)
    groups = sum(n >= 2 for n in grouped.values())
    control_keys = ("edit", "adjust", "button")
    fields_only = [box for key in control_keys for box in points[key]]
    # Keep results, input targets and structural fallback nodes distinct.
    for obj in _items(ev.get("objects"), 120):
        b = _box(obj)
        role = obj.get("role")
        if b is None or not isinstance(role, str):
            continue
        if role in ("card", "list", "article"):
            points["result"].append(b)
        elif role in ("output", "table", "canvas", "grid"):
            points["output"].append(b)
        elif role in (
            "input",
            "toggle",
            "button",
            "textarea",
            "textbox",
            "editor",
            "select",
        ):
            points["objectControl"].append(b)
            if not any(_contains(f, b) or _contains(b, f) for f in fields_only):
                count["unmatched"] += 1
                if role in ("input", "textarea", "textbox", "editor"):
                    count["objectInput"] += 1
                if role in ("toggle", "select"):
                    count["objectAdjust"] += 1
        elif role == "navigation":
            points["nav"].append(b)
        elif role in ("image", "link"):
            points[role].append(b)
    results = points["result"] + points["output"]
    inputs = points["edit"]
    adjust = points["adjust"]
    buttons = points["button"]
    objects = points["objectControl"]
    controls = fields_only or objects
    idx = _inventory(ev)
    cards, out, text, numeric, query, selectors, radio, forms, submit = idx
    regions = []
    for region in _items(ev.get("regions"), 48):
        box = _box(region)
        kind = region.get("kind")
        if box is None or kind not in (
            "main",
            "aside",
            "header",
            "footer",
            "dialog",
            "shadow",
            "frame",
        ):
            continue
        n = sum(_contains(box, b) for b in controls)
        m = sum(_contains(box, b) for b in results)
        inv = _inventory(_dict(region.get("dom")))
        regions.append(kind)
        count["together"] += bool(n and (m or inv[0] or inv[1]))
        count["outputZone"] += bool(n and inv[1])
        count["editZone"] += bool(n and inv[2])
        count["adjustZone"] += bool(n and inv[5])
        count["panel"] += n if kind in ("aside", "dialog") else 0
        count["peripheral"] += n if kind in ("header", "footer") else 0
        count["missing"] += int(not n and bool(inv[5] or inv[6]))
    count["navigating"] = sum(
        any(_contains(r, b) for r in points["nav"]) for b in controls
    )
    rows = _rows(points["link"] + objects)
    repeated = sum(n >= 3 for n in rows)
    dense = sum(n >= 3 for n in _rows(inputs))
    band = _rows(adjust)
    change, events, affected = _responses(ev, raw, results, controls)
    semantics = []
    for source in (
        ev.get("actions"),
        ev.get("fields"),
        ev.get("heading"),
        ev.get("layout"),
    ):
        seq = (
            [v[:96] for v in source[:48] if isinstance(v, str)]
            if isinstance(source, list)
            else []
        )
        words = set(site_choices.terms(seq))
        semantics.append([min(6, len(words & vocab)) for vocab in site_choices.VOCAB])
    filters, states, search, config, tool, policy = map(sum, zip(*semantics))
    n = len(adjust)
    near = _relations(controls, results)
    vec = [
        *idx,
        len(fields),
        len(objects),
        len(regions),
        len(results),
        len(points["image"]),
        len(points["link"]),
        len(inputs),
        n,
        len(buttons),
        groups,
        sum(v for v in grouped.values() if v >= 2),
        len(tags),
        len(band),
        sum(v >= 2 for v in band),
        repeated,
        max(rows, default=0),
        dense,
        *[
            count[k]
            for k in (
                "edge",
                "bottom",
                "captions",
                "unmatched",
                "objectInput",
                "objectAdjust",
                "together",
                "outputZone",
                "editZone",
                "adjustZone",
                "panel",
                "peripheral",
                "missing",
                "navigating",
            )
        ],
        *[regions.count(k) for k in ("main", "aside", "dialog", "shadow", "frame")],
        *near,
        *_relations(adjust, points["result"]),
        *_relations(adjust, points["output"]),
        *_relations(adjust, inputs),
        *_relations(inputs, results),
        *_relations(buttons, results),
        *_relations(objects, results),
        *_relations(objects, points["image"]),
        *_relations(points["link"], results),
        *change,
        filters,
        states,
        search,
        config,
        tool,
        policy,
        filters * len(tags),
        filters * repeated,
        filters * near[0],
        states * repeated,
        states * n,
        config * n,
        config * len(band),
        policy * count["panel"],
        search * (n <= 1),
        tool * numeric,
        tool * len(inputs),
        tool * dense,
        tool * out,
        dense * len(buttons),
        min(2, n) * cards,
        min(2, n) * out,
        min(2, n) * text,
        query * n,
        max(0, selectors - n),
        max(0, radio - sum(grouped.values())),
        (not fields_only) * len(objects),
        repeated * len(results),
        repeated * len(points["image"]),
        forms * submit,
        min(2, n) * affected,
    ]
    info = {
        "inputControls": len(inputs),
        "adjustableControls": n,
        "choiceGroups": groups,
        "repeatedRows": repeated,
        "nearResults": near[0],
        "responseEvents": events,
        "resultChanges": affected,
        "unmatchedControls": count["unmatched"],
    }
    return np.log1p(np.asarray(vec, dtype=np.float32)), info


SIZE = features({})[0].size

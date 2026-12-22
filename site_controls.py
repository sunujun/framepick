"""Control family evidence independent of the browser probe budget.

This model sees only bounded feature counts. A repeated field can occur in
the page, a nested region, and an accessibility inventory at once.
"""

import io
import re
import unicodedata
from collections import Counter

import numpy as np
from PIL import Image

import screen_search
from site_workflows import VOCAB

LABELS = screen_search.LABELS
FAMILIES = (
    "select select-one select-multiple combobox listbox",
    "switch checkbox radio toggle",
    "range slider color",
    "date time month datetime-local week",
    "tab tablist",
    "search searchbox",
    "input text textbox number",
    "editable textarea editor",
    "password email tel",
    "button action submit",
    "form fieldset label",
    "table row",
    "p article h2 h3",
    "li link",
    "canvas video audio iframe",
)
GROUPS = tuple(tuple(s.split()) for s in FAMILIES)


def terms(values):
    if not isinstance(values, list):
        return []
    return [s[:96] for s in values[:48] if isinstance(s, str)]


def inventory(ev):
    source = ev.get("layout")
    view = (
        source[0][:1440]
        if isinstance(source, list) and source and isinstance(source[0], str)
        else ""
    )
    hist = {k: int(v) for k, v in re.findall(r"([a-z0-9_-]+)=(\d{1,4})", view)}
    tags = Counter(terms(ev.get("elements")))
    return np.array(
        [
            max(sum(source.get(k, 0) for k in family) for source in (hist, tags))
            for family in GROUPS
        ],
        dtype="f",
    )


def words(ev):
    s = " ".join(terms(ev.get("fields")) + terms(ev.get("actions")))
    token = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFKC", s).casefold())
    return [len(set(token) & set(group.split())) for group in VOCAB]


def features(ev, obj, items, primary):
    page = inventory(ev)
    rows = (ev.get("regions") or {}).get("items", [])
    regions = [
        r["dom"]
        for r in rows[:32]
        if r.get("kind") not in ("header", "nav", "footer", "dialog")
        and isinstance(r.get("dom"), dict)
    ]
    # Max-pool across overlapping ancestors. Do not double count repeated elements.
    peak = np.maximum.reduce([page, *[inventory(d) for d in regions]])
    pooled = np.maximum.reduce([words(e) for e in [ev, *regions]])
    vec = list(peak) + list(pooled)
    for g in (peak[:3], peak[:5], peak[:9], peak[9:]):
        vec.extend([g.sum(), np.count_nonzero(g), np.count_nonzero(g > 1)])
    fields = terms(ev.get("fields"))
    vec.extend(
        [
            len(fields),
            len(set(fields)),
            len(terms(ev.get("actions"))),
            len(terms(ev.get("heading"))),
        ]
    )
    # Localize sibling controls and horizontal/vertical groups without selectors.
    for roles in (
        ("input", "toggle"),
        ("button", "input", "toggle"),
        ("button",),
        ("link",),
    ):
        boxes = [
            i["box"]
            for i in (obj or {}).get("items", [])[:120]
            if i.get("role") in roles
        ]
        groups = Counter()
        for x, y, w, h in boxes:
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
                continue
            if 0.13 < y + h * 0.5 < 0.93:
                groups["body"] += 1
                groups["x", round(20 * (x + w * 0.5))] += 1
                groups["y", round(20 * (y + h * 0.5))] += 1
        vec.extend([len(boxes), groups["body"]])
        for axis in ("x", "y"):
            series = [n for k, n in groups.items() if k[0] == axis]
            vec.extend([max(series, default=0), sum(n > 1 for n in series)])
    for group in (("form", "main", "body", "aside"), ("nav", "header", "footer")):
        probes = [i for i in items if i.get("scope") in group]
        vec.extend(
            [
                len(probes),
                sum(
                    i["inputType"] in ("search", "tab", "select", "checkbox", "radio")
                    for i in probes
                ),
                sum(
                    bool(
                        i["delta"]["expanded"]
                        or i["delta"]["revealed"]
                        or i["delta"]["hidden"]
                    )
                    for i in probes
                ),
            ]
        )
    return np.r_[np.log1p(vec), [float(k == primary) for k in LABELS]].astype("f")


DIM = len(features({}, None, [], "기타"))


def compact(png, pixels):
    """Only shrink large screenshots for the optional second opinion."""
    if not pixels:
        return png
    with Image.open(io.BytesIO(png)) as im:
        w, h = im.size
        if w * h > 24_000_000:
            raise ValueError("화면 크기 초과")
        if max(w, h) <= pixels or max(w, h) > min(w, h) * 2:
            return png
        im.thumbnail((pixels, pixels), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG", compress_level=1)
        return buf.getvalue()


SETTING = LABELS.index("설정")


def load(src):
    """Validate sizes, leaf outputs and child indices before inference."""
    k = len(LABELS)
    out = {}
    for prefix, width in (("setting", 1), ("control", 2 * k)):
        p = {
            key: src[f"{prefix}_{key}"]
            for key in ("left", "right", "feature", "roots", "split", "values")
        }
        n = p["feature"].size
        if not 1 <= n <= 110000:
            raise ValueError("잘못된 조작부 모델 크기")
        for key, value in p.items():
            shape = {"roots": (128,), "values": (n, width)}.get(key, (n,))
            if (
                value.shape != shape
                or value.dtype.kind not in ("f" if key in ("values", "split") else "iu")
                or not np.isfinite(value).all()
            ):
                raise ValueError("잘못된 조작부 모델 계수")
        if np.min(p["feature"]) < -2 or np.max(p["feature"]) >= DIM:
            raise ValueError("조작부 특징 범위 오류")
        for ids in (
            p["roots"],
            p["left"][p["feature"] >= 0],
            p["right"][p["feature"] >= 0],
        ):
            if ids.size and (ids.min() < 0 or ids.max() >= n):
                raise ValueError("조작부 노드 오류")
        out[prefix] = p
    for name, shape in (
        ("control_mix", (k,)),
        ("control_limits", (k,)),
        ("policy", (3,)),
    ):
        value = src[name]
        if (
            value.shape != shape
            or value.dtype.kind != "f"
            or not np.isfinite(value).all()
            or value.min() < 0
            or value.max() > 3
        ):
            raise ValueError("조작부 조정 기준 오류")
        out[name] = value
    size = src["compact"]
    if size.shape != () or size.dtype.kind not in "iu" or int(size) not in (0, 768):
        raise ValueError("보조 분석 크기 오류")
    out["compact"] = int(size)
    return out


def merge(raw, limit, previous, signal, model):
    """Combine independent role scores, reserving a dedicated settings head."""
    confirm, minimum, boost = model["policy"]
    direct = model["control_limits"]
    known = np.array([k in previous[1:] for k in LABELS])
    control_margin = signal - direct
    base_margin = raw - limit
    # A candidate can use its own detector or corroboration by the deployed model.
    extra = np.maximum(base_margin - minimum, control_margin - boost)
    extra = np.maximum(extra, np.where(known, np.maximum(raw, signal) - confirm, -3))
    # OOF calibration for compound settings inputs is independent of other roles.
    extra[SETTING] = control_margin[SETTING]
    thresholds = np.full(len(LABELS), 0.5)
    thresholds[SETTING] = direct[SETTING]
    return np.clip(thresholds + extra, 0.0, 1.0), thresholds


def score(vec, model, vote):
    parts = vote(vec, model["control"])
    s, shared = np.split(parts, 2)
    signals = s + (shared - s) * model["control_mix"]
    signals[SETTING] = float(vote(vec, model["setting"])[0])
    return signals

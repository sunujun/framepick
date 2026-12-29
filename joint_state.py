"""Reconcile proposals after review. A strip can coexist with an inline field.

Fit four mutually exclusive foreground targets. The banner target refers only
to an actionable, nonblocking strip, never a dimmed strip behind a drawer.
"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import active_state

CLASSES = ("search", "modal", "banner", "page")
WEIGHTS = Path(__file__).with_name("models") / "joint_state.json"


def relations(a, b):
    """Directional coverage matters: a field inside a strip vs. a separate drawer."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    dx = min(ax+aw, bx+bw) - max(ax, bx)
    dy = min(ay+ah, by+bh) - max(ay, by)
    area = max(0, dx) * max(0, dy)
    return dict(cover=area/(aw*ah), reverse=area/(bw*bh), gap=max(0,-dy),
                separate=float(dy <= 0), aligned=max(0, dx)/min(aw,bw),
                above=float(ay+ah <= by), below=float(by+bh <= ay))


def features(row):
    out = active_state.features(row)
    region = row.get("region_kind")
    field = row.get("field_box") or (row.get("region_box") if region=="search" else None)
    strip = row.get("strip_box")
    panel = row.get("interior_box") or row.get("panel_box")
    edge = row.get("banner_box") or (row.get("region_box") if region=="banner" else None)
    strength = active_state._score(row.get("strip_score"))
    out["strip"] = strength
    out["panel"] = active_state._score(row.get("panel_score"))
    layers = tuple(row.get("layer"+k) for k in ("4","8"))
    out["layers=" + str(layers)] = 1.
    out["explicit_search"] = float(row.get("overlay8")=="empty_search")
    out["paired_panel"] = float(bool(panel) and layers==("modal","modal"))
    for key, box in (("field",field), ("panel",panel), ("edge",edge)):
        if not box or not strip:
            continue
        rel = relations(active_state._box(box),active_state._box(strip))
        for name,value in rel.items():
            out[key+"_strip_"+name] = value * strength
        out[key+"_strip_layer="+str(layers[1])] = strength
    if strip:
        _, y, w, h = active_state._box(strip)
        out.update(strip_top=y,strip_width=w,strip_height=h)
    if field:
        out["input_with_notice"] = float(row.get("banner_signal") not in (None,"none","unavailable"))
    for key in ("search_signal","element_role","overlay8","surface_kind","banner_signal"):
        if row.get(key):
            out[key+"|layer8="+str((row[key],layers[1]))] = 1.
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if (m["version"]!=1 or m["classes"]!=list(CLASSES) or not m["weights"]
            or not all(len(v)==len(CLASSES) and all(map(math.isfinite,v))
                       for v in (m["bias"], *m["weights"].values()))):
        raise ValueError("상태 재판정 가중치를 확인하세요.")
    return m, hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def predict(row, model=None):
    m = load()[0] if model is None else model
    z = m["bias"].copy()
    for key,value in features(row).items():
        weights = m["weights"].get(key)
        if weights and value:
            for i,w in enumerate(weights):
                z[i] += w*value
    scores = [math.exp(v-max(z)) for v in z]
    return dict(zip(CLASSES, (v/math.fsum(scores) for v in scores), strict=True))

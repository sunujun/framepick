"""A conditional preference model for retaining a screen state or accepting a rival."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import joint_state
import motion_state
import retention_gate as prior

WEIGHTS = Path(__file__).with_name("models") / "motion_gate.json"


def features(keep, candidate, observation, row=None, probabilities=None):
    """Signed contrasts. An image-only example contributes only to the visual coefficients."""
    out = {}
    s = int(candidate == "search") - int(keep == "search")
    b = int(candidate == "banner") - int(keep == "banner")
    for name in motion_state.KINDS:
        value = observation["motion_"+name]
        out["search_"+name] = s * value
    out["banner_strip"] = b * observation["motion_banner"]
    out["displacement"] = s * observation["change_ratio"]
    if row is None:
        return out
    p = probabilities
    gap = p[candidate] - p[keep]
    out.update(margin=gap, support=p[candidate], competing=p[keep],
               log_ratio=max(-4.,min(4.,math.log(max(p[candidate],1e-6)/max(p[keep],1e-6)))),
               explicit=s * (row.get("search_signal") in ("dismiss","drawer","suggestions")
                             or "empty_search" in (row.get("overlay4"), row.get("overlay8"))),
               query=s * (row.get("element_role") in ("query","results")),
               isolated=s * bool(row.get("interior_box") or row.get("panel_box")),
               still_query=s * observation["motion_stay"] * (row.get("element_role") in ("query","results")),
               inline=s * (row.get("search_signal")=="field"),
               strip=b * (row.get("strip_score") or 0.),
               banner_text=b * (row.get("banner_signal") not in (None, "none", "unavailable")),
               consent=b * (row.get("banner_signal") == "consent"),
               strip_seen=b * (row.get("region_kind") == "banner"),
               color=b * observation["change_ratio"])
    for name in joint_state.CLASSES:
        out["to_"+name] = int(candidate == name) - int(keep == name)
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if (m["version"] != 1 or not .5 <= m["threshold"] < 1 or not m["weights"]
            or not all(map(math.isfinite, m["weights"].values()))):
        raise ValueError("변화 기반 판정 유지 모델을 확인하세요.")
    return m, hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def score(x, model):
    w = model["weights"]
    z = math.fsum(w.get(k,0.) * v for k,v in x.items())
    return round(1 / (1+math.exp(-max(-45.,min(45.,z)))), 6)


def decide(row, observation):
    if observation["change_status"] != "paired":
        return prior.decide(row)
    keep = prior.incumbent(row)
    p = {k:row["joint_"+k] for k in joint_state.CLASSES[:3]}
    p["page"] = max(0., 1 - math.fsum(p.values()))
    candidate = max(p, key=p.get)
    if row.get("retry_status") == "changed" or row.get("error"):
        return candidate, None, False
    # A motion candidate still has to beat the incumbent in the learned gate.
    event = observation["motion_kind"]
    if event == "open" and keep != "search":
        candidate = "search"
    elif event == "close" and keep == "search":
        candidate = max(("page","banner","modal"),key=p.get)
    elif event == "banner" and keep == "page":
        candidate = "banner"
    if candidate == keep:
        return candidate, None, False
    model = load()[0]
    v = score(features(keep, candidate, observation, row, p), model)
    return candidate, v, v >= model["threshold"]

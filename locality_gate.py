"""A conditional preference model for retaining a screen state or accepting a rival."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import joint_state
import motion_gate
import retention_gate as prior

WEIGHTS = Path(__file__).with_name("models") / "locality_gate.json"


def features(keep, candidate, observation, row=None, probabilities=None):
    """Signed contrasts. An image-only example contributes only to the visual coefficients."""
    out = motion_gate.features(keep,candidate,observation,row,probabilities)
    s = int(candidate == "search") - int(keep == "search")
    out["global_stay"] = s * observation["scene_stay"]
    if observation["local_stay"] is not None:
        out["nearby_stay"] = s * observation["local_stay"]
        out["nearby_change"] = s * observation["vicinity_change"]
        out["background_change"] = s * observation["outside_change"]
        out["stay_agreement"] = s * min(observation["scene_stay"],observation["local_stay"])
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


score = motion_gate.score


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
    if event in ("open","stay") and keep != "search":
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

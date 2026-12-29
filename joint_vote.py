"""Conditional ranking of raw 4B/8B and action hypotheses after state resolution."""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from review_evidence import CUES

WEIGHTS = Path(__file__).with_name("models") / "joint_vote.json"
OBS = ("first", "reviewer", "layer4", "layer8", "overlay4", "overlay8",
       "page4", "page8", "element_role", "visual_layer", "task_signal",
       "search_signal", "banner_signal")


def votes(row):
    out = {key: row.get(key) for key in ("first", "reviewer")}
    for key in ("page4", "page8", "overlay4", "overlay8"):
        if key.startswith("page") or row.get("layer"+key[-1]) == "modal":
            out[key] = CUES.get(row.get(key), (None,))[0]
    return out


def candidates(row):
    return sorted(set(filter(None, votes(row).values())))


def features(row, label):
    """The same observations are extracted before training and during replay.

    Neither reference layers nor decisions are features. Each side of a
    layer boundary has its own expert. A vote from a crop is never a page vote.
    """
    v = votes(row)
    matches = {k for k in v if v[k] == label}
    out = {"label="+label: 1}
    for k in sorted(matches):
        out["supports="+k] = 1
        out[k+"="+label] = 1
        if k.startswith(("page", "overlay")):
            out[k+"-cue="+row[k]] = 1
    for k in OBS:
        if row.get(k):
            out[k+"-raw="+row[k]] = 1
    for a in ("first", "page4", "overlay4"):
        for b in ("reviewer", "page8", "overlay8"):
            if a in matches and b in matches:
                out[a+"+"+b] = 1
    out["role_match"] = int((row.get("element_role"), label) in
                            (("settings", "설정"), ("results", "목록")))
    out["paired_modal"] = int(row.get("layer4") == row.get("layer8") == "modal")
    return out


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if m["version"] != 1 or not 0 < m["margin"] < m["minimum"] < 1:
        raise ValueError("최종 판정 모델 버전 또는 기준을 확인하세요.")
    for key in ("page", "modal"):
        head = m[key]
        if not head["weights"] or not all(math.isfinite(w) for w in (head["bias"], *head["weights"].values())):
            raise ValueError("최종 판정 모델 가중치를 확인하세요.")
    return m, hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def score(row, label, head):
    z = head["bias"] + math.fsum(v*head["weights"].get(k, 0.) for k, v in features(row, label).items())
    return 1 / (1 + math.exp(-max(-60, min(60, z))))


def backed(row, label, expert):
    v = votes(row)
    if expert == "modal":
        # An edge notice alone does not establish a blocking action. Require
        # geometry, matching controls, or agreement from the other observer.
        if label != v.get("overlay8") or row.get("overlay8") == "empty_search":
            return False
        box = row.get("interior_box") or row.get("panel_box")
        controls = row.get("element_role") == "settings" and label == "설정"
        return bool(box or (row.get("layer4") == "modal" and
                            (controls or label in (v.get("overlay4"), v["first"]))))
    if label not in (v["page4"], v["page8"]):
        return False
    peer = (label == "목록" and v["page8"] == label == v["reviewer"]
            and (row.get("repeat_score") or 0) >= .5)
    return peer or (label in (v["first"], v["page4"]) and label in (v["reviewer"], v["page8"]))


def rank(row, model):
    state = row.get("state_choice")
    if (state not in ("inline", "other", "modal") or not row.get("reviewer")
            or not row.get("first") or row.get("retry_status") not in ("skip", "kept", None)
            or not row.get("predicted") or row.get("predicted") == "로그인"):
        return None, None, False
    expert = "modal" if state == "modal" else "page"
    ranked = sorted(((score(row, label, model[expert]), label)
                     for label in candidates(row)), reverse=True)
    best, label = ranked[0]
    margin = best - (ranked[1][0] if len(ranked) > 1 else 0.)
    apply = (label != row["predicted"] and best >= model["minimum"]
             and margin >= model["margin"] and backed(row, label, expert))
    return label, round(best, 6), apply


def decide(row):
    return rank(row, load()[0])

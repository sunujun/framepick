"""Score candidate actions from independent observations after the old vote.

Only proposals directly supported by the reviewer can replace the old vote.
Never fit on the old verdict, state labels or on the current evaluation batch.
"""
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

WEIGHTS = Path(__file__).with_name("models") / "final_evidence.json"
TASKS = {"credentials":"로그인", "preferences":"설정", "subscription":"기타",
         "transaction":"기타"}
OBS = ("first","reviewer","layer4","layer8","overlay4","overlay8","page4","page8",
       "element_role","visual_layer","task_signal","search_signal","banner_signal")


def propose(row):
    if not row.get("reviewer") or not row.get("first"):
        return None
    if row.get("layer8") == "modal":
        return TASKS.get(row.get("overlay8"))
    if row.get("page8") == "peers" or row["reviewer"] == "목록":
        return "목록"
    return None


def features(row, label):
    # Historical reports use different policies. Only include raw observations
    # that are also available at prediction time, with explicit missing values.
    values = {k+"="+str(row[k]):1. for k in OBS if row.get(k)}
    values["proposal="+label] = 1.
    values.update(
        agreement=float(row["first"]==label), review_vote=float(row["reviewer"]==label),
        paired_layers=float(row.get("layer4")==row.get("layer8")=="modal"),
        repeated_cue=float(row.get("page4")==row.get("page8")=="peers"),
        paired_action=float(row.get("overlay4")==row.get("overlay8") and row.get("layer8")=="modal"),
        controls=float(row.get("element_role")=="settings" and label=="설정"),
        raised=float(bool(row.get("panel_box"))), isolated=float(bool(row.get("interior_box"))),
        supported_setting=float(row.get("overlay8")=="preferences" and row.get("element_role")=="settings"
                                and row.get("layer4")=="modal"),
        spatial_consent=float(row.get("overlay8")=="preferences" and
                              bool(row.get("panel_box") or row.get("interior_box") or row.get("modal_box"))),
        list_backing=float(label=="목록" and row.get("page8")=="peers" and row.get("reviewer")=="목록"),
        panel_choice=float(bool(row.get("panel_box")) and row.get("layer8")=="modal"),
        banner=float(row.get("banner_signal") not in ("none", "unavailable", None)),
        weak_first=float(row.get("confidence") is not None and row["confidence"]<.998),
    )
    return values


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    model=json.loads(raw)
    if (model["version"]!=1 or not model["weights"] or not 0 < model["preference_margin"] <= model["margin"] < 1
            or not all(math.isfinite(v) for v in (model["bias"],*model["weights"].values()))):
        raise ValueError("최종 판정 모델을 확인하세요.")
    return model, hashlib.sha256(Path(__file__).read_bytes()+raw).hexdigest()


def score(row,label,model):
    z=model["bias"]+math.fsum(v*model["weights"].get(k,0.) for k,v in features(row,label).items())
    return 1/(1+math.exp(-max(-60,min(60,z))))


def decide(row, repeat_strong):
    label=propose(row)
    if not label:
        return None, None, False
    model=load()[0]
    probability=round(score(row,label,model),6)
    # Use conservative independent support before overriding first-answer
    # protection. Keep successful retry evidence, active searches and login.
    if label=="목록":
        support=(row["state_choice"] in ("inline","other") and repeat_strong
                 and row["page8"]=="peers" and row["layer8"]!="modal")
    else:
        support=(row["state_choice"]=="modal" and
                 (row.get("panel_box") is not None or row.get("interior_box") is not None
                  or row["layer4"]=="modal" and row.get("element_role")=="settings" and label=="설정"))
    minimum=model["preference_margin"] if label=="설정" else model["margin"]
    apply=bool(support and probability>=minimum and row["predicted"]!=label
               and row["predicted"]!="로그인" and row.get("retry_status")=="skip")
    return label, probability, apply

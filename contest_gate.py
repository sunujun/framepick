"""One joint distribution over competing surface states with an explicit close constraint."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import motion_state
import retention_gate
import review_motion

WEIGHTS=Path(__file__).with_name("models") / "contest_gate.json"
STATES=("search","modal","banner","page")


def features(row,obs,p=None):
    if p is None:
        p={k:row["joint_"+k] for k in STATES[:3]}
        p["page"]=max(0.,1-math.fsum(p.values()))
    out={"prior_"+k:p[k] for k in STATES}
    out["keep_"+retention_gate.incumbent(row)]=1.
    for k in motion_state.SCORES:
        out[k]=obs[k]
    for k in ("change_ratio","scene_stay","outside_change","local_stay","vicinity_change","field_change","field_stay"):
        out[k]=obs.get(k) or 0.
    out["input"]=int(obs.get("input_box") is not None)
    out["still_field"]=out["field_stay"]*(1-out["field_change"])
    out["changing_field"]=out["field_stay"]*math.sqrt(out["field_change"])
    out["closed_query"]=p["search"]*out["motion_close"]
    for k in ("element_role","search_signal","banner_signal","region_kind","layer4","layer8","overlay4","overlay8"):
        out[k+"_"+str(row.get(k))]=1.
    out["strip"]=row.get("strip_score") or 0.
    out["panel"]=float(bool(row.get("interior_box") or row.get("panel_box")))
    return out


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    m=json.loads(raw)
    if (m["version"]!=1 or not .5<=m["threshold"]<1 or not .5<=m["close_min"]<=1
            or set(m["weights"])!=set(STATES) or any(not w or not all(map(math.isfinite,w.values()))
            for w in m["weights"].values())):
        raise ValueError("다중 후보 모델을 확인하세요.")
    return m,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def predict(x,model):
    logits={k:math.fsum(w.get(i,0.)*v for i,v in x.items()) for k,w in model["weights"].items()}
    peak=max(logits.values())
    exp={k:math.exp(v-peak) for k,v in logits.items()}
    denom=math.fsum(exp.values())
    return {k:exp[k]/denom for k in STATES}


def decide(row,obs):
    if obs["change_status"]!="paired":
        return (*retention_gate.decide(row),None,False)
    model=load()[0]
    scores=predict(features(row,obs),model)
    keep=retention_gate.incumbent(row)
    locked=bool(row.get("retry_status")=="changed" or row.get("error") or row.get("review_error"))
    # On a reliable close, remove the search option even if the previous
    # decision was already non-search. Still compare all remaining options.
    closed=not locked and obs["motion_kind"]=="close" and obs["motion_close"]>=model["close_min"]
    supported=review_motion.supported(row)
    allowed=[k for k in STATES if k!="search" or (not closed and (supported or keep==k))]
    candidate=keep if locked else max(allowed,key=scores.get)
    if candidate==keep:
        return candidate,None,False,scores,closed
    baseline=0. if closed and keep=="search" else scores[keep]
    score=round(scores[candidate]/(scores[candidate]+baseline),6)
    return candidate,score,score>=model["threshold"],scores,closed

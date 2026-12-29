"""Compare a search surface with a competing strip, then protect the task independently."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import contest_gate
import retention_gate
import veto_gate

WEIGHTS=Path(__file__).with_name("models")/"stable_gate.json"
PAIR=("search","banner")


def features(row,obs,p=None):
    # Keep the direction of the interaction, not just its amount. A rotating
    # strip can move simultaneously with a much smaller edit in the field.
    x=veto_gate.features(row,obs,p)
    field=obs["input_box"]
    strip=row.get("strip_box") or row.get("banner_box")
    delta=obs["field_change"] or 0.
    x.update(edited=float(delta>0),ink=math.sqrt(delta)*(1-delta),
             query_edited=x["query"]*float(delta>0),stationary_query=x["query"]*float(delta==0),
             input_close=x["motion_close"]*float(bool(field)),changing_outside=x["outside_change"]*(1-delta),
             strip_exists=float(bool(strip)),both_regions=float(bool(field and strip)),
             active_strip=x["strip"]*x["query"],opening_with_input=x["motion_open"]*float(bool(field)))
    if field and strip:
        y,h=field[1],field[3]
        t,u=strip[1],strip[3]
        x["strip_gap"]=max(t-y-h,y-t-u,0.)
        x["strip_overlap"]=max(0.,min(y+h,t+u)-max(y,t))/max(.0001,h)
    for k in ("banner_position","pixel_cue","motion_kind","scene_kind"):
        x[k+"_"+str(row.get(k) if k in ("banner_position","pixel_cue") else obs[k])]=1.
    return x


def task_features(row,obs,p=None,*,label=None):
    x=features(row,obs,p)
    label=label or row["predicted"]
    x["task_"+str(label)]=1.
    for k in ("first","reviewer","foreground","background"):
        x["supports_"+k]=float(row.get(k)==label)
    x["votes_agree"]=float(row.get("first")==row.get("reviewer"))
    x["first_confidence"]=(row.get("confidence") or 0.)*x["supports_first"]
    x["result_list"]=x["result"]*float(label=="목록")
    x["active_nonquery"]=x["query"]*float(label not in ("목록","기타"))
    x["list_edit"]=float(label=="목록")*x["edited"]
    # Repeated rows and a changing field favor browsing; changes restricted
    # to the strip should not suppress an otherwise well supported page.
    x["unsupported_edit"]=x["edited"]*float(label not in ("목록","기타"))
    x["edited_results"]=x["list_edit"]*x["result"]
    x["unchanged_body"]=x["stationary_query"]*float(label not in ("목록","기타"))
    x["items_match"]=x["search_items"]*float(label=="목록")
    x["joint_support"]=x["supports_first"]*x["supports_reviewer"]
    x["agreement_no_field"]=x["joint_support"]*(1-x["input"])
    return x


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    model=json.loads(raw)
    if model["version"]!=1 or not .5<=model["rivalry"]["accept"]<1. or any(not m["weights"] or not math.isfinite(m["bias"])
            or not all(map(math.isfinite,m["weights"].values())) for m in (model["rivalry"],model["keep"])):
        raise ValueError("검색창·배너 및 대표 유형 모델을 확인하세요.")
    return model,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def choose(row,obs,original):
    """Rerank just the surviving pair. Preserve their joint mass and other states."""
    selected,_,accepted,scores,closed,risks,excluded=original
    keep=retention_gate.incumbent(row)
    incumbent=selected if accepted else keep
    if (scores is None or selected not in PAIR or any(k in excluded for k in PAIR)
        or row.get("retry_status")=="changed" or row.get("error") or row.get("review_error") or not row.get("first")):
        return original,None,False
    p=veto_gate.probability(features(row,obs),load()[0]["rivalry"])
    total=scores["search"]+scores["banner"]
    scores=dict(scores,search=total*p,banner=total*(1-p))
    candidate=max((k for k in veto_gate.STATES if k not in excluded),key=scores.get)
    base=0. if keep in excluded else scores[keep]
    ratio=None if candidate==keep else round(scores[candidate]/(scores[candidate]+base),6)
    threshold=load()[0]["rivalry"]["accept"] if {candidate,keep}==set(PAIR) else contest_gate.load()[0]["threshold"]
    accepted=ratio is not None and ratio>=threshold
    result=candidate if accepted else keep
    return (candidate,ratio,accepted,scores,closed,risks,excluded),p,result!=incumbent


def protect(row,obs,proposed,competition=None):
    if (obs["change_status"]!="paired" or row["predicted"]==proposed or not row.get("predicted")
        or not proposed or row.get("retry_status")=="changed" or row.get("error") or row.get("review_error")):
        return None,False
    head=load()[0]["keep"]
    current=veto_gate.probability(task_features(row,obs),head)
    alternate=veto_gate.probability(task_features(row,obs,label=proposed),head)
    # In a direct banner/search switch compare the old and proposed task
    # conditional on the new competition evidence. A landing page can still
    # be behind a search panel, but cannot be the search panel's task.
    if competition is not None:
        def relevance(label):
            return competition if label in ("목록","기타") else 1.-competition
        current*=.5+.5*relevance(row["predicted"])
        alternate*=.5+.5*relevance(proposed)
    p=current/(current+alternate)
    return p,p>=.5

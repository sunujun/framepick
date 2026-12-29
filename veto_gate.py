"""Screen-specific surface exclusions and conditional search-results recognition."""
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

import contest_gate
import retention_gate

STATES=contest_gate.STATES
WEIGHTS=Path(__file__).with_name("models")/"veto_gate.json"


def layout(raw,box):
    """Compare aligned repeated rows below the field with the surrounding page.

    A missing field falls back to a broad central crop, explicitly flagged.
    There is no OCR, URL, reference label, DOM or action history here.
    """
    with Image.open(io.BytesIO(raw)) as im:
        im.draft("RGB",(320,200))
        gray=np.asarray(im.convert("L").resize((320,200),Image.Resampling.BILINEAR),dtype=np.float32)/255.
    x,y,w,h=box or (.18,.05,.64,.1)
    center=round(320*(x+w/2))
    width=max(48,round(160*w))
    left,right=max(0,center-width),min(320,center+width)
    top=max(0,min(176,round((y+h)*200)))
    field=gray[max(0,top-max(round(h*200),8)):top,left:right]
    if not field.size:
        field=gray[:8,left:right]
    out=[float(box is not None),x,y,w,h,gray.mean(),gray.std(),field.mean(),field.std()]
    for zone in [gray[top:top+110,left:right],gray[top:top+110],gray[20:180,48:272]]:
        dx=np.abs(np.diff(zone,axis=1))>.09
        dy=np.abs(np.diff(zone,axis=0))>.09
        rows=dx.mean(1)
        cols=dy.mean(0)
        # Autocorrelation of row density, vertical alignment of glyph edges,
        # horizontal separators and contrast versus the input.
        periodic=[(rows[i:]*rows[:-i]).mean() for i in (6,9,12,15,18,21)]
        out.extend([zone.mean(),zone.std(),abs(zone.mean()-field.mean()),
                    rows.mean(),rows.std(),rows.max(),cols.mean(),cols.std(),cols.max(),
                    (rows<.02).mean(),(cols<.02).mean(),dy.mean(1).max(),*periodic])
        for part in np.array_split(dx,4,axis=1):
            out.extend([part.mean(),part.mean(1).std()])
    return np.asarray(out,dtype=np.float32)


def visual(values,forest):
    total=0.
    for tree in forest["trees"]:
        node=tree[0]
        while node[0]!=-1:
            node=tree[node[2] if float(values[node[0]])<=node[1] else node[3]]
        total+=node[2]
    return round(total/len(forest["trees"]),7)


def features(row,obs,p=None):
    x=contest_gate.features(row,obs,p)
    for k in ("task_signal","first","reviewer","page4","page8","search_task"):
        x[k+"_"+str(row.get(k))]=1.
    q=obs["result_score"]
    query=obs["motion_open"]+obs["motion_stay"]
    x.update(result=q,result_field=q*x["input"],result_query=q*query,
             result_panel=q*x["panel"],query=query,query_field=query*x["input"],
             closed_field=obs["motion_close"]*x["input"],
             close_rank=float(obs["motion_kind"]=="close"),
             search_items=float(row.get("task_signal")=="items" or row.get("overlay8")=="peers"))
    x["repeat"]=row.get("repeat_score") or 0.
    x["aligned_results"]=q*x["repeat"]
    x["residual_query"]=float(obs["motion_kind"]=="close")*p_search(x)
    for key in ("first","reviewer"):
        x["result_list_"+key]=q*float(row.get(key)=="목록")
    return x


def p_search(x):
    return x["prior_search"]+x.get("keep_search",0.)


def active(x,model):
    raw={k:h["bias"]+math.fsum(v*h["weights"].get(key,0.) for key,v in x.items())
         for k,h in model["active"].items()}
    exp={k:math.exp(v-max(raw.values())) for k,v in raw.items()}
    return {k:v/math.fsum(exp.values()) for k,v in exp.items()}


def probability(x,head):
    z=head["bias"]+math.fsum(v*head["weights"].get(k,0.) for k,v in x.items())
    return 1./(1.+math.exp(-max(-40.,min(z,40.))))


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    m=json.loads(raw)
    f=m["forest"]
    heads=m["heads"]
    if (m["version"]!=1 or set(heads)!=set(STATES)
        or set(m["active"])!={"modal","results","query"}
        or any(not math.isfinite(h["bias"]) or not h["weights"] or not all(map(math.isfinite,h["weights"].values()))
               for h in m["active"].values())
        or any(not 0<h["cut"]<1 or not math.isfinite(h["bias"]) or not h["weights"]
               or not all(map(math.isfinite,h["weights"].values())) for h in heads.values())
        or f["classes"]!=["modal","results"] or not f["trees"] or f["size"]!=87
        or any(not tree or any((len(n)!=3 or min(n[1:])<0 or not math.isclose(sum(n[1:]),1,abs_tol=1e-6))
               if n[0]==-1 else (len(n)!=4 or not 0<=n[0]<f["size"] or not math.isfinite(n[1])
                                  or not all(i<j<len(tree) for j in n[2:]))
               for i,n in enumerate(tree)) for tree in f["trees"])):
        raise ValueError("후보 제외 모델을 확인하세요.")
    return m,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def rejected(scores,risks,heads):
    # If independent classifiers reject every option, abstain from pruning.
    blocked=[k for k in STATES if risks[k]>=heads[k]["cut"]]
    return [] if len(blocked)==len(scores) else blocked


def decide(row,obs):
    if obs["change_status"]!="paired":
        return (*retention_gate.decide(row),None,False,None,[])
    heads=load()[0]["heads"]
    x=features(row,obs)
    risks={k:probability(x,heads[k]) for k in STATES}
    scores=contest_gate.predict(contest_gate.features(row,obs),contest_gate.load()[0])
    keep=retention_gate.incumbent(row)
    locked=bool(row.get("retry_status")=="changed" or row.get("error") or row.get("review_error") or not row.get("first"))
    excluded=[] if locked else rejected(scores,risks,heads)
    # Resolve the remaining active pair by purpose. Do not move any
    # probability mass between foreground and background candidates.
    if excluded==["banner","page"]:
        panel=active(x,load()[0])
        total=scores["search"]+scores["modal"]
        scores.update(search=total*(panel["results"]+panel["query"]),modal=total*panel["modal"])
    closed=obs["motion_kind"]=="close" and "search" in excluded
    candidate=keep if locked else max((k for k in STATES if k not in excluded),key=scores.get)
    if candidate==keep:
        return candidate,None,False,scores,closed,risks,excluded
    baseline=0. if keep in excluded else scores[keep]
    score=round(scores[candidate]/(scores[candidate]+baseline),6)
    return candidate,score,score>=contest_gate.load()[0]["threshold"],scores,closed,risks,excluded

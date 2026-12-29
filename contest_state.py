"""Learn changes inside an input independently of its surroundings."""
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

import locality_state as prior
import motion_state as scene
import search_transition

WEIGHTS = Path(__file__).with_name("models") / "contest_state.json"
EXTRA = ("input_box","field_change","field_stay")


def bounds(proposals):
    # Never substitute a surrounding panel for an input. The crop stays at
    # the same coordinates when one endpoint has no visible field.
    choices = [(v,box) for v,box in (p["field"] for p in proposals) if box and v>=.35]
    if not choices:
        return None
    _,(x,y,w,h)=max(choices)
    a,b=max(0,math.floor(x*640)),max(0,math.floor(y*400))
    c,d=min(640,math.ceil((x+w)*640)),min(400,math.ceil((y+h)*400))
    return (a,b,c,d) if c-a>=10 and d-b>=6 else None


def crop(raw,rect):
    with Image.open(io.BytesIO(raw)) as image:
        image.draft("RGB",(640,400))
        gray=image.convert("L").resize((640,400),Image.Resampling.BILINEAR)
        return np.asarray(gray.crop(rect),dtype=np.float32)/255.


def input_features(before,after,proposals):
    rect=bounds(proposals)
    if rect is None:
        return None,dict(input_box=None,field_change=None)
    a,b,c,d=rect
    box=[a/640,b/400,(c-a)/640,(d-b)/400]
    x=crop(before,rect)
    y=x if before==after else crop(after,rect)
    delta=y-x
    mask=np.abs(delta)>.07
    n,m=mask.shape
    # Compare the editable middle, the frame, and leading/trailing glyphs.
    # A change in a small number of letters can disappear at scene scale.
    iy,ix=max(1,n//6),max(1,m//18)
    core=mask[iy:-iy,ix:-ix]
    total=max(int(mask.sum()),1)
    values=[*box,mask.mean(),core.mean(),core.sum()/total,
            (mask.sum()-core.sum())/(mask.size-core.size),
            mask.mean(0).max(),mask.mean(1).max(),np.any(mask,0).mean(),
            np.any(mask,1).mean(),np.abs(delta).mean(),delta.mean(),delta.std(),
            (delta>.12).mean(),(delta<-.12).mean(),
            np.logical_xor(np.abs(np.diff(x,axis=1))>.12,np.abs(np.diff(y,axis=1))>.12).mean()]
    for col in np.array_split(mask,4,axis=1):
        values.extend([col.mean(),col.sum()/total])
    for p,img in zip(proposals,(x,y),strict=True):
        dx,dy=np.abs(np.diff(img,axis=1)),np.abs(np.diff(img,axis=0))
        values.extend([p["field"][0],p["search"][0],img.mean(),img.std(),
                       (dx>.10).mean(),(dy>.10).mean(),(dy>.08).mean(1).max(),
                       img[iy:-iy,ix:-ix].std(),img.std(0).mean()])
    return np.asarray(values),dict(input_box=box,field_change=round(float(mask.mean()),7))


def features(before,after,proposals=None):
    if proposals is None:
        with Image.open(io.BytesIO(before)) as a,Image.open(io.BytesIO(after)) as b:
            if a.size!=b.size:
                return None
        left=prior.locate(before)
        proposals=left,left if before==after else prior.locate(after)
    pair=prior.features(before,after,proposals)
    if pair is None:
        return None
    base,x,z,info=pair
    inner,extra=input_features(before,after,proposals)
    return base,x,z,inner,info | extra


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    m=json.loads(raw)
    if (m["version"]!=1 or not 0<m["alpha"]<1 or not 0<m["beta"]<1 or any(
            tuple(branch["classes"])!=scene.KINDS or not branch["trees"] or any(
                not tree or any((len(n)!=6 or min(n[1:])<0 or not math.isclose(sum(n[1:]),1,abs_tol=1e-6))
                if n[0]==-1 else (len(n)!=4 or not 0<=n[0]<branch["size"] or not math.isfinite(n[1])
                                 or not all(i<j<len(tree) for j in n[2:]))
                for i,n in enumerate(tree)) for tree in branch["trees"])
            for branch in (m["scene"],m["local"],m["field"]))):
        raise ValueError("입력란 변화 모델을 확인하세요.")
    return m,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def describe(g,v,f,model):
    combined=prior.fuse(g,v,model["alpha"])
    overall=scene.describe(g)
    return {**scene.describe(prior.fuse(combined,f,model["beta"])),
            "scene_kind":overall["motion_kind"],"scene_stay":overall["motion_stay"],
            "local_stay":scene.describe(v)["motion_stay"],"field_stay":scene.describe(f)["motion_stay"]}


def detect(before,after):
    pair=features(before,after) if before is not None else None
    if pair is None:
        return prior.detect(None,b"") | dict.fromkeys(EXTRA) | {
            "change_status":"missing" if before is None else "mismatch"}
    base,x,z,inner,info=pair
    model=load()[0]
    scores=[scene.score(data,model[name]) if data is not None else None
            for data,name in zip((x,z,inner),("scene","local","field"),strict=True)]
    return dict(change_status="paired",change_ratio=round(float(base[0]),7),
                open_score=round(search_transition.score(base),7),**info,**describe(*scores,model))

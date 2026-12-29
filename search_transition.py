"""Direction-sensitive visual evidence. No click, DOM, path or URL at inference."""
import hashlib
import io
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

WEIGHTS = Path(__file__).with_name("models") / "search_transition.json"
SIZE = (320, 200)


def _thumbnail(raw):
    with Image.open(io.BytesIO(raw)) as image:
        shape=image.size
        image.draft("RGB", SIZE)
        return shape,np.asarray(image.convert("L").resize(SIZE, Image.Resampling.BILINEAR),
                                dtype=np.float32)/255.


def _stats(image):
    dx=np.abs(np.diff(image,axis=1))
    dy=np.abs(np.diff(image,axis=0))
    row=(dy>.09).mean(axis=1)
    # New long horizontal edges and the short gap between the two sides
    # distinguish an input field from a tall slide or a broad dimming mask.
    paired=max(np.minimum(row[i:],row[:-i]).max() for i in (4,6,8,10,12,14,16))
    return [image.mean(),image.std(),(image>.90).mean(),(image<.24).mean(),
            (dx>.13).mean(),(dy>.13).mean(),row.max(),paired,
            (image.std(axis=1)<.065).mean(),(dx>.18).mean(axis=1).max()]


def features(before,after):
    size,left=_thumbnail(before)
    current,right=_thumbnail(after)
    if size!=current:
        return None
    delta=right-left
    mag=np.abs(delta)
    moving=mag>.07
    v=[moving.mean(),mag.mean(),mag.std(),(delta>.16).mean(),(delta<-.16).mean()]
    for a,b in ((0,42),(42,92),(92,150),(150,200),(0,200)):
        mask=moving[a:b]
        d=delta[a:b]
        x,y=mask.mean(axis=0),mask.mean(axis=1)
        v.extend([mask.mean(),d.mean(),d.std(),x.std(),y.std(),x.max(),y.max(),
                  (y>.6).mean(),(y<.03).mean(),(d>.30).mean(),(d<-.30).mean()])
        earlier,later=_stats(left[a:b]),_stats(right[a:b])
        v.extend(later)
        v.extend(float(new-old) for old,new in zip(earlier,later))
    return np.asarray(v,dtype=np.float64)


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    m=json.loads(raw)
    n=m["size"]
    if (m["version"]!=1 or not .5<m["minimum"]<=1 or not m["trees"]
            or not all(len(node)==4 and type(node[0]) is int and -1<=node[0]<n and
                       math.isfinite(node[1]) and (0<=node[1]<=1 if node[0]<0 else
                       all(type(k) is int and i<k<len(tree) for k in node[2:]))
                       for tree in m["trees"] for i,node in enumerate(tree))):
        raise ValueError("화면 변화 모델을 확인하세요.")
    return m,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def score(values, model=None):
    m=load()[0] if model is None else model
    if len(values)!=m["size"] or not np.isfinite(values).all():
        raise ValueError("화면 변화 특징을 확인하세요.")
    data=np.asarray(values,dtype=np.float32)
    total=0.
    for tree in m["trees"]:
        node=tree[0]
        while node[0]>=0:
            node=tree[node[2] if float(data[node[0]])<=node[1] else node[3]]
        total+=node[1]
    return total/len(m["trees"])


def detect(before,after):
    if before is None:
        return "missing",None,None
    x=features(before,after)
    if x is None:
        return "mismatch",None,None
    return "paired",round(float(x[0]),7),round(score(x),7)

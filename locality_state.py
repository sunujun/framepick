"""Independent whole-frame and search-neighborhood observations, joined after scoring."""
from functools import lru_cache
from pathlib import Path
import hashlib
import io
import json
import math

import numpy as np
from PIL import Image

import refined_detector
import search_transition
import motion_state as scene

WEIGHTS = Path(__file__).with_name("models") / "locality_state.json"
EXTRA = ("vicinity_box","vicinity_change","outside_change","scene_kind","scene_stay","local_stay")


def locate(raw):
    """Use the frozen visual detector, with no labels, DOM, focus or interaction data."""
    with Image.open(io.BytesIO(raw)) as img:
        gray = np.asarray(img.convert("L"), dtype=np.int16)
    found = refined_detector.detect(gray)
    return {k:found.get(k,(0.,None)) for k in ("field","search")}


def region(left, right):
    # Compare at the same coordinates even when a panel has disappeared.
    choices = []
    for proposal in (left,right):
        for name in ("field","search"):
            confidence,box = proposal[name]
            if not box or confidence < .35:
                continue
            x,y,w,h = box
            if name=="search":
                h = min(.15,h)
            choices.append((confidence + .12*(name=="field"),x,y,w,h))
    if not choices:
        return None
    _,x,y,w,h = max(choices)
    x1,x2 = max(0,math.floor((x-.045)*320)),min(320,math.ceil((x+w+.045)*320))
    y1,y2 = max(0,math.floor((y-.055)*200)),min(200,math.ceil((y+h+.105)*200))
    return (x1,y1,x2,y2) if x2-x1>=3 and y2-y1>=3 else None


def neighborhood(before, after, proposals=None):
    if proposals is None:
        left = locate(before)
        proposals = left, left if before == after else locate(after)
    rect = region(*proposals)
    if rect is None:
        return None, None, None, None
    x,y,r,s = rect
    a,b = (search_transition._thumbnail(raw)[1][y:s,x:r] for raw in (before,after))
    delta = b-a
    mag = np.abs(delta)
    mask = mag>.07
    box = [x/320,y/200,(r-x)/320,(s-y)/200]
    # Only features inside this rectangle enter the local forest. Neither
    # model learns from a page's URL, its DOM, or the observed click.
    f = box + [float(mask.mean()),mag.mean(),mag.std(),delta.mean(),
               (delta<-.07).mean(),(delta>.07).mean(),mask.mean(0).max(),mask.mean(1).max()]
    for j, img in zip(proposals,(a,b),strict=True):
        dx = np.abs(np.diff(img,axis=1))
        dy = np.diff(img,axis=0)
        edges = (np.abs(dy)>.09).mean(axis=1)
        f.extend([j[k][0] for k in ("field","search")])
        f.extend([img.mean(),img.std(),(img>.90).mean(),(img<.24).mean(),
                  img.std(axis=1).mean(),(dx>.13).mean(),edges.max(),edges.mean(),
                  (dy>.09).mean(axis=1).max(),(dy<-.09).mean(axis=1).max(),
                  (img.std(axis=1)<.065).mean()])
    return np.asarray(f), box, int(mask.sum()), mask.size


def features(before, after, proposals=None):
    base,x = scene.features(before,after)
    if x is None:
        return None
    z,box,count,area = neighborhood(before,after,proposals)
    outside = float(base[0])
    if box is not None:
        outside = (round(outside*64000)-count)/(64000-area)
    return base,x,z,dict(vicinity_box=box, vicinity_change=round(count/area,7) if box else None,
                         outside_change=round(outside,7))


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    m = json.loads(raw)
    if (m["version"] != 1 or not 0 < m["alpha"] < 1 or any(
            tuple(branch["classes"]) != scene.KINDS or not branch["trees"] or any(
                not tree or any((len(n)!=6 or min(n[1:])<0 or not math.isclose(sum(n[1:]),1,abs_tol=1e-6))
                if n[0]==-1 else (len(n)!=4 or not 0<=n[0]<branch["size"] or not math.isfinite(n[1])
                                 or not all(i<j<len(tree) for j in n[2:]))
                for i,n in enumerate(tree)) for tree in branch["trees"])
            for branch in (m["scene"],m["local"]))):
        raise ValueError("검색 영역과 화면 변화 모델을 확인하세요.")
    return m, hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def fuse(global_scores, local_scores, alpha):
    if local_scores is None:
        return global_scores
    return [g+(v-g)*alpha for g,v in zip(global_scores,local_scores,strict=True)]


def detect(before, after):
    pair = features(before,after) if before is not None else None
    if pair is None:
        return dict(scene.detect(None,b""), **dict.fromkeys(EXTRA)) | {
            "change_status":"missing" if before is None else "mismatch", "scene_kind":"unknown"}
    base,x,z,info = pair
    model = load()[0]
    g = scene.score(x,model["scene"])
    v = scene.score(z,model["local"]) if z is not None else None
    primary = scene.describe(g)
    return dict(change_status="paired", change_ratio=round(float(base[0]),7),
                open_score=round(search_transition.score(base),7), **info,
                scene_kind=primary["motion_kind"], scene_stay=primary["motion_stay"],
                local_stay=scene.describe(v)["motion_stay"],
                **scene.describe(fuse(g,v,model["alpha"])))

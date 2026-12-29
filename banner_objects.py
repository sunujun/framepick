"""Screen-relative visual detector for nonblocking notice and consent banners.

Only RGB pixels enter this detector. Compact trees are loaded once without
a training runtime. Scores rank proposals and are not calibrated probabilities.
"""
import hashlib
import io
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

WEIGHTS = Path(__file__).with_name("models") / "banner_objects.json"
W, H = 320, 200


def anchors(edge):
    """Full bands from color transitions plus floating bottom-corner panels."""
    boxes = set()
    for h in (7, 10, 14, 20, 28, 38, 54, 70, 87):
        boxes.update(((0, 0, W, h), (0, H-h, W, H)))
    for y in (9, 17, 25, 34, 43, 52, 61):
        for h in (9, 14, 24):
            boxes.add((0, y, W, y+h))
    for width in (87, 115, 157, 217, 292):
        for h in (19, 36, 56, 83, 125):
            for x in (5, W-5-width):
                boxes.add((x, H-h-6, x+width, H-6))
    for width in (100, 192, 230):
        for h in (16, 35, 67):
            boxes.add(((W-width)//2, H-h-4, (W+width)//2, H-4))
    cuts = [0, H]
    peaks = np.flatnonzero((edge > .25) & (edge >= np.roll(edge, 1)) & (edge >= np.roll(edge, -1)))
    cuts.extend(peaks[np.argsort(-edge[peaks], kind="stable")[:18]].tolist())
    for a in cuts:
        for b in cuts:
            if 5 <= b-a <= 70 and (a < 70 or b > 170):
                boxes.add((0, a, W, b))
    return np.asarray(sorted(boxes), dtype=np.int32)


def extract(raw):
    with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
        if im.width * im.height > 24_000_000 or min(im.size) < 80:
            return None, None
        im.draft("RGB", (W, H))
        rgb = np.asarray(im.convert("RGB").resize((W, H), Image.Resampling.BILINEAR), np.int16)
    g = (rgb[:, :, 0] + rgb[:, :, 1]*2 + rgb[:, :, 2]) / 1020.
    sat = np.ptp(rgb, axis=2) / 255.
    dy = np.abs(np.diff(rgb, axis=0, prepend=rgb[:1])).max(2)
    dx = np.abs(np.diff(rgb, axis=1, prepend=rgb[:, :1])).max(2)
    edge = (dy > 19).mean(1)
    x, y, a, b = anchors(edge).T
    w, h = a-x, b-y
    if (np.any(x < 0) or np.any(y < 0) or np.any(a > W) or np.any(b > H)
            or np.any(w <= 0) or np.any(h <= 0)):
        raise ValueError("배너 후보 경계 오류")
    boxes = np.column_stack((x/W, y/H, w/W, h/H))
    channels = np.stack((g, g*g, sat, dx>13, dy>13, dx>43, dy>43,
                         (dx<4) & (dy<4), g>.94, g<.08), axis=2)
    integral = np.pad(channels.cumsum(0).cumsum(1), ((1,0),(1,0),(0,0)))

    def patch(left, top, right, end):
        vals = (integral[end,right] - integral[top,right]
                - integral[end,left] + integral[top,left])
        vals /= np.maximum((right-left)*(end-top), 1)[:,None]
        vals[:,1] = np.sqrt(np.maximum(0, vals[:,1]-vals[:,0]**2))
        return vals

    inside = patch(x+1, y+1, a-1, b-1)
    left = patch(x+1, y+1, x+w//5, b-1)
    right = patch(a-w//5, y+1, a-1, b-1)
    center = patch(x+w//4, y+1, a-w//4, b-1)
    band = np.maximum(2,h//5)
    top = patch(x+1, y+1, a-1, y+band)
    bottom = patch(x+1, b-band, a-1, b-1)
    above = patch(x,np.maximum(0,y-6),a,y)
    below = patch(x,b,a,np.minimum(H,b+6))
    lower = patch(x+1,y+h//2,a-1,b-1)
    boundary = patch(x, y, a, y+1)[:,[4,6]]
    end = patch(x, np.minimum(H-1,b), a, np.minimum(H,b+1))[:,[4,6]]
    # A centered notice often has wide, uniform margins. Header menus and
    # navigation controls tend to distribute glyphs across the full width.
    zones = np.stack([patch(x+w*i//10, y+1, x+w*(i+1)//10, b-1)[:,3] for i in range(10)],axis=1)
    # Text strips typically have a single centered instruction or two
    # compact control clusters. Measure vertical support and the symmetry
    # of the underlying fill independently of the visible text.
    bands = np.stack([patch(x, y+h*i//5, a, y+h*(i+1)//5) for i in range(5)], axis=1)
    bands_x = bands[:,:,3]
    bands_y = bands[:,:,4]
    text_mass = np.maximum(1e-4, zones.sum(1))
    loc = (zones * np.linspace(-1,1,10)).sum(1)/text_mass
    spread = (zones * (np.linspace(-1,1,10)-loc[:,None])**2).sum(1)/text_mass
    centered = (center[:,3]+.001)/(left[:,3]+right[:,3]+.002)
    edge_col = np.abs(left[:,:3]-right[:,:3])
    feats = np.column_stack((
        boxes, b/H, w/h, boundary, end, inside, center, left, right, lower,
        centered, np.abs(loc), spread, edge_col.max(1),
        bands_x, bands_y, bands_x.std(1), bands_y.std(1),
        bands_x.max(1), bands_y.max(1), bands[:, :, 0].std(1),
        np.abs(bands[:, 0, 0] - bands[:, -1, 0]),
        np.minimum(boundary[:,0],end[:,0]), np.maximum(boundary[:,0],end[:,0]),
        (left[:,7]+right[:,7])/2, np.abs(left[:,3]-right[:,3]),
        (zones[:,0]+zones[:,-1])/2, np.maximum(zones[:,0], zones[:,-1]),
        above, below, top, bottom, np.abs(left-right), center-(left+right)/2,
        np.abs(inside-above), np.abs(inside-below), np.abs(top-bottom),
        (zones<.012).mean(1), zones.std(1), zones.max(1), zones[:,1:-1].min(1),
        np.abs(zones-zones[:,::-1]).mean(1), zones,
    ))
    return boxes, feats


@lru_cache(maxsize=1)
def load():
    data = json.loads(WEIGHTS.read_bytes())
    if (data["version"] != 1 or not 0 < data["threshold"] <= data["strict"] <= 1
            or not math.isfinite(data["bias"]) or not data["trees"]):
        raise ValueError("배너 객체 모델을 확인하세요.")
    # Pad and traverse all trees simultaneously.
    arr = np.zeros((len(data["trees"]), max(map(len, data["trees"])), 5))
    for i, tree in enumerate(data["trees"]):
        arr[i, :len(tree)] = tree
    data["forest"] = tuple(arr[:,:,i].astype(int) if i in (0,2,3) else arr[:,:,i] for i in range(5))
    return data


@lru_cache(maxsize=1)
def signature():
    return hashlib.sha256(Path(__file__).read_bytes() + WEIGHTS.read_bytes()).hexdigest()


def scores(x):
    model = load()
    f, threshold, left, right, value = model["forest"]
    tree = np.arange(len(f))[:,None]
    row = np.arange(len(x))
    node = np.zeros((len(f),len(x)), dtype=int)
    for _ in range(model["depth"]):
        lo = x[row, f[tree, node]] <= threshold[tree, node]
        node = np.where(lo, left[tree, node], right[tree, node])
    v = model["bias"] + value[tree,node].sum(0)
    return 1/(1+np.exp(-v))


def detect(raw):
    boxes, x = extract(raw)
    if x is None:
        return {"box": None, "score": 0.}
    p = scores(x)
    i = int(p.argmax())
    return {"score": round(float(p[i]), 6), "box": boxes[i].tolist()}

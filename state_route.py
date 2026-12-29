"""Score active UI before any 8B answer. No reviewed status or post-hoc state."""
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

import active_state as state

WEIGHTS = Path(__file__).with_name("models") / "state_route.json"
ALIASES = {"first": "category", "page4": "page", "overlay4": "overlay",
           "visual_layer": "visual", "layer4": "layer"}
CUES = ("search_signal", "surface_kind", "task_signal", "pixel_cue", "banner_signal",
        "banner_position", "region_kind", "element_role", "search_state",
        *state.BOXES, *state.SCORES, *state.FLAGS)


def observation(row):
    """Only immutable fields observed during primary. Search state can change later."""
    obs = {k: row.get(k) for k in CUES}
    for name, primary in ALIASES.items():
        obs[name] = row.get(primary, row.get(name))
    if row.get("pre_guard_layer"):
        obs["search_state"] = row["pre_guard_layer"]["search_state"]
    return obs


def visual_features(raw):
    """Foreground cards and input bars often occlude or defocus the background."""
    with Image.open(io.BytesIO(raw)) as img:
        if min(img.size)<48:
            return None
        img.draft("RGB",(240,150))
        rgb = np.asarray(img.convert("RGB").resize((240,150),Image.Resampling.BILINEAR),np.float32)
    y = rgb.mean(axis=2)
    chroma = np.ptp(rgb,axis=2)
    delta = np.maximum(np.abs(np.diff(y,axis=1,append=y[:,-1:])),
                       np.abs(np.diff(y,axis=0,append=y[-1:,:])))
    maps = np.stack([y, chroma, (y>232), (y<50), (delta<2), (delta>12), (delta>40)])
    # Measure relative detail and contrast inside and around a potential dialog.
    v = []
    for zone in (maps, maps[:,:48], maps[:,48:], maps[:,:48,48:-48],
                 maps[:,24:115,48:-48], maps[:,115:],
                 np.concatenate((maps[:,:,:36], maps[:,:,-36:]), axis=2)):
        v.extend(zone.mean(axis=(1,2)))
        v.extend(zone[:2].std(axis=(1,2)))
        v.extend(zone.mean(axis=2).std(axis=1))
    return np.asarray(v, dtype=float)


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    payload = json.loads(raw)
    model = payload["observations"]
    pixels = payload["pixels"]
    bias = np.asarray(pixels["bias"], dtype=float)
    coef = np.asarray(pixels["weights"], dtype=float)
    if (payload["version"] != 1 or model["classes"] != list(state.CLASSES)
            or len(model["bias"]) != 4 or not model["weights"]
            or not all(len(w) == 4 and all(math.isfinite(v) for v in w)
                       for w in (model["bias"], *model["weights"].values()))
            or coef.shape != (4, 112) or bias.shape != (4,)
            or not np.all(np.isfinite(coef)) or not np.all(np.isfinite(bias))):
        raise ValueError("재검토 전 활성 상태 모델을 확인하세요.")
    return model, (coef, bias), hashlib.sha256(raw).digest()


@lru_cache(maxsize=1)
def signature():
    return hashlib.sha256(Path(__file__).read_bytes() + load()[2] +
                          Path(state.__file__).read_bytes()).hexdigest()


def visual_scores(features, params):
    weights, bias = params
    z = weights @ features + bias
    s = np.exp(z - z.max())
    return s / s.sum()


def pixels(raw):
    try:
        x = visual_features(raw)
    except (OSError, ValueError, TypeError):
        x = None
    if x is None:
        return {"route_pixel_search": 0., "route_pixel_modal": 0.}
    p = visual_scores(x, load()[1])
    return {"route_pixel_search": round(float(p[0]), 6),
            "route_pixel_modal": round(float(p[1]), 6)}


def combine(first, semantic, image, cutoff=.30):
    """A second opinion is useful when the apparent task and layer conflict.

    The lower threshold is for asking a question only, never for declaring
    that the screen contains a panel. Require some support from each source.
    """
    a = (semantic["search"], semantic["modal"])
    if any(type(v) not in (int, float) or not 0 <= v <= 1 for v in image) or sum(image) > 1.000001:
        raise ValueError("재검토 전 이미지 점수가 잘못되었습니다.")
    if sum(image):
        search, modal = (round((p+q)*.5, 6) for p, q in zip(a, image, strict=True))
        supported = min(sum(a), sum(image)) >= .05
    else:
        search, modal = (round(v, 6) for v in a)
        supported = True
    target = "search" if search >= modal else "modal"
    consistent = (first in ("기타", "목록") if target == "search"
                  else first in ("설정", "로그인"))
    request = bool(first and not consistent and supported and search + modal >= cutoff)
    return dict(search=search, modal=modal, request=request, reason=target if request else "none")


def predict(first):
    """Return review eligibility; existing 8B reviews must not be duplicated."""
    obs = observation(first)
    p = state.predict(obs, load()[0])
    return combine(obs["first"], p, (first.get("route_pixel_search", 0.),
                                     first.get("route_pixel_modal", 0.)))

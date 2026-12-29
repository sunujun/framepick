"""Recover raised cards whose boundaries are curved, skewed or partly occluded.

This is a fallback for a missing interior crop. It keeps the original scene
for 8B, since an irregular edge can cut off context such as a country list.
All coordinates are normalized xywh on the full image.
"""
import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def signature():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def proposals(gray):
    height, width = gray.shape
    # A single connected paper surface around the controls is more tolerant
    # of curved edges than fitting four straight lines. Use both polarities.
    for field in (gray, 255 - gray):
        for threshold in (222, 176):
            mask, _ = ndimage.label(field >= threshold)
            regions = ndimage.find_objects(mask)
            sizes = np.bincount(mask.ravel())
            for idx in np.argsort(-sizes[1:])[:6]:
                if sizes[idx + 1] < .035 * field.size:
                    break
                sy, sx = regions[idx]
                t, b, l, r = sy.start, sy.stop, sx.start, sx.stop
                h, w = b-t, r-l
                if (not .2*width <= w <= .92*width or not .13*height <= h <= .94*height
                        or min(t,l,height-b,width-r) < 2):
                    continue
                component = mask[sy, sx] == idx + 1
                fill = component.mean()
                if fill < .39:
                    continue
                # Holes are expected where independent actions or text lie.
                silhouette = ndimage.binary_fill_holes(component)
                coverage = float(silhouette.mean())
                if coverage < .81:
                    continue
                ink = float((field[sy,sx][silhouette] < threshold-22).mean())
                if not .025 <= ink <= .56:
                    continue
                band = np.zeros_like(field, dtype=bool)
                band[sy,sx] = silhouette
                inner = field[mask == idx+1]
                surround = field[~band]
                shade = np.median(inner)
                isolation = float(np.mean(surround < shade-22))
                if isolation < .82 or surround.std() < 6:
                    continue
                # A card that belongs to a repeated row has equally bright
                # neighbors. Require raised contrast around the perimeter.
                ring = field[ndimage.binary_dilation(band, iterations=2) & ~band]
                contrast = float(np.mean(ring < shade-14))
                if contrast < .75:
                    continue
                center = 1 - (abs((l+r)/width-1)+abs((t+b)/height-1))/2
                quality = .3*contrast + .3*isolation + .25*coverage + .15*center
                yield round(quality,6), [round(v,6) for v in (l/width,t/height,w/width,h/height)]


def detect(raw):
    try:
        with Image.open(io.BytesIO(raw)) as frame:
            if min(frame.size) < 80 or frame.width*frame.height > 24_000_000:
                return None, 0.
            frame.draft("L", (384,240))
            frame.thumbnail((384,384), Image.Resampling.BILINEAR)
            gray = np.asarray(frame.convert("L"),dtype=np.float32)
    except (OSError, ValueError, TypeError, Image.DecompressionBombError):
        return None, 0.
    score, box = max(proposals(gray), default=(0., None))
    return box, score

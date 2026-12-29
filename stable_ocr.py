"""Bounded local OCR. No recognized strings leave the current screen."""
import hashlib
import io
import os
from pathlib import Path
import sys

from PIL import Image
import review_banner

TIMEOUT=4.25
RETRY_TIMEOUT=2.
MAX_EDGE=896


def signature():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


class Reader:
    """Per-request state, owned by the one semantic reader thread."""
    def __init__(self):
        self.attempts=0
        self.recovered=False

    def __call__(self,raw,observe):
        if sys.platform!="darwin" or os.getenv("FRAMEPICK_VISION")=="off":
            return None
        self.attempts=1
        regions=review_banner.scan(raw,observe,timeout=TIMEOUT,extract=list)
        if isinstance(regions,list):  # An empty page is a valid result.
            return regions
        # The original helper has exited and has been reaped at this point.
        # Vision returns fractional coordinates, valid after uniform rescaling.
        try:
            with Image.open(io.BytesIO(raw)) as im:
                im.thumbnail((MAX_EDGE,MAX_EDGE),Image.Resampling.LANCZOS)
                buf=io.BytesIO()
                im.convert("RGB").save(buf,"JPEG",quality=91)
        except (OSError,ValueError):
            return None
        self.attempts=2
        regions=review_banner.scan(buf.getvalue(),observe,timeout=RETRY_TIMEOUT,extract=list)
        self.recovered=isinstance(regions,list)
        return regions if self.recovered else None

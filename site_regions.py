"""Viewport region inference on already redacted screenshots. No DOM text is stored."""

import hashlib
import io
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

import screen_search as base
import site_acquisition as acquisition
import site_focus as focus
import site_semantic as semantic
import site_sigweb as web
import site_training as training

MODEL = base.MODEL.parent / "region-web-v1.npz"
KINDS = ("header", "main", "aside", "footer", "dialog", "frame", "shadow")
SOURCES = ("document", "iframe", "shadow")
MAX_ITEMS = 8


def valid(box):
    return (
        isinstance(box, list)
        and len(box) == 4
        and all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
        and box[2] > 0
        and box[3] > 0
        and box[0] + box[2] <= 1.000001
        and box[1] + box[3] <= 1.000001
    )


def area(item):
    return item["box"][2] * item["box"][3]


def count(raw, key):
    x = raw.get(key)
    return x if type(x) is int and 0 <= x <= 256 else 0


def inner_frame(shell, parts):
    """An outer dialog may expose only one iframe. Require unambiguous coverage."""
    if (
        not shell
        or shell["source"] != "document"
        or shell["dom"].get("elements") != ["iframe"]
    ):
        return None
    x, y, w, h = shell["box"]
    matches = []
    for row in parts:
        if (
            row["kind"] != "frame"
            or row["source"] != "iframe"
            or not row["dom"].get("layout")
        ):
            continue
        u, v, a, b = row["box"]
        intersection = max(0, min(x + w, u + a) - max(x, u)) * max(
            0, min(y + h, v + b) - max(y, v)
        )
        if intersection >= 0.9 * max(w * h, a * b):
            matches.append(row)
    return matches[0] if len(matches) == 1 else None


def summary(dom):
    """Only bounded structural counts may cross the API boundary."""
    return {
        key: min(len(dom[key]), 14)
        for key in ("actions", "fields", "samples", "heading")
        if isinstance(dom.get(key), list) and dom[key]
    }


def plan(evidence):
    raw = evidence.get("regions")
    if not isinstance(raw, dict):
        raw = {}
    items = raw.get("items")
    parts = []
    for v in items[:24] if isinstance(items, list) else []:
        if (
            not isinstance(v, dict)
            or v.get("kind") not in KINDS
            or v.get("source") not in SOURCES
            or not valid(v.get("box"))
            or not isinstance(v.get("dom"), dict)
        ):
            continue
        parts.append(
            {
                "kind": v["kind"],
                "source": v["source"],
                "box": v["box"],
                "dom": v["dom"],
                "blocking": v["kind"] == "dialog" and v.get("blocking") is True,
            }
        )
    original = evidence.get("focus")
    top = (
        original
        if (
            isinstance(original, dict)
            and valid(original.get("box"))
            and isinstance(original.get("reason"), str)
            and original["reason"] in focus.REASONS
            and isinstance(original.get("foreground"), dict)
            and isinstance(original.get("background"), dict)
        )
        else None
    )
    # An enclosing backdrop is often the full viewport. Prefer its actual interactive panel.
    chosen = next(
        (
            p
            for p in parts
            if p["blocking"] and p["source"] != "document" and area(p) >= 0.012
        ),
        None,
    )
    layer = top
    if chosen is None and top and area(top) > 0.8:
        chosen = next(
            (v for v in parts if v["blocking"] and 0.012 <= area(v) < 0.8), None
        )
    if chosen is None and top:
        chosen = {
            "kind": "dialog",
            "source": "document",
            "box": top["box"],
            "dom": top["foreground"],
            "blocking": True,
        }
    if chosen is None:
        chosen = next((p for p in parts if p["blocking"] and area(p) >= 0.012), None)
    frame = inner_frame(chosen, parts)
    if frame:
        chosen = {**frame, "kind": "dialog", "blocking": True}
    mains = [
        p for p in parts if p["kind"] in ("frame", "shadow", "main") and area(p) >= 0.12
    ]
    main = max(
        mains, key=lambda p: area(p) + 0.12 * (p["kind"] == "main"), default=None
    )
    if chosen and (
        not top or chosen["source"] != "document" or chosen["box"] != top["box"]
    ):
        layer = {
            "box": chosen["box"],
            "reason": "aria",
            "foreground": chosen["dom"],
            "background": top["background"] if top else main["dom"] if main else {},
        }
    if not chosen:
        chosen = main or {
            "kind": "main",
            "source": "document",
            "box": [0, 0, 1, 1],
            "dom": {},
            "blocking": False,
        }
    ordered = [chosen]
    for part in parts:
        if len(ordered) >= MAX_ITEMS:
            break
        if (
            part is frame
            or part is chosen
            or (part["kind"] == "dialog" and chosen["blocking"] and part["blocking"])
        ):
            continue
        if any(
            part["box"] == v["box"]
            and part["source"] == v["source"]
            and part["kind"] == v["kind"]
            for v in ordered
        ):
            continue
        ordered.append(part)
    clean = {k: v for k, v in evidence.items() if k not in ("regions", "focus")}
    if layer:
        clean["focus"] = layer
    return (
        clean,
        ordered,
        {
            "frames": count(raw, "frames"),
            "shadows": count(raw, "shadows"),
            "ms": count_ms(raw),
        },
    )


def count_ms(raw):
    t = raw.get("ms")
    return t if type(t) is int and 0 <= t <= 60000 else 0


def patches(png, items, modal):
    """Bound pixel count and GPU work. Never send patches to a generative model."""
    images = {}
    with Image.open(io.BytesIO(png)) as image:
        w, h = image.size
        if w * h > 24000000:
            raise ValueError("이미지가 너무 큽니다.")
        for i, v in enumerate(items):
            if i == 0 and (modal or area(v) >= 0.97):
                continue
            x, y, a, b = v["box"]
            bounds = (
                round(w * x),
                round(h * y),
                min(w, round(w * (x + a))),
                min(h, round(h * (y + b))),
            )
            if bounds[2] - bounds[0] < 32 or bounds[3] - bounds[1] < 18:
                continue
            if bounds not in images:
                patch = image.crop(bounds).convert("RGB")
                patch.thumbnail((512, 512))
                buf = io.BytesIO()
                patch.save(buf, format="PNG", compress_level=1)
                images[bounds] = (buf.getvalue(), [])
            images[bounds][1].append(i)
    return list(images.values())


@dataclass(frozen=True)
class Model:
    head: focus.Model
    active_count: int

    def predict(self, pred, vector, png, evidence, stop, *, before=None):
        clean, items, info = plan(evidence if isinstance(evidence, dict) else {})
        p, scores, text, details, inference, dom = self.head.predict(
            pred, vector, png, clean, stop, **({"before": before} if before else {})
        )
        modal = details["modal"]
        if modal and items[0]["source"] != "document":
            details["reason"] = "내부 프레임 또는 웹 컴포넌트의 활성 창"
        rows = [
            {
                "kind": x["kind"],
                "source": x["source"],
                "counts": summary(x["dom"]),
                "box": x["box"],
                "primary": i == 0,
                "category": None,
            }
            for i, x in enumerate(items)
        ]
        crops = patches(png, items, modal) if not stop.is_set() else []
        if crops and not stop.is_set():
            z = web.encoder.encode_batch([img for img, _ in crops])
            t = self.head.teacher
            sim = semantic.similarities(z, t.prompts)
            relative = np.clip(
                (semantic.centered(sim) - t.origin) / t.spread, -3.0, 3.0
            )
            if not np.isfinite(relative).all():
                raise ValueError("영역 분석 점수가 올바르지 않습니다.")
            for values, (_, indices) in zip(relative, crops, strict=True):
                for i in indices:
                    role = (
                        focus.dialog_role(items[i]["dom"])
                        if items[i]["kind"] == "dialog"
                        else None
                    )
                    rows[i]["category"] = role or base.LABELS[int(values.argmax())]
                    # Crops offer weak evidence only. Never let a header or a background outvote a modal.
                    if (
                        i == 0
                        and not modal
                        and items[i]["kind"] in ("frame", "shadow", "main")
                        and area(items[i]) >= 0.25
                    ):
                        p = training.prediction(
                            pred.index, p.values + 0.008 * values, pred.neighbors
                        )
                        p.count = self.head.count
        rows[0]["category"] = p.category
        u = acquisition.uncertainty(
            p.values,
            scores,
            self.head.limits,
            base.LABELS.index(text["matches"][0]["category"]),
        )
        info.update(
            items=rows,
            modelId=self.head.model_id,
            activeCount=self.active_count,
            uncertainty=round(u, 6),
            review=u >= 0.55,
        )
        return p, scores, text, details, inference, dom, info


def load(idx, raw, baseline):
    head = focus.load(idx, raw, baseline.teacher)
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        n = f["active_count"]
        if (
            n.shape != ()
            or not np.issubdtype(n.dtype, np.integer)
            or int(n) < 1
            or head.count != baseline.count + int(n)
            or str(f["baseline"])[:16] != baseline.model_id
        ):
            raise ValueError("활성 학습 모델과 기준 모델의 버전이 다릅니다.")
        return Model(head, int(n))


@lru_cache(maxsize=2)
def _read(idx, path, stamp, previous):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("영역 모델 파일의 검증에 실패했습니다.")
    return load(idx, raw, focus.current(idx))


def current(idx):
    stamp = tuple(
        (s.st_ino, s.st_ctime_ns, s.st_size)
        for s in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp, focus.current(idx).model_id)


def available():
    try:
        if MODEL.is_file() and focus.available():
            return current(base.index()).head.count
    except web.ERRORS:
        pass
    return 0

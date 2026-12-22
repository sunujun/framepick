"""Local region-proposal detector and verified temporal dialog analysis."""

import hashlib
import io
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

import screen_search as base
import site_acquisition as acquisition
import site_context as context
import site_intent as intent
import site_regions as regional
import site_sigweb as web
import site_training as training

MODEL = base.MODEL.parent / "object-web-v2.npz"
ROLES = (
    "button",
    "link",
    "input",
    "toggle",
    "image",
    "card",
    "list",
    "heading",
    "navigation",
    "other",
)
# Nine kinds of visible components and a catch-all proposal, used for abstention.
WIDTH = 45


def proposals(data):
    """Remove semantic DOM labels before inference. Accept only bounded numerical inputs."""
    items = data.get("items") if isinstance(data, dict) else None
    clean = []
    for item in items[:120] if isinstance(items, list) else ():
        if not isinstance(item, dict) or not regional.valid(item.get("box")):
            continue
        style = item.get("style")
        if (
            not isinstance(style, list)
            or len(style) != 5
            or any(type(x) not in (float, int) or not 0 <= x <= 1e5 for x in style)
        ):
            continue
        clean.append(
            {"box": item["box"], "style": style, "modal": item.get("modal") is True}
        )
    return clean


def features(png, items):
    """Pool RGB, edges and contrast inside the boxes, alongside geometry and CSS dimensions."""
    if not items:
        return np.empty((0, WIDTH), np.float32)
    with Image.open(io.BytesIO(png)) as im:
        if im.width * im.height > 6000000:
            raise ValueError("화면이 너무 큽니다.")
        img = np.asarray(im.convert("RGB"))
    h, w = img.shape[:2]
    boxes = np.asarray([i["box"] for i in items], np.float32)
    x, y, bw, bh = boxes.T
    styles = np.asarray([i["style"] for i in items], np.float32)
    # Fixed-size sampling keeps costs independent of nested panel area.
    xs = np.clip(
        ((x[:, None] + bw[:, None] * (np.arange(24) + 0.5) / 24) * w).astype(int),
        0,
        w - 1,
    )
    ys = np.clip(
        ((y[:, None] + bh[:, None] * (np.arange(12) + 0.5) / 12) * h).astype(int),
        0,
        h - 1,
    )
    rgb = img[ys[:, :, None], xs[:, None, :]].astype("f") / 255
    lum = rgb.mean(3)
    sat = rgb.max(3) - rgb.min(3)
    edges = np.abs(np.diff(lum, axis=2))
    vert = np.abs(np.diff(lum, axis=1))
    bd = np.concatenate([lum[:, 0], lum[:, -1], lum[:, :, 0], lum[:, :, -1]], axis=1)

    def avg(a):
        return a.mean((1, 2))

    def std(a):
        return a.std((1, 2))

    # Parent/child structure computed from boxes only.
    tl = boxes[:, :2]
    br = tl + boxes[:, 2:]
    inside = np.all(
        (tl[None, :, :] >= tl[:, None, :] - 0.001)
        & (br[None, :, :] <= br[:, None, :] + 0.001),
        axis=2,
    )
    size = bw * bh
    nested = inside & (size[:, None] > size[None, :] + 1e-6)
    parent = np.min(np.where(nested, size[:, None], 1), axis=0)
    child = np.max(np.where(nested, size[None, :], 0), axis=1)

    def siblings(v, tol):
        return (np.abs(v[:, None] - v[None, :]) <= tol).sum(1)

    local = [
        siblings(x, 0.002),
        siblings(y, 0.002),
        siblings(bw, 0.002),
        siblings(bh, 0.002),
        siblings(styles[:, 0], 0.01),
        siblings(bw * bh, 0.0001),
        size / parent,
        child / np.maximum(size, 1e-12),
        styles[:, 0] / np.maximum(bh * h, 0.1),
        styles[:, 0] / np.maximum(bw * w, 0.1),
        std(lum[:, 1:-1, :]),
        std(lum[:, :, 1:-1]),
        avg(lum > 0.95),
        avg((edges > 0.02) & (edges < 0.15)),
    ]
    cols = np.column_stack(
        [
            x,
            y,
            bw,
            bh,
            bw * bh,
            bw / np.maximum(bh, 1e-5),
            inside.sum(1),
            inside.sum(0),
            styles,
            rgb.mean((1, 2)),
            rgb.std((1, 2)),
            std(lum),
            avg(sat),
            std(sat),
            avg(edges),
            avg(vert),
            avg(edges > 0.07),
            avg(vert > 0.07),
            bd.mean(1),
            bd.std(1),
            avg(lum[:, 3:-3, 4:-4]),
            std(lum[:, 3:-3, 4:-4]),
            avg(lum < 0.35),
            *local,
        ]
    )
    assert cols.shape == (len(boxes), WIDTH)
    return cols.astype("f")


def overlap(a, b):
    x, y, w, h = a
    u, v, p, q = b
    area = max(0, min(x + w, u + p) - max(x, u)) * max(0, min(y + h, v + q) - max(y, v))
    union = w * h + p * q - area
    return min(1.0, area / union) if union > 0 else 0.0


@dataclass(frozen=True)
class Detector:
    roots: np.ndarray
    left: np.ndarray
    right: np.ndarray
    feature: np.ndarray
    threshold: np.ndarray
    value: np.ndarray
    cutoff: np.ndarray

    def scores(self, x):
        nodes = np.broadcast_to(self.roots, (len(x), len(self.roots)))
        for _ in range(32):
            col = self.feature[nodes]
            if np.all(col < 0):
                return self.value[nodes].mean(1)
            test = (
                x[np.arange(len(x))[:, None], col.clip(min=0)] <= self.threshold[nodes]
            )
            nodes = np.where(
                col < 0, nodes, np.where(test, self.left[nodes], self.right[nodes])
            )
        raise ValueError("객체 분류 트리 깊이 오류")

    def detect(self, png, data):
        items = proposals(data)
        if not items:
            return []
        scores = self.scores(features(png, items))
        return select(items, scores, self.cutoff)


def select(items, scores, cut):
    scores = np.asarray(scores)
    if (
        scores.shape != (len(items), len(ROLES))
        or not np.isfinite(scores).all()
        or np.any((scores < 0) | (scores > 1))
    ):
        raise ValueError("객체 점수가 유효하지 않습니다.")
    cut = np.asarray(cut)
    if (
        cut.shape != (len(ROLES),)
        or not np.isfinite(cut).all()
        or np.any((cut < 0) | (cut > 1))
    ):
        raise ValueError("객체 기준 점수 오류")
    accepted = []
    for i in np.argsort(-scores.max(1), kind="stable"):
        j = int(scores[i].argmax())
        confidence = float(scores[i, j])
        if j == len(ROLES) - 1 or confidence < cut[j]:
            continue
        item = items[i]
        if any(
            r["role"] == ROLES[j] and overlap(r["box"], item["box"]) >= 0.55
            for r in accepted
        ):
            continue
        accepted.append(
            {
                "box": item["box"],
                "role": ROLES[j],
                "score": round(confidence, 6),
                "modal": item["modal"],
            }
        )
    return accepted


def read_early(folder, result):
    """The extra PNG lives only in the per-job temporary directory."""
    evidence = result.get("evidence")
    raw = evidence.get("objects") if isinstance(evidence, dict) else None
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("transition"), dict)
        or not raw["transition"].get("available")
    ):
        return
    p = Path(folder) / "before.png"
    if p.is_file() and p.stat().st_size <= 16 * 1024 * 1024:
        raw["beforePng"] = p.read_bytes()


def transition(data, png, focus):
    record = data.get("transition", {})
    if not isinstance(record, dict):
        record = {}
    reason = record.get("reason")
    if (
        not isinstance(reason, str)
        or not reason.isascii()
        or not reason.replace("_", "").isalpha()
        or len(reason) > 32
    ):
        reason = "unverified"
    info = {
        "available": False,
        "compared": False,
        "reason": reason,
        "before": None,
        "after": None,
        "ms": count(record, "ms", 90000),
    }
    if record.get("available") is not True:
        if reason == "matched":
            info["reason"] = "unverified"
        return None, info
    info["reason"] = "invalid"
    prior = data.get("beforePng")
    anchors = count(record, "anchors", 80)
    matched = count(record, "matched", 80)
    gap = count(record, "gapMs", 15000)
    if not (
        reason == "matched"
        and gap
        and 3 <= matched <= anchors
        and matched >= anchors * 0.65
        and isinstance(prior, bytes)
        and 0 < len(prior) <= 16 * 1024 * 1024
        and prior != png
        and hashlib.sha256(prior).hexdigest() == record.get("sha")
        and hashlib.sha256(png).hexdigest() == record.get("afterSha")
    ):
        return None, info
    if not isinstance(focus, dict) or not regional.valid(focus.get("box")):
        info["reason"] = "not_modal"
        return None, info
    x, y, w, h = focus["box"]
    try:
        with Image.open(io.BytesIO(prior)) as a, Image.open(io.BytesIO(png)) as b:
            if a.format != "PNG" or a.size != b.size or a.width * a.height > 6000000:
                return None, info
            rect = (
                int(x * a.width),
                int(y * a.height),
                int((x + w) * a.width),
                int((y + h) * a.height),
            )
            if rect[2] <= rect[0] or rect[3] <= rect[1]:
                return None, info

            def patch(im):
                return np.asarray(
                    im.crop(rect).convert("RGB").resize((96, 64)), dtype=np.int16
                )

            changed = float((np.abs(patch(a) - patch(b)).max(2) >= 20).mean())
            if changed < 0.02:
                info["reason"] = "unchanged"
                return None, info
    except (OSError, ValueError, Image.DecompressionBombError):
        return None, info
    info.update(
        available=True,
        reason="matched",
        gapMs=gap,
        matched=matched,
        anchors=anchors,
        changed=round(changed, 6),
    )
    return prior, info


def count(record, key, limit):
    v = record.get(key)
    return v if type(v) is int and 0 <= v <= limit else 0


@dataclass(frozen=True)
class Model:
    parent: intent.Model
    detector: Detector
    total: int
    positive: int
    instances: int
    vote: context.Context | None = None
    candidate: tuple | None = None

    @property
    def head(self):
        return self.parent.head

    def predict(self, pred, vector, png, evidence, stop, objects, *, full_vectors=None):
        with web.encoder.request_vectors() as memo:
            result = self._predict(pred, vector, png, evidence, stop, objects)
            if full_vectors is not None and png in memo:
                full_vectors.append(memo[png].copy())
            return result

    def _predict(self, pred, vector, png, evidence, stop, objects):
        data = objects if isinstance(objects, dict) else {}
        focus = (
            regional.plan(evidence if isinstance(evidence, dict) else {})[0].get(
                "focus"
            )
            if data.get("beforePng")
            else None
        )
        before, info = transition(data, png, focus)
        result = self.parent.predict(pred, vector, png, evidence, stop, before=before)
        details = result[3]
        applied = False
        alternatives = []
        if not details["modal"] and self.vote is not None and not stop.is_set():
            p, scores, txt, details, raw, dom, areas, action = result
            residual, adjust = self.vote.residual(evidence, p.values)
            if np.any(residual):
                p = training.prediction(pred.index, p.values + residual, p.neighbors)
                p.count = self.head.count
                scores = scores + adjust
                areas["items"][0]["category"] = p.category
                u = acquisition.uncertainty(
                    p.values,
                    scores,
                    self.head.limits,
                    base.LABELS.index(txt["matches"][0]["category"]),
                )
                areas.update(uncertainty=round(u, 6), review=u >= 0.55)
                applied = True
                result = (p, scores, txt, details, raw, dom, areas, action)
            if self.candidate:
                w, b, limits = self.candidate
                z = web.encoder.encode(png)
                alt = (
                    web.combine(vector, z, self.head.teacher.classifier.weight) @ w + b
                )
                alternatives = [
                    base.LABELS[j]
                    for j in np.argsort(limits - alt, kind="stable")
                    if alt[j] >= limits[j] and base.LABELS[j] != "기타"
                ]
        if before and details["modal"] and details["background"]:
            info.update(
                compared=True, before=details["background"], after=result[0].category
            )
        elif before:
            info.update(available=False, reason="not_modal")
        items = [] if stop.is_set() else self.detector.detect(png, data)
        # The accessibility role is a separate observation. It is not an input to the tree.
        original = data.get("items")
        if isinstance(original, list):
            for item in items:
                roles = sorted(
                    {
                        row["role"]
                        for row in original[:120]
                        if isinstance(row, dict)
                        and row.get("box") == item["box"]
                        and row.get("role") in ROLES[:-1]
                    }
                )
                if roles:
                    item["domRoles"] = roles
        return (
            *result,
            {
                "modelId": self.head.model_id,
                "trainingCount": self.total,
                "contextApplied": applied,
                "reviewCandidates": alternatives,
                "positiveCount": self.positive,
                "detectorCount": self.instances,
                "items": items,
                "transition": info,
                "ms": count(data, "ms", 90000),
            },
        )


def load(idx, raw, prior):
    parent = intent.load(idx, raw, regional.current(idx))
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        if (
            str(f["parent"])[:16] != prior.head.model_id
            or tuple(f["object_roles"]) != ROLES
        ):
            raise ValueError("객체 모델 버전 불일치")
        sizes = []
        for key in ("object_total", "object_positive", "object_instances"):
            v = f[key]
            if v.shape != () or v.dtype.kind not in "iu" or not 0 < int(v) < 10000000:
                raise ValueError("객체 학습 자료 수 오류")
            sizes.append(int(v))
        if sizes[0] < parent.head.count or sizes[1] > 2 * sizes[0]:
            raise ValueError("부가 학습 건수 오류")
        arrays = {k: f["det_" + k] for k in Detector.__annotations__}
        n = arrays["feature"].size
        for key, a in arrays.items():
            if key in ("feature", "roots", "left", "right"):
                if a.dtype.kind != "i":
                    raise ValueError("객체 인덱스 오류")
            elif a.dtype.kind != "f" or not np.isfinite(a).all():
                raise ValueError("객체 계수 오류")
            if key == "roots":
                if (
                    a.ndim != 1
                    or not 1 <= a.size <= 192
                    or not (0 <= a.min() <= a.max() < n)
                ):
                    raise ValueError("객체 트리 오류")
            elif a.shape != (
                {"value": (n, len(ROLES)), "cutoff": (len(ROLES),)}.get(key, (n,))
            ):
                raise ValueError("객체 구조 오류")
        model = Detector(**arrays)
        split = model.feature >= 0
        if (
            n > 1000000
            or (model.feature >= WIDTH).any()
            or not np.allclose(model.value.sum(1), 1.0, atol=1e-5)
        ):
            raise ValueError("객체 학습 결과 오류")
        for branch in [model.left, model.right]:
            if np.any(branch[split] <= np.flatnonzero(split)) or np.any(
                branch[split] >= n
            ):
                raise ValueError("객체 트리 연결 오류")
        for a in [model.value, model.cutoff]:
            if np.any((a < 0) | (a > 1)):
                raise ValueError("객체 확률 오류")
        if "context_weight" not in f:
            return Model(parent, model, *sizes)
        alt = tuple(
            f["review_" + key]
            for key in ("secondary_weights", "secondary_bias", "limits")
        )
        for a, ref in zip(
            alt,
            (
                parent.head.secondary_weights,
                parent.head.secondary_bias,
                parent.head.limits,
            ),
            strict=True,
        ):
            if a.shape != ref.shape or a.dtype.kind != "f" or not np.isfinite(a).all():
                raise ValueError("검토 모델 구조 오류")
        return Model(parent, model, *sizes, context.load(f), alt)


@lru_cache(maxsize=2)
def _read(idx, path, stamp, previous):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("객체 모델이 손상되었습니다.")
    return load(idx, raw, intent.current(idx))


def current(idx):
    stamp = tuple(
        (s.st_ino, s.st_ctime_ns, s.st_size)
        for s in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp, intent.current(idx).head.model_id)


def available():
    try:
        if MODEL.is_file() and intent.available():
            return current(base.index()).total
    except web.ERRORS:
        pass
    return 0

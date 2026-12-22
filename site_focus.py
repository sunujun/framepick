"""Local contrastive web classifier and visual isolation of active dialogs."""

import hashlib
import io
import math
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

import screen_search as base
import site_semantic as semantic
import site_sigweb as web
import site_training as training
from focus_learning import OTHER, RANK, K

MODEL = base.MODEL.parent / "focus-web-v1.npz"
REASONS = {
    "native": "브라우저의 활성 대화상자",
    "aria": "접근성 속성으로 선언된 모달",
    "backdrop": "배경 조작을 막는 가림막",
    "inert": "배경의 상호작용이 비활성화됨",
    "focus-lock": "배경 스크롤이 잠기고 초점이 창에 있음",
}


@dataclass(frozen=True)
class Layers:
    foreground: bytes
    fg_dom: dict
    background: bytes | None
    bg_dom: dict
    reason: str


def split_layers(raw, evidence):
    """Read the already masked viewport. Neither click nor reconstruct hidden content."""
    region = evidence.get("focus") if isinstance(evidence, dict) else None
    if not isinstance(region, dict):
        return None
    box = region.get("box")
    reason = region.get("reason")
    if (
        not isinstance(reason, str)
        or reason not in REASONS
        or not isinstance(box, list)
        or len(box) != 4
    ):
        return None
    if not all(type(v) in (float, int) and 0 <= v <= 1 for v in box):
        return None
    x, y, w, h = box
    if not w or not h or x + w > 1.000001 or y + h > 1.000001:
        return None
    fg, bg = region.get("foreground"), region.get("background")
    if not isinstance(fg, dict) or not isinstance(bg, dict):
        return None

    def png(im):
        stream = io.BytesIO()
        im.save(stream, format="PNG", compress_level=1)
        return stream.getvalue()

    with Image.open(io.BytesIO(raw)) as source:
        if source.width * source.height > 24000000:
            raise ValueError("이미지가 너무 큽니다.")
        width, height = source.size
        bounds = (
            math.floor(x * width),
            math.floor(y * height),
            min(width, math.ceil((x + w) * width)),
            min(height, math.ceil((y + h) * height)),
        )
        if bounds[2] - bounds[0] < 24 or bounds[3] - bounds[1] < 20:
            return None
        image = source.convert("RGB")
    front = png(image.crop(bounds))
    back = None
    if w * h < 0.90 and any(
        bg.get(t) for t in ("layout", "heading", "elements", "actions", "samples")
    ):
        image.paste((183, 188, 202), bounds)
        back = png(image)
    return Layers(front, fg, back, bg, REASONS[reason])


def dialog_role(dom):
    """Only a blocking dialog with unambiguous controls gets a structural label."""
    controls = dom.get("elements", [])
    if not isinstance(controls, list) or not all(isinstance(v, str) for v in controls):
        return None
    layout = dom.get("layout")
    facts = (
        layout[0]
        if isinstance(layout, list) and layout and isinstance(layout[0], str)
        else ""
    )
    counts = (
        dict(re.findall(r"([a-z0-9_-]+)=(\d{1,5})", facts[:320]))
        if facts.startswith("in view:")
        else {}
    )

    def count(name, key):
        entries = dom.get(key)
        return max(
            controls.count(name),
            int(counts.get(name, "0")),
            len(entries) if isinstance(entries, list) else 0,
        )

    if "password" in controls:
        return "로그인"
    choices = sum(v in ("checkbox", "radio", "switch", "select") for v in controls)
    if choices >= 2 and all(
        v
        in (
            "checkbox",
            "radio",
            "switch",
            "select",
            "action",
            "link",
            "label",
            "form",
            "h1",
            "h2",
            "h3",
        )
        for v in controls
    ):
        return "설정"
    if (
        1 <= count("action", "actions") <= 4
        and not dom.get("fields")
        and all(v in ("h1", "h2", "h3", "link", "action") for v in controls)
        and count("link", "samples") <= 3
    ):
        return "기타"
    return None


@dataclass(frozen=True)
class Model:
    teacher: semantic.SemanticModel
    weights: np.ndarray
    bias: np.ndarray
    projection: np.ndarray
    center: np.ndarray
    metric_head: np.ndarray
    secondary_weights: np.ndarray
    secondary_bias: np.ndarray
    limits: np.ndarray
    count: int
    hard_pairs: int
    model_id: str

    def score(self, pred, vector, png):
        z = web.encoder.encode(png)
        teacher = self.teacher
        x = web.combine(vector, z, teacher.classifier.weight)
        h = (x - self.center) @ self.projection
        h = h / max(float(np.linalg.norm(h)), 1e-6)
        sim = semantic.similarities(z, teacher.prompts)
        raw = x @ self.weights + self.bias + h @ self.metric_head
        offset = semantic.adjust(
            np.zeros(2 * K), sim, teacher.origin, teacher.spread, teacher.strength
        )[:K]
        secondary = x @ self.secondary_weights + self.secondary_bias
        if not np.isfinite(raw + offset).all() or not np.isfinite(secondary).all():
            raise ValueError("유효하지 않은 분류 점수입니다.")
        p = training.prediction(pred.index, raw + offset, pred.neighbors)
        p.count = self.count
        detail = {
            "prompts": int(np.prod(teacher.prompts.shape[:2])),
            "weight": teacher.strength,
            "textId": teacher.digest[:16],
            "matches": [
                {"category": base.LABELS[i], "similarity": round(float(sim[i]), 6)}
                for i in np.argsort(-sim, kind="stable")[:3]
            ],
        }
        return p, secondary, detail

    def predict(self, pred, vector, png, evidence, stop, *, before=None):
        layer = split_layers(png, evidence)
        bg = None
        role = None
        if layer:
            background = before or layer.background
            if background:
                behind = base.classify(
                    background, None if before else layer.bg_dom, stop
                )
                bg = self.score(
                    behind,
                    training.project(behind.index, behind.features),
                    background,
                )[0].category
            png = layer.foreground
            evidence = layer.fg_dom
            pred = base.classify(png, evidence, stop)
            vector = training.project(pred.index, pred.features)
            role = dialog_role(evidence)
        p, scores, text = self.score(pred, vector, png)
        if role:
            # A blocking dialog with only acknowledgement buttons has no independent background task.
            p.category = role
            p.decisive = True
        info = {
            "modal": bool(layer),
            "foreground": p.category if layer else None,
            "background": bg,
            "reason": layer.reason if layer else "활성 모달 없음",
            "modelId": self.model_id,
            "hardPairs": self.hard_pairs,
            "secondary": [],
        }
        return p, scores, text, info, png, evidence

    def secondary(self, category, scores):
        if category == "기타":
            return []
        ids = np.argsort(-(scores - self.limits), kind="stable")
        return [
            {
                "category": base.LABELS[i],
                "score": float(scores[i]),
                "threshold": float(self.limits[i]),
            }
            for i in ids
            if i != OTHER and base.LABELS[i] != category and scores[i] >= self.limits[i]
        ][:2]

    def labels(self, category, scores):
        return [category] + [v["category"] for v in self.secondary(category, scores)]


def load(idx, raw, teacher):
    dim = training.dimension(idx) + web.encoder.DIM
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        for key in ("version", "count", "hard_pairs"):
            if (
                f[key].shape != ()
                or not np.issubdtype(f[key].dtype, np.integer)
                or int(f[key]) < 1
            ):
                raise ValueError("잘못된 모델 메타데이터입니다.")
        if (
            int(f["version"]) != 1
            or tuple(f["labels"]) != base.LABELS
            or str(f["signature"]) != training.signature(idx)
            or str(f["teacher"])[:16] != teacher.classifier.head.model_id
        ):
            raise ValueError("기준 모델과 이 분류기의 버전이 다릅니다.")
        arrays = {}
        for k, shape in {
            "weights": (dim, K),
            "bias": (K,),
            "center": (dim,),
            "projection": (dim, RANK),
            "metric_head": (RANK, K),
            "secondary_weights": (dim, K),
            "secondary_bias": (K,),
            "limits": (K,),
        }.items():
            a = f[k]
            if (
                a.shape != shape
                or a.dtype not in (np.float32, np.float64)
                or not np.isfinite(a).all()
            ):
                raise ValueError("분류기 계수가 손상됐습니다.")
            arrays[k] = a
        if np.any(arrays["limits"] <= 0) or np.any(arrays["limits"] > 2):
            raise ValueError("부가 유형 기준이 올바르지 않습니다.")
        return Model(
            teacher=teacher,
            count=int(f["count"]),
            hard_pairs=int(f["hard_pairs"]),
            model_id=hashlib.sha256(raw).hexdigest()[:16],
            **arrays,
        )


@lru_cache(maxsize=2)
def _read(idx, path, stamp, teacher_id):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("대조 학습 모델의 검증에 실패했습니다.")
    return load(idx, raw, semantic.current(idx))


def current(idx):
    stamp = tuple(
        (f.st_ino, f.st_ctime_ns, f.st_size)
        for f in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp, semantic.current(idx).classifier.head.model_id)


def available():
    try:
        if MODEL.is_file() and semantic.available():
            return current(base.index()).count
    except web.ERRORS:
        pass
    return 0

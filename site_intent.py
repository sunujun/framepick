"""Opt-in, local action classification for the visible foreground only."""

import hashlib
import io
import re
import unicodedata
import zlib
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

import screen_search as base
import site_focus as focus
import site_regions as regional
import site_sigweb as web

MODEL = base.MODEL.parent / "intent-web-v1.npz"
PURPOSES = (
    "acknowledge",
    "consent",
    "preferences",
    "authentication",
    "input",
    "navigation",
    "other",
)
TARGETS = ("기타", "기타", "설정", "로그인", "편집", "기타", None)
TEXT_WIDTH = 4096
M = len(PURPOSES)


def lexical(text):
    """Ephemeral character n-grams. Never store recognized text or field values."""
    features = np.zeros(TEXT_WIDTH, np.float32)
    words = re.findall(
        r"[^\W\d_]+", unicodedata.normalize("NFKC", text[:1200]).casefold()
    )
    for word in words[:96]:
        bounded = "^" + word[:48] + "$"
        for width in (2, 3, 4):
            for j in range(len(bounded) - width + 1):
                features[zlib.crc32(bounded[j : j + width].encode()) % TEXT_WIDTH] = 1
    return features / max(1.0, float(np.linalg.norm(features)))


def controls(dom):
    """Use masked foreground button names and headings, ignoring structural placeholders."""
    text = []
    for key in ("actions", "heading"):
        values = dom.get(key)
        if isinstance(values, list):
            text.extend(
                v[:96]
                for v in values[:10]
                if isinstance(v, str) and v not in ("action", "heading")
            )
    tags = dom.get("elements")
    tags = (
        [v for v in tags[:32] if isinstance(v, str)] if isinstance(tags, list) else []
    )
    return " ".join(text), tags


def softmax(a):
    e = np.exp(a - np.max(a, axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def visual(z, weight, bias, prompts):
    return 0.78 * (z @ weight + bias) + 0.22 * softmax(120 * (z @ prompts.T))


@dataclass(frozen=True)
class ActionModel:
    weight: np.ndarray
    bias: np.ndarray
    prompts: np.ndarray
    language: np.ndarray

    def predict(self, z, dom):
        text, tags = controls(dom)
        shape = focus.dialog_role(dom)
        # A standalone search field requests a query; a search box within
        # a settings, sign-in or editing form does not define the whole task.
        query = tags.count("search") == 1 and set(tags) <= {
            "form",
            "search",
            "link",
            "action",
            "label",
            "listbox",
            "option",
            "li",
            "h1",
            "h2",
            "h3",
        }
        score = visual(z, self.weight, self.bias, self.prompts)
        if text:
            score += 0.85 * np.maximum(0, lexical(text) @ self.language)
        # Preserve strong direct evidence. A settings link alone is not a settings form.
        if shape == "로그인":
            score[3] += 1.45
        elif query:
            score[4] += 1.1
        elif shape == "설정":
            score[2] += 0.95
        elif any(
            t in tags for t in ("textarea", "editable", "email", "text", "number")
        ):
            score[4] += 0.34
        if not np.all(np.isfinite(score)):
            raise ValueError("행동 목적 점수가 올바르지 않습니다.")
        rank = softmax(5 * score)
        top = int(rank.argmax())
        label = "목록" if query and PURPOSES[top] == "input" else TARGETS[top]
        # Do not turn long prose into a form, nor a form into a simple dismissal.
        if label == "기타" and any(
            t in tags
            for t in (
                "password",
                "search",
                "text",
                "email",
                "textarea",
                "editable",
                "number",
                "canvas",
                "grid",
            )
        ):
            label = None
        if label == "설정" and not any(
            t in tags for t in ("checkbox", "radio", "switch", "select")
        ):
            label = None
        if label == "편집" and not any(
            t in tags
            for t in ("text", "email", "textarea", "editable", "number", "form")
        ):
            label = None
        if (
            label == "로그인"
            and not any(t in tags for t in ("password", "text", "email", "form"))
            and not text
        ):
            label = None
        confidence = float(rank[top])
        return PURPOSES[top], confidence, label if confidence >= 0.50 else None


@dataclass(frozen=True)
class Model:
    region: regional.Model
    action: ActionModel
    reviewed: int
    examples: int

    @property
    def head(self):
        return self.region.head

    def predict(self, pred, vector, png, evidence, stop, *, before=None):
        p, secondary, text, details, raw, dom, info = self.region.predict(
            pred, vector, png, evidence, stop, **({"before": before} if before else {})
        )
        result = {
            "modelId": self.head.model_id,
            "modal": details["modal"],
            "purpose": None,
            "confidence": None,
            "trainingCount": self.head.count,
            "reviewedCount": self.reviewed,
            "modalCount": self.examples,
            "applied": False,
        }
        if details["modal"] and not stop.is_set():
            purpose, score, label = self.action.predict(web.encoder.encode(raw), dom)
            result.update(
                purpose=purpose, confidence=round(score, 6), applied=label is not None
            )
            if label:
                p.category = label
                p.decisive = True
                details["foreground"] = label
                info["items"][0]["category"] = label
            if score < 0.5:
                info["uncertainty"] = max(info["uncertainty"], round(1 - score, 6))
                info["review"] = info["uncertainty"] >= 0.55
        return p, secondary, text, details, raw, dom, info, result


def load(idx, raw, prior):
    model = regional.load(idx, raw, focus.current(idx))
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        if (
            tuple(f["purposes"]) != PURPOSES
            or str(f["prior"])[:16] != prior.head.model_id
            or model.head.count != prior.head.count
        ):
            raise ValueError("행동 분류기의 기준 모델을 확인하세요.")
        for key in ("reviewed", "examples"):
            if (
                f[key].shape != ()
                or f[key].dtype.kind not in "iu"
                or not 0 < int(f[key]) <= model.head.count
            ):
                raise ValueError("행동 학습 자료 수를 확인하세요.")
        args = {}
        for k, shape in {
            "weight": (web.encoder.DIM, M),
            "bias": (M,),
            "prompts": (M, web.encoder.DIM),
            "language": (TEXT_WIDTH, M),
        }.items():
            a = f["action_" + k]
            if a.shape != shape or a.dtype.kind != "f" or not np.isfinite(a).all():
                raise ValueError("행동 분류기 계수가 올바르지 않습니다.")
            args[k] = a
        return Model(model, ActionModel(**args), int(f["reviewed"]), int(f["examples"]))


@lru_cache(maxsize=2)
def _read(idx, path, stamp, previous):
    raw = path.read_bytes()
    if (
        hashlib.sha256(raw).hexdigest()
        != path.with_suffix(".sha256").read_text().strip()
    ):
        raise ValueError("행동 분류기 파일을 확인하세요.")
    return load(idx, raw, regional.current(idx))


def current(idx):
    stamp = tuple(
        (s.st_ino, s.st_ctime_ns, s.st_size)
        for s in (MODEL.stat(), MODEL.with_suffix(".sha256").stat())
    )
    return _read(idx, MODEL, stamp, regional.current(idx).head.model_id)


def available():
    try:
        if MODEL.is_file() and regional.available():
            return current(base.index()).head.count
    except web.ERRORS:
        pass
    return 0

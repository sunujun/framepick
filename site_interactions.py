"""Local control embeddings, human action priors and opt-in auxiliary labels."""

import hashlib
import io
import os
import zipfile
import zlib
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

import screen_search as base
import site_choices as choices
import site_context as context
import site_controls as family
import site_fields as fields
import site_joint as joint
import site_objects as objects
import site_operation as operation
import site_purpose as purpose
import site_roles as roles
import site_siglip as vision
import site_workflows as workflows

# Preview runs may opt in to an advisory model. Never accept a path here.
_variant = os.environ.get("FRAMEPICK_INTERACTIONS_MODEL", "v6.2")
if _variant not in ("v6.2", "v7", "v7.1", "v8", "v8.1"):
    _variant = "v6.2"
MODEL = objects.MODEL.with_name(f"interaction-web-{_variant}.npz")
LABELS = base.LABELS
ROLES = objects.ROLES
OPS = ("CLICK", "TYPE", "SELECT")
KINDS = (
    "none",
    "search",
    "text",
    "textarea",
    "select",
    "checkbox",
    "radio",
    "button",
    "summary",
    "tab",
    "link",
)
SCOPES = ("nav", "dialog", "form", "main", "header", "footer", "aside", "body")
EVENTS = ("focus", "hover", "details", "click", "type", "select", "toggle")
K = len(LABELS)


def crops(png, items, *, decoded=False):
    if not items:
        return []
    out = []
    with Image.open(io.BytesIO(png)) as img:
        if img.width * img.height > 24_000_000:
            raise ValueError("화면 크기 초과")
        im = img.convert("RGB")
    for item in items:
        x, y, w, h = item["box"]
        ww, hh = min(1, max(0.25, 1.35 * w)), min(1, max(0.16, 2.1 * h))
        a, b = (
            min(max(x + (w - ww) / 2, 0), 1 - ww),
            min(max(y + (h - hh) / 2, 0), 1 - hh),
        )
        patch = im.crop(
            (a * im.width, b * im.height, (a + ww) * im.width, (b + hh) * im.height)
        )
        if decoded:
            out.append(patch)
            continue
        buf = io.BytesIO()
        patch.save(buf, format="PNG", compress_level=1)
        out.append(buf.getvalue())
    return out


def one(v, options):
    return [float(v == key) for key in options]


def controls(items, vectors, frame):
    geom = []
    for i in items:
        x, y, w, h = i["box"]
        geom.append(
            [
                x,
                y,
                w,
                h,
                w * h,
                min(1, h / max(0.001, w)),
                float(y < 0.15),
                float(x < 0.2),
            ]
            + one(i["role"], ROLES)
            + one(i["inputType"], KINDS)
        )
    return np.hstack(
        (
            vectors,
            np.asarray(geom, dtype="f") * 0.42,
            np.broadcast_to(frame, (len(items), vision.DIM)) * 1.15,
        )
    )


def probability(r):
    t = np.exp(r - r.max(axis=1, keepdims=True))
    return t / t.sum(axis=1, keepdims=True)


GOALS = ("조건 검색", "예약·이동", "상품 구매", "콘텐츠 탐색", "정보 확인", "신청·관리")
SPLITS = (1, 4, 4 + len(GOALS))
CONTROL = 2 * vision.DIM + 8 + len(ROLES) + len(KINDS)
OUTPUT = 4 + len(GOALS) + K


def priors(x, w, b, temp):
    rating = x @ w + b
    return [np.clip(rating[:, :1], 0, 1)] + [
        probability(col / t)
        for col, t in zip(np.split(rating, SPLITS, axis=1)[1:], temp, strict=True)
    ]


def bounded(items):
    """Whitelist browser signals before sending anything to history or the learner."""
    if not isinstance(items, list) or len(items) > 8:
        raise ValueError("조작 관찰 크기 오류")
    result = []
    for r in items:
        if (
            not isinstance(r, dict)
            or r.get("role") not in ROLES
            or r.get("scope") not in SCOPES
            or r.get("inputType") not in KINDS
            or r.get("event") not in EVENTS[:3]
            or r.get("origin") != ("replica" if r.get("event") == "details" else "page")
        ):
            raise ValueError("조작 속성 오류")
        box = r["box"]
        if (
            not isinstance(box, list)
            or len(box) != 4
            or not all(type(x) in (float, int) and 0 <= x <= 1 for x in box)
            or min(box[2:]) <= 0
            or any(box[i] + box[i + 2] > 1.001 for i in (0, 1))
        ):
            raise ValueError("조작 범위 오류")
        clean = {
            k: r[k] for k in ["event", "scope", "inputType", "role", "origin", "box"]
        }
        for side in ("before", "after"):
            s = r[side]
            counts = {k: s["counts"][k] for k in ROLES}
            if any(type(n) != int or not 0 <= n <= 500 for n in counts.values()):
                raise ValueError("상태 오류")
            clean[side] = {
                "counts": counts,
                "focus": s["focus"] is True,
                "expanded": s["expanded"] is True,
            }
        a, b = clean["before"], clean["after"]
        counts = {k: b["counts"][k] - a["counts"][k] for k in ROLES}
        delta = {
            "counts": counts,
            "style": r["delta"]["style"] is True,
            "hidden": sum(max(0, -v) for v in counts.values()),
            "revealed": sum(max(0, v) for v in counts.values()),
            "focus": int(b["focus"]) - int(a["focus"]),
            "expanded": int(b["expanded"]) - int(a["expanded"]),
        }
        delta["changed"] = any(x for k, x in delta.items() if k != "counts")
        clean.update(delta=delta, restored=r.get("restored") is True)
        result.append(clean)
    return result


def unit(x):
    return x / max(1e-7, np.linalg.norm(x))


FEATURES = 2 * len(ROLES) + len(SCOPES) + len(KINDS) + 3 + 4 + 8 + OUTPUT
ACTION_DIM = FEATURES * 3 + 1
LAYOUT_DIM = 7 * len(ROLES)


def layout(obj):
    """Repeated components, spatial grouping and independent task areas."""
    hist = np.zeros((7, len(ROLES)))
    for item in (obj or {}).get("items", [])[:120]:
        role = item.get("role")
        if role not in ROLES:
            continue
        k = ROLES.index(role)
        x, y, w, h = item["box"]
        if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < w <= 1 and 0 < h <= 1):
            continue
        hist[0, k] += 1
        hist[1, k] += w * h
        hist[2 + int(y + h / 2 > 0.18) + int(y + h / 2 > 0.76), k] += 1
        hist[5 + int(0.21 < x + w / 2 < 0.79), k] += 1
    return unit(np.log1p(hist.ravel()))


def behavior(items, P):
    if not items:
        return np.zeros(ACTION_DIM)
    a = []
    for r, p in zip(items, np.column_stack(P), strict=True):
        d = r["delta"]
        vec = (
            one(r["role"], ROLES)
            + one(r["scope"], SCOPES)
            + one(r["inputType"], KINDS)
            + one(r["event"], EVENTS[:3])
            + r["box"]
            + [
                d["style"],
                d["focus"],
                d["expanded"],
                d["changed"],
                r["restored"],
                float(r["origin"] == "page"),
                np.log1p(d["hidden"]),
                np.log1p(d["revealed"]),
            ]
        )
        row = np.r_[vec, np.tanh([d["counts"][k] for k in ROLES]), p]
        a.append(row)
    x = np.asarray(a)
    return unit(
        np.r_[
            x.mean(0),
            x.max(0),
            np.average(x, axis=0, weights=P[0][:, 0] + 0.1),
            len(x) * 0.25,
        ]
    )


def signals(items, vectors, params):
    z = vectors[0]
    if not items:
        return None
    return priors(
        controls(items, vectors[1:], z),
        params["control_weight"],
        params["control_bias"],
        params["temp"],
    )


def features(ev, obj, items, vectors, params):
    p = signals(items, vectors, params)
    return np.concatenate(
        [vectors[0], context.describe(ev), layout(obj), behavior(items, p)]
    ).astype("f"), p


DIM = vision.DIM + context.DIM + LAYOUT_DIM + ACTION_DIM


def suggestions(primary, previous, modal, raw, limit):
    if modal or primary == "기타":
        return [], []
    ids = [
        j
        for j in np.argsort(limit - raw, kind="stable")
        if LABELS[j] not in [primary, "기타"] and limit[j] < 2
    ]
    new = [
        {"category": LABELS[j], "score": float(raw[j]), "threshold": float(limit[j])}
        for j in ids
        if raw[j] >= limit[j] and LABELS[j] not in previous
    ][: max(0, 3 - len(previous))]
    held = [
        LABELS[j]
        for j in ids
        if limit[j] - 0.085 <= raw[j] < limit[j] and LABELS[j] not in previous
    ][:2]
    return new, held


@dataclass(frozen=True)
class Model:
    model_id: str
    params: dict

    def evaluate(
        self,
        png,
        ev,
        obj,
        obs,
        primary,
        previous,
        modal,
        url,
        *,
        field_groups=None,
        full_vector=None,
        relation=None,
    ):
        if not isinstance(obs, dict) or obs.get("mode") != "offline-observe":
            raise ValueError("조작 관찰 결과가 없습니다.")
        items = bounded(obs["items"])
        params = self.params
        # Encode the screen and small control crops in one bounded MLX call.
        fast = "fields" in params
        reused = fast and full_vector is not None
        patches = crops(png, items, decoded=fast)
        vectors = (
            np.vstack([full_vector, vision.encode_batch(patches)])
            if reused
            else vision.encode_batch([png] + patches)
        )
        x, P = features(ev, obj, items, vectors, params)
        raw = x @ params["weight"] + params["bias"]
        tree = forest_vote(affordances(ev, obj, items, P), params)
        raw = raw * (1 - params["blend"]) + tree * params["blend"]
        if "workflows" in params:
            vector = workflows.features(ev, obj, items, primary, LABELS)
            additional = forest_vote(vector, params["workflows"])
            sub = np.vstack([raw, *np.split(additional, 2)])
            # Calibrate each kind of evidence on previously unseen negative examples.
            z = params["weights"] @ ((sub - params["offset"]) / params["spread"])
            raw = 1 / (1 + np.exp(-np.clip(z, -15, 15)))
        limit = params["threshold"]
        control = None
        group_info = None
        if "roles" in params:
            role_model = params["roles"]
            control = roles.predict(
                role_model,
                vectors[0],
                family.features(ev, obj, items, primary),
                ev,
                vector,
            )
            if fast and not modal and primary not in ("기타", "설정"):
                groups = fields.sanitize(field_groups)
                if groups is not None:
                    control[family.SETTING], group_info = fields.combine(
                        params["fields"], groups, control[family.SETTING]
                    )
                    if "purpose" in params and "hints" in field_groups:
                        control[family.SETTING], task = purpose.combine(
                            params["purpose"],
                            ev,
                            field_groups,
                            groups,
                            vectors[0],
                            control[family.SETTING],
                        )
                        if task:
                            if "operation" in params:
                                control[family.SETTING] = operation.refine(
                                    params["operation"],
                                    ev,
                                    groups,
                                    control[family.SETTING],
                                    float(role_model["control_limits"][family.SETTING]),
                                    task,
                                )
                            if "choices" in params:
                                (
                                    control[family.SETTING],
                                    group_info["choiceAnalysis"],
                                ) = choices.refine(
                                    params["choices"],
                                    ev,
                                    field_groups,
                                    groups,
                                    control[family.SETTING],
                                    float(role_model["control_limits"][family.SETTING]),
                                    task,
                                )
                            if "joint" in params:
                                try:
                                    if relation is None:
                                        relation = joint.predict(
                                            params["joint"],
                                            {
                                                **ev,
                                                "objects": obj,
                                                "interactions": obs,
                                                "fieldGroups": field_groups,
                                            },
                                            vectors[0],
                                        )
                                    (
                                        control[family.SETTING],
                                        group_info["choiceAnalysis"],
                                    ) = joint.refine(
                                        relation,
                                        params["joint"][1],
                                        control[family.SETTING],
                                        float(
                                            role_model["control_limits"][family.SETTING]
                                        ),
                                        task,
                                    )
                                except (
                                    ValueError,
                                    TypeError,
                                    KeyError,
                                    IndexError,
                                    ArithmeticError,
                                ):
                                    # Keep the independent legacy settings score on malformed relation data.
                                    relation = None
                            group_info["purpose"] = task
            raw, limit = family.merge(raw, limit, previous, control, role_model)
        elif "controls" in params:
            controls_model = params["controls"]
            control = family.score(
                family.features(ev, obj, items, primary), controls_model, forest_vote
            )
            raw, limit = family.merge(raw, limit, previous, control, controls_model)
        selected, held = suggestions(primary, [primary], modal, raw, limit)
        candidate = [primary] + [r["category"] for r in selected]
        if previous[1:]:
            held = list(
                dict.fromkeys(held + [v for v in previous[1:] if v not in candidate])
            )[:2]
        active = bool(params["enabled"]) and not modal and primary != "기타"
        if not active:
            held = [
                value
                for value in [v["category"] for v in selected] + held
                if value not in previous
            ][:2]
            selected = []
        for j, r in enumerate(items):
            for i, (field, options) in enumerate(
                [("operation", OPS), ("task", GOALS), ("next", LABELS)]
            ):
                probabilities = P[i + 1][j]
                best = int(probabilities.argmax())
                r[field] = (
                    options[best] if probabilities[best] >= params["cuts"][i] else None
                )
            r["targetScore"] = round(float(P[0][j, 0]), 4)
            r["score"] = round(float(P[2][j].max()), 4) if r["task"] else None
        from site_demonstrations import suggest

        personal, similar = suggest(url, items)
        info = {
            "mode": "offline-observe",
            "modelId": self.model_id,
            "trainingCount": int(params["count"]),
            "screens": int(params["screens"]),
            "ms": max(0, min(int(obs["ms"]), 83000)),
            "items": items,
            "blocked": max(0, min(int(obs.get("blocked", 0)), 100000)),
            "applied": active and previous != candidate,
            "enabled": active,
            "candidateLabels": candidate,
            "reviewed": False,
            "verification": None,
            "reviewCandidates": held,
            "personalCount": personal,
            "personalSuggestions": similar,
        }
        if fast:
            info["reusedImage"] = reused
        if group_info is not None:
            info["fieldGroups"] = {**group_info, **fields.inspection(field_groups)}
        if control is not None and not modal and primary not in ("기타", "설정"):
            info["settings"] = {
                "score": round(float(control[family.SETTING]), 5),
                "threshold": round(float(limit[family.SETTING]), 5),
                "candidate": "설정" in candidate[1:],
            }
        if relation is not None and "joint" in params:
            info["relations"] = relation
        return info, selected


def load(raw, parent):
    with np.load(io.BytesIO(raw), allow_pickle=False) as f:
        if (
            int(f["version"]) not in (1, 2, 3, 4, 5, 6, 7, 8, 9)
            or str(f["parent"]) != parent
            or str(f["encoder"]) != vision.signature()
            or tuple(f["labels"]) != LABELS
            or tuple(f["goals"]) != GOALS
        ):
            raise ValueError("조작 모델 버전이 일치하지 않습니다.")
        shapes = {
            "weight": (DIM, K),
            "bias": (K,),
            "threshold": (K,),
            "temp": (3,),
            "cuts": (3,),
            "control_weight": (CONTROL, OUTPUT),
            "control_bias": (OUTPUT,),
            "count": (),
            "screens": (),
            "enabled": (),
        }
        n = len(f["feature"])
        if not 1 <= n <= 100000:
            raise ValueError("트리 크기 오류")
        shapes.update(
            blend=(),
            roots=(112,),
            left=(n,),
            right=(n,),
            feature=(n,),
            split=(n,),
            values=(n, K),
        )
        p = {k: f[k] for k in shapes}
        if (
            any(
                v.shape != shapes[k]
                or v.dtype.kind
                not in (
                    "b"
                    if k == "enabled"
                    else "iu"
                    if k
                    in (
                        "count",
                        "screens",
                        "roots",
                        "left",
                        "right",
                        "feature",
                    )
                    else "f"
                )
                or not np.isfinite(v).all()
                for k, v in p.items()
            )
            or np.min(p["temp"]) <= 0
            or min(p["count"], p["screens"]) <= 0
            or p["enabled"].dtype.kind != "b"
        ):
            raise ValueError("조작 학습 계수가 잘못되었습니다.")
        if (
            not 0 <= float(p["blend"]) <= 1
            or np.any(p["roots"] < 0)
            or np.any(p["roots"] >= n)
            or p["feature"].min() < -2
            or p["feature"].max() >= len(affordances({}, None, [], None))
        ):
            raise ValueError("행동 모델 범위 오류")
        for key in ("left", "right"):
            ids = p[key][p["feature"] >= 0]
            if len(ids) and (ids.min() < 0 or ids.max() >= n):
                raise ValueError("행동 모델 노드 오류")
        if int(f["version"]) >= 2:
            extra = {
                k: f["workflow_" + k]
                for k in ("left", "right", "feature", "roots", "split", "values")
            }
            n = len(extra["feature"])
            if not 1 <= n <= 100000:
                raise ValueError("트리 크기 오류")
            expected = {
                "roots": (128,),
                "feature": (n,),
                "left": (n,),
                "right": (n,),
                "split": (n,),
                "values": (n, 2 * K),
            }
            for key, shape in expected.items():
                value = extra[key]
                if (
                    value.shape != shape
                    or value.dtype.kind
                    not in ("f" if key in ("split", "values") else "iu")
                    or not np.isfinite(value).all()
                ):
                    raise ValueError("영역 학습 계수 오류")
            if (
                np.any(extra["roots"] < 0)
                or np.any(extra["roots"] >= n)
                or extra["feature"].min() < -2
                or extra["feature"].max()
                >= len(workflows.features({}, None, [], "기타", LABELS))
            ):
                raise ValueError("영역 모델 범위 오류")
            for key in ("left", "right"):
                ids = extra[key][extra["feature"] >= 0]
                if len(ids) and (ids.min() < 0 or ids.max() >= n):
                    raise ValueError("영역 모델 노드 오류")
            for k, s in (("weights", (3,)), ("offset", (3, K)), ("spread", (3, K))):
                value = f[k]
                if (
                    value.shape != s
                    or value.dtype.kind != "f"
                    or not np.isfinite(value).all()
                    or (k == "spread" and value.min() <= 0)
                ):
                    raise ValueError("조작 점수 기준 오류")
                p[k] = value
            p["workflows"] = extra
        if int(f["version"]) == 3:
            p["controls"] = family.load(f)
        if int(f["version"]) == 9:
            if bool(p["enabled"]):
                raise ValueError(
                    "영역 관계 모델의 부가 후보는 자동 확정할 수 없습니다."
                )
            p["joint"] = joint.load(f)
            if "joint_keep_review" in f:
                flag = f["joint_keep_review"]
                if flag.shape != () or flag.dtype.kind != "b":
                    raise ValueError("재검토 설정을 확인하세요.")
                p["keep_review"] = bool(flag)
        if int(f["version"]) == 8:
            if bool(p["enabled"]):
                raise ValueError("선택 묶음 모델은 검토 전용입니다.")
            p["choices"] = choices.load(f)
        if int(f["version"]) >= 7:
            p["operation"] = operation.load(f)
        if int(f["version"]) >= 6:
            p["purpose"] = purpose.load(f)
        if int(f["version"]) >= 5:
            p["fields"] = fields.load(f)
        if int(f["version"]) >= 4:
            p["roles"] = roles.load(f)
    return Model(hashlib.sha256(raw).hexdigest()[:16], p)


@lru_cache(maxsize=2)
def _read(paths, stamp):
    p, sign, old, prior = paths
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sign.read_text().strip():
        raise ValueError("조작 모델 파일 손상")
    parent = hashlib.sha256(old.read_bytes()).hexdigest()
    if prior.read_text().strip() != parent:
        raise ValueError("기존 모델 파일 손상")
    return load(raw, parent)


def current():
    paths = (
        MODEL,
        MODEL.with_suffix(".sha256"),
        objects.MODEL,
        objects.MODEL.with_suffix(".sha256"),
    )
    return _read(paths, tuple((p.stat().st_mtime_ns, p.stat().st_size) for p in paths))


def available():
    try:
        return int(current().params["count"])
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        EOFError,
        zipfile.BadZipFile,
        zlib.error,
        IndexError,
        OverflowError,
        AttributeError,
    ):
        return 0


def affordances(ev, obj, items, signals):
    """Bounded counts of opportunities for action, grouped by control family."""
    import re

    view = (ev.get("layout") or [""])[0]
    hist = dict(re.findall(r"([a-z0-9_-]+)=(\d{1,4})", view[:750]))
    tags = ev.get("elements", [])[:64]
    types = [
        "range",
        "select-one",
        "select-multiple",
        "checkbox",
        "radio",
        "color",
        "date",
        "time",
        "number",
        "textarea",
        "text",
        "search",
        "password",
        "email",
        "form",
        "tablist",
        "action",
        "link",
        "input",
        "iframe",
        "table",
        "row",
        "li",
        "article",
        "h1",
        "h2",
        "h3",
        "p",
        "canvas",
        "video",
        "audio",
        "summary",
        "img",
    ]
    vec = []
    for counts in [
        [int(hist.get(k, 0)) for k in types],
        [tags.count(k) for k in types],
    ]:
        vec += counts
        for subset in [counts[:6], counts[:13], counts[6:15], counts[-7:]]:
            vec.extend([sum(subset), sum(v > 0 for v in subset)])
    vec.extend(
        [len(ev.get(k, [])) for k in ("fields", "actions", "heading", "samples")]
    )
    vec.extend(layout(obj))
    vec.extend(behavior(items, signals))
    return np.asarray(vec, dtype="f")


def forest_vote(x, p):
    ids = p["roots"].copy()
    for _ in range(13):
        feat = p["feature"][ids]
        if np.all(feat < 0):
            return p["values"][ids].mean(axis=0)
        nxt = np.where(x[feat] <= p["split"][ids], p["left"][ids], p["right"][ids])
        ids = np.where(feat < 0, ids, nxt)
    raise ValueError("행동 분류 트리 깊이 오류")

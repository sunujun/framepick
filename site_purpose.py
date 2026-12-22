"""Page-level task discrimination for auxiliary settings. No URLs or field values."""

import re
import unicodedata

import numpy as np

import site_controls as controls
import site_fields as fields
import site_roles as roles
import site_siglip

NAMES = (
    "filter",
    "preferences",
    "calculator",
    "search",
    "navigation",
    "editor",
    "other",
)
DESCRIPTIONS = (
    "목록 조건 조정",
    "표시·동작 조정",
    "계산값 입력",
    "검색어 입력",
    "메뉴 탐색",
    "내용 편집·미리보기",
    "기타 작업",
)
KINDS = ("collapsed", "focusable", "pointer")
DELTAS = ("rows", "controls", "options", "links", "results")
STATES = ("panel", "expanded", "selected", "marker", "removed")
# Only pooled counts of generic concepts, shared across all sites.
SENSES = [
    set(v.split())
    for v in (
        "calculate calculator calculation conversions convert converter result estimate estimation total sum value rate amount percent percentage interest term principal payment monthly annual period length weight units 계산 계산기 변환 결과 합계 금액 이율 대출 기간 단위",
        "search find query keywords keyword name browse lookup explore view all more go next previous 검색 찾기 결과 전체 다음 이전 더보기",
        "type enter custom preview text sample test font size copy edit paste generate output input content editor letter style weight 입력 문구 글꼴 폰트 미리보기 내용 편집 크기 출력",
        "settings preferences options configuration mode theme color layout background display hide show enable disable advanced scale zoom adjust reset 설정 옵션 테마 표시 배경 변경 초기화",
        "filter filters refine criteria sort categories category selection select clear reset narrow brand price group level from until capacity language duration date guests location range order 조건 분류 카테고리 정렬 선택 필터 가격 지역 날짜 인원 언어",
        "about contact help home news store blog guide docs support account log register menu login sign products services resources links privacy terms navigation 메뉴 소개 홈 로그인 이용 고객센터",
    )
]


def effect(raw):
    e = raw.get("effect") if isinstance(raw, dict) else None
    if not isinstance(e, dict) or e.get("kind") not in KINDS:
        return None
    if any(type(e.get(k)) is not int or abs(e[k]) > 100 for k in DELTAS):
        return None
    if any(type(e.get(k)) is not bool for k in STATES):
        return None
    hints = fields.inspection(raw).get("unverified", {})
    if hints.get(e["kind"], 0) < 2:
        return None
    return {k: e[k] for k in ("kind", *DELTAS, *STATES)}


def semantic(items):
    seq = unicodedata.normalize("NFKC", " ".join(items)).casefold()
    tokens = set(re.findall(r"[^\W\d_]+", seq))
    return [len(tokens.intersection(v)) for v in SENSES] + [
        int("%" in seq),
        int(bool(re.search(r"\d", seq))),
    ]


def evidence(ev, groups, items):
    raw = fields.inspection(groups).get("unverified", {})
    f = effect(groups)
    m = np.array([raw.get(k, 0) for k in KINDS], float)
    types = [o[0] for o in items]
    topics = [o[2] for o in items]
    labels = set().union(*topics)
    distinct = sum(1 for c in labels if 0 < c < 11)
    form = [types.count(k) for k in fields.KINDS]
    layout = [
        len(labels),
        distinct,
        fields.pair_evidence(items),
        sum(o[3] for o in items),
        sum(o[4] for o in items),
        sum(bool(t) for t in topics),
        sum(not t for t in topics),
        sum(o[0] == "button" and not o[2] for o in items),
        sum(o[0] in ("select", "toggle", "disclosure") for o in items),
        sum(o[0] == "input" and (not o[2] or 12 in o[2]) for o in items),
    ]
    senses = []
    for keys in (
        ("fields",),
        ("actions",),
        ("heading",),
        ("fields", "actions", "heading", "samples"),
    ):
        senses += semantic([s for k in keys for s in controls.terms(ev.get(k))])
    senses += [sum(t in s for s in topics) for t in range(len(fields.FACETS))]
    delta = [(f or {}).get(k, 0) for k in DELTAS]
    flags = [bool(f and f[k]) for k in STATES]
    # Keep purely decorative changes separate from selection and content changes.
    signals = [
        *np.log1p(m),
        *[f is not None and f["kind"] == k for k in KINDS],
        *[v > 0 for v in delta],
        *[v < 0 for v in delta],
        *flags,
        bool(
            f
            and (
                f["panel"]
                or f["selected"]
                or f["controls"] > 0
                or f["options"] > 0
                or f["rows"] > 0
            )
        ),
        bool(f and f["links"] > 0),
    ]
    return [np.log1p(np.asarray(v, dtype="f")) for v in (form + layout, senses)] + [
        np.asarray(signals, dtype="f")
    ]


def feature_vector(ev, groups, items, image):
    layout, meaning, change = evidence(ev, groups, items)

    def normalized(x):
        return x / max(np.linalg.norm(x), 1e-6)

    # Panel type and option count vary by widget. Cross-widget similarity
    # should depend on what changed, not the framework used to implement it.
    changed = bool(change[-2] and not change[-1])
    change[: len(KINDS)] *= 0.18
    change[-2:] *= 4.0
    context = 0.48 if changed else 1.0
    return np.concatenate(
        [
            context * normalized(image),
            0.55 * context * normalized(roles.features(ev)),
            0.55 * context * normalized(layout),
            0.85 * context * normalized(meaning),
            (1.5 if changed else 1.0) * normalized(change),
        ]
    ).astype("f")


DIM = len(feature_vector({}, {}, [], np.zeros(site_siglip.DIM, dtype="f")))


def load(f):
    count = f["purpose_vectors"].shape[0] if f["purpose_vectors"].ndim == 2 else 0
    if not 1 <= count <= 4096 or tuple(f["purpose_classes"]) != NAMES:
        raise ValueError("작업 목적 모델 형식 오류")
    out = {}
    for k, shape in [
        ("vectors", (count, DIM)),
        ("weights", (count, len(NAMES))),
        ("params", (4,)),
    ]:
        val = f["purpose_" + k]
        if (
            val.shape != shape
            or val.dtype.kind != "f"
            or not np.isfinite(val).all()
            or np.max(np.abs(val)) > 100
        ):
            raise ValueError("작업 목적 모델 계수 오류")
        out[k] = val
    gamma, mix, cut, anchor = out["params"]
    if (
        not (0 < gamma <= 10 and 0 <= mix <= 1 and 0 < cut < 1 and 0 < anchor < 1)
        or (np.linalg.norm(out["vectors"], axis=1) > 2.01).any()
    ):
        raise ValueError("작업 목적 모델 범위 오류")
    out["norm"] = np.einsum("ij,ij->i", out["vectors"], out["vectors"])
    return out


def predict(model, vector):
    gamma = model["params"][0]
    dist = model["norm"] + float(vector @ vector) - 2 * (model["vectors"] @ vector)
    values = np.exp(-gamma * np.maximum(dist, 0)) @ model["weights"]
    p = np.clip(values, 0, 1)
    if p.sum() < 1e-6:
        return None
    return p / p.sum()


def calibrate(model, parts, prior):
    _, positive, negative, anchor = model["params"]
    idx = int(parts.argmax())
    if idx < 2 and parts[idx] >= positive:
        return max(float(prior), float(anchor + min(1 - anchor, parts[idx] - positive)))
    # Navigation and search are related ways to reach content. Pool their
    # evidence only when a substantive non-setting role wins.
    opposition = max(float(parts[idx]), float(parts[3] + parts[4]))
    if idx in (3, 4):
        opposition -= max(0.0, prior - anchor)
    if 2 <= idx < 6 and opposition >= negative:
        return min(
            float(prior), max(0.0, float(anchor - (opposition - negative) - 0.001))
        )
    return float(prior)


def combine(model, ev, groups, items, image, prior):
    vector = feature_vector(ev, groups, items, image)
    parts = predict(model, vector)
    if parts is None:
        return prior, {}
    score = float(parts[:2].sum())
    calibrated = calibrate(model, parts, prior)
    output = {
        "role": NAMES[int(parts.argmax())],
        "description": DESCRIPTIONS[int(parts.argmax())],
        "score": round(score, 5),
        "previous": round(float(prior), 5),
        "examples": len(model["vectors"]),
    }
    change = effect(groups)
    if change is not None:
        output["observation"] = change
    return calibrated, output

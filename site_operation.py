"""Distinguish a computation or query from independently adjustable preferences."""

import re
import unicodedata

import numpy as np

import site_controls

CONCEPTS = [
    r"calculat\w*|calculator|math|estimate|formula|equation|compute|solve|percent\w*|result|sum|total|계산\w*|연산|결과|합계",
    r"convert\w*|conversion|exchange|units?|measure\w*|quantity|ratio|rates?|환산\w*|변환\w*|단위|환율",
    r"length|area|speed|time|height|weight|temperature|distance|hours?|seconds?|currency|amount|value|input|output|number|크기|시간|거리|금액|결괏값",
    r"search\w*|find\w*|browse|lookup|query|look|keyword\w*|검색\w*|찾기|조회",
    r"filter\w*|refine|sort\w*|criteria|catalog\w*|categor\w*|apply|options?|설정|조건|필터|선택|정렬",
    r"setting\w*|preference\w*|configur\w*|display|adjust\w*|visual\w*|layout|customiz\w*|appearance|theme|view|advanced|style|표시|배치|테마|옵션",
]
MATCH = [re.compile(r"^(?:" + item + r")$") for item in CONCEPTS]


def text_signals(values):
    s = unicodedata.normalize("NFKC", " ".join(values)).casefold()
    terms = set(re.findall(r"[^\W\d_]+", s))
    counts = [sum(bool(expr.match(term)) for term in terms) for expr in MATCH]
    return [
        *counts,
        len(re.findall(r"(?:[%‰=×÷±→]|\d\s*[+*/-]\s*\d)", s)),
        len(re.findall(r"\d+", s)),
        len(terms),
    ]


def features(ev, items):
    heading = site_controls.terms(ev.get("heading"))
    actions = site_controls.terms(ev.get("actions"))
    labels = site_controls.terms(ev.get("fields"))
    signal = []
    # Differentiate a task the user can start here from mentions in the body.
    # Interactions between the heading and the kind of fields are part of the fit.
    first = text_signals(heading[:1])
    action = text_signals(actions)
    field = text_signals(labels)
    for i in [0, 1, 3, 4, 5]:
        signal.extend(
            [
                first[i] * 4,
                first[i] * action[i],
                first[i] * field[i],
                first[i] * sum(o[0] == "input" for o in items),
                first[i]
                * sum(o[0] in ("toggle", "select", "disclosure") for o in items),
            ]
        )

    for block in (heading[:1], heading, actions, labels):
        signal.extend(text_signals(block))
    controls = [item for item in items if item[0] != "caption"]
    kinds = [i[0] for i in controls]
    dims = [i[2] for i in controls]
    anchors = [bool(t & set(range(1, 11))) for t in dims]
    signal += [
        len(controls),
        sum(anchors),
        len(set().union(*dims)),
        sum(12 in t for t in dims),
        sum(0 in t for t in dims),
        sum(i[3] for i in controls),
        sum(i[4] for i in controls),
    ]
    signal += [
        kinds.count(k) for k in ("input", "toggle", "select", "button", "disclosure")
    ]
    signal += [min(sum(tag in tags for tags in dims), 3) for tag in range(1, 11)]
    return np.log1p(np.array(signal, dtype="f"))


DIM = len(features({}, []))


def load(f):
    w = f["operation_weights"]
    b = f["operation_offsets"]
    if any(
        x.shape != shape
        or x.dtype.kind != "f"
        or not np.isfinite(x).all()
        or np.max(np.abs(x)) > 80
        for x, shape in ((w, (2, DIM)), (b, (2, 2)))
    ) or not np.all((b[:, 1] > 0) & (b[:, 1] < 1)):
        raise ValueError("입력 목적 계수가 잘못되었습니다.")
    return w, b


def refine(params, ev, items, score, anchor, task):
    w, b = params
    prob = 1 / (1 + np.exp(-np.clip(w @ features(ev, items) + b[:, 0], -30, 30)))
    margin = prob - b[:, 1]
    idx = int(margin.argmax())
    if margin[idx] < 0 or score < anchor:
        return score
    # Direct evidence of an option or selection wins over the text-only head.
    effect = task.get("observation") or {}
    if (
        effect.get("selected")
        or effect.get("panel")
        or effect.get("options", 0) > 0
        or effect.get("rows", 0) > 0
    ):
        return score
    task.update(
        initialRole=task.get("role"),
        role=("calculator", "search")[idx],
        operation=("calculator", "search")[idx],
        description=("계산·단위 변환 입력", "검색어 입력")[idx],
        beforeOperation=round(float(score), 5),
    )
    return max(0.0, float(anchor - 0.086 - margin[idx]))

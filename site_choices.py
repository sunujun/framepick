"""Learn whether a collection of visible controls represents an extra task.

No persisted field names, option values, URL or page-specific lookup keys.
A missing group id stays unknown. Never infer group membership from proximity.
"""

import re
import unicodedata
from collections import Counter

import numpy as np

import site_controls
import site_fields
import site_purpose

VOCAB = tuple(
    frozenset(x.split())
    for x in (
        "filter filters refine criteria narrow categories sort sorting order options compare results match category 필터 조건 분류 카테고리 정렬 결과 비교 선택",
        "any all clear reset apply only enable disable show hide off on selected active default custom 전체 선택 초기화 적용만 적용 모두 표시 숨기기 사용 해제",
        "search find enter lookup query submit go keywords keyword 검색 찾기 검색어 조회",
        "preferences settings display appearance configure theme color size layout width mode adjust advanced 설정 표시 색상 배치 크기 모드",
        "calculate calculator convert converter result amount unit total values value generate output download copy 계산 계산기 결과 합계 변환 단위 생성 복사",
        "login account cookies cookie privacy accept agree reject consent sign register subscribe cart basket menu 개인정보 로그인 가입 쿠키 동의 장바구니",
    )
)
WORDS = re.compile(r"[^\W\d_]+")
PEERS = re.compile(r"^(\d{1,4}) peer (?:links|lis|actions|buttons):", re.IGNORECASE)


def terms(seq):
    return WORDS.findall(unicodedata.normalize("NFKC", " ".join(seq)).casefold())


def structure(raw, items):
    by_group = Counter()
    for o in raw["items"]:
        k = o.get("choiceGroup")
        if o["kind"] == "toggle" and not o["edge"] and type(k) is int and 1 <= k <= 96:
            by_group[k] += 1
    sizes = [n for n in by_group.values() if n >= 2]
    kinds = Counter(i[0] for i in items)
    # Count single-choice sets once, whether they have two or twenty options.
    independent = kinds["toggle"] - sum(sizes) + len(sizes)
    adjust = independent + kinds["select"] + kinds["disclosure"]
    return kinds, sizes, adjust


def features(ev, raw, items):
    kinds, sizes, adjust = structure(raw, items)
    heading, actions, fields, samples, layout = (
        site_controls.terms(ev.get(k))
        for k in ("heading", "actions", "fields", "samples", "layout")
    )
    lines = layout[1:]
    controls = [i for i in items if i[0] != "caption"]
    live = [i for i in controls if 55 <= i[1][1] <= 900 and i[1][3] >= 14]
    alltags = set().union(*(i[2] for i in live))
    conditions = alltags & set(range(1, 11))
    other = adjust - len(sizes)
    tabs = len(sizes)
    words = terms(actions)
    repeat = max(Counter(words).values(), default=0) / max(1, len(words))
    peaks = [
        str(v).split(":", 1)[-1].split("|")[0].strip().casefold()
        for v in lines
        if PEERS.match(v)
    ]
    peer_sizes = [int(m[1]) for v in lines if (m := PEERS.match(v))]
    semantic = []
    for seq in (fields, actions, samples + heading, lines):
        tokens = set(terms(seq))
        semantic.extend(min(5, len(tokens & voc)) for voc in VOCAB)
    token = terms(actions + fields + heading + samples + lines)
    filters, states, query, config, tool, policy = [
        len(set(token) & voc) for voc in VOCAB
    ]
    block = ev.get("regions")
    regions = block.get("items") if isinstance(block, dict) else None
    kinds_seen = (
        Counter(
            r["kind"]
            for r in regions[:48]
            if isinstance(r, dict) and isinstance(r.get("kind"), str)
        )
        if isinstance(regions, list)
        else Counter()
    )
    has_overlay = kinds_seen["dialog"] > 0
    side = kinds_seen["aside"] > 0
    forms = Counter(site_controls.terms(ev.get("elements")))
    actual = len(controls) - sum(sizes) + tabs
    pairs = site_fields.pair_evidence(live)
    effect = site_purpose.effect(raw) or {}
    direct = bool(
        effect.get("panel")
        or effect.get("selected")
        or effect.get("options", 0) > 0
        or effect.get("rows", 0) > 0
    )
    groups = [
        tabs,
        min(sum(sizes), 12),
        other if tabs else 0,
        tabs == 1 and other == 0,
        tabs > 1,
        tabs == 1 and other == 0 and kinds["input"] > 0,
        tabs * min(query + tool, 3),
        tabs * min(filters + config, 3),
        tabs * min(other, 3),
    ]
    data = [
        adjust,
        min(2, adjust),
        other,
        actual,
        kinds["input"],
        kinds["select"],
        kinds["disclosure"],
        kinds["button"],
        kinds["caption"],
        len(live),
        len(conditions),
        pairs,
        side,
        has_overlay,
        direct,
        any(i[3] for i in live),
        sum(i[4] for i in live),
        len(controls) - len(live),
        len(items) > 0 and not controls,
        len(controls) > 0 and not live,
        has_overlay and not live,
        has_overlay * policy,
        side * len(set(actions)),
        len(fields),
        len(set(fields)),
        len(set(actions)),
        len(actions) - len(set(actions)),
        repeat * 4,
        len(peer_sizes),
        len(peaks) - len(set(peaks)),
        sum(n >= 4 for n in peer_sizes),
        sum(n >= 4 for n in peer_sizes) > 1 and len(set(peaks)) < len(peaks),
        forms["search"],
        forms["checkbox"],
        forms["range"],
        forms["select-one"],
        min(filters, 4),
        min(states, 4),
        min(query, 4),
        min(config, 4),
        min(tool, 4),
        min(policy, 4),
        min(filters, 3) * min(states, 3),
        min(filters, 3) * min(query, 2),
        min(filters, 3) * min(len(set(fields)), 4),
        min(filters, 3) * min(len(conditions), 3),
        min(filters, 3) * min(2, adjust),
        min(filters, 3) * side,
        min(tool, 3) * min(3, kinds["input"]),
        min(config, 3) * min(3, adjust),
        min(query, 2) * int(adjust <= 1),
        min(filters, 3) * int(not has_overlay),
        repeat * min(5, kinds["button"]),
        len(set(fields)) >= 2 and filters > 0,
        sum(i[0] == "caption" and bool(i[2]) for i in items),
        len({v for v in actions if v in heading}),
    ]
    info = {
        "groups": tabs,
        "options": sum(sizes),
        "adjustable": adjust,
        "otherControls": other,
        "paired": pairs,
        "overlay": has_overlay,
        "repeatedRows": len(peer_sizes),
        "visibleControls": len(live),
        "observed": direct,
    }
    return np.log1p(np.array(groups + data + semantic, dtype="f")), info


DIM = len(features({}, {"items": []}, [])[0])


def load(f):
    w = f["choice_coef"]
    p = f["choice_policy"]
    if any(
        v.shape != shape
        or v.dtype.kind != "f"
        or not np.isfinite(v).all()
        or np.max(np.abs(v)) > 100
        for v, shape in ((w, (2, DIM)), (p, (2, 5)))
    ):
        raise ValueError("선택 묶음 모델의 계수가 올바르지 않습니다.")
    for _, lo, hi, down, up in p:
        if not 0 < lo < hi < 1 or not 0 <= down <= 1 or not 0 <= up <= 1:
            raise ValueError("선택 묶음 모델의 기준이 올바르지 않습니다.")
    return w, p


def decide(p, prob, old, anchor, observed):
    _, lo, hi, down, up = p
    if not observed and prob <= lo and anchor <= old <= anchor + down:
        return max(0.0, float(anchor - 0.086 - (lo - prob)))
    if prob >= hi and anchor - up <= old < anchor:
        return min(1.0, float(anchor + 0.001 + (prob - hi)))
    return float(old)


def refine(params, ev, raw, items, old, anchor, task):
    x, info = features(ev, raw, items)
    mode = int(info["groups"] > 0)
    w, p = params[0][mode], params[1][mode]
    z = float(w @ x + p[0])
    prob = float(1 / (1 + np.exp(-np.clip(z, -30, 30))))
    score = decide(p, prob, old, anchor, info["observed"])
    info.update(
        signal=round(prob, 5),
        prior=round(float(old), 5),
        action="add" if score > old else "remove" if score < old else "keep",
    )
    if info["groups"]:
        info["groupContribution"] = round(float(w[:9] @ x[:9]), 5)
    if score != old:
        task["beforeChoice"] = round(float(old), 5)
    return score, info

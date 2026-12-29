"""Recompute the anonymized screenshot benchmarks and paired repeats offline."""

import csv
import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import mean, median

if __package__:
    from . import fit_review
else:
    import fit_review


@lru_cache(maxsize=1)
def historical_limits():
    # Rebuild from 250 prior first-pass scores only, never this comparison.
    return fit_review.snapshot()["limits"]


ROOT = Path(__file__).resolve().parent / "benchmarks"
SHORT_BATCH = ("windowed", "mapped")
LOAD_RUNS = ("mapped", "mapped_reverse")
# Each input-cap comparison reuses a different archived set, not the other run.
COMPACT_SOURCES = {"compact": "mapped", "compact_second": "windowed"}
PIXEL_ARCHIVES = ("pixel", "pixel_check")
PIXEL_METHODS = ("surface", "pixel")
REGION_METHODS = ("detector", "spatial", "refined", "semantic", "utility")
TASK_RUNS = ("surface", *PIXEL_ARCHIVES, *REGION_METHODS)
TASK_METHODS = (*PIXEL_METHODS, *REGION_METHODS)
SEARCH_RUNS = ("search", *TASK_RUNS)
SCANNED_RUNS = ("banner", *SEARCH_RUNS)
INTEGRATED_RUNS = ("fused", *SCANNED_RUNS)
RSS_RUNS = (*LOAD_RUNS, *COMPACT_SOURCES, "calibrated", "evidence", *INTEGRATED_RUNS)
BOUNDED_FIFO = (*SHORT_BATCH, "compact", "calibrated", "evidence", *INTEGRATED_RUNS)
MODELS = {
    "models": ("qwen4", "gemma4", "intern2", "qwen8"),
    "cascade": ("qwen4", "qwen8", "cascade"),
    "signals": ("cascade", "consensus"),
    "lazy": ("cascade", "lazy", "queued"),
    "windowed": ("queued", "windowed"),
    "mapped": SHORT_BATCH,
    "mapped_reverse": tuple(reversed(SHORT_BATCH)),
    "compact": ("mapped", "compact"),
    "compact_second": ("compact", "mapped"),
    "calibrated": ("mapped", "calibrated"),
    "evidence": ("calibrated", "evidence"),
    "fused": ("evidence", "fused"),
    "banner": ("fused", "banner"),
    "search": ("banner", "search"),
    "surface": ("search", "surface"),
    **{name: PIXEL_METHODS for name in PIXEL_ARCHIVES},
    "detector": ("pixel", "detector"),
    "spatial": ("detector", "spatial"),
    "refined": ("spatial", "refined"),
    "semantic": ("refined", "semantic"),
    "utility": ("semantic", "utility"),
}
LABELS = set("로그인 랜딩 목록 상세 대시보드 편집 도구 캘린더 설정 기타".split())
BASE = "sample model label predicted correct ms peak_mib".split()
ROUTE = "first confidence reviewed first_ms review_ms".split()
VOTES = "classifier siglip classifier_gap siglip_gap signal_ms".split()
SIGNALS = VOTES + ["effective_threshold"]
SWITCH = "switch_ms load4_ms load8_ms unload_ms wait_ms peak4_mib peak8_mib".split()
TIMELINE = ["review_batch_end", "ready_ms"]
BATCH = ["prepare_ms", "batch_wall_ms"]
SWITCHING = ("lazy", "queued", *BOUNDED_FIFO)
EXTRA = {"models": [], "cascade": ROUTE, "signals": ROUTE + SIGNALS,
         "lazy": ROUTE + SWITCH + BATCH,
         "windowed": ROUTE + SWITCH + TIMELINE + BATCH,
         **{name: ROUTE + SWITCH + TIMELINE + BATCH + ["peak_rss_mib"] for name in RSS_RUNS}}
EXTRA["calibrated"] += ["effective_threshold", "high_review"]
LAYERS = ["modal_reference", "background_reference"]
OBSERVATION = ["modal_trigger", "modal_active", "modal_candidate", "foreground", "background",
               "disputed", "reviewer", "evidence4_ms", "overlay4", "page4", "overlay8", "page8"]
EXTRA["evidence"] += ["effective_threshold", "high_review", *LAYERS, *OBSERVATION]
INTEGRATED = ["layer4", "layer8", "visual_layer", "is_banner", "review_view", "review_edge", "first_edge"]
EXTRA["fused"] = [*EXTRA["evidence"], "banner_reference", *INTEGRATED]
BANNER_SCAN = ["banner_signal", "banner_position", "scan_ms", "scan_overlap_ms", "wait_guard"]
EXTRA["banner"] = [*EXTRA["fused"], *BANNER_SCAN]
EXTRA["search"] = [*EXTRA["banner"], "search_reference", "search_state", "search_signal"]
SURFACE_FIELDS = {
    "surface_kind": ("bar", "side", "dialog", "expanded", "none"),
    "task_signal": ("items", "terms", "empty", "unclear", "none"),
    "search_task": ("results", "query", "unknown"),
}
EXTRA["surface"] = [*EXTRA["search"], *SURFACE_FIELDS]
PIXEL_FIELDS = ["pixel_icon", "pixel_field", "pixel_cue", "pixel_ms"]
PIXEL_CUES = ("close", "shade", "dialog", "drawer")
for archive in PIXEL_ARCHIVES:
    EXTRA[archive] = [*EXTRA["surface"], *PIXEL_FIELDS]
REGION_FIELDS = ["region_kind", "region_box", "region_score", "region_ms", "region_used"]
EXTRA["detector"] = [*EXTRA["pixel"], *REGION_FIELDS]
SPATIAL_FIELDS = ["field_box", "result_box", "field_score", "relation_score", "focus_reason"]
EXTRA["spatial"] = [*EXTRA["detector"], *SPATIAL_FIELDS]
REFINED_FIELDS = ["pre_conflict", "conflict_choice", "conflict_score", "pre_box", "box_adjusted"]
EXTRA["refined"] = [*EXTRA["spatial"], *REFINED_FIELDS]
SEMANTIC_FIELDS = [
    "element_role", "element_score", "element_ms", "gap_score", "pre_retry",
    "retry_reason", "retry_label", "retry_action", "retry_status", "retry_ms",
]
EXTRA["semantic"] = [*EXTRA["refined"], *SEMANTIC_FIELDS]
UTILITY_FIELDS = ["error_risk", "expected_gain", "expected_seconds", "route_kind", "retry_evidence"]
EXTRA["utility"] = [*EXTRA["semantic"], *UTILITY_FIELDS]
ELEMENT_ROLES = ("settings", "results", "query", "inline", "background")
RETRY_ACTIONS = {
    "browse": "목록", "read_one": "상세", "enter_query": "기타", "set_preferences": "설정",
    "discover": "랜딩", "sign_in": "로그인", "edit": "편집", "calculate": "도구",
    "inspect_metrics": "대시보드", "schedule": "캘린더", "other": "기타",
}
# Freeze the archive's policy here so verification needs only the standard library.
BANNER_SIGNALS = ("notice", "consent", "offer")
BANNER_MAX_REVIEWS, BANNER_TARGET_MS, BANNER_SLOW_MS = 3, 8000, 8000
SEARCH_REFERENCES = ("active", "inline", "absent")
SEARCH_SIGNALS = {"drawer": "active", "suggestions": "active", "dismiss": "active",
                  "field": "inline", "none": "unknown", "unavailable": "unknown"}
# Label and specificity of each observation in the banner comparison.
# The earlier fused.csv predates the rules for counting modal votes.
CUES = {
    "metrics": ("대시보드", 3), "peers": ("목록", 3), "one_item": ("상세", 2),
    "credentials": ("로그인", 3), "preferences": ("설정", 3), "workspace": ("편집", 3),
    "schedule": ("캘린더", 3), "intro": ("랜딩", 2), "utility": ("도구", 3),
    "subscription": ("기타", 3), "transaction": ("기타", 3), "empty_search": ("기타", 3),
    "notice": ("기타", 1), "unclear": (None, 0),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(s):
    check(isinstance(s, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s), "잘못된 측정값")
    value = float(s)
    check(math.isfinite(value), "측정 범위 초과")
    return value


def read(name):
    with (ROOT / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == BASE + EXTRA[name], "열 이름이나 순서가 다릅니다")
        return list(reader)


def threshold(row):
    """Rebuild the historic policy from the two archived votes."""
    score = row["confidence"]
    if not 0.95 <= score < 0.9999:
        check(not any(row[k] is not None for k in VOTES), "불필요한 보조 판정")
        return 0.999
    check(all(row[k] is not None for k in VOTES) and row["signal_ms"] > 0, "보조 판정 누락")
    a, b, first = row["classifier"], row["siglip"], row["first"]
    if a == b:
        return 0.95 if a == first else 0.9999
    if (a == first and row["classifier_gap"] >= 0.05) or (
        b == first and row["siglip_gap"] >= 0.5
    ):
        return 0.98
    return 0.999


def parse(raw, name):
    model = raw["model"]
    check(model in MODELS[name], "실험과 판정 방식 불일치")
    route = model in ("cascade", "consensus", *SWITCHING)
    check(set(raw) == set(BASE + EXTRA[name]), "행의 열 수가 다릅니다")
    active = set(BASE)
    if route:
        active.update(ROUTE)
    if model == "consensus":
        active.update(SIGNALS)
    if name in ("evidence", *INTEGRATED_RUNS):
        active.update(LAYERS)
    if name in INTEGRATED_RUNS:
        active.add("banner_reference")
    if model in INTEGRATED_RUNS:
        active.update(INTEGRATED)
    if model in SCANNED_RUNS:
        active.update(BANNER_SCAN)
    if name in SEARCH_RUNS:
        active.add("search_reference")
    if model in SEARCH_RUNS:
        active.update(("search_state", "search_signal"))
    if model in TASK_METHODS:
        active.update(SURFACE_FIELDS)
    if model in ("pixel", *REGION_METHODS):
        active.update(PIXEL_FIELDS)
    if model in REGION_METHODS:
        active.update(REGION_FIELDS)
    if model in ("spatial", "refined", "semantic", "utility"):
        active.update(SPATIAL_FIELDS)
    if model in ("refined", "semantic", "utility"):
        active.update(REFINED_FIELDS)
    if model in ("semantic", "utility"):
        active.update(SEMANTIC_FIELDS)
    if model == "utility":
        active.update(UTILITY_FIELDS)
    if model in ("evidence", *INTEGRATED_RUNS):
        active.update(OBSERVATION)
    if model in ("calibrated", "evidence", *INTEGRATED_RUNS):
        active.update(("effective_threshold", "high_review"))
    if model in SWITCHING:
        active.update(SWITCH)
    if name in RSS_RUNS:
        active.add("peak_rss_mib")
    if "ready_ms" in EXTRA[name]:
        active.add("ready_ms")
        if model in BOUNDED_FIFO and raw["reviewed"] == "True":
            active.add("review_batch_end")
    if "prepare_ms" in EXTRA[name] and raw["sample"] == "1":
        active.update(BATCH)
    check(all(v == "" for k, v in raw.items() if k not in active), "해당하지 않는 값")
    check(raw["label"] in LABELS and raw["predicted"] in LABELS, "유형 오류")
    check(raw["correct"] == str(int(raw["label"] == raw["predicted"])), "정답 여부 오류")
    row = {}
    for k in active:
        value = raw[k]
        if k in ("label", "predicted", "first", "classifier", "siglip", "pre_conflict", "pre_retry"):
            check(value in LABELS or (k in VOTES and value == ""), "허용되지 않은 유형")
            row[k] = value or None
        elif k in ("foreground", "background", "reviewer", "background_reference", "retry_label"):
            check(value in LABELS or value == "", "근거 유형 오류")
            row[k] = value or None
        elif k in ("page4", "page8", "overlay4", "overlay8"):
            check(not value or value in CUES or k.startswith("overlay") and value == "none", "단서 오류")
            row[k] = value or None
        elif k == "retry_evidence":
            check(value == "" or value in archived_utility().CUES, "재추론 단서 오류")
            row[k] = value or None
        elif k == "route_kind":
            row[k] = value
        elif k in ("expected_gain", "expected_seconds", "error_risk"):
            # Signed accuracy differences and very small modeled risks are valid.
            check(isinstance(value, str) and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:e-[0-9]+)?", value),
                  "오류 예측값 형식 오류")
            row[k] = float(value)
            check(math.isfinite(row[k]), "오류 예측값 범위 오류")
        elif k == "retry_action":
            check(value in RETRY_ACTIONS or value == "", "추가 확인 작업 오류")
            row[k] = value or None
        elif k in ("element_role", "retry_status", "retry_reason"):
            # Checked against the replayed policy after all fields are parsed.
            row[k] = value
        elif k == "conflict_choice":
            check(value in ("skip", "keep", "agree", "first", "review", "foreground", "background"),
                  "판정 조정 방식 오류")
            row[k] = value
        elif k == "region_kind":
            check(value in ("none", "banner", "search"), "학습형 영역 유형 오류")
            row[k] = value
        elif k == "focus_reason":
            check(value in ("detail", "context", "skip"), "선택 확대 방식 오류")
            row[k] = value
        elif k in ("region_box", "field_box", "result_box", "pre_box"):
            check(isinstance(value, str), "탐지 좌표 누락")
            row[k] = parse_box(value) if value else None
        elif k in ("pixel_icon", "pixel_field", "region_used", "box_adjusted"):
            check(value in ("True", "False"), "이미지 단서 또는 탐지 영역 사용 여부 오류")
            row[k] = value == "True"
        elif k == "pixel_cue":
            check(value in ("none", *PIXEL_CUES), "이미지 탐지 단서 오류")
            row[k] = value
        elif k in ("reviewed", "high_review", "modal_trigger", "modal_active", "wait_guard",
                   "disputed", "modal_reference", "modal_candidate", "is_banner", "banner_reference"):
            check(value in ("True", "False"), "재검토 표시 누락")
            row[k] = value == "True"
        elif k == "banner_signal":
            check(value in (*BANNER_SIGNALS, "none", "unavailable"), "OCR 신호 오류")
            row[k] = value
        elif k == "banner_position":
            check(value in ("top", "bottom", "corner", ""), "배너 위치 오류")
            row[k] = value or None
        elif k == "search_reference":
            check(value in SEARCH_REFERENCES, "검색 기준 오류")
            row[k] = value
        elif k == "search_state":
            check(value in SEARCH_SIGNALS.values(), "검색 상태 오류")
            row[k] = value
        elif k == "search_signal":
            check(value in SEARCH_SIGNALS, "검색 신호 오류")
            row[k] = value
        elif k in SURFACE_FIELDS:
            check(value in SURFACE_FIELDS[k], "검색창 형태 또는 작업 단서 오류")
            row[k] = value
        elif k in ("layer4", "layer8", "visual_layer", "review_view"):
            options = {"visual_layer": ("panel", "banner", "unknown"),
                       "review_view": ("", "compact", "focus", "trim")}
            check(value in options.get(k, ("page", "banner", "modal", "")), "화면 계층 값 오류")
            row[k] = value or None
        elif k == "review_batch_end":
            check(value and re.fullmatch(r"[1-9][0-9]?", value), "묶음 종료 순번 오류")
            row[k] = int(value)
        elif k not in ("sample", "model", "correct"):
            optional = k in VOTES or k in ("conflict_score", "gap_score", "review_ms", "peak8_mib",
                                            "evidence4_ms", "review_edge")
            row[k] = None if optional and value == "" else number(value)
    check(row["ms"] > 0 and row["peak_mib"] > 0, "시간 또는 메모리 누락")
    if name in RSS_RUNS:
        check(row["peak_rss_mib"] > 0, "상주 메모리 누락")
    if route:
        check(0 <= row["confidence"] <= 1, "점수 범위 오류")
        limit = threshold(row) if model == "consensus" else 0.999
        modal_added = row.get("modal_trigger", False)
        if model in ("calibrated", "evidence"):
            limit = historical_limits().get(row["first"], 0.999)
            check(row["high_review"] == (modal_added or 0.999 <= row["confidence"] < limit),
                  "추가 재검토 표시 오류")
        if model in SCANNED_RUNS:
            check_scan(row)
        if model in SEARCH_RUNS:
            check_search_signals(row)
        if model in TASK_METHODS:
            opened = row["search_state"] == "active"
            check((row["surface_kind"] != "none") == opened == (row["task_signal"] != "none"),
                  "검색창 상태와 내부 단서 불일치")
            if not opened or not row["reviewer"]:
                check(row["search_task"] == "unknown", "열린 검색창의 8B 응답 없이 작업 확정")
        if model in INTEGRATED_RUNS:
            limit = 0.998
            before = row
            if model in ("semantic", "utility"):
                before = dict(row, predicted=row["pre_retry"])
                check_semantic(row, before)
            if model in ("refined", "semantic", "utility"):
                original = dict(before, predicted=row["pre_conflict"])
                check_refined(before, original)
                before = original
            modal_added = check_integrated(before, limit, allow_failure=name in TASK_RUNS)
            if name in SCANNED_RUNS:
                check_banner_decision(before, archive=name)
        check(row.get("effective_threshold", limit) == limit, "적용 기준 오류")
        review = row["reviewed"]
        if model != "utility":
            check(review == (modal_added or row["confidence"] < limit), "재검토 기준 불일치")
        if model == "evidence":
            check_layer_evidence(row, limit)
        check(review == (row["review_ms"] is not None), "재검토 시간 오류")
        check(review or row["first"] == row["predicted"], "재검토 없이 판정 변경")
        cost = sum(row.get(k) or 0 for k in ("first_ms", "review_ms", "signal_ms", "switch_ms", "evidence4_ms"))
        check(row["ms"] + 0.05 >= cost + scan_outside_first(row), "처리 시간 합계 오류")
    return row


@lru_cache(maxsize=1)
def archived_ranker():
    """Load the numeric selector without importing the image or server stack."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("conflict_ranker", ROOT.parents[1] / "conflict_ranker.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_refined(row, before):
    check((row["pre_box"] is None) == (row["region_box"] is None)
          and row["box_adjusted"] == (row["pre_box"] != row["region_box"]),
          "보정 전후 좌표 불일치")
    actual = row["predicted"], row["conflict_choice"], row["conflict_score"]
    check(archived_ranker().choose(before) == actual, "조정 모델과 최종 판정 불일치")


@lru_cache(maxsize=1)
def archived_gap():
    """Use the two numeric models only, even when invoked from evaluation/."""
    import sys
    sys.path.insert(0, str(ROOT.parents[1]))
    try:
        import candidate_gap
        return candidate_gap
    finally:
        sys.path.pop(0)


@lru_cache(maxsize=1)
def archived_utility():
    """Load the first-stage and retry rules without the server or imaging stack."""
    import sys
    sys.path.insert(0, str(ROOT.parents[1]))
    try:
        import utility_policy
        return utility_policy
    finally:
        sys.path.pop(0)


def check_utility(row, before):
    policy = archived_utility()
    check(all(row[k] == v for k, v in policy.route(row).items()), "오류 위험 또는 재검토 경로 불일치")
    check(row["gap_score"] == archived_gap().risk(before), "후보 부족 점수 불일치")
    cue = row["retry_evidence"]
    actual = tuple(row[k] for k in ("predicted", "retry_reason", "retry_status", "retry_action", "retry_label"))
    check(policy.decision(before, cue) == actual, "재추론 단서 또는 최종 판정 불일치")
    check(row["retry_ms"] <= (row["review_ms"] or 0), "재추론 시간이 재검토 시간 초과")
    if row["retry_status"] == "skip":
        check(cue is None and row["retry_ms"] == 0, "대상 밖의 추가 확인")
    else:
        check(row["retry_ms"] > 0, "추가 확인 시간 누락")


def check_semantic(row, before):
    """Replay the optional second look without using any reference label."""
    role, score = row["element_role"], row["element_score"]
    check(role in ELEMENT_ROLES and 0 <= score <= 1, "UI 요소 역할 또는 점수 오류")
    check(row["element_ms"] + row["pixel_ms"] + row["region_ms"] <= row["scan_ms"] + 0.03,
          "UI 요소 분석 시간 합계 오류")
    if "route_kind" in row:
        return check_utility(row, before)
    gap = archived_gap()
    reason = gap.reason(before, role, score)
    check(row["gap_score"] == gap.risk(before) and row["retry_reason"] == reason,
          "후보 부족 점수 또는 재추론 사유 불일치")
    action, label = row["retry_action"], row["retry_label"]
    check((action is None) == (label is None), "추가 확인 응답 불완전")
    check(row["retry_ms"] <= (row["review_ms"] or 0), "재추론 시간이 재검토 시간 초과")
    chosen = before["predicted"]
    if reason == "none":
        check(label is None and row["retry_ms"] == 0, "대상 밖의 재추론")
        status = "skip"
    else:
        check(row["retry_ms"] > 0, "재추론 시간 누락")
        status = "failed" if label is None else "kept"
        if (label and label != chosen and action != "other" and RETRY_ACTIONS[action] == label
                and (row["search_state"] != "active" or label in ("기타", "목록", "설정"))):
            status, chosen = "changed", label
    check((row["retry_status"], row["predicted"]) == (status, chosen),
          "재추론 결과와 최종 판정 불일치")


def scan_outside_first(row):
    """Only non-overlapping scan time adds to service time, including pixel and region work."""
    return row.get("scan_ms", 0) - row.get("scan_overlap_ms", 0)


def check_scan(row):
    hit = row["banner_signal"] in BANNER_SIGNALS
    check(hit == bool(row["banner_position"]), "OCR 신호와 배너 위치 불일치")
    check(0 <= row["scan_overlap_ms"] <= row["scan_ms"]
          and row["scan_overlap_ms"] <= row["first_ms"] + 2, "OCR 동시 처리 시간 오류")
    check(not row["wait_guard"] or row["reviewed"], "재검토 없이 대기 단축 표시")


def parse_box(value):
    box = json.loads(value)
    check(isinstance(box, list) and len(box) == 4
          and all(type(n) in (int, float) and 0 <= n <= 1 for n in box),
          "학습형 영역 좌표 오류")
    x, y, w, h = box
    check(w > 0 and h > 0 and x + w <= 1.000001 and y + h <= 1.000001, "화면 밖의 탐지 영역")
    return box


def check_region(row):
    kind = row["region_kind"]
    check(0 <= row["region_score"] <= 1 and (kind != "none" or row["region_score"] == 0),
          "영역 탐지 점수 오류")
    if "focus_reason" in row:
        check(kind == "none" or row["region_score"] > 0, "후보 점수 누락")
        check(0 <= row["field_score"] <= 1 and 0 <= row["relation_score"] <= 1,
              "입력란 또는 관계 점수 오류")
        check(not row["field_box"] or row["search_state"] == "active", "열린 검색창 없이 입력란 탐지")
        check(not row["result_box"] or (row["field_box"] and row["task_signal"] == "items"),
              "검색 결과와 입력란·항목 단서 불일치")
    else:
        check(row["region_score"] >= {"none": 0, "search": 0.72, "banner": 0.68}[kind],
              "보관된 모델의 후보 선정 점수 미달")
    check((kind != "none") == bool(row["region_box"]), "영역 후보와 좌표 불일치")
    check(row["region_ms"] + row["pixel_ms"] <= row["scan_ms"] + 0.02,
          "이미지·영역 탐지 시간 합계 오류")
    if row["region_used"]:
        check((kind == "search" and row["search_state"] == "active") or
              (kind == "banner" and row["visual_layer"] == "banner"), "채택한 영역과 판정 불일치")


def check_search_signals(row):
    """Pixel evidence can confirm an open panel even if OCR produced no observation."""
    opened = row["search_state"] == "active"
    check(SEARCH_SIGNALS[row["search_signal"]] == row["search_state"], "검색 신호와 상태 불일치")
    check(not opened or row["visual_layer"] == "panel", "활성 검색창의 재검토 영역 누락")
    independent = row.get("pixel_cue") in PIXEL_CUES
    if "pixel_ms" in row:
        check(0 <= row["pixel_ms"] <= row["scan_ms"] + 0.01, "이미지 탐지 시간 초과")
        check(not independent or (opened and (row["pixel_icon"] or row["pixel_field"])),
              "열린 검색창의 이미지 단서 불일치")
    if "region_kind" in row:
        check_region(row)
    if not independent and not (row.get("region_used") and row["region_kind"] == "search"):
        check((row["search_signal"] == "unavailable") == (row["banner_signal"] == "unavailable"),
              "검색과 배너의 OCR 판독 상태 불일치")


def check_integrated(row, limit, *, allow_failure=False):
    """One integrated pass and the observed 8B view. No reference label is consulted."""
    visual, layer = row["visual_layer"], row["layer4"]
    check(layer and row["page4"] and row["overlay4"] and row["evidence4_ms"] is None,
          "통합 4B 단서 또는 시간 오류")
    check(0 < row["first_edge"] <= 672 and row["modal_candidate"] == (visual == "panel"),
          "통합 4B 입력 오류")
    high = row["confidence"] >= limit
    extra = high and (visual == "panel"
                      or visual == "banner" and layer == "modal" and row["first"] in ("설정", "기타")
                      or visual == "unknown" and layer == "modal" and row["overlay4"] not in ("none","unclear"))
    if "route_kind" in row:
        extra = high and row["reviewed"]
    check(row["high_review"] == extra and row["modal_trigger"] == (high and visual == "panel"),
          "통합 판정의 재검토 경로 오류")
    reviewed = row["reviewed"]
    # A failed 8B request has an input and elapsed time, but no vote or cues.
    # Older archives only admitted complete responses.
    answered = reviewed and (not allow_failure or bool(row["reviewer"]))
    for key in ("layer8", "page8", "overlay8", "reviewer"):
        check(bool(row[key]) == answered, "8B 단서 누락 또는 과잉")
    for key in ("review_edge", "review_view"):
        check(bool(row[key]) == reviewed, "8B 단서 누락 또는 과잉")
    if "focus_reason" in row:
        # Region adoption and the review input are independent in this run.
        reason = row["focus_reason"]
        check(reviewed == (reason != "skip"), "선택 확대와 재검토 여부 불일치")
        if reason == "skip":
            check(row["review_view"] is None and row["review_edge"] is None, "재검토 생략 시 입력 금지")
        elif reason == "detail":
            check(row["review_view"] == "focus" and row["review_edge"] == 768, "확대 입력 오류")
        else:
            check(row["review_view"] == "compact" and 0 < row["review_edge"] <= 576, "원본 축소 입력 오류")
    elif reviewed:
        kind = {"banner": "trim", "panel": "focus", "unknown": "compact"}[visual]
        # Only an adopted region changes the view, never the review gate.
        if row.get("region_used"):
            kind = "focus"
        elif visual == "banner" and row.get("banner_position") == "corner":
            # A corner notice does not span the whole edge.
            kind = "compact"
        check(row["review_view"] == kind and
              (row["review_edge"] == 768 if kind == "focus" else 0 < row["review_edge"] <= 576),
              "8B 입력 경로 오류")
    check(row["disputed"] == (answered and row["reviewer"] != row["first"]), "불일치 표시 오류")
    check(not (row["is_banner"] and row["modal_active"]), "배너와 모달 중복")
    check(not (row["modal_reference"] and row["banner_reference"]), "배너와 모달 기준 중복")
    check(row["modal_active"] == bool(row["foreground"]), "전면 판정 누락")
    check(not row["modal_active"] or row["foreground"] == row["predicted"], "전면 작업 누락")
    return extra


def search_vote(row, archive):
    """Replay the archived policy. Only surface.csv uses the v2 search baseline."""
    modal_items = row["layer8"] == "modal" and row["overlay8"] == "peers"
    voted_list = row["reviewer"] == "목록"
    if "search_task" in row:
        signal = row["task_signal"]
        items = signal == "items" or (signal == "unclear" and voted_list and modal_items)
        check(row["search_task"] == ("results" if items else "query"), "검색창 작업 판정 불일치")
    else:
        suggested_items = row["search_signal"] == "suggestions" and row["page8"] == "peers"
        items = archive == "surface" and voted_list and (modal_items or suggested_items)
    if items:
        # Do not count the same results as the task and the underlying page.
        page = row["page8"] if row["overlay8"] == "peers" else row["page4"]
        return "목록", None if page == "peers" else CUES[page][0]
    return "기타", CUES[row["page8"]][0] or CUES[row["page4"]][0]


def check_banner_decision(row, *, archive):
    """Replay both strategies' final votes from the archived layers, without reference labels."""
    check(all(row[k] is None or float(row[k]).is_integer() for k in ("first_edge", "review_edge")),
          "이미지 크기는 정수 픽셀이어야 합니다")
    first, second = row["first"], row["reviewer"]
    layer4, layer8 = row["layer4"], row["layer8"]
    # The gate used the unmodified observations. Only the final vote can
    # discount an inline search field mistaken for a modal by a model.
    if row.get("search_state") == "inline" and row["visual_layer"] == "unknown":
        if layer4 == "modal" and row["overlay4"] == "empty_search":
            layer4 = "page"
        if layer8 == "modal" and row["overlay8"] == "empty_search":
            layer8 = "page"
    page4 = CUES[row["page4"]]
    page8 = CUES.get(row["page8"], (None, 0))
    # Only a model voting for a modal can contribute a foreground cue.
    # The reviewer goes first so equal-specificity ties favor its observation.
    active = [CUES[cue] for layer, cue in ((layer8, row["overlay8"]), (layer4, row["overlay4"]))
              if layer == "modal" and cue not in ("none", "unclear")]
    if row["visual_layer"] == "banner":
        modal, banner = False, True
    elif row["visual_layer"] == "panel":
        modal = bool(second and "modal" in (layer4, layer8))
        banner = not modal and "banner" in (layer4, layer8)
    else:
        banner = layer8 == "banner" or (layer4 == "banner" and layer8 in (None, "page"))
        modal = layer8 == "modal" and (layer4 == "modal" or bool(active))
    front = back = None
    chosen = first
    if row.get("search_state") == "active" and second:
        modal, banner = True, False
        front, back = search_vote(row, archive)
        chosen = front
    elif (modal and first == second and first in (page4[0], page8[0])
            and len(active) == 1 and active[0][0] != first):
        modal = False
    elif modal:
        front = max(active, key=lambda item: item[1])[0] if active else (
            first if layer4 == "modal" else second)
        back = page8[0] or page4[0]
        chosen = front
    elif second:
        support = Counter()
        for label, weight in (page4, page8):
            support[label] += weight
        if support[second] > support[first]:
            chosen = second
        if banner and page8[1] >= 2 and {"설정", "기타"}.intersection((first, second)):
            chosen = page8[0]
    check((row["modal_active"], row["is_banner"]) == (modal, banner), "모달·배너 판정 불일치")
    check((row["foreground"], row["background"], row["predicted"]) == (front, back, chosen),
          "화면 단서와 최종 판정 불일치")


def check_layer_evidence(row, limit):
    """Replay which observations were required without any reference labels."""
    def foreground(suffix):
        return row["overlay" + suffix] not in (None, "none", "unclear")
    candidate = row["modal_candidate"]
    needed = row["confidence"] < limit
    reviewed = row["reviewed"]
    for k in ("evidence4_ms", "page4", "overlay4"):
        check(bool(row[k]) == (needed or candidate), "4B 근거 누락")
    for k in ("reviewer", "page8", "overlay8"):
        check(bool(row[k]) == reviewed, "8B 근거 누락")
    check(row["modal_trigger"] == (not needed and candidate and foreground("4")), "모달 요청 오류")
    check(row["disputed"] == (reviewed and row["first"] != row["reviewer"]), "불일치 표시 오류")
    active = foreground("8") and (candidate or foreground("4"))
    check(active == row["modal_active"] == bool(row["foreground"]), "활성 창 표시 오류")
    if active:
        check(row["predicted"] == row["foreground"], "활성 창 판정 오류")
    else:
        check(not row["background"] and row["predicted"] in (row["reviewer"], row["first"]),
              "모델 근거와 다른 유형")


def review_batches(rows, model):
    """Map each 4B cut point to its pending input indices (FIFO)."""
    batches = {}
    pending = []
    maximum = BANNER_MAX_REVIEWS if model in SCANNED_RUNS else 4
    target = BANNER_TARGET_MS if model in SCANNED_RUNS else 12000
    previous_slow = False
    for pos, row in enumerate(rows, 1):
        if row["reviewed"]:
            pending.append(pos - 1)
        if not pending:
            continue
        if model in BOUNDED_FIFO:
            oldest = rows[pending[0]]
            end = oldest["review_batch_end"]
            check(pos <= end <= len(rows), "묶음 종료 순번 오류")
            check(rows[pending[-1]]["review_batch_end"] == end, "묶음 구간 겹침")
            check(len(pending) < maximum or pos == end, f"{maximum}장을 넘겨 재검토")
            if pos < end:
                check(not previous_slow, "직전 8B 지연 후 조기 재검토 누락")
                continue
            guarded = False
            if model in SCANNED_RUNS:
                guarded = oldest["wait_guard"]
                check(all(rows[i]["wait_guard"] == guarded for i in pending),
                      "묶음 내 조기 재검토 표시 불일치")
                if guarded:
                    check(pos < len(rows) and len(pending) < maximum, "일반 묶음에 조기 재검토 표시")
                    # The trigger clock is not exported. wait_ms includes the input
                    # reread, and service minus 8B work bounds the last three 4B
                    # calls from above. Reject guards impossible even at that bound.
                    upper = max(r["ms"] - (r["review_ms"] or 0) - r["load8_ms"] - r["unload_ms"]
                                for r in rows[max(0, pos - 3):pos])
                    check(previous_slow or oldest["wait_ms"] + upper + 0.05 >= target,
                          "조기 재검토를 설명할 지연 없음")
                previous_slow = any(rows[i]["review_ms"] >= BANNER_SLOW_MS for i in pending)
            if not guarded and pos < len(rows) and len(pending) < maximum:
                # Age is checked after a 4B pass. Waiting can exceed the target.
                check(oldest["wait_ms"] >= target, "대기 기준보다 이른 재검토")
        elif model == "queued" and pos < len(rows):
            continue
        batches[pos] = pending
        pending = []
    return batches


def check_timeline(rows, batches):
    """Replay completion order. Deferred inputs finish after the 4B cut point."""
    previous = rows[0]["prepare_ms"]
    for pos, row in enumerate(rows, 1):
        start = row["ready_ms"] - row["ms"] - row["wait_ms"]
        # Times are recorded independently to hundredths of a millisecond.
        check(start + 0.05 >= previous, "4B 처리 순서 오류")
        previous = (start + row["first_ms"] + row["load4_ms"] + (row.get("evidence4_ms") or 0)
                    + scan_outside_first(row)
                    if row["reviewed"] else row["ready_ms"])
        for index in batches.get(pos, ()):
            item = rows[index]
            work = item["review_ms"] + item["load8_ms"] + item["unload_ms"]
            check(item["ready_ms"] + 0.05 >= previous + work, "8B 재검토 순서 오류")
            previous = item["ready_ms"]
    check(previous <= rows[0]["batch_wall_ms"], "결과 시점이 전체 시간을 초과합니다")


def check_switches(rows, model):
    batches = review_batches(rows, model)
    starts = {indices[0] for indices in batches.values()}
    ends = {indices[-1] for indices in batches.values()}
    for i, row in enumerate(rows):
        review = row["reviewed"]
        check((row["load4_ms"] > 0) == (i in batches), "4B 재시작 오류")
        check((row["load8_ms"] > 0) == (i in starts), "8B 시작 오류")
        check((row["unload_ms"] > 0) == (i in starts or i in ends), "종료 시간 오류")
        check((row["wait_ms"] > 0) == (review and model != "lazy"), "대기 시간 오류")
        total = row["load4_ms"] + row["load8_ms"] + row["unload_ms"]
        check(abs(total - row["switch_ms"]) < 0.02, "교체 시간 합계 오류")
        check(row["peak4_mib"] > 0 and review == bool(row["peak8_mib"]), "모델별 메모리 오류")
        check(max(row["peak4_mib"], row["peak8_mib"] or 0) == row["peak_mib"], "최대 메모리 오류")
    if "ready_ms" in rows[0]:
        check_timeline(rows, batches)


def paired(name, raw):
    groups = {m: {} for m in MODELS[name]}
    indices = [str(i) for i in range(1, 51)]
    if name in RSS_RUNS:
        check([(r["model"], r["sample"]) for r in raw] ==
              [(m, i) for m in groups for i in indices],
              "비교 방식 실행 순서 오류")
    for r in raw:
        model, index = r["model"], r["sample"]
        check(model in groups, "알 수 없는 방식")
        check(index not in groups[model], "중복 표본")
        groups[model][index] = parse(r, name)
    check(all(set(g) == set(indices) for g in groups.values()), "표본 수 또는 순번 오류")
    groups = {m: [g[i] for i in indices] for m, g in groups.items()}
    for rows in zip(*groups.values()):
        check(len({r["label"] for r in rows}) == 1, "방식별 기준 유형 불일치")
        if name == "cascade":
            four, eight, mixed = rows
            check(mixed["first"] == four["predicted"], "4B 판정 불일치")
            if mixed["reviewed"]:
                check(mixed["predicted"] == eight["predicted"], "8B 판정 불일치")
        if name in INTEGRATED_RUNS:
            baseline, candidate = rows
            check(all(baseline[k] == candidate[k] for k in (*LAYERS, "banner_reference")),
                  "활성 창 또는 배너 기준 불일치")
            if name in SEARCH_RUNS:
                check(baseline["search_reference"] == candidate["search_reference"], "검색 기준 불일치")
        if name == "evidence":
            baseline, candidate = rows
            check(all(baseline[k] == candidate[k] for k in ("first", "confidence", *LAYERS)),
                  "초기 판정 또는 배경 기준 불일치")
            check(candidate["reviewed"] == (baseline["reviewed"] or candidate["modal_trigger"]),
                  "모달 재검토 대상 불일치")
        if name == "calibrated":
            baseline, candidate = rows
            check(all(baseline[k] == candidate[k] for k in ("first", "confidence")),
                  "4B 첫 판정 또는 점수 불일치")
            check(not baseline["reviewed"] or candidate["reviewed"], "기존 재검토 누락")
            check(candidate["high_review"] == (candidate["reviewed"] and not baseline["reviewed"]),
                  "추가 재검토 대상 불일치")
        if name in ("signals", "lazy", "windowed"):
            for k in ("first", "confidence", "reviewed", "predicted"):
                check(len({r[k] for r in rows}) == 1, f"실험에서 관측한 일치 조건 위반: {k}")
    # Review targets and cut points can differ across loaders. Reconstruct
    # each timeline in isolation before comparing aligned inputs.
    if "prepare_ms" in EXTRA[name]:
        for model, rows in groups.items():
            if model in SWITCHING:
                check_switches(rows, model)
            active = sum(r["ms"] for r in rows)
            check(rows[0]["batch_wall_ms"] >= rows[0]["prepare_ms"] + active, "전체 시간 오류")
    if name in COMPACT_SOURCES:
        source = COMPACT_SOURCES[name]
        reference = paired(source, read(source))
        # Sample IDs and labels are public. Screenshots are not in the archive.
        check([r["label"] for r in next(iter(reference.values()))] ==
              [r["label"] for r in groups["mapped"]], "원본 실험 기준 유형 불일치")
    return groups


def loader_differences(groups):
    pairs = list(zip(groups["windowed"], groups["mapped"]))
    both = [(a, b) for a, b in pairs if a["reviewed"] and b["reviewed"]]
    differences = {
        key: sum(a[key] != b[key] for a, b in pairs)
        for key in ("first", "confidence", "reviewed", "predicted")
    }
    differences["shared_reviews"] = len(both)
    differences["different_batches"] = sum(
        a["review_batch_end"] != b["review_batch_end"] for a, b in both
    )
    return differences


def check_repeat(original, reverse):
    """The loader comparison repeats the same 50 screens in reverse model order."""
    for a, b in zip(original["windowed"], reverse["windowed"]):
        check(a["label"] == b["label"], "반복 실험 기준 유형 불일치")


def loader_average(results):
    """Give each run equal weight for timings and quality; keep peak memory separate."""
    values = {}
    for model in SHORT_BATCH:
        a, b = (results[name][model] for name in LOAD_RUNS)
        values[model] = {key: mean((a[key], b[key])) for key in a
                         if not key.endswith("_mib") and a[key] is not None and b[key] is not None}
    return values


def loader_peaks(results, model):
    return {key: max(results[name][model][key] for name in LOAD_RUNS)
            for key in ("peak_mib", "peak_rss_mib")}


def active_search(row):
    """Infer the earlier model's search vote from its own active modal evidence."""
    if "search_state" in row:
        return row["search_state"] == "active"
    return row["modal_active"] and any(
        row["layer" + suffix] == "modal" and row["overlay" + suffix] == "empty_search"
        for suffix in ("4", "8")
    )


def search_metrics(rows):
    # Screen category accuracy and detection of the search dialog are distinct.
    groups = {kind: [r for r in rows if r["search_reference"] == kind]
              for kind in SEARCH_REFERENCES}
    detected = {kind: sum(map(active_search, group)) for kind, group in groups.items()}
    stats = dict(
        search_detected=sum(detected.values()),
        search_true_positive=detected["active"],
        search_false_negative=len(groups["active"]) - detected["active"],
        search_false_positive=detected["inline"] + detected["absent"],
        search_inline_false_positive=detected["inline"],
        search_absent_false_positive=detected["absent"],
    )
    # A correct page guess on a missed panel is not a correct search task.
    for suffix, label in (("query", "기타"), ("results", "목록"), ("combined", None)):
        eligible = [r for r in groups["active"] if label is None or r["label"] == label]
        opened = [r for r in eligible if active_search(r)]
        stats[f"joint_{suffix}_reference"] = len(eligible)
        stats[f"joint_{suffix}_detected"] = len(opened)
        # A failed review can retain an accurate page label without resolving the task.
        stats[f"joint_{suffix}_correct"] = sum(
            r.get("search_task") != "unknown" and r["label"] == r["predicted"] for r in opened
        )
    for kind, group in groups.items():
        stats[f"search_{kind}_reference"] = len(group)
        stats[f"search_{kind}_correct"] = sum(r["predicted"] == r["label"] for r in group)
    return stats


def summarize(rows, *, pooled=False):
    actual = Counter(r["label"] for r in rows)
    guesses = Counter(r["predicted"] for r in rows)
    correct = Counter(r["label"] for r in rows if r["label"] == r["predicted"])
    times = sorted(r["ms"] for r in rows)
    stats = dict(
        correct=sum(correct.values()),
        accuracy=100 * sum(correct.values()) / len(rows),
        macro_f1=mean(200 * correct[k] / (actual[k] + guesses[k]) for k in actual),
        mean_ms=mean(times), median_ms=median(times), p90_ms=times[math.ceil(len(times) * 0.9) - 1],
        peak_mib=max(r["peak_mib"] for r in rows),
    )
    if "first" in rows[0]:
        reviews = [r for r in rows if r["reviewed"]]
        errors = [r for r in rows if r["first"] != r["label"]]
        stats.update(
            first_correct=len(rows) - len(errors),
            reviewed=len(reviews), routed_errors=sum(r["reviewed"] for r in errors),
            fixed=sum(r["predicted"] == r["label"] for r in errors),
            regressed=sum(r["first"] == r["label"] != r["predicted"] for r in reviews),
        )
    if "modal_reference" in rows[0]:
        reference = [r for r in rows if r["modal_reference"]]
        stats.update(
            modal_reference=len(reference),
            modal_reference_correct=sum(r["predicted"] == r["label"] for r in reference),
            non_modal_correct=sum(r["predicted"] == r["label"] for r in rows if not r["modal_reference"]),
        )
    if "banner_reference" in rows[0]:
        banners = [r for r in rows if r["banner_reference"]]
        ordinary = [r for r in rows if not r["banner_reference"] and not r["modal_reference"]]
        stats.update(
            banner_reference=len(banners),
            banner_reference_correct=sum(r["label"] == r["predicted"] for r in banners),
            ordinary_reference=len(ordinary),
            ordinary_correct=sum(r["label"] == r["predicted"] for r in ordinary),
            banner_as_modal=sum(r["modal_active"] for r in banners),
        )
    if "is_banner" in rows[0]:
        stats.update(
            banner_count=sum(r["is_banner"] for r in rows),
            banner_true_positive=sum(r["banner_reference"] and r["is_banner"] for r in rows),
            trimmed_views=sum(r["review_view"] == "trim" for r in rows),
            compact_views=sum(r["review_view"] == "compact" for r in rows),
            focus_views=sum(r["review_view"] == "focus" for r in rows),
        )
    if "scan_ms" in rows[0]:
        stats.update(
            scan_total_ms=round(sum(r["scan_ms"] for r in rows), 2),
            scan_overlap_ms=round(sum(r["scan_overlap_ms"] for r in rows), 2),
            scan_unavailable=sum(r["banner_signal"] == "unavailable" for r in rows),
            signal_hits=sum(r["banner_signal"] in BANNER_SIGNALS for r in rows),
            guarded_reviews=sum(r["wait_guard"] for r in rows),
        )
    if "search_reference" in rows[0]:
        stats.update(search_metrics(rows))
    if "search_task" in rows[0]:
        tasks = Counter(r["search_task"] for r in rows if active_search(r))
        stats.update(search_query_count=tasks["query"], search_results_count=tasks["results"],
                     search_unresolved_count=tasks["unknown"])
    if "pixel_cue" in rows[0]:
        stats.update(pixel_icon_count=sum(r["pixel_icon"] for r in rows),
                     pixel_field_count=sum(r["pixel_field"] for r in rows),
                     pixel_active_count=sum(r["pixel_cue"] in PIXEL_CUES for r in rows),
                     pixel_total_ms=round(sum(r["pixel_ms"] for r in rows), 2))
    if "route_kind" in rows[0]:
        stats.update(
            promoted_count=sum(r["route_kind"] == "promote" for r in rows),
            saved_count=sum(r["route_kind"] == "save" for r in rows),
            error_brier=mean((r["error_risk"] - int(r["first"] != r["label"]))**2 for r in rows),
            error_risk_mean=mean(r["error_risk"] for r in rows),
        )
    if "retry_reason" in rows[0]:
        stats.update(
            retry_count=sum(r["retry_status"] != "skip" for r in rows),
            retry_changed=sum(r["retry_status"] == "changed" for r in rows),
            retry_fixed=sum(r["pre_retry"] != r["label"] == r["predicted"] for r in rows),
            retry_lost=sum(r["pre_retry"] == r["label"] != r["predicted"] for r in rows),
            retry_failed=sum(r["retry_status"] == "failed" for r in rows),
            retry_total_ms=round(sum(r["retry_ms"] for r in rows), 2),
            element_total_ms=round(sum(r["element_ms"] for r in rows), 2),
        )
    if "conflict_choice" in rows[0]:
        stats.update(
            adjusted_count=sum(r["box_adjusted"] for r in rows),
            conflict_count=sum(r["conflict_score"] is not None for r in rows),
            conflict_changed=sum(r["pre_conflict"] != r.get("pre_retry", r["predicted"]) for r in rows),
            conflict_fixed=sum(r["pre_conflict"] != r["label"] == r.get("pre_retry", r["predicted"]) for r in rows),
            conflict_lost=sum(r["pre_conflict"] == r["label"] != r.get("pre_retry", r["predicted"]) for r in rows),
        )
    if "region_kind" in rows[0]:
        stats.update(region_search_count=sum(r["region_kind"] == "search" for r in rows),
                     region_banner_count=sum(r["region_kind"] == "banner" for r in rows),
                     region_used_count=sum(r["region_used"] for r in rows),
                     region_focus_count=sum(r["region_used"] and r["review_view"] == "focus" for r in rows),
                     region_total_ms=round(sum(r["region_ms"] for r in rows), 2))
    if "focus_reason" in rows[0]:
        stats.update(field_count=sum(r["field_box"] is not None for r in rows),
                     result_count=sum(r["result_box"] is not None for r in rows),
                     detail_count=sum(r["focus_reason"] == "detail" for r in rows),
                     context_count=sum(r["focus_reason"] == "context" for r in rows))
    if "disputed" in rows[0]:
        conflicts = [r for r in rows if r["disputed"]]
        modals = [r for r in rows if r["modal_active"]]
        stats.update(
            modal_candidates=sum(r["modal_candidate"] for r in rows),
            modal_confirmed=len(modals),
            modal_true_positive=sum(r["modal_reference"] for r in modals),
            modal_extra_reviews=sum(r["modal_trigger"] for r in rows),
            disputed=len(conflicts),
            disputed_kept=sum(r["predicted"] == r["first"] for r in conflicts),
            disputed_correct=sum(r["predicted"] == r["label"] for r in conflicts),
            disputed_8b_correct=sum(r["reviewer"] == r["label"] for r in conflicts),
            evidence4_total_ms=round(sum(r["evidence4_ms"] or 0 for r in rows), 2),
        )
    if "high_review" in rows[0]:
        extra = [r for r in rows if r["high_review"]]
        stats.update(
            high_reviewed=len(extra),
            high_errors=sum(r["first"] != r["label"] for r in extra),
            high_fixed=sum(r["first"] != r["label"] == r["predicted"] for r in extra),
            high_regressed=sum(r["first"] == r["label"] != r["predicted"] for r in extra),
        )
    if "signal_ms" in rows[0]:
        calls = [r["signal_ms"] for r in rows if r["signal_ms"] is not None]
        stats.update(signal_count=len(calls), signal_mean_ms=mean(calls),
                     threshold_changes=sum(r["effective_threshold"] != 0.999 for r in rows))
    if "prepare_ms" in rows[0]:
        # The first row of each run carries preparation and total wall time.
        stats.update({k: sum(r[k] for r in rows if k in r) for k in BATCH})
    if "peak_rss_mib" in rows[0]:
        # Resident memory and physical footprint are overlapping measures.
        stats["peak_rss_mib"] = max(r["peak_rss_mib"] for r in rows)
        for key in ("load4", "load8", "unload"):
            stats[key + "_total_ms"] = round(sum(r[key + "_ms"] for r in rows), 2)
    if "wait_ms" in rows[0]:
        waits = sorted(r["wait_ms"] for r in reviews)
        stats.update(
            switch_total_ms=sum(r["switch_ms"] for r in rows),
            load8_count=sum(r["load8_ms"] > 0 for r in rows),
            reload4_count=sum(r["load4_ms"] > 0 for r in rows),
            wait_mean_ms=mean(waits) if waits else None, wait_max_ms=max(waits, default=None),
            wait_p90_ms=waits[math.ceil(len(waits) * 0.9) - 1] if waits else None,
            reviewed_elapsed_mean_ms=mean(r["ms"] + r["wait_ms"] for r in reviews) if reviews else None,
        )
    # Every run has its own clock, so the pooled set has no first result time.
    if not pooled and "ready_ms" in rows[0]:
        direct = [r["ready_ms"] for r in rows if not r["reviewed"]]
        ready = [r["ready_ms"] for r in reviews]
        stats.update(
            first_review_ready_ms=min(ready, default=None),
            reviewed_ready_mean_ms=mean(ready) if ready else None,
            direct_ready_mean_ms=mean(direct) if direct else None,
            all_ready_mean_ms=mean(r["ready_ms"] for r in rows),
        )
    return stats


def compact_differences(groups):
    """Compare final answers in the same direction, regardless of execution order."""
    pairs = list(zip(groups["mapped"], groups["compact"], strict=True))
    return dict(
        improved=sum(a["predicted"] != a["label"] == b["predicted"] for a, b in pairs),
        regressed=sum(a["predicted"] == a["label"] != b["predicted"] for a, b in pairs),
        changed=sum(a["predicted"] != b["predicted"] for a, b in pairs),
        first_changed=sum(a["first"] != b["first"] for a, b in pairs),
        added=sum(not a["reviewed"] and b["reviewed"] for a, b in pairs),
        skipped=sum(a["reviewed"] and not b["reviewed"] for a, b in pairs),
    )


def compact_totals(datasets):
    """Pool the two 50-screen sets. Weight wait time by actual reviewed screens."""
    return {model: summarize([r for name in COMPACT_SOURCES for r in datasets[name][model]],
                             pooled=True)
            for model in ("mapped", "compact")}


def surface_followup():
    """Reuse the frozen labels and baseline, with a separately marked post-hoc pass."""
    with (ROOT / "surface_followup.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        check(reader.fieldnames == BASE + EXTRA["surface"], "검색창 보완 실험의 열 순서 오류")
        rows = list(reader)
    check(len(rows) == 50 and all(r["model"] == "surface" for r in rows),
          "검색창 보완 실험에는 추가로 측정한 50장만 허용합니다")
    return paired("surface", read("surface")[:50] + rows)["surface"]


def pixel_control(name, groups):
    """Compare the untimed shared-OCR and OCR-disabled passes against the timed pairs."""
    check(name in PIXEL_ARCHIVES and tuple(groups) == PIXEL_METHODS, "이미지 대조 실험 이름 오류")

    def unique(items):
        obj = dict(items)
        check(len(obj) == len(items), "대조 실험에 중복 키가 있습니다")
        return obj

    data = json.loads((ROOT / f"{name}_control.json").read_text(encoding="utf-8"),
                      object_pairs_hook=unique)
    methods = [*PIXEL_METHODS, "pixel_only"]
    check(isinstance(data, dict) and set(data) == {"methods", "samples"}
          and data["methods"] == methods, "대조 실험의 방식 또는 열 오류")
    samples = data["samples"]
    check(isinstance(samples, list) and len(samples) == 50, "대조 실험 표본 수 오류")

    def active(signal):
        return SEARCH_SIGNALS[signal] == "active"

    def vector(values):
        if not (isinstance(values, list) and len(values) == len(methods)
                and all(isinstance(v, str) and v in SEARCH_SIGNALS for v in values)):
            return False
        surface, pixel, pixel_only = values
        if not active(pixel_only) and pixel_only != "unavailable":
            return False
        # Both joint passes share one OCR read. An accepted OCR panel takes
        # priority. A new panel needs an independent visual signal.
        if surface == "unavailable":
            return pixel == pixel_only
        return pixel == surface or (not active(surface) and active(pixel_only) and pixel == pixel_only)

    for i, item in enumerate(samples):
        check(isinstance(item, dict) and set(item) == {"sample", "before", "final"}
              and type(item["sample"]) is int and item["sample"] == i + 1,
              "대조 실험 표본 순서 또는 열 오류")
        opened = groups["surface"][i]["search_reference"] == "active"
        check(vector(item["final"]) and (vector(item["before"]) if opened else item["before"] is None),
              "클릭 전후 판정과 검색창 기준 불일치")

    pairs = [item for item in samples if item["before"] is not None]
    stats = {}
    for j, method in enumerate(methods):
        detected = sum(active(item["final"][j]) for item in pairs)
        stats[method] = dict(
            controls=len(pairs),
            true_positive=detected,
            false_negative=len(pairs) - detected,
            false_positive=sum(active(item["final"][j]) for item in samples) - detected,
            closed_positive=sum(active(item["before"][j]) for item in pairs),
            correct_switch=sum(not active(item["before"][j]) and active(item["final"][j])
                               for item in pairs),
        )
        if method in groups:
            stats[method]["changed_vs_timed"] = sum(
                item["final"][j] != row["search_signal"] for item, row in zip(samples, groups[method])
            )
    return stats


def detector_control(groups, records=None):
    """Compare both focus boxes, including fallbacks, against independent references."""
    if records is None:
        records = json.loads((ROOT / "detector_control.json").read_text())
    check(len(records) == len(groups["pixel"]) == len(groups["detector"]) == 50, "대조 표본 수 오류")
    stats = Counter(n=50, ocr=0, excluded_count=0)
    for method in ("pixel", "detector"):
        stats.update({method + suffix: 0 for suffix in ("_iou50", "_center")})
        for mode in ("same", "off"):
            stats.update({f"{mode}_{method}_{suffix}": 0 for suffix in ("tp", "fp")})
    for kind in ("search", "banner"):
        stats.update({kind + suffix: 0 for suffix in ("_reference_count", "_iou50_count")})

    def covers(box, ref):
        if not box:
            return False
        x, y, w, h = box
        a, b, c, d = ref
        overlap = (max(0, min(x + w, a + c) - max(x, a))
                   * max(0, min(y + h, b + d) - max(y, b)))
        return 2 * overlap >= w * h + c * d - overlap

    for i, item in enumerate(records):
        check(item["sample"] == i + 1 and type(item["read"]) is bool, "대조 표본 순번 또는 OCR 상태 오류")
        stats["ocr"] += item["read"]
        row = groups["detector"][i]
        search = row["search_reference"] == "active"
        kind = "search" if search else "banner" if row["banner_reference"] else None
        target = item["target"]
        if target is not None:
            check(kind is not None, "객체가 없는 화면에 기준 좌표가 있습니다")
            target = parse_box(json.dumps(target))
            stats[kind + "_reference_count"] += 1
            stats[kind + "_iou50_count"] += row["region_kind"] == kind and covers(row["region_box"], target)
        elif kind:
            check(not search, "검색창 기준 위치 누락")
            stats["excluded_count"] += 1
        for method in ("pixel", "detector"):
            for mode in ("same", "off"):
                key = f"{mode}_{method}"
                check(type(item[key]) is bool, "검색창 대조 신호 오류")
                stats[key + ("_tp" if search else "_fp")] += item[key]
            if search:
                x, y = item["center"]
                check(all(type(n) in (int, float) and 0 <= n <= 1 for n in (x, y)), "입력란 중심 좌표 오류")
                crop = item[method + "_crop"]
                timed = groups[method][i]
                focused = active_search(timed) and timed["review_view"] == "focus"
                check((crop is not None) == focused, "실제 검색창 확대 여부와 불일치")
                if focused:
                    a, b, w, h = parse_box(json.dumps(crop))
                    if timed.get("region_used"):
                        check(crop == timed["region_box"], "채택한 확대 영역의 좌표가 다릅니다")
                    stats[method + "_center"] += a <= x <= a + w and b <= y <= b + h
                    stats[method + "_iou50"] += covers(crop, target)
    return dict(stats)


def box_match(candidate, reference):
    """Intersection over union. Both boxes are normalized xywh."""
    if not candidate or not reference:
        return False
    a, b, w, h = candidate
    x, y, u, v = reference
    common = (max(0, min(a + w, x + u) - max(a, x))
              * max(0, min(b + h, y + v) - max(b, y)))
    return 3 * common >= w * h + u * v


def contains_center(candidate, reference):
    if not candidate or not reference:
        return False
    a, b, w, h = candidate
    x, y, u, v = reference
    return a <= x + u / 2 <= a + w and b <= y + v / 2 <= b + h


def spatial_control(groups, records=None):
    """Score the objects even when 8B did not need a larger input."""
    if records is None:
        records = json.loads((ROOT / "spatial_control.json").read_text())
    check(len(records) == len(groups["detector"]) == len(groups["spatial"]) == 50,
          "영역 관계 검증 표본 수 오류")
    stats = Counter()
    for i, item in enumerate(records):
        check(item["sample"] == i + 1 and type(item["read"]) is bool,
              "영역 검증 표본 번호 또는 문자 인식 상태 오류")
        stats["ocr"] += item["read"]
        row = groups["spatial"][i]
        search = row["search_reference"] == "active"
        has_items = search and row["label"] == "목록"
        field, results, target = (item[k] for k in ("field", "result", "target"))
        check((target is not None) == (search or row["banner_reference"]) and
              (field is not None) == search and (results is not None) == has_items,
              "영역 기준과 작업 정답 불일치")
        for box in (field, results, target):
            if box is not None:
                parse_box(json.dumps(box))
        stats["search_reference"] += search
        stats["result_reference"] += has_items
        stats["field_iou50"] += box_match(row["field_box"], field)
        stats["field_center"] += contains_center(row["field_box"], field)
        stats["result_iou50"] += box_match(row["result_box"], results)
        stats["result_center"] += contains_center(row["result_box"], results)
        stats["result_hits"] += has_items and bool(row["result_box"])
        stats["result_fp"] += not has_items and bool(row["result_box"])
        for name in ("detector", "spatial"):
            measured = groups[name][i]
            panel = item[name + "_panel"]
            check((panel is not None) == active_search(measured), "실제 열린 검색창 판정과 위치 불일치")
            if panel is not None:
                parse_box(json.dumps(panel))
                if measured["region_used"]:
                    check(panel == measured["region_box"], "채택한 검색창과 확대 후보의 좌표 불일치")
            stats[name + "_panel_iou50"] += search and box_match(panel, target)
            stats[name + "_panel_center"] += contains_center(panel, field)
            stats[name + "_banner_iou50"] += (measured["region_kind"] == "banner"
                                               and measured["banner_reference"]
                                               and box_match(measured["region_box"], target))
            for mode in ("same", "off"):
                key = mode + "_" + name
                check(type(item[key]) is bool and type(item[key + "_items"]) is bool,
                      "대조 실험 결과 오류")
                stats[key + "_tp"] += search and item[key]
                stats[key + "_fp"] += not search and item[key]
                stats[key + "_items_tp"] += has_items and item[key + "_items"]
                stats[key + "_items_fp"] += not has_items and item[key + "_items"]
    return dict(stats)


def refined_control(groups, records=None, *, name="refined"):
    """Separate detected state, selected proposal and correction of the same box."""
    check(name in ("refined", "semantic", "utility"), "영역 보정 실험 오류")
    methods = MODELS[name]
    if records is None:
        records = json.loads((ROOT / f"{name}_control.json").read_text())
    check(len(records) == len(groups[methods[0]]) == len(groups[name]) == 50,
          "영역 보정 검증 표본 수 오류")
    stats = Counter()
    for i, item in enumerate(records):
        check(item["sample"] == i + 1 and type(item["read"]) is bool,
              "영역 검증 순서 또는 문자 인식 여부 오류")
        stats["ocr"] += item["read"]
        row = groups[name][i]
        search = row["search_reference"] == "active"
        banner = row["banner_reference"]
        results = search and row["label"] == "목록"
        expected = "search" if search else "banner" if banner else "none"
        check((item["target"] is not None) == (search or banner) and
              (item["field"] is not None) == search and
              (item["result"] is not None) == results, "영역 기준과 작업 정답 불일치")
        refs = {"search": item["target"] if search else None,
                "banner": item["target"] if banner else None,
                "field": item["field"], "result": item["result"]}
        for kind, ref in refs.items():
            if ref is not None:
                parse_box(json.dumps(ref))
            stats[kind + "_reference"] += bool(ref)
            if kind in ("field", "result"):
                raw = item["pre_" + kind]
                check(bool(raw) == bool(row[kind + "_box"]), "보정 전 입력·결과 위치 누락")
                if raw is not None:
                    parse_box(json.dumps(raw))
            else:
                raw = row["pre_box"] if row["region_kind"] == kind else None
            stats["anchor_" + kind + "_iou50"] += box_match(raw, ref)
            for model in methods:
                r = groups[model][i]
                box = (r[kind + "_box"] if kind in ("field", "result")
                       else r["region_box"] if r["region_kind"] == kind else None)
                stats[model + "_" + kind + "_iou50"] += box_match(box, ref)
                stats[model + "_" + kind + "_center"] += contains_center(box, ref)
                stats[model + "_" + kind + "_fp"] += ref is None and bool(box)
        for model in methods:
            r = groups[model][i]
            panel = item[model + "_panel"]
            check((panel is not None) == active_search(r), "검색창 판정과 위치 불일치")
            if panel is not None:
                parse_box(json.dumps(panel))
                if r["region_used"]:
                    check(panel == r["region_box"], "검색창 채택 영역 불일치")
            stats[model + "_panel_iou50"] += expected == "search" and box_match(panel, item["target"])
            stats[model + "_panel_center"] += contains_center(panel, item["field"])
            for mode in ("same", "off"):
                key = mode + "_" + model
                check(type(item[key]) is bool and type(item[key + "_items"]) is bool, "대조 신호 오류")
                stats[key + "_tp"] += search and item[key]
                stats[key + "_fp"] += not search and item[key]
                stats[key + "_items_tp"] += results and item[key + "_items"]
                stats[key + "_items_fp"] += not results and item[key + "_items"]
    return dict(stats)


def semantic_control(groups, records=None):
    return refined_control(groups, records, name="semantic")


def utility_control(groups, records=None):
    return refined_control(groups, records, name="utility")


def load_datasets():
    # The new policy is available before the first independent run is published.
    # A partial archive must still fail instead of hiding incomplete data.
    pending = not (ROOT / "utility.csv").exists() and not (ROOT / "utility_control.json").exists()
    datasets = {name: paired(name, read(name)) for name in MODELS
                if name != "utility" or not pending}
    check_repeat(*(datasets[name] for name in LOAD_RUNS))
    return datasets


def calculate(datasets=None):
    if datasets is None:
        datasets = load_datasets()
    return {name: {m: summarize(rows) for m, rows in groups.items()}
            for name, groups in datasets.items()}


def main():
    datasets = load_datasets()
    results = calculate(datasets)
    for name, group in results.items():
        print(f"\n{name} · 정답, 일치율, Macro F1, 평균/중앙값/P90(초), 최대 물리 점유량(GiB)")
        for model, r in group.items():
            print(f"{model:10} {r['correct']}/50  {r['accuracy']:.0f}%  {r['macro_f1']:.1f}%  "
                  f"{r['mean_ms']/1000:.2f} / {r['median_ms']/1000:.2f} / {r['p90_ms']/1000:.2f}  "
                  f"{r['peak_mib']/1024:.2f}")
            if "peak_rss_mib" in r:
                print(f"  최대 RSS {r['peak_rss_mib']/1024:.2f} GiB (물리 점유량과 별도)"
                      f" · 4B 재시작 {r['load4_total_ms']/1000:.2f}초"
                      f" · 8B 시작 {r['load8_total_ms']/1000:.2f}초"
                      f" · 종료 {r['unload_total_ms']/1000:.2f}초")
            if "reviewed" in r:
                print("  첫 정답 {first_correct}장 · 재검토 {reviewed}장 중 첫 오답 {routed_errors}장"
                      " · 오답→정답 {fixed}장 · 정답→오답 {regressed}장".format(**r))
            if "high_reviewed" in r:
                print("  높은 점수 추가 재검토 {high_reviewed}장 · 첫 오답 {high_errors}장"
                      " · 오답→정답 {high_fixed}장 · 정답→오답 {high_regressed}장".format(**r))
            if "modal_reference" in r:
                print("  활성 창 작업 정답 {modal_reference_correct}/{modal_reference}장"
                      " · 일반 화면 정답 {non_modal_correct}장".format(**r))
            if "banner_reference" in r:
                print("  배너가 있는 화면 {banner_reference_correct}/{banner_reference}장 · "
                      "배너를 모달로 오인 {banner_as_modal}장 · "
                      "그 외 {ordinary_correct}/{ordinary_reference}장".format(**r))
            if "scan_total_ms" in r:
                print("  OCR 배너 단서 {signal_hits}장 · 판독 불가 {scan_unavailable}장 · "
                      "문자·화면 분석 합계 {scan_total_ms:.2f}ms 중 4B와 동시 처리 {scan_overlap_ms:.2f}ms"
                      " · 조기 재검토 {guarded_reviews}장".format(**r))
            if "pixel_active_count" in r:
                print("  이미지에 열린 검색창 단서 {pixel_active_count}장 · 돋보기 {pixel_icon_count}장"
                      " · 입력 영역 후보 {pixel_field_count}장 · 이미지 탐지 합계 {pixel_total_ms:.2f}ms"
                      " (문자·화면 분석 시간에 포함)".format(**r))
            if "region_used_count" in r:
                print("  학습형 영역 탐지 · 검색창 후보 {region_search_count}장"
                      " · 배너 후보 {region_banner_count}장 · 후보 채택 {region_used_count}장 · 확대 재검토 {region_focus_count}장"
                      " · 탐지 합계 {region_total_ms:.2f}ms (문자·화면 분석 시간에 포함)".format(**r))
            if "detail_count" in r:
                print("  영역 관계·선택 확대 · 입력란 위치 {field_count}장 · 결과 위치 {result_count}장"
                      " · 확대 재검토 {detail_count}장 · 원본 축소 재검토 {context_count}장".format(**r))
            if "search_active_reference" in r:
                print("  활성 검색창 탐지 {search_true_positive}/{search_active_reference}장"
                      " · 누락 {search_false_negative}장 · 오탐 {search_false_positive}장"
                      " (일반 입력란 {search_inline_false_positive}장, 입력란 없음 {search_absent_false_positive}장)"
                      .format(**r))
                print("  대표 유형 정답 · 활성 검색창 {search_active_correct}/{search_active_reference}장"
                      " · 일반 입력란 {search_inline_correct}/{search_inline_reference}장"
                      " · 입력란 없음 {search_absent_correct}/{search_absent_reference}장".format(**r))
            if "joint_combined_correct" in r:
                print("  검색창과 작업 모두 정답 {joint_combined_correct}/{joint_combined_reference}장"
                      " · 검색어 입력 {joint_query_correct}/{joint_query_reference}장"
                      " · 항목 탐색 {joint_results_correct}/{joint_results_reference}장".format(**r))
            if "search_query_count" in r:
                print("  열린 검색창으로 판단한 화면 중 검색어 입력 {search_query_count}장"
                      " · 결과 탐색 {search_results_count}장 · 작업 미확인 {search_unresolved_count}장"
                      .format(**r))
            if "disputed" in r:
                print("  활성 창 탐지 {modal_true_positive}/{modal_reference}장"
                      " · 4B·8B 불일치 {disputed}장 중 최종 정답 {disputed_correct}장".format(**r))
            if "signal_count" in r:
                print("  보조 판정 {signal_count}장 · 기준 변경 {threshold_changes}장"
                      " · 평균 {signal_mean_ms:.2f}ms".format(**r))
            if "batch_wall_ms" in r:
                print(f"  초기 준비 포함 전체 {r['batch_wall_ms']/1000:.2f}초")
            if "load8_count" in r:
                print(f"  8B 시작 {r['load8_count']}회 · 4B 재시작 {r['reload4_count']}회"
                      f" · 교체 합계 {r['switch_total_ms']/1000:.2f}초")
            if r.get("wait_max_ms"):
                print(f"  재검토 대기 평균 {r['wait_mean_ms']/1000:.2f}초"
                      f" · P90 {r['wait_p90_ms']/1000:.2f}초"
                      f" · 최대 {r['wait_max_ms']/1000:.2f}초")
            if r.get("reviewed_ready_mean_ms") is not None:
                print(f"  재검토 처리와 대기 평균 {r['reviewed_elapsed_mean_ms']/1000:.2f}초"
                      f" · 실행 시작부터 재검토 결과까지 평균 {r['reviewed_ready_mean_ms']/1000:.2f}초")
                print(f"  실행 시작부터 첫 재검토 결과까지 {r['first_review_ready_ms']/1000:.2f}초"
                      f" · 전체 화면의 결과 시점 평균 {r['all_ready_mean_ms']/1000:.2f}초")
        if name in ("refined", "semantic", "utility"):
            control = refined_control(datasets[name], name=name)
            pairs = []
            for kind, title in (("panel", "검색창"), ("banner", "배너 후보"), ("result", "결과 목록")):
                counts = (control[f"{model}_{kind}_iou50"] for model in MODELS[name])
                pairs.append(title + " " + " → ".join(f"{n}장" for n in counts))
            print("  위치 IoU 0.5 이상 · " + " · ".join(pairs))
            print("  좌표 보정 {adjusted_count}장 · 충돌 {conflict_count}장 중 {conflict_changed}장 변경"
                  " · 오답→정답 {conflict_fixed}장 · 정답→오답 {conflict_lost}장".format(**group[name]))
        if name == "utility":
            print("  오류 예측 Brier {error_brier:.4f} · 고점수 재검토 추가 {promoted_count}장"
                  " · 비용을 고려해 생략 {saved_count}장".format(**group[name]))
        if name in ("semantic", "utility"):
            print("  요소 분석 합계 {element_total_ms:.2f}ms · 재추론 {retry_count}장 중 {retry_changed}장 변경"
                  " · 오답→정답 {retry_fixed}장 · 정답→오답 {retry_lost}장 · 실패 {retry_failed}장"
                  " · 재추론 합계 {retry_total_ms:.2f}ms (8B 재검토에 포함)".format(**group[name]))
        if name == "spatial":
            control = spatial_control(datasets[name])
            print("  검색창 IoU 0.5 이상 {detector_panel_iou50}장 → {spatial_panel_iou50}장"
                  " · 배너 후보 {detector_banner_iou50}장 → {spatial_banner_iou50}장".format(**control))
            print("  입력란 중심 포함 {field_center}/{search_reference}장"
                  " · 결과 목록 IoU 0.5 이상 {result_iou50}/{result_reference}장".format(**control))
            print("  검색창 탐지 · 고정된 4B와 같은 OCR 사용 {same_detector_tp}장 → {same_spatial_tp}장"
                  " · OCR 제외 {off_detector_tp}장 → {off_spatial_tp}장".format(**control))
        if name == "detector":
            control = detector_control(datasets[name])
            print("  검색창 확대 영역과 입력란 중심 일치 {pixel_center}장 → {detector_center}장"
                  " · 검색창 IoU 0.5 이상 {pixel_iou50}장 → {detector_iou50}장".format(**control))
            print("  검색창 탐지 · 고정된 4B와 같은 OCR 사용 {same_pixel_tp}장 → {same_detector_tp}장"
                  " · OCR 제외 {off_pixel_tp}장 → {off_detector_tp}장".format(**control))
        if name in PIXEL_ARCHIVES:
            print("  검색창 대조 실험 · 처리 시간에서 제외 · surface와 pixel은 OCR 공유 · pixel_only는 OCR 제외")
            for method, stats in pixel_control(name, datasets[name]).items():
                diff = (f" · 본 실험과 단서 차이 {stats['changed_vs_timed']}장"
                        if "changed_vs_timed" in stats else "")
                print(f"  {method} · 클릭 전후 모두 정답 {stats['correct_switch']}/{stats['controls']}쌍"
                      f" · 클릭 전 오탐 {stats['closed_positive']}장"
                      f" · 최종 화면 누락 {stats['false_negative']}장"
                      f" · 최종 화면 오탐 {stats['false_positive']}장{diff}")
    followup = summarize(surface_followup())
    print("\n검색창 경계 보완 후 같은 50장 재실행 · 사후 검증")
    print(f"  정답 {followup['correct']}/50 · 검색창 {followup['search_true_positive']}/{followup['search_active_reference']}"
          f" · 검색창과 작업 모두 정답 {followup['joint_combined_correct']}/{followup['joint_combined_reference']}"
          f" · 배너 {followup['banner_true_positive']}/{followup['banner_reference']}")
    print(f"  화면당 {followup['mean_ms']/1000:.2f}초 · 재검토 대기 평균 {followup['wait_mean_ms']/1000:.2f}초"
          f" · 전체 {followup['batch_wall_ms']/1000:.2f}초 · 최대 RSS {followup['peak_rss_mib']:.2f} MiB"
          f" · 최대 물리 점유량 {followup['peak_mib']:.2f} MiB")
    lazy = results["lazy"]
    reduction = 1 - lazy["queued"]["peak_mib"] / lazy["cascade"]["peak_mib"]
    print(f"\nlazy · 동시 로드 대비 일괄 재검토 최대 메모리 감소 {reduction:.1%}")
    group = results["windowed"]
    queued, short = group["queued"], group["windowed"]
    saved = 1 - short["wait_mean_ms"] / queued["wait_mean_ms"]
    extra = (short["batch_wall_ms"] - queued["batch_wall_ms"]) / 1000
    print(f"windowed · 전체 일괄 대비 짧은 묶음의 평균 대기 감소 {saved:.1%}"
          f" · 전체 처리 시간 증가 {extra:.2f}초")
    for name in LOAD_RUNS:
        delta = loader_differences(datasets[name])
        print(name + " · 재검토 대상 차이 {reviewed}장 · 공통 재검토 {shared_reviews}장 중"
              " 묶음 종료 순번 차이 {different_batches}장 · 최종 판정 차이 {predicted}장".format(**delta))
    print("\n같은 화면 50장 · 두 회차의 산술평균과 두 회차 중 최대 메모리")
    for model, r in loader_average(results).items():
        peaks = loader_peaks(results, model)
        print(f"{model:10} 일치율 {r['accuracy']:.1f}% · 화면당 {r['mean_ms']/1000:.2f}초"
              f" · 중앙값 {r['median_ms']/1000:.2f}초 · P90 {r['p90_ms']/1000:.2f}초 · 전체 {r['batch_wall_ms']/1000:.2f}초"
              f" · 최대 물리 점유량 {peaks['peak_mib']/1024:.2f} GiB"
              f" · 최대 RSS {peaks['peak_rss_mib']/1024:.2f} GiB")
        print(f"  교체 합계 {r['switch_total_ms']/1000:.2f}초"
              f" · 4B 재시작 {r['load4_total_ms']/1000:.2f}초"
              f" · 8B 시작 {r['load8_total_ms']/1000:.2f}초"
              f" · 종료 {r['unload_total_ms']/1000:.2f}초")
        if "wait_mean_ms" in r:
            print(f"  재검토 대기 {r['wait_mean_ms']/1000:.2f}초"
                  f" · 재검토 처리와 대기 {r['reviewed_elapsed_mean_ms']/1000:.2f}초"
                  f" · 결과 시점 평균 {r['all_ready_mean_ms']/1000:.2f}초")

    print("\n4B 입력 축소 · 기존 두 표본의 화면 100장 · mapped → compact 최종 판정 비교")
    paired_total = Counter()
    for name in COMPACT_SOURCES:
        delta = compact_differences(datasets[name])
        paired_total.update(delta)
        print(name + " · 첫 판정 변경 {first_changed}장 · 재검토 추가 {added}장 · 제외 {skipped}장"
              " · 최종 판정 변경 {changed}장 중 오답→정답 {improved}장 · 정답→오답 {regressed}장".format(**delta))
    print("합계 · 오답→정답 {improved}장 · 정답→오답 {regressed}장".format(**paired_total))
    for model, r in compact_totals(datasets).items():
        print(f"{model:10} 정답 {r['correct']}/100 · 화면당 {r['mean_ms']/1000:.2f}초"
              f" · 두 실험 합계 {r['batch_wall_ms']/1000:.2f}초 · 재검토 {r['reviewed']}장"
              f" · 최대 물리 점유량 {r['peak_mib']/1024:.2f} GiB · 최대 RSS {r['peak_rss_mib']/1024:.2f} GiB")
        if r["reviewed"]:
            print(f"  재검토 대기 평균 {r['wait_mean_ms']/1000:.2f}초")


if __name__ == "__main__":
    main()

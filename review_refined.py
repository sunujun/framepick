"""Mined and regressed detections plus an independently trained arbitration step."""

import hashlib
import time
from pathlib import Path

import conflict_ranker
import refined_detector as detector
import review_banner as banner
import review_pixel as pixel
import review_spatial as prior

FIELDS = (
    "conflict_choice",
    "conflict_score",
    "pre_conflict",
    "box_adjusted",
    "pre_box",
)
review = prior.review


def sha(module):
    return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()


def settings():
    model, weights = detector.load()
    ranker, signature = conflict_ranker.load()
    return {
        **prior.settings(),
        "policy": "qwen-refined-regions-v1",
        "trigger": "mined region proposals with box regression, selective zoom, then candidate ranking",
        "region_weights_sha256": weights,
        "region_detector_sha256": sha(detector),
        "region_policy_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "spatial_policy_sha256": sha(prior),
        "spatial_proposals_sha256": sha(prior.spatial),
        "conflict_sha256": signature,
        "conflict_code_sha256": sha(conflict_ranker),
        "conflict_margin": ranker["margin"],
        **{
            "region_" + k + "_" + t: model["heads"][k][t]
            for k in ("field", "search", "result", "banner")
            for t in ("threshold", "strict")
        },
    }


def prepare(raw, prediction, observation):
    pixels, regions, found, ms, audit = observation
    first = prior.prepare(
        raw, prediction, (pixels, regions, found, ms), heads=detector.load()[0]["heads"]
    )
    kind = first["region_kind"]
    original = audit.get(kind)
    first["pre_box"] = (
        list(map(float, original)) if original is not None else first["region_box"]
    )
    first["box_adjusted"] = first["pre_box"] != first["region_box"]
    return first


def primary(raw, query, observe=lambda pid: None, *, ocr=True):
    def reader(data, watch):
        pixels = pixel.visual(data)
        start = time.perf_counter()
        audit = {}
        found = detector.detect(pixels[0], audit=audit)
        ms = round((time.perf_counter() - start) * 1000, 2)
        regions = banner.scan(data, watch, extract=lambda items: items) if ocr else None
        return pixels, regions if isinstance(regions, list) else None, found, ms, audit

    return banner.primary(raw, query, observe, reader=reader, prepare_result=prepare)


def _suffix(choice, label):
    source = {
        "first": "4B",
        "review": "8B",
        "background": "배경 작업",
        "foreground": "전면 작업",
    }
    if choice not in source:
        return ""
    return f" 판정 조정 모델이 {source[choice]}의 근거를 우선해 최종 유형을 ‘{label}’로 바꿨습니다."


def finish(first, review):
    row = prior.finish(first, review)
    label, choice, score = conflict_ranker.choose(row)
    row.update(
        pre_conflict=row["predicted"],
        conflict_choice=choice,
        conflict_score=score,
        predicted=label,
        box_adjusted=first["box_adjusted"],
        pre_box=first["pre_box"],
    )
    row["decision"] += _suffix(choice, label)
    return row


def validate(row, classes):
    err = ValueError("영역 보정 또는 판정 조정 기록을 확인하세요.")
    if any(k not in row for k in FIELDS):
        raise err
    box = row["pre_box"]
    if (
        (box is None) != (row["region_box"] is None)
        or (box is not None and not prior.valid_box(box))
        or row["box_adjusted"] is not (box != row["region_box"])
    ):
        raise err
    base = {**row, "predicted": row["pre_conflict"]}
    chosen = conflict_ranker.choose(base)
    if (
        chosen != (row["predicted"], row["conflict_choice"], row["conflict_score"])
        or type(row["conflict_score"]) is bool
    ):
        raise err
    suffix = _suffix(row["conflict_choice"], row["predicted"])
    if not row["decision"].endswith(suffix):
        raise err
    base["decision"] = row["decision"].removesuffix(suffix)
    return prior.validate(base, classes)

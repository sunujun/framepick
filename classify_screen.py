"""Classify unlabeled screenshots without retaining images or running two models together."""

import argparse
import hashlib
import io
import json
import os
import sys
import time

import semantic_cache
import review_transition
from pathlib import Path

import compare_inference
import compare_jobs
import compare_lazy
import compare_run
import compare_signals
import compare_store
import vl_engine
from compare_models import (
    BANNER, SEARCH, SURFACE, PIXEL, DETECTOR, SPATIAL, REFINED, SEMANTIC, UTILITY, FOCUS, ORIGIN, LAYERS, PURPOSE, STRUCTURE, JOINT, TRANSITION, MOTION, LOCALITY, CONTEST, VETO, STABLE, RESULTS, RESULT_INTERNAL, CALIBRATED, CASCADE, COMPACT, EVIDENCE, FUSED, LAZY, MAPPED, MAPPED_LOADERS, PAIR, QUEUED, SHORT_BATCH, WINDOWED,
)


def ready():
    return any(m["id"] == CASCADE and m["ready"] for m in compare_jobs.installed())


def signals_ready():
    return compare_signals.installed()


def from_library(data, raw, *, previous=None, enhanced=False, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False, refresh=False):
    return classify(
        data, lambda: compare_store.encode(io.BytesIO(raw)), previous=compare_store.encode(io.BytesIO(previous)) if previous else None, enhanced=enhanced, calibrated=calibrated, evidence=evidence, fused=fused, banner=banner, search=search, surface=surface, pixel=pixel, detector=detector, spatial=spatial, refined=refined, semantic=semantic, utility=utility, focus=focus, origin=origin, layers=layers, purpose=purpose, structure=structure, joint=joint, transition=transition, motion=motion, locality=locality, contest=contest, veto=veto, stable=stable, results=results, refresh=refresh
    )


def classify(data, load, *, previous=None, enhanced=False, standard_load=False, compact=False, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False, refresh=False):
    if sum((semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results)) > 1 or (semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results) and any((enhanced, standard_load, compact, calibrated, evidence, fused, banner, search, surface, pixel, detector, spatial, refined)):
        raise ValueError("한 번에 한 가지 재검토 방식만 선택하세요.")
    if previous is not None and not (transition or motion or locality or contest or veto or stable or results):
        raise ValueError("이전 이미지는 판정 유지·화면 변화, 변화 기반 판정 유지, 검색 영역·화면 변화, 다중 후보·입력란 변화, 후보별 제외·검색 결과 구분, 검색·배너 경합과 유형 보호, 검색 결과 구분·목록 교정에서만 사용할 수 있습니다.")
    start = time.perf_counter()
    if semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results:
        raw = load()
        signature = semantic_cache.identity(RESULTS if results else STABLE if stable else VETO if veto else CONTEST if contest else LOCALITY if locality else MOTION if motion else TRANSITION if transition else JOINT if joint else STRUCTURE if structure else PURPOSE if purpose else LAYERS if layers else ORIGIN if origin else FOCUS if focus else UTILITY if utility else SEMANTIC)
        digest = hashlib.sha256(raw).hexdigest()
        if previous is not None:
            digest=review_transition.cache_key(digest,hashlib.sha256(previous).hexdigest())
        hit = None if refresh else semantic_cache.get(data, signature, digest, start)
        if hit is not None:
            return hit
        lookup = semantic_cache.elapsed(start)
    with compare_run.exclusive(data), vl_engine.reserve_for_comparison(data):
        if enhanced and not signals_ready():
            raise ValueError("화면 분류기와 SigLIP 학습 파일을 확인하세요.")
        result = compare_inference.on_demand(
            raw if semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results else load(),
            compare_run.verify,
            **({"previous":previous} if previous is not None else {}),
            enhanced=enhanced,
            mapped=not standard_load,
            compact=compact,
            calibrated=calibrated, evidence=evidence, fused=fused, banner=banner, search=search, surface=surface, pixel=pixel, detector=detector, spatial=spatial, refined=refined, semantic=semantic, utility=utility, focus=focus, origin=origin, layers=layers, purpose=purpose, structure=structure, joint=joint, transition=transition, motion=motion, locality=locality, contest=contest, veto=veto, stable=stable, results=results,
        )
        if semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results:
            semantic_cache.put(data, signature, digest, result)
            result.update(cache_hit=False, cache_ms=lookup)
        if results:
            for field in RESULT_INTERNAL:
                result.pop(field, None)
        return result


def classify_many(
    data, paths, *, immediate=False, full_batch=False, standard_load=False, compact=False, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False, refresh=False
):
    """Process one image at a time. A queued review must see exactly the same bytes."""
    if not 1 <= len(paths) <= compare_store.MAX_SAMPLES:
        raise ValueError(
            f"한 번에 1~{compare_store.MAX_SAMPLES}장의 이미지를 지정하세요."
        )
    if sum((immediate, full_batch, standard_load, compact, calibrated, evidence, fused, banner, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results)) > 1:
        raise ValueError("한 번에 한 가지 재검토 방식만 선택하세요.")
    if immediate:
        mode = LAZY
    elif full_batch:
        mode = QUEUED
    elif compact:
        mode = COMPACT
    elif calibrated:
        mode = CALIBRATED
    elif evidence:
        mode = EVIDENCE
    elif results:
        mode = RESULTS
    elif stable:
        mode = STABLE
    elif veto:
        mode = VETO
    elif contest:
        mode = CONTEST
    elif locality:
        mode = LOCALITY
    elif motion:
        mode = MOTION
    elif transition:
        mode = TRANSITION
    elif joint:
        mode = JOINT
    elif structure:
        mode = STRUCTURE
    elif purpose:
        mode = PURPOSE
    elif layers:
        mode = LAYERS
    elif origin:
        mode = ORIGIN
    elif focus:
        mode = FOCUS
    elif utility:
        mode = UTILITY
    elif semantic:
        mode = SEMANTIC
    elif refined:
        mode = REFINED
    elif spatial:
        mode = SPATIAL
    elif detector:
        mode = DETECTOR
    elif pixel:
        mode = PIXEL
    elif surface:
        mode = SURFACE
    elif search:
        mode = SEARCH
    elif banner:
        mode = BANNER
    elif fused:
        mode = FUSED
    else:
        mode = WINDOWED if standard_load else MAPPED
    digests = {}

    def read(index):
        raw = compare_store.normalize(paths[index])
        digest = hashlib.sha256(raw).digest()
        if digests.setdefault(index, digest) != digest:
            raise ValueError(f"{index + 1}번째 이미지가 재검토 전에 변경됐습니다.")
        return raw

    pending = list(range(len(paths)))
    if semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results:
        signature = semantic_cache.identity(RESULTS if results else STABLE if stable else VETO if veto else CONTEST if contest else LOCALITY if locality else MOTION if motion else TRANSITION if transition else JOINT if joint else STRUCTURE if structure else PURPOSE if purpose else LAYERS if layers else ORIGIN if origin else FOCUS if focus else UTILITY if utility else SEMANTIC)
        pending, aliases, lookups = [], {}, {}
        for i in range(len(paths)):
            start = time.perf_counter()
            read(i)
            key = digests[i].hex()
            hit = None if refresh else semantic_cache.get(data, signature, key, start)
            if hit is not None:
                yield {"input": i + 1, "mode": mode, **hit}
            elif key in aliases:
                aliases[key].append(i)
            else:
                pending.append(i)
                aliases[key] = []
                lookups[i] = semantic_cache.elapsed(start)
        if not pending:
            return
    with compare_run.exclusive(data), vl_engine.reserve_for_comparison(data):
        compare_run.verify(PAIR)
        # Interactive runs have no reason to classify a blank image first.
        # Benchmarks keep the original warmup for matching timing conditions.
        with compare_lazy.session(
            mapped=mode in MAPPED_LOADERS, compact=mode == COMPACT,
            calibrated=mode == CALIBRATED, evidence=mode == EVIDENCE, fused=mode == FUSED, banner=mode == BANNER, search=mode == SEARCH, surface=mode == SURFACE, pixel=mode == PIXEL, detector=mode == DETECTOR, spatial=mode == SPATIAL, refined=mode == REFINED, semantic=mode == SEMANTIC, utility=mode == UTILITY, focus=mode == FOCUS, origin=mode == ORIGIN, layers=mode == LAYERS, purpose=mode == PURPOSE, structure=mode == STRUCTURE, joint=mode == JOINT, transition=mode == TRANSITION, motion=mode == MOTION, locality=mode == LOCALITY, contest=mode == CONTEST, veto=mode == VETO, stable=mode == STABLE, results=mode == RESULTS, warmup=False
        ) as engine:
            for index, result in engine.evaluate(
                lambda i: read(pending[i]), len(pending), queued=not immediate, windowed=mode in SHORT_BATCH
            ):
                index = pending[index]
                if results:
                    for field in RESULT_INTERNAL:
                        result.pop(field, None)
                if semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results:
                    digest = digests[index].hex()
                    semantic_cache.put(data, signature, digest, result)
                    result.update(cache_hit=False, cache_ms=lookups[index])
                    for other in aliases[digest]:
                        read(other)
                        yield {"input": other+1, "mode": mode, **result, "deduplicated": True}
                yield {
                    "input": index + 1,
                    "mode": mode,
                    **result,
                }


def main():
    parser = argparse.ArgumentParser(
        prog="./framepick classify",
        description="4B로 분류하고 필요한 화면만 8B로 다시 봅니다. 여러 장은 짧게 모은 뒤 빠른 교체로 처리합니다.",
    )
    parser.add_argument("image", type=Path, nargs="+", help="PNG, JPG 또는 WebP 이미지")
    schedule = parser.add_mutually_exclusive_group()
    schedule.add_argument(
        "--results", action="store_true", help="실제 검색 결과와 추천 검색어를 구분하고 목록 판정을 교정"
    )
    schedule.add_argument(
        "--stable", action="store_true", help="검색·배너 경합, 기존 유형 보호와 화면별 OCR 재시도 결과를 확인"
    )
    schedule.add_argument(
        "--veto", action="store_true", help="후보별 제외 근거와 검색 결과 목록 점수를 확인"
    )
    schedule.add_argument(
        "--contest", action="store_true", help="조작 전후 입력란의 변화와 네 가지 상태 후보의 점수를 비교"
    )
    schedule.add_argument(
        "--locality", action="store_true", help="조작 전후 검색 영역 안팎의 변화와 전체 화면 단서를 결합"
    )
    schedule.add_argument(
        "--motion", action="store_true", help="조작 전후 상태와 현재 화면의 단서로 기존 판정을 유지할지 결정"
    )
    schedule.add_argument(
        "--transition", action="store_true", help="이전 판정 유지 여부와 검색창을 열기 전후의 변화를 함께 학습한 방식"
    )
    schedule.add_argument(
        "--joint", action="store_true", help="검색창과 배너의 관계로 활성 상태를 다시 확인하고 작업 후보를 비교"
    )
    schedule.add_argument(
        "--structure", action="store_true", help="모달 경계와 반복 요소를 찾고 8B의 작업 근거로 최종 판정"
    )
    schedule.add_argument(
        "--purpose", action="store_true", help="활성 상태 점수로 8B 재검토 대상을 보완하고 모달 작업을 분류"
    )
    schedule.add_argument(
        "--layers", action="store_true", help="활성 상태 분류와 배너 전용 객체 탐지로 전면 작업과 배경 구분"
    )
    schedule.add_argument(
        "--origin", action="store_true", help="검색 결과 소속과 첫 답 보호, 추가 질문의 실제 효과를 학습한 정책"
    )
    schedule.add_argument(
        "--focus", action="store_true", help="차단 창 내부를 확인하고 추가 질문의 기대 효과와 시간을 반영"
    )
    schedule.add_argument(
        "--utility", action="store_true", help="4B 오류 위험과 단위 시간당 기대 이득으로 재검토 선택"
    )
    schedule.add_argument(
        "--semantic", action="store_true", help="요소 의미와 후보 부족을 확인하고 필요 시 8B에 다시 질문"
    )
    schedule.add_argument(
        "--refined", action="store_true", help="오탐 후보 재학습, 경계 보정과 판정 조정"
    )
    schedule.add_argument(
        "--spatial", action="store_true", help="입력란과 검색 결과의 관계를 분석하고 작은 영역만 선택 확대"
    )
    schedule.add_argument(
        "--detector", action="store_true", help="학습형 영역 탐지로 검색창·배너를 찾아 8B 원본과 함께 재검토"
    )
    schedule.add_argument(
        "--pixel", action="store_true", help="돋보기·입력 영역을 이미지에서 찾아 검색 작업 판정"
    )
    schedule.add_argument(
        "--surface", action="store_true", help="열린 검색창과 내부의 입력·결과 탐색 작업을 따로 판정"
    )
    schedule.add_argument(
        "--search", action="store_true", help="열린 검색창과 일반 입력란을 구분하고 배너와 전면 창을 확인"
    )
    schedule.add_argument(
        "--banner", action="store_true", help="기기 내 OCR과 화면 경계로 배너 판정, 대기열 조기 재검토"
    )
    schedule.add_argument(
        "--fused",
        action="store_true",
        help="4B에 유형과 단서를 한 번에 묻고 배너를 구분해 8B 입력을 조정합니다.",
    )
    schedule.add_argument(
        "--evidence",
        action="store_true",
        help="활성 창과 배경을 구분하고 4B와 8B의 단서를 비교합니다.",
    )
    schedule.add_argument(
        "--calibrated",
        action="store_true",
        help="유형별 오답 기록을 반영해 높은 4B 점수에서도 일부 화면을 8B로 다시 봅니다.",
    )
    schedule.add_argument(
        "--compact",
        action="store_true",
        help="실험용으로 4B의 이미지 토큰 상한만 줄입니다. 작은 글씨를 놓칠 수 있습니다.",
    )
    schedule.add_argument(
        "--standard-load",
        action="store_true",
        help="메모리 매핑을 사용하지 않고 기존 방식으로 불러옵니다.",
    )
    schedule.add_argument(
        "--full-batch",
        action="store_true",
        help="전체 입력의 첫 판정이 끝난 뒤 8B를 최대 한 번만 시작합니다.",
    )
    schedule.add_argument(
        "--immediate",
        action="store_true",
        help="여러 장을 입력 순서대로 즉시 재검토합니다. 모델을 여러 번 교체할 수 있습니다.",
    )
    parser.add_argument(
        "--consensus",
        action="store_true",
        help="기존 분류기와 SigLIP의 불일치를 재검토 기준에 반영",
    )
    parser.add_argument("--refresh",action="store_true",help="UI 의미·추가 확인 캐시를 무시하고 다시 분석")
    parser.add_argument("--before",type=Path,help="검색 조작 전의 같은 화면 한 장. --transition, --motion, --locality, --contest, --veto, --stable 또는 --results와 현재 화면 한 장을 함께 지정")
    args = parser.parse_args()
    if args.before and (not (args.transition or args.motion or args.locality or args.contest or args.veto or args.stable or args.results) or len(args.image)!=1):
        parser.error("--before는 --transition, --motion, --locality, --contest, --veto, --stable 또는 --results와 현재 화면 한 장에만 사용할 수 있습니다.")
    if args.refresh and not (args.semantic or args.utility or args.focus or args.origin or args.layers or args.purpose or args.structure or args.joint or args.transition or args.motion or args.locality or args.contest or args.veto or args.stable or args.results):
        parser.error("--refresh는 --semantic, --utility, --focus, --origin, --layers, --purpose, --structure, --joint, --transition, --motion, --locality, --contest, --veto, --stable 또는 --results와 함께 사용하세요.")
    if (args.utility or args.focus or args.origin or args.layers or args.purpose or args.structure or args.joint or args.transition or args.motion or args.locality or args.contest or args.veto or args.stable or args.results) and args.consensus:
        parser.error("오류 예측·비용 고려와 보조 판정은 따로 실행하세요.")
    if args.semantic and args.consensus:
        parser.error("UI 의미·추가 확인과 보조 판정은 따로 실행하세요.")
    if args.refined and args.consensus:
        parser.error("영역 보정·판정 조정과 보조 판정은 따로 실행하세요.")
    if args.spatial and args.consensus:
        parser.error("영역 관계·선택 확대와 보조 판정은 따로 실행하세요.")
    if args.detector and args.consensus:
        parser.error("학습형 영역 탐지와 보조 판정은 따로 실행하세요.")
    if args.pixel and args.consensus:
        parser.error("아이콘 탐지와 보조 판정은 따로 실행하세요.")
    if args.surface and args.consensus:
        parser.error("검색창·작업 분리와 보조 판정은 따로 실행하세요.")
    if args.search and args.consensus:
        parser.error("검색창 판정과 보조 판정은 따로 실행하세요.")
    if args.banner and args.consensus:
        parser.error("배너 판정과 보조 판정은 따로 실행하세요.")
    if args.fused and args.consensus:
        parser.error("통합 판정과 보조 판정은 따로 실행하세요.")
    if args.evidence and args.consensus:
        parser.error("근거 비교와 보조 판정은 따로 실행하세요.")
    if args.calibrated and args.consensus:
        parser.error("유형별 재검토와 보조 판정은 따로 실행하세요.")
    if args.compact and args.consensus:
        parser.error("4B 입력 축소는 기본 토큰 기준에서만 사용할 수 있습니다.")
    if len(args.image) > 1:
        if args.consensus:
            parser.error(
                "불일치 반영은 한 장씩 실행하세요. 여러 장은 토큰 기준을 사용합니다."
            )
        failed = False
        for result in classify_many(
            compare_run.DATA,
            args.image,
            immediate=args.immediate,
            full_batch=args.full_batch,
            standard_load=args.standard_load,
            compact=args.compact,
            calibrated=args.calibrated, evidence=args.evidence, fused=args.fused, banner=args.banner, search=args.search, surface=args.surface, pixel=args.pixel, detector=args.detector, spatial=args.spatial, refined=args.refined, semantic=args.semantic, utility=args.utility, focus=args.focus, origin=args.origin, layers=args.layers, purpose=args.purpose, structure=args.structure, joint=args.joint, transition=args.transition, motion=args.motion, locality=args.locality, contest=args.contest, veto=args.veto, stable=args.stable, results=args.results, refresh=args.refresh,
        ):
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
            failed |= bool(result["error"])
        return int(failed)
    result = classify(
        compare_run.DATA,
        lambda: compare_store.normalize(args.image[0]),
        **({"previous":compare_store.normalize(args.before)} if args.before else {}),
        enhanced=args.consensus,
        standard_load=args.standard_load,
        compact=args.compact,
        calibrated=args.calibrated, evidence=args.evidence, fused=args.fused, banner=args.banner, search=args.search, surface=args.surface, pixel=args.pixel, detector=args.detector, spatial=args.spatial, refined=args.refined, semantic=args.semantic, utility=args.utility, focus=args.focus, origin=args.origin, layers=args.layers, purpose=args.purpose, structure=args.structure, joint=args.joint, transition=args.transition, motion=args.motion, locality=args.locality, contest=args.contest, veto=args.veto, stable=args.stable, results=args.results, refresh=args.refresh,
    )
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return int(bool(result["error"]))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("분류를 중단했습니다.")
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"화면 분류 실패 · {exc}")

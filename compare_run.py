"""Run repeatable cross-family vision benchmarks from a local annotated manifest."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import compare_boards
import compare_inference as inference
import compare_lazy
import compare_models
import compare_signals
import compare_store as store
import model_metrics
import review_calibration
import review_evidence
import review_fused
import review_banner
import review_search
import review_surface
import review_pixel
import review_detector
import review_spatial
import review_refined
import review_semantic
import review_utility
import review_focus
import review_origin
import review_layers
import review_purpose
import review_structure
import review_joint
import review_transition
import review_motion
import review_locality
import review_contest
import review_veto
import review_stable
import review_results
import semantic_cache
import setup_vl
import vl_engine
from model_config import BINARY

DATA = Path(
    os.getenv("FRAMEPICK_DATA") or Path(__file__).resolve().parent / ".local"
).resolve()
PROTOCOL = "framepick-image-primary-v1"
METHOD = (
    "스크린샷 한 장에서 대표 유형 1개를 분류합니다. 같은 이미지·질문, 모델별 1회 예열 후 화면별 1회. "
    "브라우저·OCR·모델 로딩 시간 제외. 메모리는 모델 서버의 추론 중 최대 물리 점유량입니다."
)


def _system(key):
    return subprocess.check_output(["/usr/sbin/sysctl", "-n", key], text=True).strip()


def settings(digest):
    return {
        "protocol": PROTOCOL,
        "dataset_sha256": digest,
        "prompt_sha256": hashlib.sha256(
            json.dumps(inference.request_body(b""), sort_keys=True).encode()
        ).hexdigest(),
        "machine": _system("machdep.cpu.brand_string"),
        "os": "macOS " + platform.mac_ver()[0],
        "ram_gib": int(_system("hw.memsize")) / (1024**3),
        "runtime": "llama.cpp b13599, Metal, load-mode none",
        "temperature": 0,
        "seed": inference.SEED,
        "context": inference.CONTEXT,
        "max_edge": inference.MAX_EDGE,
        "sample_interval_ms": inference.POLL_MS,
        "warmup": "one blank image, excluded",
        "metric": "proc_pid_rusage ri_phys_footprint MiB",
        "input": "screenshot only, JPEG q92, 10-way constrained JSON",
        "repeats": 1,
    }


def entry(key, order):
    m = compare_models.MODELS[compare_models.dependencies([key])[0]]
    is_cascade = key in compare_models.ROUTERS
    routing = {}
    if is_cascade:
        second = compare_models.MODELS[compare_models.PAIR[1]].files
        routing = {
            "review_revision": second.revision,
            "review_weights_sha256": second.weight_sha256,
            "review_projector_sha256": second.projector_sha256,
            "policy": inference.POLICY,
            "threshold": inference.THRESHOLD,
            "top_logprobs": inference.TOP_LOGPROBS,
            "calibration_sha256": inference.CALIBRATION_SHA,
            "trigger": "score lt threshold or missing",
            "fallback": "keep first on invalid review",
            "memory_scope": "peak sum of two resident processes per tick",
        }
    if key in compare_models.LOW_MEMORY:
        routing.update(
            scheduling="two passes" if key == compare_models.QUEUED else "immediate",
            memory_scope="per-sample peaks including switches, excluding initial preparation and final cleanup outside sample times",
            warmup="initial 4B only, subsequent loads included in sample",
            latency_scope="active service including switches, wait recorded separately",
            runner_sha256=hashlib.sha256(
                Path(compare_lazy.__file__).read_bytes()
            ).hexdigest(),
        )
    if key in compare_models.SHORT_BATCH:
        mapped = key in compare_models.MAPPED_LOADERS
        compact = key == compare_models.COMPACT
        routing.update(
            scheduling="fifo size or age",
            first_image_max_tokens=inference.image_limit(compare_models.PAIR[0], compact),
            review_image_max_tokens=inference.image_limit(compare_models.PAIR[1], compact),
            load_mode="mmap" if mapped else "none",
            read_ahead="Darwin F_RDADVISE best effort" if mapped else "off",
            context=inference.MAPPED_CONTEXT if mapped else inference.CONTEXT,
            ubatch=inference.MAPPED_UBATCH if mapped else 512,
            fit="off" if mapped else "on",
            loader_sha256=hashlib.sha256(Path(inference.__file__).read_bytes()).hexdigest(),
            window_max_reviews=compare_models.WINDOW_MAX_REVIEWS,
            window_target_ms=compare_models.WINDOW_TARGET_MS,
        )
    if key in (compare_models.CALIBRATED, compare_models.EVIDENCE):
        routing.update(review_calibration.settings())
    if key == compare_models.EVIDENCE:
        routing.update(review_evidence.settings())
    if key in (compare_models.FUSED, compare_models.BANNER, compare_models.SEARCH, compare_models.SURFACE, compare_models.PIXEL, compare_models.DETECTOR, compare_models.SPATIAL, compare_models.REFINED, compare_models.SEMANTIC, compare_models.UTILITY, compare_models.FOCUS, compare_models.ORIGIN, compare_models.LAYERS, compare_models.PURPOSE, compare_models.STRUCTURE, compare_models.JOINT, compare_models.TRANSITION, compare_models.MOTION, compare_models.LOCALITY, compare_models.CONTEST, compare_models.VETO, compare_models.STABLE, compare_models.RESULTS):
        routing.pop("calibration_sha256")
        policy = {compare_models.FUSED: review_fused, compare_models.BANNER: review_banner,
                  compare_models.SEARCH: review_search, compare_models.SURFACE: review_surface, compare_models.PIXEL: review_pixel,
                  compare_models.DETECTOR: review_detector, compare_models.SPATIAL: review_spatial, compare_models.REFINED: review_refined, compare_models.SEMANTIC: review_semantic, compare_models.UTILITY: review_utility, compare_models.FOCUS: review_focus, compare_models.ORIGIN: review_origin, compare_models.LAYERS: review_layers, compare_models.PURPOSE: review_purpose, compare_models.STRUCTURE: review_structure, compare_models.JOINT: review_joint, compare_models.TRANSITION: review_transition,
                  compare_models.MOTION: review_motion, compare_models.LOCALITY: review_locality, compare_models.CONTEST: review_contest, compare_models.VETO: review_veto, compare_models.STABLE: review_stable, compare_models.RESULTS: review_results}[key]
        routing.update(policy.settings())
    if key == compare_models.CONSENSUS:
        routing.update(compare_signals.settings())
    return dict(
        id=key,
        name=compare_models.NAMES[key],
        status="pending",
        rows=[],
        load_ms=None,
        params={
            "context": inference.CONTEXT,
            "load_mode": "none",
            "revision": m.files.revision,
            "weights_sha256": m.files.weight_sha256,
            "projector_sha256": m.files.projector_sha256,
            "quantization": "Q4_K_M",
            "projector": "F16",
            "order": order,
            **routing,
        },
        **model_metrics.summarize([]),
        **(model_metrics.switch_stats([]) if key in compare_models.LOW_MEMORY else {}),
        **(
            {"threshold": routing["threshold"], **model_metrics.routing_stats([])}
            if is_cascade
            else {}
        ),
    )


@contextmanager
def exclusive(data):
    # Don't let two benchmarks compete for Metal memory in this library.
    (data / "comparisons").mkdir(mode=0o700, parents=True, exist_ok=True)
    with (data / "comparisons" / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise ValueError("이미 비교 평가가 실행 중입니다.") from e
        for saved in (data / "comparisons").glob("*/report.json"):
            # Lock ownership establishes that any older "running" view is stale.
            try:
                prior = store.load_report(data, saved.parent.name)
                if prior["status"] == "running":
                    store.mark_interrupted(prior)
                    store.save(saved, prior)
            except (ValueError, OSError, TypeError, KeyError):
                continue
        yield


def begin(data, manifest, keys, title):
    return _new(data, keys, title, lambda target: store.freeze(manifest, target))


def from_board(data, board, keys, count, version):
    return _new(
        data,
        keys,
        f"보드 {board} · 확인한 화면 {count}장",
        lambda path: compare_boards.freeze(data, board, count, path, version),
    )


def replay(data, source, keys):
    if source["status"] not in ("complete", "failed"):
        raise ValueError("실행 중인 비교는 종료 후에 재실행하세요.")

    def snapshot(target):
        # Link normalized inputs, never recapture a live page or JPEG-encode it twice.
        original = data / "comparisons" / source["id"]
        samples = source["samples"]
        target.mkdir(mode=0o700)
        for sample in samples:
            name = sample["id"] + ".jpg"
            image = original / "images" / name
            if (
                not store.ID.fullmatch(sample["id"])
                or image.is_symlink()
                or image.parent.is_symlink()
            ):
                raise ValueError("잘못된 이미지 경로입니다.")
            store.model_image(original, sample)
            os.link(image, target / name)
            if "before_sha256" in sample:
                store.previous_image(original,sample)
                filename=sample["id"]+".before.jpg"
                os.link(original/"images"/filename,target/filename)
        digest = store.dataset_digest(samples)
        if digest != source["params"]["dataset_sha256"]:
            raise ValueError("기존 입력 또는 정답이 변경됐습니다.")
        return samples, digest

    return _new(
        data,
        keys,
        source["title"][:90].removesuffix(" · 재실행") + " · 재실행",
        snapshot,
    )


def _new(data, keys, title, snapshot):
    root = data / "comparisons"
    now = datetime.now().astimezone()
    key = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    folder = root / key
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp)
        samples, digest = snapshot(path / "images")
        report = {
            "id": key,
            "title": title or f"화면 {len(samples)}장 · 모델 {len(keys)}개",
            "created": now.isoformat(timespec="seconds"),
            "status": "running",
            "count": len(samples),
            "protocol": METHOD,
            "params": settings(digest),
            "samples": samples,
            "error": None,
            "models": [entry(k, i) for i, k in enumerate(keys, 1)],
        }
        if compare_models.CONSENSUS in keys:
            report["protocol"] = (
                "같은 이미지로 각 방식을 독립 실행합니다. 예열과 브라우저 시간은 제외합니다. "
                "기존 방식은 4B 점수만, 불일치 반영 방식은 판단이 달라질 수 있는 구간에서 기존 화면 분류기와 "
                "SigLIP도 참고합니다. 점수가 기준 미만이거나 누락되면 8B가 같은 이미지를 다시 분류합니다. "
                "보조 분류 시간과 두 서버·보조 모델·Vision의 시점별 합산 최대 메모리를 포함합니다."
            )
            report["params"]["protocol"] = "framepick-image-disagreement-v1"
        elif compare_models.CASCADE in keys:
            report["protocol"] += (
                " 결합 방식은 4B의 유형 첫 토큰 점수가 기준 미만이거나 확인되지 않을 때만 "
                "같은 이미지를 8B가 다시 분류합니다. 메모리는 두 서버의 시점별 합계 중 최댓값입니다."
            )
            report["params"]["protocol"] = "framepick-image-primary-cascade-v1"
        if any(k in compare_models.LOW_MEMORY for k in keys):
            report["protocol"] = (
                "같은 이미지를 독립적으로 분류합니다. 교체 방식은 최초 4B 준비만 제외하고 추가 로딩과 종료 비용을 포함합니다. "
                "모아서 재검토할 때 다른 화면을 기다리는 시간은 별도입니다. "
                "메모리는 25ms마다 실행 중인 서버의 물리 점유량을 합산한 최댓값입니다."
            )
            report["params"]["protocol"] = "framepick-image-lazy-v1"
            report["params"]["warmup"] = (
                "resident models once, low-memory modes initial 4B only"
            )
        edge_modes = (compare_models.BANNER, compare_models.SEARCH, compare_models.SURFACE, compare_models.PIXEL, compare_models.DETECTOR, compare_models.SPATIAL, compare_models.REFINED, compare_models.SEMANTIC, compare_models.UTILITY, compare_models.FOCUS, compare_models.ORIGIN, compare_models.LAYERS, compare_models.PURPOSE, compare_models.STRUCTURE, compare_models.JOINT, compare_models.TRANSITION, compare_models.MOTION, compare_models.LOCALITY, compare_models.CONTEST, compare_models.VETO, compare_models.STABLE, compare_models.RESULTS)
        if any(k in compare_models.SHORT_BATCH and k not in edge_modes for k in keys):
            report["params"]["protocol"] = "framepick-image-windowed-v1"
            report["protocol"] += (
                f" 짧게 모으기는 {compare_models.WINDOW_MAX_REVIEWS}장, "
                f"{compare_models.WINDOW_TARGET_MS // 1000}초 경과 또는 입력 종료 시 "
                "진행 중인 판정을 마치고 대기 순서대로 재검토합니다."
            )
        if any(k in compare_models.MAPPED_LOADERS for k in keys):
            report["params"].update(
                protocol="framepick-image-mapped-v1",
                runtime="llama.cpp b13599, Metal, mmap for " + ", ".join(k for k in keys if k in compare_models.MAPPED_LOADERS),
                metric="proc_pid_rusage ri_phys_footprint and ri_resident_size MiB",
            )
            report["params"].pop("context")
            report["protocol"] += (
                " 빠른 교체는 기존 서버 종료 후 다음 모델의 파일 읽기를 요청합니다. "
                "준비와 첫 추론을 모두 측정하며 물리 점유량과 RSS를 더하지 않습니다."
            )
        if compare_models.COMPACT in keys:
            report["params"]["protocol"] = "framepick-image-compact-v1"
            report["protocol"] += (
                f" 4B 입력 축소는 첫 판정의 이미지 토큰 상한만 {inference.COMPACT_MAX_TOKENS}개로 낮춥니다."
                f" 8B 재검토에는 같은 원본과 기존 상한 {inference.IMAGE_MAX_TOKENS:,}개를 사용합니다."
            )
        if compare_models.CALIBRATED in keys or compare_models.EVIDENCE in keys:
            report["params"]["protocol"] = "framepick-image-calibrated-v1"
            report["protocol"] += (
                " 유형별 재검토는 과거 250장의 첫 판정과 기준 유형을 이용해 재검토 기준을 보정했습니다."
                " 기본 기준에 걸린 화면은 모두 다시 봅니다. 현재 화면의 정답은 채점할 때만 사용합니다."
            )
        if compare_models.EVIDENCE in keys:
            report["params"]["protocol"] = "framepick-image-evidence-v1"
            report["protocol"] += (
                " 근거 비교는 4B의 첫 판정 후 활성 창 후보와 재검토 대상의 단서를 추출합니다."
                " 8B는 앞선 답을 보지 않고 판단합니다. 창 후보가 있으면 원본과 창, 창을 가린 배경을 함께 봅니다."
            )
        if compare_models.FUSED in keys:
            report["params"]["protocol"] = "framepick-image-integrated-v1"
            report["protocol"] += (
                " 통합 판정에서는 첫 질문과 입력 크기가 달라집니다. 4B는 유형과 전면·배경의 단서를"
                " 한 요청으로 기록합니다. 8B는 필요에 따라 축소본 또는 후보 영역을 강조한 입력을 봅니다."
            )
        if any(k in edge_modes for k in keys):
            report["params"]["warmup"] = "initial 4B, edge policies also warm local OCR before first sample"
            report["params"]["protocol"] = "framepick-image-banner-v1"
            age = "5초" if compare_models.RESULTS in keys else "8초"
            if compare_models.RESULTS in keys and any(k in edge_modes and k != compare_models.RESULTS for k in keys):
                age = "5초(검색 결과 구분·목록 교정), 다른 방식은 8초"
            report["protocol"] += (
                f" 배너·검색창 판정은 4B와 기기 내 OCR을 함께 실행합니다. 최대 3장 또는 {age} 기준이며"
                " 다음 요청이 길어질 것으로 예상되면 먼저 재검토합니다. 메모리에 Vision 도우미를 포함합니다."
            )
        if compare_models.SEARCH in keys:
            report["params"]["protocol"] = "framepick-image-search-v1"
            report["protocol"] += (
                " 검색창 판정은 입력칸 주변의 닫기 버튼, 추천 검색어와 가려진 배경을 확인합니다."
                " 실제 브라우저 포커스나 클릭 기록은 모델에 제공하지 않습니다."
            )
        if compare_models.SURFACE in keys:
            report["params"]["protocol"] = "framepick-image-surface-v1"
            report["protocol"] += (
                " 검색창·작업 분리는 열린 영역을 먼저 찾고 내부의 검색어 입력과 항목 탐색을 구분합니다."
                " 클릭이나 포커스 기록은 입력에 포함하지 않습니다."
            )
        if compare_models.PIXEL in keys:
            report["params"]["protocol"] = "framepick-image-pixel-v1"
            report["protocol"] += (
                " 돋보기와 입력 영역의 형태를 문자와 독립적으로 확인합니다."
                " 이미지 탐지 시간은 기기 내 화면 분석 시간에 포함합니다."
            )
        if compare_models.DETECTOR in keys:
            report["params"]["protocol"] = "framepick-image-detector-v1"
            report["protocol"] += (
                " 학습한 검색창·배너 후보 중 근거가 충분한 영역을 선택합니다."
                " 재검토할 때만 8B가 원본과 선택 영역을 함께 봅니다."
            )
        if compare_models.SPATIAL in keys:
            report["params"]["protocol"] = "framepick-image-spatial-v1"
            report["protocol"] += (
                " 영역 관계·선택 확대는 입력란과 결과 목록이 같은 검색창 안에 있는지 확인합니다."
                " 작은 영역을 자세히 볼 필요가 있을 때만 8B에 확대 이미지를 함께 보냅니다."
            )
        if compare_models.REFINED in keys:
            report["params"]["protocol"] = "framepick-image-refined-v1"
            report["protocol"] += (
                " 영역 보정·판정 조정은 오탐 후보를 재학습한 탐지기로 위치를 보정합니다."
                " 후보가 다르면 기존 판정과 두 모델의 근거를 비교해 대표 유형을 고릅니다."
            )
        if compare_models.SEMANTIC in keys:
            report["params"]["protocol"] = "framepick-image-semantic-v1"
            report["protocol"] += (
                " UI 의미·추가 확인은 화면 요소의 역할을 분류합니다."
                " 후보가 부족하거나 근거가 충돌하면 8B에 새 질문을 한 번 더 보냅니다. 비교 실행은 캐시를 읽지 않습니다."
            )
        if compare_models.UTILITY in keys:
            report["params"]["protocol"] = "framepick-image-utility-v1"
            report["protocol"] += (
                " 오류 예측·비용 고려는 첫 오류 위험과 예상 순이득, 소요 시간으로 재검토를 결정합니다."
                " 추가 확인에서는 8B의 시각 근거 하나에서 작업과 유형을 함께 결정합니다. 비교 시 캐시를 읽지 않습니다."
            )
        if compare_models.FOCUS in keys:
            report["params"]["protocol"] = "framepick-image-focus-v1"
            report["protocol"] += (
                " 창 내부·변경 근거 방식은 차단 창 안의 선택지를 따로 읽고 첫 판정 변경의 근거를 확인합니다."
                " 재검토 비용에 추가 질문의 기대 효과와 시간도 반영합니다. 비교할 때 캐시를 읽지 않습니다."
            )
        if compare_models.ORIGIN in keys:
            report["params"]["protocol"] = "framepick-image-origin-v1"
            report["protocol"] += (
                " 요소 소속·첫 답 보호 방식은 검색 결과가 창 안에 속하는지 확인하고 첫 판정을 바꿀 위험을 추정합니다."
                " 과거에 생략했던 질문도 실제로 다시 실행한 기록을 이용합니다. 비교할 때 캐시를 읽지 않습니다."
            )
        if compare_models.LAYERS in keys:
            report["params"]["protocol"] = "framepick-image-layers-v1"
            report["protocol"] += (
                " 활성 상태·배너 탐지는 검색이나 설정 창이 열렸는지 판단하고 가장자리 안내를 별도로 탐지합니다."
                " 두 모델은 이전 실험의 오탐 후보를 포함해 학습했습니다. 비교할 때 캐시를 읽지 않습니다."
            )
        if compare_models.PURPOSE in keys:
            report["params"]["protocol"] = "framepick-image-purpose-v1"
            report["protocol"] += (
                " 활성 점수·모달 작업은 첫 분석에서 검색·모달 점수를 계산해 8B 검토 대상을 추가합니다."
                " 검색창이 아닌 활성 창의 설정 작업은 내부 단서로 다시 구분합니다."
            )
        if compare_models.STRUCTURE in keys:
            report["params"]["protocol"] = "framepick-image-structure-v1"
            report["protocol"] += (
                " 모달 경계·반복 구조는 기울어진 창과 반복 요소를 탐지합니다."
                " 8B가 제시한 단서의 신뢰도를 학습해 최종 유형을 결정합니다."
            )
        if compare_models.JOINT in keys:
            report["params"]["protocol"] = "framepick-image-joint-v1"
            report["protocol"] += (
                " 상태 재판정·근거 통합은 검색창과 배너의 관계를 학습해 활성 상태를 다시 확인합니다."
                " 창과 본문을 구분해 작업 후보의 신뢰도를 비교합니다."
            )
        if compare_models.TRANSITION in keys:
            report["params"]["protocol"] = "framepick-image-transition-v1"
            report["protocol"] += (
                " 판정 유지·화면 변화는 이전 답을 유지할지 학습한 모델과 조작 전후의 변화로 판정합니다."
                " 이전 화면을 제공하지 않으면 현재 화면으로만 판정합니다."
            )
        if compare_models.MOTION in keys:
            report["params"]["protocol"] = "framepick-image-motion-v1"
            report["protocol"] += (
                " 변화 기반 판정 유지는 검색창이 열리거나 닫히는 변화와 배너 등 다른 변화를 구분합니다."
                " 두 상태가 다르면 화면 변화와 현재 단서를 함께 평가해 변경 여부를 결정합니다."
            )
        if compare_models.LOCALITY in keys:
            report["params"]["protocol"] = "framepick-image-locality-v1"
            report["protocol"] += (
                " 검색 영역·화면 변화는 검색 영역 안팎의 변화량을 비교합니다."
                " 전체 화면과 검색 영역에서 얻은 단서를 결합해 검색창이 계속 열려 있는지 판단합니다."
            )
        if compare_models.CONTEST in keys:
            report["params"]["protocol"] = "framepick-image-contest-v1"
            report["protocol"] += (
                " 다중 후보·입력란 변화는 조작 전후의 입력란을 전체 화면과 함께 비교합니다."
                " 검색창, 다른 창, 일반 배너, 본문의 점수를 비교해 최종 후보를 선택합니다."
            )
        if compare_models.VETO in keys:
            report["params"]["protocol"] = "framepick-image-veto-v1"
            report["protocol"] += (
                " 후보별 제외·검색 결과 구분은 검색 결과 목록과 다른 창을 구분합니다."
                " 검색창, 다른 창, 일반 배너, 본문을 각각 제외할 근거가 있는지 확인합니다."
            )
        if compare_models.STABLE in keys:
            report["params"]["protocol"] = "framepick-image-stable-v1"
            report["protocol"] += (
                " 검색·배너 경합과 유형 보호는 검색창과 배너의 단서가 겹치면 두 후보를 비교합니다."
                " 기존 대표 유형을 유지할지 평가하고, OCR 판독이 실패하면 화면별 재시도 결과를 기록합니다."
            )
        if compare_models.RESULTS in keys:
            report["params"]["protocol"] = "framepick-image-results-v1"
            report["protocol"] += (
                " 검색 결과 구분·목록 교정은 실제 결과, 추천 검색어, 결과 없음과 빈 검색창을 구분합니다."
                " 목록 판정 오류 가능성을 평가하고 대표 유형을 교정합니다."
            )
        store.save(path / "report.json", report)
        path.rename(folder)
    print(f"비교 시작 · {key} · {len(samples)}장 · {digest[:12]}", flush=True)
    return report


def publish(data, report):
    if report["status"] != "complete":
        raise ValueError("완료된 비교만 MLflow에 기록할 수 있습니다.")
    if not report.get("tracking"):
        try:
            report["tracking"] = model_metrics.track(data, report)
        except Exception as exc:
            report["error"] = (
                f"측정은 완료됐습니다. MLflow 기록 재시도: ./framepick compare --track {report['id']}"
            )
            store.save(data / "comparisons" / report["id"] / "report.json", report)
            raise RuntimeError(report["error"]) from exc
        report["error"] = None
        store.save(data / "comparisons" / report["id"] / "report.json", report)
    print("MLflow", store.mlflow_url(report))


def verify(keys, checkpoint=None):
    if compare_models.CONSENSUS in keys and not compare_signals.installed():
        raise ValueError(
            "불일치 비교에는 로컬 화면 색인, 다중 유형 분류기와 SigLIP 의미 모델이 필요합니다."
        )
    required = compare_models.dependencies(keys)
    if not setup_vl.valid_runtime(BINARY):
        raise ValueError(
            "런타임이 없거나 손상됐습니다. ./framepick compare --prepare --models "
            + " ".join(required)
        )
    missing = [k for k in required if not compare_models.verify(k, checkpoint)]
    if missing:
        raise ValueError(
            "모델 설치 또는 복구가 필요합니다. ./framepick compare --prepare --models "
            + " ".join(missing)
        )


class Cancelled(Exception):
    pass


def _clock_offset():
    # macOS mach_absolute_time pauses in sleep, unlike elapsed wall time.
    return time.time() - time.monotonic()


def _auxiliary_snapshot(model):
    # Keep a concurrent model replacement from mixing two sets of weights
    # under the same comparison ID. File hashing is outside the sample clock.
    if model["id"] != compare_models.CONSENSUS:
        return None
    expected = model["params"]
    if any(expected.get(k) != v for k, v in compare_signals.settings().items()):
        raise ValueError("비교 준비 중 보조 모델이 변경됐습니다.")
    return tuple(
        (s.st_ino, s.st_size, s.st_ctime_ns)
        for s in (p.stat() for p in compare_signals.assets().values())
    )


@contextmanager
def _predictions(key, cancel, read, count, on_defer):
    if key in compare_models.LOW_MEMORY:
        with compare_lazy.session(
            cancel, mapped=key in compare_models.MAPPED_LOADERS,
            compact=key == compare_models.COMPACT,
            calibrated=key == compare_models.CALIBRATED,
            evidence=key == compare_models.EVIDENCE,
            fused=key == compare_models.FUSED,
            banner=key == compare_models.BANNER,
            search=key == compare_models.SEARCH,
            surface=key == compare_models.SURFACE,
            pixel=key == compare_models.PIXEL,
            detector=key == compare_models.DETECTOR,
            spatial=key == compare_models.SPATIAL,
            refined=key == compare_models.REFINED,
            semantic=key == compare_models.SEMANTIC,
            utility=key == compare_models.UTILITY,
            focus=key == compare_models.FOCUS, origin=key == compare_models.ORIGIN, layers=key == compare_models.LAYERS, purpose=key == compare_models.PURPOSE, structure=key == compare_models.STRUCTURE, joint=key == compare_models.JOINT, transition=key == compare_models.TRANSITION,
            motion=key == compare_models.MOTION, locality=key == compare_models.LOCALITY, contest=key == compare_models.CONTEST, veto=key == compare_models.VETO, stable=key == compare_models.STABLE, results=key == compare_models.RESULTS,
        ) as engine:
            if key in (compare_models.TRANSITION, compare_models.MOTION, compare_models.LOCALITY, compare_models.CONTEST, compare_models.VETO, compare_models.STABLE, compare_models.RESULTS):
                engine.previous=read.previous
            yield engine.slot.load_ms, engine.evaluate(
                read,
                count,
                key in compare_models.BATCHED,
                on_defer,
                windowed=key in compare_models.SHORT_BATCH,
            )
    else:
        with inference.model_server(key, cancel) as (elapsed, predict):
            yield elapsed, ((i, predict(read(i))) for i in range(count))


def measure(data, report, cancel=None):
    def checkpoint():
        if cancel is not None and cancel.is_set():
            raise Cancelled

    folder = data / "comparisons" / report["id"]
    path = folder / "report.json"
    try:
        with vl_engine.reserve_for_comparison(data, checkpoint):
            if cancel is not None:
                verify([m["id"] for m in report["models"]], checkpoint)
            offset = _clock_offset()
            report["params"]["timing_check"] = "wall vs monotonic drift over 2s"
            report["params"]["timing_valid"] = True
            samples = report["samples"]
            position = {s["id"]: i for i, s in enumerate(samples)}

            def read(i):
                checkpoint()
                return store.model_image(folder, samples[i])

            read.previous=lambda i:store.previous_image(folder,samples[i])

            for m in report["models"]:
                checkpoint()
                m["status"] = "running"
                store.save(path, report)
                print(m["name"], "불러오는 중", flush=True)
                auxiliary_snapshot = _auxiliary_snapshot(m)
                # Never read the cache in a benchmark. Include populating the
                # same local cache as the CLI in this policy's wall time.
                signature = semantic_cache.identity(m["id"]) if m["id"] in (compare_models.SEMANTIC, compare_models.UTILITY, compare_models.FOCUS, compare_models.ORIGIN, compare_models.LAYERS, compare_models.PURPOSE, compare_models.STRUCTURE, compare_models.JOINT, compare_models.TRANSITION, compare_models.MOTION, compare_models.LOCALITY, compare_models.CONTEST, compare_models.VETO, compare_models.STABLE, compare_models.RESULTS) else None
                if m["id"] in compare_models.BATCHED:
                    m.update(first_done=0, waiting=0)

                def on_defer(current=m):
                    current["first_done"] += 1
                    current["waiting"] += 1
                    store.save(path, report)

                started = time.perf_counter()
                with _predictions(m["id"], cancel, read, len(samples), on_defer) as (
                    elapsed,
                    predictions,
                ):
                    m["load_ms"] = elapsed
                    m["prepare_ms"] = round((time.perf_counter() - started) * 1000, 2)
                    for index, pred in predictions:
                        # Independent of per-image service time: how long from the
                        # start of this batch until the final answer is available?
                        pred["ready_ms"] = round((time.perf_counter() - started) * 1000, 2)
                        sample = samples[index]
                        if signature:
                            digest=sample["sha256"]
                            if m["id"] in (compare_models.TRANSITION, compare_models.MOTION, compare_models.LOCALITY, compare_models.CONTEST, compare_models.VETO, compare_models.STABLE, compare_models.RESULTS):
                                digest=review_transition.cache_key(digest,sample.get("before_sha256"))
                            semantic_cache.put(data, signature, digest, pred)
                        if abs(_clock_offset() - offset) > 2:
                            report["params"]["timing_valid"] = False
                            report["warning"] = (
                                "잠자기 또는 시스템 시간 변경이 감지됐습니다. 속도 비교는 다시 실행하세요."
                            )
                        m["rows"].append(
                            {"id": sample["id"], "label": sample["label"], **pred}
                        )
                        if m["id"] in compare_models.LOW_MEMORY:
                            if m["id"] in compare_models.BATCHED:
                                if pred["reviewed"]:
                                    m["waiting"] -= 1
                                else:
                                    m["first_done"] += 1
                                m["rows"].sort(key=lambda row: position[row["id"]])
                            m.update(model_metrics.switch_stats(m["rows"]))
                        m.update(model_metrics.summarize(m["rows"]))
                        if m["id"] in compare_models.ROUTERS:
                            m.update(model_metrics.routing_stats(m["rows"]))
                        store.save(path, report)
                        if m["done"] % 5 == 0 or m["done"] == report["count"]:
                            print(
                                m["name"],
                                f"{m['done']}/{report['count']}",
                                f"정답 {m['correct']} · 실패 {m['failed']}",
                                flush=True,
                            )
                checkpoint()
                m["batch_wall_ms"] = round((time.perf_counter() - started) * 1000, 2)
                if _auxiliary_snapshot(m) != auxiliary_snapshot:
                    raise ValueError("측정 중 보조 모델이 변경됐습니다.")
                m["status"] = "complete"
                store.save(path, report)
    except BaseException as exc:
        report["status"] = "failed"
        report["error"] = (
            "측정이 중단됐습니다. 완료한 화면까지 표시합니다. 터미널 메시지를 확인하세요."
        )
        if isinstance(exc, Cancelled) or (cancel is not None and cancel.is_set()):
            report["error"] = (
                "사용자가 비교를 중단했습니다. 완료한 화면까지 표시합니다."
            )
        elif isinstance(exc, ValueError):
            report["error"] = (
                "입력과 설치 파일을 확인하세요. 원본이나 설치 파일이 변경됐을 수 있습니다."
            )
        for m in report["models"]:
            if m["status"] == "running":
                m["status"] = "failed"
        store.save(path, report)
        if cancel is not None and cancel.is_set():
            raise Cancelled from None
        raise
    report["status"] = "complete"
    store.save(path, report)
    publish(data, report)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="./framepick compare",
        description="로컬 이미지의 대표 유형을 같은 질문으로 비교한 뒤 MLflow에 기록합니다.",
        epilog="최초 준비: ./framepick compare --prepare --models qwen4 gemma4 intern2 qwen8",
    )
    p.add_argument(
        "dataset", nargs="?", type=Path, help="로컬 스크린샷과 정답 목록 (dataset.json)"
    )
    p.add_argument(
        "--models",
        choices=list(compare_models.NAMES),
        nargs="+",
        default=None,
        help="모델 ID를 실행 순서대로 나열. cascade 동시 상주, lazy 필요할 때 로드, queued 전체 일괄, windowed 짧게 모아 재검토, mapped 빠른 교체, compact 4B 입력 축소, calibrated 유형별 재검토, evidence 근거 비교, fused 통합 판정, banner 배너 판정, search 검색창 판정, surface 검색창·작업 분리, pixel 아이콘·입력 영역 탐지, detector 학습형 영역 탐지, spatial 영역 관계·선택 확대, refined 영역 보정·판정 조정, semantic UI 의미·추가 확인, utility 오류 예측·비용 고려, consensus 분류 불일치 반영",
    )
    p.add_argument("--title", default="", help="실험 이름 (Framepick에서만 표시)")
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--prepare",
        action="store_true",
        help="선택한 모델과 런타임만 내려받고 해시 검증",
    )
    group.add_argument(
        "--track", metavar="RUN_ID", help="기존 결과를 재측정 없이 로컬 MLflow에 기록"
    )
    if (
        argv
        and argv[0] == "--models"
        and not any(k in argv for k in ["--prepare", "--track", "-h", "--help"])
    ):
        p.error("dataset.json을 --models 앞에 입력하세요.")
    args = p.parse_args(argv)
    if (args.prepare or args.track) and (args.dataset or args.title):
        p.error("준비·기록 모드에는 데이터셋이나 제목이 필요하지 않습니다.")
    if args.track is not None and not store.RUN_ID.fullmatch(args.track):
        p.error("비교 실험 ID를 확인하세요.")
    if args.track and args.models:
        p.error("기존 결과의 모델을 바꿀 수 없습니다.")
    if not args.prepare and not args.track and not args.dataset:
        p.error("dataset.json 경로가 필요합니다.")
    args.models = args.models or list(compare_models.MODELS)
    if (
        len(set(args.models)) != len(args.models)
        or not args.prepare
        and len(args.models) < 2
    ):
        p.error("중복되지 않는 모델을 비교하세요. 평가는 두 모델 이상 필요합니다.")
    if len(args.title) > 100 or any(not c.isprintable() for c in args.title):
        p.error("이름은 한 줄 100자 이하로 입력하세요.")
    return args


def main(argv):
    os.umask(0o077)
    args = parse_args(argv)
    with exclusive(DATA):
        if args.track:
            try:
                previous = store.load_report(DATA, args.track)
            except FileNotFoundError:
                raise ValueError(
                    "비교 기록을 찾을 수 없습니다. 실행 ID와 FRAMEPICK_DATA를 확인하세요."
                ) from None
            except (KeyError, TypeError, ValueError):
                raise ValueError("비교 기록의 형식이 올바르지 않습니다.") from None
            return publish(DATA, previous)
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise RuntimeError("현재 비교 평가는 Apple Silicon Mac에서 지원합니다.")
        if args.prepare:
            setup_vl.ensure_runtime()
            for key in compare_models.dependencies(args.models):
                compare_models.prepare(key)
            if (
                compare_models.CONSENSUS in args.models
                and not compare_signals.installed()
            ):
                print(
                    "Qwen 준비 완료. 불일치 반영에 필요한 로컬 학습 파일은 docs/model-comparison.md를 확인하세요."
                )
            return
        verify(args.models)
        report = begin(DATA, args.dataset, args.models, args.title.strip())
        measure(DATA, report)
        print(
            "결과",
            "http://127.0.0.1:"
            + os.getenv("FRAMEPICK_PORT", "4699")
            + "/compare.html?run="
            + report["id"],
        )


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        sys.exit("평가가 중단됐습니다.")
    except (ValueError, TypeError, RuntimeError, OSError) as exc:
        sys.exit(f"비교 평가 실패 · {exc}")

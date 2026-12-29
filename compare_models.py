"""Pinned local vision backends, independent from the library's active reviewer."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import setup_vl
from model_config import ModelProfile, profile


@dataclass(frozen=True)
class Backend:
    name: str
    repo: str
    files: ModelProfile


def _qwen(size):
    return Backend(
        f"Qwen3-VL {size.upper()}",
        f"Qwen/Qwen3-VL-{size.upper()}-Instruct-GGUF",
        profile(size),
    )


CACHE = Path.home() / "Library" / "Caches" / "Framepick"
GEMMA = CACHE / "gemma-3-4b-it"
INTERN = CACHE / "internvl3-2b"
MODELS = {
    "qwen4": _qwen("4b"),
    "gemma4": Backend(
        "Gemma 3 4B",
        "ggml-org/gemma-3-4b-it-GGUF",
        ModelProfile(
            "4b",
            "Gemma 3 4B IT · Q4_K_M",
            GEMMA / "gemma-3-4b-it-Q4_K_M.gguf",
            GEMMA / "mmproj-model-f16.gguf",
            "d0976223747697cb51e056d85c532013931fe52e",
            2489757856,
            "882e8d2db44dc554fb0ea5077cb7e4bc49e7342a1f0da57901c0802ea21a0863",
            851251104,
            "8c0fb064b019a6972856aaae2c7e4792858af3ca4561be2dbf649123ba6c40cb",
        ),
    ),
    "intern2": Backend(
        "InternVL3 2B",
        "ggml-org/InternVL3-2B-Instruct-GGUF",
        ModelProfile(
            "2b",
            "InternVL3 2B Instruct · Q4_K_M",
            INTERN / "InternVL3-2B-Instruct-Q4_K_M.gguf",
            INTERN / "mmproj-InternVL3-2B-Instruct-f16.gguf",
            "f763aa88f2ad2dbd5246350660fec7d50a20a7b0",
            1116758816,
            "dc36eddc05ff1db5e11e0aa38efe7a5063b045aa5350c3b1a2510f3ff9107179",
            628237600,
            "e4e6f0663d591169e8ddd2f415262cef2a5a994705658841e56c09401a54deb3",
        ),
    ),
    "qwen8": _qwen("8b"),
}


def prepare(model_id):
    backend = MODELS[model_id]
    m = backend.files
    directory = m.weights.parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    base = f"https://huggingface.co/{backend.repo}/resolve/{m.revision}/"
    with TemporaryDirectory(dir=directory) as tmp:
        for dest, digest in (
            (m.weights, m.weight_sha256),
            (m.projector, m.projector_sha256),
        ):
            setup_vl.ensure_file(Path(tmp), dest, base + dest.name, digest)


def verify(model_id, checkpoint=None):
    def matches(path, digest):
        if not checkpoint:
            return setup_vl.valid(path, digest)
        check = hashlib.sha256()
        with path.open("rb") as file:
            while block := file.read(4 * 1024**2):
                checkpoint()
                check.update(block)
        return check.hexdigest() == digest

    m = MODELS[model_id].files
    return all(
        path.is_file() and path.stat().st_size == size and matches(path, digest)
        for path, size, digest in (
            (m.weights, m.weight_size, m.weight_sha256),
            (m.projector, m.projector_size, m.projector_sha256),
        )
    )


# A strategy can reference more than one physical installation. Keep the normal
# four-way benchmark, setup and storage independent of this opt-in mode.
CASCADE = "cascade"
CONSENSUS = "consensus"
LAZY = "lazy"
QUEUED = "queued"
WINDOWED = "windowed"
MAPPED = "mapped"
COMPACT = "compact"
CALIBRATED = "calibrated"
EVIDENCE = "evidence"
FUSED = "fused"
BANNER = "banner"
SEARCH = "search"
SURFACE = "surface"
PIXEL = "pixel"
DETECTOR = "detector"
SPATIAL = "spatial"
REFINED = "refined"
SEMANTIC = "semantic"
UTILITY = "utility"
FOCUS = "focus"
ORIGIN = "origin"
LAYERS = "layers"
PURPOSE = "purpose"
STRUCTURE = "structure"
JOINT = "joint"
TRANSITION = "transition"
MOTION = "motion"
LOCALITY = "locality"
CONTEST = "contest"
VETO = "veto"
STABLE = "stable"
RESULTS = "results"
# Keep the numeric feature vector and prior state snapshot in the private report only.
RESULT_FIELDS = ("result_kind", "kind_scores", "list_error_score", "before_list", "list_changed")
RESULT_INTERNAL = ("list_features", "before_list_detail")
MAPPED_LOADERS = (MAPPED, COMPACT, CALIBRATED, EVIDENCE, FUSED, BANNER, SEARCH, SURFACE, PIXEL, DETECTOR, SPATIAL, REFINED, SEMANTIC, UTILITY, FOCUS, ORIGIN, LAYERS, PURPOSE, STRUCTURE, JOINT, TRANSITION, MOTION, LOCALITY, CONTEST, VETO, STABLE, RESULTS)
WINDOW_MAX_REVIEWS = 4
WINDOW_TARGET_MS = 12_000
SHORT_BATCH = (WINDOWED, *MAPPED_LOADERS)
BATCHED = (QUEUED, *SHORT_BATCH)
LOW_MEMORY = (LAZY, *BATCHED)
ROUTERS = (CASCADE, CONSENSUS, *LOW_MEMORY)
SWITCH_FIELDS = (
    "switch_ms",
    "load4_ms",
    "load8_ms",
    "unload_ms",
    "wait_ms",
    "peak4_mib",
    "peak8_mib",
)
PAIR = ("qwen4", "qwen8")
NAMES = {
    **{key: spec.name for key, spec in MODELS.items()},
    CASCADE: "Qwen 4B → 8B",
    LAZY: "Qwen 4B → 8B (필요할 때 로드)",
    QUEUED: "Qwen 4B → 8B (모아서 재검토)",
    WINDOWED: "Qwen 4B → 8B (짧게 모아 재검토)",
    MAPPED: "Qwen 4B → 8B (빠른 교체)",
    COMPACT: "Qwen 4B → 8B (4B 입력 축소)",
    RESULTS: "Qwen 4B → 8B (검색 결과 구분·목록 교정)",
    STABLE: "Qwen 4B → 8B (검색·배너 경합과 유형 보호)",
    VETO: "Qwen 4B → 8B (후보별 제외·검색 결과 구분)",
    CONTEST: "Qwen 4B → 8B (다중 후보·입력란 변화)",
    LOCALITY: "Qwen 4B → 8B (검색 영역·화면 변화)",
    MOTION: "Qwen 4B → 8B (변화 기반 판정 유지)",
    TRANSITION: "Qwen 4B → 8B (판정 유지·화면 변화)",
    JOINT: "Qwen 4B → 8B (상태 재판정·근거 통합)",
    STRUCTURE: "Qwen 4B → 8B (모달 경계·반복 구조)",
    PURPOSE: "Qwen 4B → 8B (활성 점수·모달 작업)",
    LAYERS: "Qwen 4B → 8B (활성 상태·배너 탐지)",
    ORIGIN: "Qwen 4B → 8B (요소 소속·첫 답 보호)",
    FOCUS: "Qwen 4B → 8B (창 내부·변경 근거)",
    UTILITY: "Qwen 4B → 8B (오류 예측·비용 고려)",
    SEMANTIC: "Qwen 4B → 8B (UI 의미·추가 확인)",
    REFINED: "Qwen 4B → 8B (영역 보정·판정 조정)",
    SPATIAL: "Qwen 4B → 8B (영역 관계·선택 확대)",
    DETECTOR: "Qwen 4B → 8B (학습형 영역 탐지)",
    PIXEL: "Qwen 4B → 8B (아이콘·입력 영역 탐지)",
    SURFACE: "Qwen 4B → 8B (검색창·작업 분리)",
    SEARCH: "Qwen 4B → 8B (검색창 판정)",
    BANNER: "Qwen 4B → 8B (배너 판정)",
    FUSED: "Qwen 4B → 8B (통합 판정)",
    EVIDENCE: "Qwen 4B → 8B (근거 비교)",
    CALIBRATED: "Qwen 4B → 8B (유형별 재검토)",
    CONSENSUS: "Qwen 4B → 8B (불일치 반영)",
}


def dependencies(keys):
    return list(
        dict.fromkeys(
            model for key in keys for model in (PAIR if key in ROUTERS else (key,))
        )
    )

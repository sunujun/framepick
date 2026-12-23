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
LOW_MEMORY = (LAZY, QUEUED)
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
    CONSENSUS: "Qwen 4B → 8B (불일치 반영)",
}


def dependencies(keys):
    return list(
        dict.fromkeys(
            model for key in keys for model in (PAIR if key in ROUTERS else (key,))
        )
    )

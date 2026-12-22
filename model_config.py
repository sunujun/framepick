"""Pinned local Qwen3-VL profiles shared by setup and inference."""

from dataclasses import dataclass
from pathlib import Path

_CACHE = Path.home() / "Library/Caches/Framepick"
# Both models use the original 4B installation's llama.cpp distribution.
BINARY = _CACHE / "qwen3-vl-4b/llama-b13599/llama-server"


@dataclass(frozen=True)
class ModelProfile:
    size: str
    model: str
    weights: Path
    projector: Path
    revision: str
    weight_size: int
    weight_sha256: str
    projector_size: int
    projector_sha256: str


def profile(size: str = "4b") -> ModelProfile:
    if size == "4b":
        assets = _CACHE / "qwen3-vl-4b"
        return ModelProfile(
            size=size,
            model="Qwen3-VL-4B-Instruct · Q4_K_M",
            weights=assets / "Qwen3VL-4B-Instruct-Q4_K_M.gguf",
            projector=assets / "mmproj-Qwen3VL-4B-Instruct-F16.gguf",
            revision="1cd86afb9a95c410a6038ab3b40d8b578c892266",
            weight_size=2497281664,
            weight_sha256="66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a",
            projector_size=836180256,
            projector_sha256="256f3a43bd4205ffef48d6b92715e1e70b5b0e9aef06522584967513a9985331",
        )
    if size == "8b":
        assets = _CACHE / "qwen3-vl-8b"
        return ModelProfile(
            size=size,
            model="Qwen3-VL-8B-Instruct · Q4_K_M",
            weights=assets / "Qwen3VL-8B-Instruct-Q4_K_M.gguf",
            projector=assets / "mmproj-Qwen3VL-8B-Instruct-F16.gguf",
            revision="f982a07559d4a2f6c8744d840bf6fccab30eea96",
            weight_size=5027784800,
            weight_sha256="67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2",
            projector_size=1159029824,
            projector_sha256="ca524100ebf825c9a870db1c580d03879e0da0ab2541697e2458e64891cf9d38",
        )
    raise ValueError("FRAMEPICK_MODEL 값은 4b 또는 8b로 지정하세요.")

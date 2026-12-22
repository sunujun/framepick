"""Frozen SigLIP B/16-224 vision encoder. All inference is offline with MLX."""

import hashlib
import io
import sys
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent / "artifacts" / "sigdata"
LIB = ROOT / "lib"
MODEL = ROOT / "model.safetensors"
DIGEST = "2c63cb7d1f2e95ba501893cbb8faeb4ea9a3af295498d35097126228659c2af8"
DIM = 768
BATCH = 16
_LOCK = threading.RLock()


def signature() -> str:
    """Fingerprint the original checkpoint and preprocessing/encoder revision."""
    return hashlib.sha256(
        f"{DIGEST}:rgb-bicubic224-mlx-fp16-map-l2-v1".encode()
    ).hexdigest()


def _pixels(raw):
    if isinstance(raw, Image.Image):
        if raw.width * raw.height > 24_000_000 or raw.mode != "RGB":
            raise ValueError("조작부 이미지 오류")
        rgb = raw
    else:
        with Image.open(io.BytesIO(raw)) as img:
            if img.width * img.height > 24_000_000:
                raise ValueError("이미지가 너무 큽니다.")
            rgb = ImageOps.exif_transpose(img).convert("RGB")
    # Match Google's SiglipImageProcessor. No center crop of wide web pages.
    resized = rgb.resize((224, 224), Image.Resampling.BICUBIC)
    return np.asarray(resized, dtype=np.float32) / 127.5 - 1.0


@lru_cache(maxsize=1)
def _verified(path, stamp):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == DIGEST


def _stamp():
    stat = MODEL.stat()
    return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=1)
def _mlx():
    # Only expose the optional MLX runtime, never change the project's venv.
    if not (LIB / "mlx").is_dir():
        raise ImportError("MLX가 설치되지 않았습니다.")
    if str(LIB) not in sys.path:
        sys.path.append(str(LIB))
    import mlx.core as mx

    if not mx.metal.is_available():
        raise RuntimeError("Metal을 사용할 수 없습니다.")
    return mx


def available() -> bool:
    try:
        with _LOCK:
            return _verified(MODEL, _stamp()) and _mlx() is not None
    except (OSError, RuntimeError, ImportError):
        return False


@lru_cache(maxsize=1)
def _weights(path, stamp):
    if not _verified(path, stamp):
        raise ValueError("SigLIP 가중치 검증에 실패했습니다.")
    mx = _mlx()
    weights = {
        k.removeprefix("vision_model."): v.astype(mx.float16)
        for k, v in mx.load(str(path)).items()
        if k.startswith("vision_model.")
    }
    # PyTorch's patch convolution is OIHW. MLX uses OHWI.
    patch = "embeddings.patch_embedding.weight"
    weights[patch] = mx.contiguous(weights[patch].transpose(0, 2, 3, 1))
    mx.eval(weights)
    return weights


def _forward(pixels, w, mx):
    batch = len(pixels)

    def dense(x, name):
        return mx.addmm(w[name + ".bias"], x, w[name + ".weight"].T)

    def norm(x, name):
        return mx.fast.layer_norm(x, w[name + ".weight"], w[name + ".bias"], 1e-6)

    def attend(q, k, v, name):
        def heads(x):
            return x.reshape(batch, -1, 12, 64).transpose(0, 2, 1, 3)

        out = mx.fast.scaled_dot_product_attention(
            heads(q), heads(k), heads(v), scale=0.125
        )
        return dense(
            out.transpose(0, 2, 1, 3).reshape(batch, -1, DIM), name + ".out_proj"
        )

    def mlp(x, prefix):
        h = dense(x, prefix + ".fc1")
        # gelu_pytorch_tanh
        h = h * (0.5 + 0.5 * mx.tanh(0.7978845608028654 * h * (1 + 0.044715 * h * h)))
        return dense(h, prefix + ".fc2")

    x = mx.conv2d(
        mx.array(pixels, dtype=mx.float16),
        w["embeddings.patch_embedding.weight"],
        stride=16,
    )
    x = (
        x.reshape(batch, 196, DIM)
        + w["embeddings.patch_embedding.bias"]
        + w["embeddings.position_embedding.weight"]
    )
    for i in range(12):
        prefix = f"encoder.layers.{i}."
        name = prefix + "self_attn"
        z = norm(x, prefix + "layer_norm1")
        q, k, v = (dense(z, name + "." + c + "_proj") for c in "qkv")
        x = x + attend(q, k, v, name)
        x = x + mlp(norm(x, prefix + "layer_norm2"), prefix + "mlp")
    # SigLIP uses a learned attention probe instead of the first patch or mean.
    x = norm(x, "post_layernorm")
    probe = mx.broadcast_to(w["head.probe"], (batch, 1, DIM))
    kernel = mx.split(w["head.attention.in_proj_weight"], 3, axis=0)
    bias = mx.split(w["head.attention.in_proj_bias"], 3)
    q, k, v = (mx.addmm(b, z, a.T) for z, a, b in zip((probe, x, x), kernel, bias))
    pooled = attend(q, k, v, "head.attention")
    pooled = pooled + mlp(norm(pooled, "head.layernorm"), "head.mlp")
    result = np.array(pooled[:, 0].astype(mx.float32))
    magnitudes = np.linalg.norm(result, axis=1, keepdims=True)
    if not np.isfinite(magnitudes).all() or np.any(magnitudes < 1e-8):
        raise ValueError("SigLIP이 올바른 벡터를 반환하지 않았습니다.")
    return result / magnitudes


def encode_batch(images: list[bytes | Image.Image]) -> np.ndarray:
    """Unit-length float32 image vectors, in input order. Bound GPU batch size."""
    result = np.empty((len(images), DIM), np.float32)
    for start in range(0, len(images), BATCH):
        batch = np.stack([_pixels(raw) for raw in images[start : start + BATCH]])
        with _LOCK:
            if not available():
                raise ValueError("로컬 SigLIP 가중치와 MLX 설정을 확인하세요.")
            result[start : start + BATCH] = _forward(
                batch, _weights(MODEL, _stamp()), _mlx()
            )
    return result


_request_vectors = ContextVar("framepick_request_vectors", default=None)


@contextmanager
def request_vectors():
    """Reuse the exact foreground or full-screen vector only within the current analysis."""
    memo = {}
    token = _request_vectors.set(memo)
    try:
        yield memo
    finally:
        memo.clear()
        _request_vectors.reset(token)


def encode(raw: bytes) -> np.ndarray:
    memo = _request_vectors.get()
    if memo is None:
        return encode_batch([raw])[0]
    if raw not in memo:
        if len(memo) >= 3:
            memo.clear()
        memo[raw] = encode_batch([raw])[0]
    return memo[raw].copy()

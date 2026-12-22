"""Install the optional pinned Apple Silicon runtime. No user image is read."""

import hashlib
import os
import platform
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from model_config import BINARY, profile

RUNTIME = "https://github.com/ggml-org/llama.cpp/releases/download/b13599/llama-b13599-bin-macos-arm64.tar.gz"
RUNTIME_SHA256 = "11b2bbb473f24cc1a78e45b7545a5bb7767e48c45560ddbedb0e5028a7423805"
# llama-b13599/llama-server from the verified distribution above.
BINARY_SHA256 = "b98ac18a32c1f421253cdf26b304884469a9f40f585d1bab8579544ca3a3108f"
# The server's @rpath imports (otool -L), hashed from the same archive.
# Check the loader names so a broken versioned symlink also triggers repair.
LIBRARY_SHA256 = {
    "libggml-base.1.dylib": "59edbd2c1b543b1524f47eb7261aa71dea56afc48b6f18d86d2e5e454bc1a476",
    "libggml-blas.1.dylib": "9efcc513016dfb65996c12e273a3b1b601b1de63d9bfe42f882c24a605efbeca",
    "libggml-cpu.1.dylib": "aba4ffd66c8e370d6560f9ecc7848d511457028f873ac734dad5e5176b3f9021",
    "libggml-metal.1.dylib": "e5aef7fa9a6b753e22b2e5e66aef1d9653a399576afc4082011a6d242503885d",
    "libggml-rpc.1.dylib": "36e2ea47816ee35d75dd6c0b0833f9cfac814a4570c9876ff4bef3140a744a0e",
    "libggml.1.dylib": "ebac3289a44b9b2cb882515a84145490b7b6457c1a668bdaaae4a5d7621faf3a",
    "libllama-common.1.dylib": "0ea5437f9dfdf0c87d80c1a16ebd1f9e23fa7ab80fb0b91adb50c8c14d0a8de2",
    "libllama-server-impl.dylib": "aa9e977099c60a3fdf66985ada1c28c10c7bf69167e42f3ec3c338f5dda5676c",
    "libllama.1.dylib": "060ed27a343f56b932b8aeffac1461f9c590d4341f783b28d2b1eb79c8779ea0",
    "libmtmd.1.dylib": "7b39b58b059bbe346cf75ff1baf112dd40bbe4fe6bccd512b6d872592de37fc1",
}


def valid(path: Path, digest: str):
    if not path.is_file():
        return False
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest() == digest


def ensure_file(stage: Path, dest: Path, url: str, digest: str):
    if not valid(dest, digest):
        tmp = stage / dest.name
        subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "--retry",
                "3",
                "--max-time",
                "1800",
                "-fL",
                "--progress-bar",
                "-o",
                str(tmp),
                url,
            ],
            check=True,
        )
        if not valid(tmp, digest):
            raise SystemExit("파일 검증에 실패했습니다. 다시 시도하세요. " + dest.name)
        tmp.replace(dest)
    print("SHA-256 확인 완료", dest.name, flush=True)


def valid_runtime(binary: Path) -> bool:
    try:
        return (
            os.access(binary, os.X_OK)
            and valid(binary, BINARY_SHA256)
            and all(
                valid(binary.with_name(name), digest)
                for name, digest in LIBRARY_SHA256.items()
            )
        )
    except OSError:
        return False


def ensure_runtime():
    if valid_runtime(BINARY):
        print("SHA-256 확인 완료", BINARY.name, "및 라이브러리", flush=True)
        return
    assets = BINARY.parent.parent
    assets.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=assets) as staging:
        stage = Path(staging)
        archive = assets / "runtime.tar.gz"
        ensure_file(stage, archive, RUNTIME, RUNTIME_SHA256)
        # Extract the verified distribution, including relative dylib links.
        subprocess.run(["tar", "-xzf", str(archive), "-C", str(stage)], check=True)
        extracted = stage / BINARY.parent.name
        if not valid_runtime(extracted / BINARY.name):
            raise SystemExit("실행 파일, 라이브러리, 실행 권한을 확인하세요.")
        backup = stage / "previous"
        if BINARY.parent.exists():
            BINARY.parent.rename(backup)
        try:
            extracted.rename(BINARY.parent)
        except OSError:
            if backup.exists():
                backup.rename(BINARY.parent)
            raise


def install():
    try:
        model = profile(os.environ.get("FRAMEPICK_MODEL", "4b"))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise SystemExit("현재 자동 설치는 Apple Silicon Mac용입니다.")
    assets = model.weights.parent
    assets.mkdir(mode=0o700, parents=True, exist_ok=True)
    size = model.size.upper()
    gb = (model.weight_size + model.projector_size) / 1e9
    print(
        f"Qwen3-VL {size} 모델 파일(약 {gb:.2f}GB)과 llama.cpp를 준비합니다.",
        flush=True,
    )
    base = f"https://huggingface.co/Qwen/Qwen3-VL-{size}-Instruct-GGUF/resolve/{model.revision}/"
    with TemporaryDirectory(dir=assets) as staging:
        stage = Path(staging)
        ensure_file(
            stage, model.weights, base + model.weights.name, model.weight_sha256
        )
        ensure_file(
            stage, model.projector, base + model.projector.name, model.projector_sha256
        )
    ensure_runtime()
    print(
        f"로컬 AI 준비 완료. FRAMEPICK_MODEL={model.size} ./start.sh로 실행한 뒤 "
        "AI 분석 탭을 여세요."
    )


if __name__ == "__main__":
    install()

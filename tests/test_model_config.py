"""Exercise setup with tiny fake downloads in a temporary cache."""

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

import model_config
import setup_vl
from model_config import profile


def test_profiles_keep_original_default_and_separate_assets():
    small = profile()
    large = profile("8b")
    assert small == profile("4b")
    assert model_config.BINARY == small.weights.parent / "llama-b13599/llama-server"
    assert (small.weight_size, small.projector_size) == (2497281664, 836180256)
    assert (large.weight_size, large.projector_size) == (5027784800, 1159029824)
    for model in (small, large):
        size = model.size.upper()
        assert model.model == f"Qwen3-VL-{size}-Instruct · Q4_K_M"
        assert model.weights.parent.name == f"qwen3-vl-{model.size}"
        assert model.projector.parent == model.weights.parent
        assert model.weights.name == f"Qwen3VL-{size}-Instruct-Q4_K_M.gguf"
        assert model.projector.name == f"mmproj-Qwen3VL-{size}-Instruct-F16.gguf"


@pytest.mark.parametrize("size", ["", "8B", "7b", "../8b"])
def test_reject_unknown_model_before_setup(monkeypatch, size):
    monkeypatch.setenv("FRAMEPICK_MODEL", size)
    with pytest.raises(ValueError, match="FRAMEPICK_MODEL"):
        profile(size)
    with pytest.raises(SystemExit, match="4b.*8b"):
        setup_vl.install()


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def installer(tmp_path, monkeypatch):
    monkeypatch.setattr(model_config, "_CACHE", tmp_path)
    binary = tmp_path / "qwen3-vl-4b/llama-b13599/llama-server"
    monkeypatch.setattr(setup_vl, "BINARY", binary)
    monkeypatch.setattr(setup_vl.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(setup_vl.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(setup_vl, "RUNTIME_SHA256", digest(b"archive"))
    monkeypatch.setattr(setup_vl, "BINARY_SHA256", digest(b"runtime"))
    monkeypatch.setattr(
        setup_vl,
        "LIBRARY_SHA256",
        {
            "libllama-server-impl.dylib": digest(b"server"),
            "libggml.1.dylib": digest(b"ggml"),
        },
    )
    monkeypatch.setattr(
        setup_vl,
        "profile",
        lambda size: replace(
            profile(size),
            weight_sha256=digest(b"weights"),
            projector_sha256=digest(b"projector"),
        ),
    )
    urls = []

    def run(command, check):
        assert check
        if command[0] == "curl":
            url = command[-1]
            urls.append(url)
            dest = Path(command[command.index("-o") + 1])
            if url == setup_vl.RUNTIME:
                dest.write_bytes(b"archive")
            else:
                dest.write_bytes(b"projector" if "mmproj-" in url else b"weights")
        else:
            assert command[0] == "tar"
            dest = Path(command[-1]) / binary.parent.name / binary.name
            dest.parent.mkdir()
            dest.write_bytes(b"runtime")
            dest.chmod(0o700)
            dest.with_name("libllama-server-impl.dylib").write_bytes(b"server")
            dest.with_name("libggml.1.3.0.dylib").write_bytes(b"ggml")
            dest.with_name("libggml.1.dylib").symlink_to("libggml.1.3.0.dylib")

    monkeypatch.setattr(setup_vl.subprocess, "run", run)
    return urls


def test_default_install_then_8b_reuses_verified_runtime(installer, monkeypatch):
    monkeypatch.delenv("FRAMEPICK_MODEL", raising=False)
    setup_vl.install()
    small, large = profile(), profile("8b")
    assert small.weights.read_bytes() == b"weights"
    assert not large.weights.parent.exists()
    assert setup_vl.BINARY.read_bytes() == b"runtime"
    assert installer[-1] == setup_vl.RUNTIME
    marker = setup_vl.BINARY.parent / "keep"
    marker.touch()
    installer.clear()
    monkeypatch.setenv("FRAMEPICK_MODEL", "8b")
    setup_vl.install()
    setup_vl.install()
    base = "https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct-GGUF/resolve/f982a07559d4a2f6c8744d840bf6fccab30eea96/"
    assert installer == [base + large.weights.name, base + large.projector.name]
    assert large.projector.read_bytes() == b"projector"
    assert small.weights.read_bytes() == b"weights"
    assert marker.exists()


def test_8b_only_install_and_repair(installer, monkeypatch):
    monkeypatch.setenv("FRAMEPICK_MODEL", "8b")
    setup_vl.install()
    assert not profile().weights.exists()
    assert not profile().projector.exists()
    assert setup_vl.BINARY.read_bytes() == b"runtime"
    setup_vl.BINARY.write_bytes(b"corrupted")
    installer.clear()
    setup_vl.install()
    assert setup_vl.BINARY.read_bytes() == b"runtime"
    assert installer == []


@pytest.mark.parametrize(
    "name", ["libllama-server-impl.dylib", "libggml.1.dylib", "libggml.1.3.0.dylib"]
)
def test_missing_library_repairs_from_cached_archive(installer, name):
    setup_vl.ensure_runtime()
    installer.clear()
    setup_vl.BINARY.with_name(name).unlink()
    setup_vl.ensure_runtime()
    assert (
        setup_vl.BINARY.with_name("libllama-server-impl.dylib").read_bytes()
        == b"server"
    )
    assert setup_vl.BINARY.with_name("libggml.1.dylib").read_bytes() == b"ggml"
    assert installer == []


def test_damaged_library_and_failed_repair_keep_previous_install(
    installer, monkeypatch
):
    setup_vl.ensure_runtime()
    installer.clear()
    library = setup_vl.BINARY.with_name("libggml.1.dylib")
    library.write_bytes(b"oops")
    with monkeypatch.context() as patch:
        patch.setitem(setup_vl.LIBRARY_SHA256, library.name, digest(b"bad pin"))
        with pytest.raises(SystemExit, match="라이브러리"):
            setup_vl.ensure_runtime()
    assert library.read_bytes() == b"oops"
    setup_vl.ensure_runtime()
    assert library.read_bytes() == b"ggml"
    assert installer == []


def test_bad_download_preserves_existing_file(installer, monkeypatch):
    monkeypatch.setenv("FRAMEPICK_MODEL", "8b")
    model = profile("8b")
    model.weights.parent.mkdir()
    model.weights.write_bytes(b"previous")
    monkeypatch.setattr(setup_vl, "profile", profile)
    with pytest.raises(SystemExit, match="검증"):
        setup_vl.install()
    assert model.weights.read_bytes() == b"previous"
    assert not model.projector.exists()
    assert not setup_vl.BINARY.exists()

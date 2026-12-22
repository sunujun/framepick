"""The optional encoder must stay offline and match the full precision model."""

import io

import numpy as np
import pytest
from PIL import Image

import site_siglip as sig


def split_image():
    image = Image.new("RGB", (224, 224), "red")
    image.paste("blue", (112, 0, 224, 224))
    f = io.BytesIO()
    image.save(f, "PNG")
    return f.getvalue()


def test_full_rgb_frame_normalization():
    pixels = sig._pixels(split_image())
    assert pixels.shape == (224, 224, 3) and pixels.dtype == np.float32
    np.testing.assert_array_equal(pixels[0, 0], [1, -1, -1])
    np.testing.assert_array_equal(pixels[0, -1], [-1, -1, 1])


def test_missing_or_changed_weights_are_unavailable(monkeypatch, tmp_path):
    path = tmp_path / "model.safetensors"
    monkeypatch.setattr(sig, "MODEL", path)
    monkeypatch.setattr(sig, "_mlx", lambda: pytest.fail("invalid weights reached MLX"))
    assert not sig.available()
    path.write_bytes(b"corrupt")
    assert not sig.available()
    with pytest.raises(ValueError, match="SigLIP"):
        sig.encode(split_image())


def test_empty_batch_and_invalid_input():
    empty = sig.encode_batch([])
    assert empty.shape == (0, 768) and empty.dtype == np.float32
    with pytest.raises(OSError):
        sig.encode(b"not an image")


def test_frozen_encoder_parity_and_order(monkeypatch):
    if not sig.available():
        pytest.skip("requires local SigLIP weights and Metal")
    monkeypatch.setattr(sig, "BATCH", 2)
    raw = split_image()
    b = io.BytesIO()
    Image.new("RGB", (120, 48), "green").save(b, "PNG")
    one = sig.encode(raw)
    batch = sig.encode_batch([raw, b.getvalue(), raw])
    assert batch.shape == (3, 768) and batch.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(batch, axis=1), 1, atol=1e-6)
    assert batch[0] @ one > 0.9998 and batch[-1] @ one > 0.9998
    assert batch[1] @ one < 0.97
    # First 16 components for this synthetic input, Xenova/siglip-base-patch16-224
    # FP32 vision_model.onnx revision 4649052661e53c7000355844105f8a1792088239.
    expected = [
        0.01912146,
        -0.01581026,
        -0.01813244,
        -0.00789028,
        0.00260244,
        0.03566593,
        -0.01677974,
        -0.01835945,
        -0.03645406,
        0.04608328,
        0.00745122,
        0.02026592,
        0.01757770,
        -0.01959562,
        -0.01186805,
        -0.01161371,
    ]
    np.testing.assert_allclose(one[:16], expected, atol=0.001)

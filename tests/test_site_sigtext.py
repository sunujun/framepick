"""Text embeddings tested against Xenova's independent CPU ONNX export."""

import hashlib
import json

import numpy as np
import pytest

import site_sigtext as t


def test_prompt_bank_matches_label_order():
    bank = json.loads(t.DEFAULT_PROMPTS)
    texts = t.descriptions(json.dumps(dict(reversed(list(bank.items())))))
    assert len(texts) == 60
    assert texts == [x for key in t.base.LABELS for x in bank[key]]
    assert len(set(texts)) == len(texts)


@pytest.mark.parametrize(
    "variant", ["mismatch", "short", "duplicate", "blank", "missing"]
)
def test_rejects_invalid_bank(variant):
    bank = json.loads(t.DEFAULT_PROMPTS)
    keys = t.base.LABELS
    if variant == "mismatch":
        bank[keys[1]].pop()
    if variant == "short":
        for key in keys:
            bank[key].pop()
    if variant == "duplicate":
        bank[keys[1]][0] = bank[keys[0]][0]
    if variant == "blank":
        bank[keys[0]][1] = " "
    if variant == "missing":
        del bank[keys[-1]]
    with pytest.raises(ValueError):
        t.descriptions(json.dumps(bank))


@pytest.mark.skipif(
    not t.VOCAB.exists(), reason="Run ./setup-sigtext.sh to use local vocabulary"
)
def test_pinned_tokenizer_eos_and_padding():
    first = t.descriptions(t.DEFAULT_PROMPTS)[0]
    ids = t.tokenize([first, first.upper(), "   hello!!   " * 130])
    assert ids.shape == (3, 64)
    assert (
        ids[0].tolist()
        == [262, 266, 12444, 267, 262, 266, 900, 6933, 10931, 2272, 693, 843, 10869]
        + [1] * 51
    )
    assert np.array_equal(ids[0], ids[1])
    assert ids[2][-1] == 1 and 1 not in ids[2][:-1]
    with pytest.raises(ValueError):
        t.tokenize(["!? "])


def test_text_embedding_against_fixed_fp32_reference():
    if not t.VOCAB.exists() or not t.image.available():
        pytest.skip("Use local SigLIP weights")
    v = t.encode(t.descriptions(t.DEFAULT_PROMPTS)[:2])
    assert v.shape == (2, 768) and v.dtype == np.float32
    np.testing.assert_allclose(np.linalg.norm(v, axis=1), 1, atol=1e-5)
    np.testing.assert_allclose(
        v[0, :16],
        [
            0.04722413,
            0.00186817,
            -0.00348148,
            0.00321624,
            0.02798224,
            -0.00065817,
            0.00236119,
            -0.04839811,
            -0.02395046,
            -0.02811807,
            -0.01359064,
            0.00744544,
            0.00039148,
            0.00081684,
            0.0230856,
            0.02411891,
        ],
        atol=2e-5,
    )


def test_full_export_against_independent_tokenizer_and_onnx(monkeypatch):
    verify = t.ROOT / "verify"
    model = verify / "text_model.onnx"
    if not model.is_file() or not (t.ROOT / "prompts.npz").exists():
        pytest.skip("Run ./setup-sigtext.sh --verify to include the CPU reference")
    monkeypatch.syspath_prepend(str(verify / "deps"))
    monkeypatch.syspath_prepend(str(t.image.ROOT / "verify" / "deps"))
    import onnxruntime as ort
    import tokenizers

    with model.open("rb") as f:
        assert (
            hashlib.file_digest(f, "sha256").hexdigest()
            == "3aa7fdbd20eaa8740cce17bf82913de641fcb632a768fed59f661cdcd0c32553"
        )
    raw = (t.ROOT / "prompts.json").read_bytes()
    texts = t.descriptions(raw)
    tokenizer = tokenizers.Tokenizer.from_file(str(t.ROOT / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=64)
    tokenizer.enable_padding(length=64, pad_id=1, pad_token="</s>")
    tokens = np.array([x.ids for x in tokenizer.encode_batch(texts)], dtype=np.int64)
    np.testing.assert_array_equal(tokens, t.tokenize(texts))
    sess = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    ref = np.vstack(
        [
            sess.run(["pooler_output"], {"input_ids": tokens[i : i + 16]})[0]
            for i in range(0, len(tokens), 16)
        ]
    )
    ref /= np.linalg.norm(ref, axis=1, keepdims=True)
    with np.load(t.ROOT / "prompts.npz", allow_pickle=False) as src:
        assert str(src["digest"]) == hashlib.sha256(raw).hexdigest()
        assert str(src["signature"]) == t.image.signature()
        assert tuple(src["labels"]) == t.base.LABELS
        actual = src["vectors"].reshape(-1, 768)
    np.testing.assert_allclose(np.linalg.norm(actual, axis=1), 1, atol=1e-5)
    assert np.all((ref * actual).sum(1) > 0.99999)

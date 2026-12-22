"""Request-local reuse, confidence gating and separation of object and page predictions."""

import io

import numpy as np
import pytest

import site_context as ctx
import site_siglip as siglip


def test_no_cross_request_embeddings(monkeypatch):
    calls = []

    def batch(images):
        calls.append(images)
        return np.ones((len(images), 5))

    monkeypatch.setattr(siglip, "encode_batch", batch)
    with pytest.raises(ValueError), siglip.request_vectors():
        siglip.encode(b"private").fill(0)
        assert siglip.encode(b"private")[0] == 1
        with siglip.request_vectors():
            siglip.encode(b"private")
        siglip.encode(b"private")
        raise ValueError("aborted")
    siglip.encode(b"private")
    assert len(calls) == 3


def test_context_uses_bounded_inputs_and_excludes_url_and_field_values():
    ev = {
        "title": "문서",
        "layout": ["in view: p=2, button=1", "button run"],
        "elements": ["action", "text"],
        "heading": ["문서"],
        "actions": ["run"],
    }
    x = ctx.describe(ev)
    assert x.shape == (ctx.DIM,) and np.isclose(np.linalg.norm(x), 1)
    assert np.array_equal(
        x,
        ctx.describe(
            dict(
                ev,
                url="hidden",
                objects={"items": [{"role": "input"}]},
                values=["private"],
            )
        ),
    )
    assert not ctx.describe(None).any()
    assert not ctx.describe({"heading": 3, "layout": [{}, True]}).any()
    assert not np.array_equal(x, ctx.describe(dict(ev, actions=["save"])))


def sample(**kw):
    f = io.BytesIO()
    props = {
        "context_weight": np.zeros((ctx.DIM, ctx.K * 2), dtype="f"),
        "context_bias": np.zeros(ctx.K * 2, dtype="f"),
        "context_primary": 0.12,
        "context_secondary": 0.0,
        "strict": False,
        "minimum": 0.16,
    }
    props.update(kw)
    np.savez(f, **props)
    with np.load(io.BytesIO(f.getvalue()), allow_pickle=False) as model:
        return ctx.load(model)


def test_context_abstains_on_low_margin_and_without_observations():
    v = sample()
    v.bias[0] = 0.15
    ev = {"heading": ["문서"]}
    assert not v.residual(ev, np.ones(ctx.K))[0].any()
    v.bias[0] = 0.20
    assert not v.residual({}, np.ones(ctx.K))[0].any()
    a, b = v.residual(ev, np.ones(ctx.K))
    assert a[0] > 0 and not b.any()
    other = sample(strict=True, context_bias=v.bias)
    assert not other.residual(ev, np.arange(ctx.K))[0].any()


@pytest.mark.parametrize(
    "props",
    [
        {"minimum": -1.0},
        {"context_primary": np.inf},
        {"context_secondary": -3.0},
        {"context_weight": np.zeros(2)},
        {"context_bias": np.full(ctx.K * 2, np.nan)},
        {"strict": 1},
    ],
)
def test_invalid_context_parameters(props):
    with pytest.raises(ValueError):
        sample(**props)

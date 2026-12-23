"""Rebuild the experimental policies without private captures or trained models."""

import json

import numpy as np
import pytest

import site_joint
import train_choices
import train_joint


def test_review_policy_preserves_learned_arrays(tmp_path):
    rows = []
    for i in range(24):
        path = tmp_path / f"{i}.json"
        path.write_text(json.dumps({"evidence": {"heading": [f"Sample {i}"]}}))
        image = path.with_suffix(".png")
        image.write_bytes(f"fixture {i}".encode())
        rows.append(
            {
                "path": str(path),
                "domain": f"site-{i}.example",
                "sha": train_joint.sha(image),
                "primary": "목록" if i % 2 else "도구",
                "old": "목록",
                "role": "filter" if i % 2 else "calculator",
                "prior": 0.99 if i % 2 else 0.01,
                "setting": bool(i % 2),
            }
        )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(rows))
    vectors = tmp_path / "vectors.npy"
    np.save(vectors, np.eye(len(rows), site_joint.VISUAL, dtype="f"))
    base = tmp_path / "base.npz"
    np.savez(base, version=7, enabled=False, role_cut=np.full(site_joint.K, 0.5))
    for version, keep in (("v8", False), ("v8.1", True)):
        dest = tmp_path / version
        train_joint.train(manifest, vectors, base, dest, keep_review=keep)
        meta = json.loads((dest / "model.json").read_text())
        assert meta["variant"] == version
        assert meta["digest"] == train_joint.sha(dest / "ready.npz")
    with (
        np.load(tmp_path / "v8/ready.npz", allow_pickle=False) as first,
        np.load(tmp_path / "v8.1/ready.npz", allow_pickle=False) as revised,
    ):
        assert set(revised) == set(first) | {"joint_keep_review"}
        assert revised["joint_keep_review"].item() is True
        for name in first:
            np.testing.assert_array_equal(first[name], revised[name])


def test_group_calibration_protects_observed_and_ungrouped_rows():
    labels = np.array([False, False, True, True, False, False])
    grouped = np.array([True] * 5 + [False])
    observed = np.array([False] * 4 + [True, False])
    policy = np.array([[0.0, 0.2, 0.8, 0.3, 0.2]] * 2)
    args = (labels, np.full(6, 0.6), observed, grouped, 0.5, policy, np.ones(6, bool))
    revised, result = train_choices.calibrate_grouped(
        *args, np.array([0.3, 0.4, 0.6, 0.7, 0.1, 0.1])
    )
    assert revised[1, 1] == 0.5 and policy[1, 1] == 0.2
    assert result.tolist() == [False, False, True, True, True, True]
    with pytest.raises(ValueError, match="겹칩니다"):
        train_choices.calibrate_grouped(*args, np.array([0.3, 0.6, 0.4, 0.7, 0.1, 0.1]))

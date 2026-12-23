"""Fit local relation, operation-purpose and primary corrections from past public screens."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import site_controls
import site_joint as joint


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def label(y, vocab):
    return np.array([vocab.index(v) if v in vocab else -1 for v in y])


def fit(x, rows):
    class_y = label((r["primary"] for r in rows), joint.LABELS)
    task_y = label((r["role"] for r in rows), joint.ROLES)
    settings = label((r["setting"] for r in rows), (False, True))
    fold = np.array(
        [int(hashlib.sha256(r["domain"].encode()).hexdigest(), 16) % 5 for r in rows]
    )
    if set(fold) != set(range(5)):
        raise ValueError("검증 그룹 오류")
    blocks = [
        (class_y, np.eye(joint.K)[class_y]),
        (task_y, np.eye(len(joint.ROLES))[task_y]),
        (settings, np.eye(2)[settings, 1:]),
    ]
    predictions = []
    weights = []
    summary = []
    kernels = []
    for scales in [
        (1.8, 1.0, 0.65, 0.4),
        (1.2, 1.5, 1.0, 0.65),
        (1.2, 0.7, 1.7, 1.1),
        (0.7, 1.0, 1.6, 1.6),
        (1, 1.8, 0.7, 1),
    ]:
        scale = np.repeat([*scales, 1], [*joint.WIDTHS, 1])
        kernels.append((scales, scale, (x * scale**2) @ x.T))
    for y, target in blocks:
        mask = y >= 0
        best = None
        for scales, scale, kernel in kernels:
            for penalty in (0.09, 0.45, 1.6):
                pred = np.zeros_like(target)
                for i in range(5):
                    train = mask & (fold != i)
                    gram = kernel[train][:, train]
                    fitted = np.linalg.solve(
                        gram + penalty * np.eye(len(gram)), target[train]
                    )
                    pred[fold == i] = kernel[fold == i][:, train] @ fitted
                loss = np.mean((pred[mask] - target[mask]) ** 2)
                accuracy = np.mean(
                    (
                        pred[mask].argmax(axis=1)
                        if target.shape[1] > 1
                        else pred[mask, 0] >= 0.5
                    )
                    == y[mask]
                )
                key = (float(loss), -float(accuracy))
                if best is None or key < best[0]:
                    best = key, pred, scale, kernel, scales, penalty
        (loss, neg_acc), pred, scale, kernel, scales, penalty = best
        gram = kernel[mask][:, mask]
        fitted = np.linalg.solve(gram + penalty * np.eye(len(gram)), target[mask])
        weights.append((x[mask] * scale**2).T @ fitted)
        predictions.append(pred)
        summary.append(
            {
                "n": int(mask.sum()),
                "accuracy": -neg_acc,
                "loss": loss,
                "penalty": penalty,
                "scales": scales,
            }
        )
    return np.hstack(weights), np.hstack(predictions), summary, fold


def score(y, guess):
    tp = int((y & guess).sum())
    fp = int((~y & guess).sum())
    fn = int((y & ~guess).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "f1": 2 * tp / max(1, 2 * tp + fp + fn)}


def calibrate(rows, s, seen, anchor):
    valid = np.array([i for i, r in enumerate(rows) if r["old"] and r["primary"]])
    if not len(valid):
        raise ValueError("대표 유형 기준이 필요합니다.")
    old = np.array([rows[i]["old"] for i in valid])
    actual = np.array([rows[i]["primary"] for i in valid])
    ranking = np.argsort(-s[valid, : joint.K], axis=1, kind="stable")
    guess = np.array(joint.LABELS)[ranking[:, 0]]
    gaps = np.take_along_axis(s[valid, : joint.K], ranking[:, :2], axis=1)
    margins = gaps[:, 0] - gaps[:, 1]
    original = int((old == actual).sum())
    best = None
    for threshold in (0.08, 0.12, 0.16, 0.22, 0.28, 0.36, 0.45, 0.55, 0.70, 1.0):
        updated = np.array(
            [
                joint.primary({"primary": g, "margin": m}, (threshold, 0.20), prior)[0]
                for g, m, prior in zip(guess, margins, old, strict=True)
            ]
        )
        repairs = int(((updated == actual) & (old != actual)).sum())
        regress = int(((updated != actual) & (old == actual)).sum())
        key = repairs - 1.35 * regress, -regress, threshold
        if best is None or key > best[0]:
            best = key, threshold, repairs, regress
    _, cut, fixed, lost = best
    primary = {
        "n": len(valid),
        "cut": cut,
        "before": original,
        "after": original + fixed - lost,
        "fixed": fixed,
        "regressed": lost,
    }
    select = np.array(
        [
            i
            for i, r in enumerate(rows)
            if r["prior"] is not None and r["setting"] is not None
        ]
    )
    if not len(select):
        raise ValueError("설정 판정 기준이 필요합니다.")
    prior = np.array([rows[i]["prior"] for i in select])
    truth = np.array([rows[i]["setting"] for i in select], bool)
    before = prior >= anchor
    baseline = score(truth, before)
    protect = seen[select]
    best = None
    for blend in (0.15, 0.35, 0.55, 0.75):
        sig = (
            s[select, -1] * (1 - blend)
            + s[select, joint.K : joint.K + 2].sum(axis=1) * blend
        )
        for lo in (0.0, 0.05, 0.10, 0.16, 0.22, 0.28, 0.35):
            for hi in (0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.80):
                for down in (0.10, 0.22, 0.40, 0.72):
                    for up in (0.06, 0.13, 0.20, 0.285):
                        pred = (
                            before & (protect | (sig > lo) | (prior > anchor + down))
                        ) | (~before & (sig >= hi) & (prior >= anchor - up))
                        v = score(truth, pred)
                        if v["fp"] > baseline["fp"] or v["fn"] > baseline["fn"]:
                            continue
                        regress = int(((pred != before) & (truth == before)).sum())
                        key = (v["f1"] - 0.001 * regress, -regress, -down - up, hi - lo)
                        if best is None or key > best[0]:
                            best = key, v, [lo, hi, down, up, blend]
    if not best:
        raise ValueError("설정 교차 검증을 통과하지 못했습니다.")
    return (
        np.array([cut, 0.20, *best[2]]),
        primary,
        {"n": len(select), "before": baseline, "after": best[1]},
    )


def train(manifest, vectors, base, dest, *, keep_review=False):
    rows = json.loads(manifest.read_text())
    if any(len({r[k] for r in rows}) != len(rows) for k in ("domain", "sha")):
        raise ValueError("중복 학습 데이터")
    visual = np.load(vectors, allow_pickle=False)
    feats = []
    observed = []
    for row, vec in zip(rows, visual, strict=True):
        p = Path(row["path"])
        if sha(p.with_suffix(".png")) != row["sha"]:
            raise ValueError("학습 화면이 변경됐습니다.")
        ev = json.loads(p.read_text())["evidence"]
        x, _, info = joint.encode(ev, vec)
        feats.append(x)
        observed.append(info["observed"])
    mat = np.stack(feats)
    with np.load(base, allow_pickle=False) as f:
        if int(f["version"]) != 7 or bool(f["enabled"]):
            raise ValueError("v6.2 검토 전용 모델이 필요합니다.")
        data = dict(f)
    anchor = float(data["role_cut"][site_controls.SETTING])
    weights, s, models, fold = fit(mat, rows)
    policy, main, secondary = calibrate(rows, s, np.array(observed), anchor)
    data.update(
        version=9,
        joint_weights=weights,
        joint_roles=np.array(joint.ROLES),
        joint_policy=policy,
    )
    # v8.1 has identical learned coefficients to v8. Only the fallback to
    # the existing hybrid vote changes when two uncertain votes agree.
    if keep_review:
        data["joint_keep_review"] = np.array(True)
    joint.load(data)
    dest.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(dest / "ready.npz", **data)
    np.savez_compressed(dest / "oof.npz", fold=fold, predictions=s, observed=observed)
    sig = sha(dest / "ready.npz")
    (dest / "ready.sha256").write_text(sig + "\n")
    meta = {
        "variant": "v8.1" if keep_review else "v8",
        "screens": len(rows),
        "models": models,
        "policy": policy.tolist(),
        "primary": main,
        "settings": secondary,
        "priorDigest": sha(base),
        "digest": sig,
    }
    (dest / "model.json").write_text(json.dumps(meta, indent=1))
    print(meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("manifest", "vectors", "base", "dest"):
        parser.add_argument(field, type=Path)
    parser.add_argument(
        "--keep-review",
        action="store_true",
        help="v8.1: 두 분류가 일치해도 기존 모델이 요청한 Qwen 재검토를 유지합니다.",
    )
    train(**vars(parser.parse_args()))

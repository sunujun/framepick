"""Train pixel-only object heads and an input/result relationship scorer."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.model_selection import GroupKFold

import spatial_detector as spatial
import train_ui_detector as trainer
import ui_detector as trees


def read_manifest(path):
    items = json.loads(path.read_text())
    seen = set()
    for row in items:
        if not row["group"] or not set(row.get("skip", [])) <= {"search", "banner"}:
            raise ValueError("그룹 또는 학습 제외 유형을 확인하세요.")
        if row.get("result") and not (row.get("field") and row.get("search")):
            raise ValueError("결과의 입력란과 검색창이 필요합니다.")
        for key in spatial.OBJECTS:
            box = row.get(key)
            if box is None:
                continue
            if not (
                len(box) == 4
                and all(type(n) in (int, float) and 0 <= n <= 1 for n in box)
                and min(box[2:]) > 0
                and max(box[0] + box[2], box[1] + box[3]) <= 1.000001
            ):
                raise ValueError("좌표를 확인하세요.")
        digest = hashlib.sha256((path.parent / row["image"]).read_bytes()).hexdigest()
        if digest in seen:
            raise ValueError("학습 이미지 중복")
        seen.add(digest)
    return items, hashlib.sha256("".join(sorted(seen)).encode()).hexdigest()


def extract(path, items):
    rows = []
    for i, row in enumerate(items):
        with Image.open(path.parent / row["image"]) as source:
            image = source.convert("L")
            image.thumbnail((864, 864), Image.Resampling.LANCZOS)
            b, x = spatial.features(np.asarray(image, np.int16))
        if x is None:
            raise ValueError("이미지가 너무 작습니다.")
        rows.append((b, x, np.full(len(b), i)))
    return tuple(map(np.concatenate, zip(*rows, strict=True)))


def fit_head(x, y, usable, sample, folds):
    indices = np.arange(len(y))

    def fit(mask):
        ok = mask & usable
        pos = indices[ok & y]
        neg = indices[ok & ~y]
        if not len(pos) or not len(neg):
            raise ValueError("각 분할에 객체와 배경 예시가 필요합니다.")
        if len(neg) > 30000:
            neg = np.random.default_rng(91).choice(neg, 30000, replace=False)
        subset = np.r_[pos, neg]
        return trainer.fit(
            x[subset],
            y[subset],
            np.where(y[subset], min(14, max(1, len(neg) / len(pos) / 3)), 1.0),
        )

    oof = np.zeros(len(y))
    for train, valid in folds:
        model = fit(np.isin(sample, train))
        mask = np.isin(sample, valid)
        oof[mask] = model.predict_proba(x[mask])[:, 1]
    model = fit(np.ones(len(y), dtype=bool))
    head = trainer.export(model)
    replay = {**head, "trees": [np.array(t, dtype=float) for t in head["trees"]]}
    if not np.allclose(
        trees.evaluate(replay, x), model.predict_proba(x)[:, 1], rtol=1e-6, atol=1e-7
    ):
        raise ValueError("내보낸 수치 모델이 학습 결과와 다릅니다.")
    return head, oof


def pairs(groups, overlaps, boxes, x, active):
    """Build positives and displaced, unrelated or background examples."""
    rng = np.random.default_rng(373)
    rows = []
    for i, idx in enumerate(groups):
        if not active[i]:
            continue
        b = boxes[idx]
        plausible = np.flatnonzero((b[:, 1] < 0.52) & (b[:, 3] < 0.15))
        under = np.flatnonzero((b[:, 1] > 0.035) & (b[:, 3] > 0.08))
        if not len(plausible) or not len(under):
            continue
        f, r = (overlaps[k][idx] for k in ("field", "result"))
        candidates = np.union1d(
            np.argsort(-f)[:4] if f.max() else [], rng.choice(plausible, 3)
        ).astype(int)
        blocks = np.union1d(
            np.argsort(-r)[:12] if r.max() else [], rng.choice(under, 28)
        ).astype(int)
        a, c = np.meshgrid(candidates, blocks)
        a, c = a.ravel(), c.ravel()
        features = spatial.relation_features(b, x[idx], a, c)
        positive = (f[a] >= 0.25) & (r[c] >= 0.36)
        usable = positive | (f[a] < 0.10) | (r[c] < 0.16)
        rows.append((features, positive, usable, np.full(len(a), i)))
    return tuple(map(np.concatenate, zip(*rows, strict=True)))


def train(items, inputs):
    b, x, ids = inputs
    sites = np.array([r["group"] for r in items])
    folds = list(
        GroupKFold(n_splits=5, shuffle=True, random_state=431).split(
            items, groups=sites
        )
    )
    groups = np.split(np.arange(len(ids)), np.flatnonzero(np.diff(ids)) + 1)
    if len(groups) != len(items):
        raise ValueError("학습 입력 개수가 다릅니다.")
    model = {"version": spatial.VERSION, "width": x.shape[1], "heads": {}}
    audit = {
        "groups": len(set(sites)),
        "screens": len(items),
        "proposals": len(b),
        "folds": len(folds),
    }
    overlaps = {}
    for kind in spatial.OBJECTS:
        target = np.array([row.get(kind) is not None for row in items])
        eligible = np.array(
            [
                ("banner" if kind == "banner" else "search") not in row.get("skip", [])
                for row in items
            ]
        )
        overlap = np.zeros(len(b))
        for i in np.flatnonzero(target):
            idx = groups[i]
            overlap[idx] = trees.iou(b[idx], items[i][kind])
        overlaps[kind] = overlap
        threshold = {"search": 0.54, "banner": 0.53, "result": 0.4, "field": 0.39}[kind]
        positive = overlap >= threshold
        usable = eligible[ids] & ((overlap <= 0.16) | positive)
        head, scores = fit_head(x, positive, usable, ids, folds)
        best, strict, _peaks, _ = trainer.calibration(
            scores, target & eligible, overlap, ids, eligible
        )
        head.update(threshold=best["threshold"], strict=max(strict, best["threshold"]))
        model["heads"][kind] = head
        audit[kind] = dict(
            eligible=int(eligible.sum()),
            positive=int((target & eligible).sum()),
            strict=head["strict"],
            **best,
        )
        print(kind, audit[kind], flush=True)
    rx, ry, mask, idx = pairs(groups, overlaps, b, x, eligible)
    head, scores = fit_head(rx, ry, mask, idx, folds)
    model["heads"]["relation"] = head
    audit["relation"] = {
        "pairs": int(mask.sum()),
        "positive": int(ry.sum()),
        "positive_screens": len(set(idx[ry].tolist())),
        "features": rx.shape[1],
    }
    print("relation", audit["relation"], flush=True)
    return model, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    args = parser.parse_args()
    samples, digest = read_manifest(args.manifest)
    model, report = train(samples, extract(args.manifest, samples))
    report.update(
        images_sha256=digest,
        manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(model, separators=(",", ":"), allow_nan=False) + "\n"
    )
    args.audit.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

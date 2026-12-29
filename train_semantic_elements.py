"""Fit screenshot role votes with domain-disjoint validation and OCR dropout."""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold

import semantic_elements as se


def extract(manifest, token_directory=None, jobs=1):
    """Learn from already normalized JPEGs. OCR tokens never enter the exported model."""
    import review_banner

    rows = json.loads(manifest.read_text())
    groups = {r["group"] for r in rows}
    if len(groups) < 5 or {r["role"] for r in rows} != set(se.ROLES):
        raise ValueError("5개 이상의 사이트 그룹과 5개 유형의 학습 자료가 필요합니다.")

    def one(entry):
        idx, r = entry
        image = manifest.parent / r["image"]
        raw = image.read_bytes()
        with Image.open(image) as im:
            gray = np.asarray(im.convert("L"), dtype=np.int16)
        if token_directory:
            observed = json.loads((token_directory / f"{idx:03}.json").read_text())
        else:
            observed = review_banner.scan(
                raw, lambda _: None, timeout=15, extract=se.tokens
            )
        if not isinstance(observed, list):
            raise TypeError(f"{idx}번 화면을 로컬 OCR로 읽지 못했습니다.")
        return (
            se.features(gray, observed),
            se.features(gray, None),
            hashlib.sha256(raw).hexdigest(),
        )

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        x, n, hashes = zip(*pool.map(one, enumerate(rows)), strict=True)
    if len(set(hashes)) != len(rows):
        raise ValueError("중복 이미지가 있습니다.")
    y = np.asarray([se.ROLES.index(r["role"]) for r in rows])
    sites = np.asarray([r["group"] for r in rows])
    return (
        np.vstack(x),
        np.vstack(n),
        y,
        sites,
        hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest(),
    )


def fit(x, no_text, y):
    """Use the same screenshot without recognized text at one fifth of its weight."""
    model = ExtraTreesClassifier(
        n_estimators=64,
        max_depth=12,
        min_samples_leaf=1,
        random_state=412,
        class_weight="balanced",
        max_features=0.22,
    )
    weight = np.r_[np.ones(len(y)), np.full(len(y), 0.2)]
    return model.fit(np.r_[x, no_text], np.r_[y, y], sample_weight=weight)


def pack(estimator):
    trees = []
    for tree in estimator.estimators_:
        nodes = tree.tree_
        out = []
        for i, feature in enumerate(nodes.feature):
            if feature < 0:
                weights = nodes.value[i][0]
                out.append([-1, *(weights / weights.sum()).tolist()])
            else:
                out.append(
                    [
                        int(feature),
                        float(nodes.threshold[i]),
                        int(nodes.children_left[i]),
                        int(nodes.children_right[i]),
                    ]
                )
        trees.append(out)
    return {
        "version": se.VERSION,
        "width": estimator.n_features_in_,
        "roles": list(se.ROLES),
        "trees": trees,
    }


def metrics(y, p):
    pred = p.argmax(axis=1)
    stats = {
        "correct": int(np.sum(y == pred)),
        "accuracy": float(np.mean(y == pred)),
        "macro_f1": float(f1_score(y, pred, average="macro")),
        "confusion": confusion_matrix(y, pred).tolist(),
        "thresholds": {},
    }
    for j, role in enumerate(se.ROLES):
        for cut in (0.4, 0.5, 0.6, 0.7):
            selected = (pred == j) & (p[:, j] >= cut)
            stats["thresholds"].setdefault(role, {})[str(cut)] = {
                "tp": int(np.sum(selected & (y == j))),
                "fp": int(np.sum(selected & (y != j))),
            }
    return stats


def train(x, n, y, groups):
    oof = np.zeros((len(y), len(se.ROLES)))
    muted = np.zeros_like(oof)
    splitter = GroupKFold(n_splits=5, shuffle=True, random_state=413)
    for tr, va in splitter.split(x, y, groups):
        if len(np.unique(y[tr])) != len(se.ROLES) or set(groups[tr]) & set(groups[va]):
            raise ValueError("학습 그룹과 유형 분포를 확인하세요.")
        model = fit(x[tr], n[tr], y[tr])
        oof[va] = model.predict_proba(x[va])
        muted[va] = model.predict_proba(n[va])
    fitted = fit(x, n, y)
    model = pack(fitted)
    # Test every threshold and floating-point input against sklearn before saving.
    both = np.r_[x, n]
    if not np.allclose(
        [se.predict_proba(model, row) for row in both],
        fitted.predict_proba(both),
        atol=1e-10,
        rtol=0,
    ):
        raise ValueError("내보낸 모델의 추론 값이 학습 모델과 다릅니다.")
    audit = {
        "groups": len(set(groups)),
        "screens": len(y),
        "folds": 5,
        "width": x.shape[1],
        "trees": len(model["trees"]),
        "roles": list(se.ROLES),
        "support": dict(Counter(se.ROLES[i] for i in y)),
        "validation": metrics(y, oof),
        "without_ocr": metrics(y, muted),
    }
    return model, audit


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    p.add_argument(
        "--token-directory",
        type=Path,
        help="Optional ordered token files for a frozen local training snapshot",
    )
    args = p.parse_args()
    *data, digest = extract(args.manifest, args.token_directory, args.jobs)
    model, audit = train(*data)
    audit.update(
        images_sha256=digest,
        manifest_sha256=hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
    )
    args.output.write_text(
        json.dumps(model, separators=(",", ":"), allow_nan=False) + "\n"
    )
    audit["weights_sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.audit.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n")
    print(audit["weights_sha256"], audit["validation"]["accuracy"])

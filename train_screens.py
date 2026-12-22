"""Rebuild a screen index from a reviewed manifest. Run locally from Framepick root."""

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

import screen_search as model
import vision

ROOT = Path(__file__).resolve().parent
PATH = ROOT / "artifacts" / "learning"
WEIGHTS = (
    (0.50, 0.24, 0.14, 0.12),
    (0.33, 0.23, 0.33, 0.11),
    (0.25, 0.48, 0.19, 0.08),
    (0.68, 0.12, 0.10, 0.10),
    (0.15, 0.30, 0.40, 0.15),
    (0.32, 0.14, 0.14, 0.40),
    (0.20, 0.20, 0.50, 0.10),
)
BOOST = (
    0,
    0.025,
    0.05,
    0.075,
    0.10,
    0.15,
    0.20,
    0.25,
    0.30,
    0.40,
    0.50,
    0.60,
    0.8,
    1,
    1.5,
    2,
)


def read(p):
    return json.loads(p.read_text())


def extract(entries, folder):
    docs = []
    dest = folder / "previews"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    for row in entries:
        raw = Path(row["file"]).read_bytes()
        sig = hashlib.sha256(raw).hexdigest()
        if sig != row["sha"] or row["id"] != sig[:16]:
            raise ValueError("학습 이미지의 해시가 바뀌었습니다.")
        image = model.image_data(raw)
        tmp = folder / "features" / (row["id"] + ".json")
        if tmp.exists():
            data = read(tmp)
            vector, regions = data["vector"], data["regions"]
        else:
            vector, regions, _ = vision._vision(image)
        ev = read(Path(row["side"]))["evidence"] if row.get("side") else {}
        docs.append(model.describe(image, ev, vector, regions))
        image.thumbnail((880, 660))
        image.save(dest / (row["id"] + ".jpg"), format="JPEG", quality=84)
    return docs


def folds(rows):
    # Group products sharing a domain before assigning balanced folds.
    groups = Counter(x["group"] for x in rows)
    part = [0] * 5
    owner = {}
    for key, count in sorted(groups.items(), key=lambda p: (-p[1], p[0])):
        bucket = int(np.argmin(part))
        owner[key] = bucket
        part[bucket] += count
    assigned = np.array([owner[x["group"]] for x in rows])
    for n in range(5):
        yield np.flatnonzero(assigned != n), np.flatnonzero(assigned == n)


def validation(rows, docs, y):
    n = len(rows)
    scores = {}
    matches = {}
    for train, test in folds(rows):
        state = model.channels([docs[i] for i in train])
        ix = {
            name: {t: i for i, t in enumerate(state[name + "_terms"])}
            for name in ("text", "structure")
        }
        tr = model.sim_matrix(state)
        te = np.stack([model.query_scores(state, ix, docs[i]) for i in test], axis=1)
        for w in WEIGHTS:
            a, b = model.kernel(tr, w), model.kernel(te, w)
            near = model.rank(b, y[train])
            matches.setdefault(w, np.zeros(n, bool))[test] = (
                y[train][b.argmax(axis=1)] == y[test]
            )
            for reg in (0.1, 0.5, 1.5):
                coef, intercept = model.fit(a, y[train], reg)
                pred = b @ coef + intercept
                for r in (0, 0.25, 0.50):
                    scores.setdefault((w, reg, r), np.zeros((n, len(model.LABELS))))[
                        test
                    ] = (1 - r) * pred + r * near
    return scores, matches


def corrections(truth, output, smoothing=5):
    # Estimate a regularized conditional distribution for each possible Qwen answer.
    c = len(model.LABELS)
    counts = np.zeros((c, c))
    np.add.at(counts, (output, truth), 1)
    counts += smoothing * (0.65 * np.eye(c) + 0.35 / c)
    return counts / counts.sum(axis=1, keepdims=True)


def select(rows, y, scores, matches):
    valid = np.array(
        [i for i, r in enumerate(rows) if r.get("baseline") in model.LABELS]
    )
    pred = np.array([model.LABELS.index(rows[i]["baseline"]) for i in valid])
    q = np.eye(len(model.LABELS))[pred]

    def hits(z):
        return int((z.argmax(axis=1) == y[valid]).sum())

    key = max(
        scores,
        key=lambda k: (
            hits(scores[k][valid]),
            int((scores[k].argmax(axis=1) == y).sum()),
            int(matches[k[0]][valid].sum()),
        ),
    )
    oof = scores[key][valid]
    calibrated = np.zeros_like(q)
    for train, test in folds(rows):
        a, b = np.isin(valid, train), np.isin(valid, test)
        calibrated[b] = corrections(y[valid][a], pred[a])[pred[b]]
    predictions = np.sort(oof, axis=1)
    gap = predictions[:, -1] - predictions[:, -2]
    # Prefer a faster route on ties. The final test cohort is never used here.
    plans = []
    for calibrated_prior, prior in [(False, q), (True, calibrated)]:
        for b in BOOST:
            for th in (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.6, 2.0):
                skip = gap >= th
                result = oof + b * prior * (~skip[:, None])
                plans.append((hits(result), int(skip.sum()), calibrated_prior, b, th))
    count, fast, calibrated_prior, b, threshold = max(plans)
    stats = {
        "labels": len(rows),
        "groups": len({r["group"] for r in rows}),
        "n": len(valid),
        "before": int((pred == y[valid]).sum()),
        "learned": hits(oof),
        "hybrid": count,
        "retrieved": int(matches[key[0]][valid].sum()),
        "weights": key[0],
        "reg": key[1],
        "blend": key[2],
        "boost": b,
        "calibrated": calibrated_prior,
        "threshold": threshold,
        "skipped": fast,
        "distribution": dict(Counter(r["category"] for r in rows)),
    }
    return stats


def main(folder):
    rows = read(folder / "source.json")
    y = np.array([model.LABELS.index(r["category"]) for r in rows])
    if len({r["id"] for r in rows}) != len(y) or set(y) != set(
        range(len(model.LABELS))
    ):
        raise ValueError("중복 이미지 또는 누락 유형을 확인하세요.")
    docs = extract(rows, folder)
    stats = select(rows, y, *validation(rows, docs, y))
    print(json.dumps(stats, ensure_ascii=False), flush=True)
    state = model.channels(docs)
    sim = model.kernel(model.sim_matrix(state), stats["weights"])
    coef, offset = model.fit(sim, y, stats["reg"])
    public = [{k: r[k] for k in ("id", "title", "category")} for r in rows]
    votes = [i for i, x in enumerate(rows) if x.get("baseline") in model.LABELS]
    vote_labels = [model.LABELS.index(rows[i]["baseline"]) for i in votes]
    prior = (
        corrections(y[votes], vote_labels)
        if stats["calibrated"]
        else np.eye(len(model.LABELS))
    )
    state.update(
        version=model.VERSION,
        prior=prior,
        threshold=stats["threshold"],
        coef=coef,
        offset=offset,
        y=y,
        weights=stats["weights"],
        blend=stats["blend"],
        boost=stats["boost"],
        items=json.dumps(public, ensure_ascii=False),
        classes=np.array(model.LABELS),
    )
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        output = Path(scratch) / "index.npz"
        np.savez_compressed(output, **state)
        os.chmod(output, 0o600)
        output.replace(folder / "index.npz")
    (folder / "cv.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=PATH)
    main(parser.parse_args().folder)

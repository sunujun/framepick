"""Learn a four-way screen state from independent historical reference labels.

Every outer validation batch is excluded from feature fitting, mining, and
the final fit. Each training example receives a prediction from a model which
has not seen that example's batch. Use these errors as difficult examples.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import active_state as state

SOURCES = (
    ("search50", "20261226-202229-e101c2dd", "search"),
    ("surface50", "20261226-204859-71d6e05d", "surface"),
    ("pixel50", "20261226-211518-cf7e9b70", "pixel"),
    ("pixel_check50", "20261226-213006-b40beca0", "pixel"),
    ("detector50", "20261226-215521-d20e234e", "detector"),
    ("spatial50", "20261226-222043-568261c2", "spatial"),
    ("refine50", "20261226-224403-c3169d4a", "refined"),
    ("semantic50", "20261226-230810-3cac7c60", "semantic"),
    ("utility50", "20261227-000033-60556ac6", "utility"),
    ("interior50", "20261227-002808-a4696ee5", "focus"),
    ("guarded50", "20261227-004411-0dd56c91", "focus"),
    ("origin50", "20261227-011826-bf28dd5b", "origin"),
)
NAMES = state.CLASSES
N = len(NAMES)


def reference(layer):
    if layer["search"] not in ("active", "inline", "absent") or type(layer["active"]) is not bool:
        raise ValueError("기준 레이블 오류")
    if layer["search"] == "active":
        if not layer["active"]:
            raise ValueError("열린 검색창은 활성 상태여야 합니다.")
        return 0
    if layer["active"]:
        return 1
    return 2 if layer["search"] == "inline" else 3


def current(layer):
    if layer["search_state"] == "active":
        return 0
    if layer["modal_active"]:
        return 1
    return 2 if layer["search_state"] == "inline" else 3


def history(root):
    seen, images, rows, hashes = set(), set(), [], {}
    for name, run, mode in SOURCES:
        source = (root / ".local" / "comparisons" / run / "report.json").read_bytes()
        labels = (root / "artifacts" / name / "layers.json").read_bytes()
        report, layers = json.loads(source), json.loads(labels)
        hashes[name] = {
            "report": hashlib.sha256(source).hexdigest(),
            "layers": hashlib.sha256(labels).hexdigest(),
        }
        samples = {s["id"]: s for s in report["samples"]}
        arm = report["models"][-1]
        if (
            len(samples) != 50 or len(report["samples"]) != 50 or set(layers) != set(samples)
            or report["status"] != "complete" or report["id"] != run or arm["id"] != mode
            or len(arm["rows"]) != 50 or {x["id"] for x in arm["rows"]} != set(samples)
        ):
            raise ValueError("대응하는 화면 50장과 최종 정책 기록이 필요합니다.")
        for row in arm["rows"]:
            sample = samples[row["id"]]
            host = sample["host"].lower().strip(".").removeprefix("www.")
            sha = sample["sha256"]
            if not host or not sha or host in seen or sha in images:
                raise ValueError("동일 호스트 또는 이미지가 중복되었습니다.")
            seen.add(host)
            images.add(sha)
            initial = {**row, **row.get("pre_guard_layer", {})}
            observations = {key: initial.get(key) for key in state.OBSERVATIONS}
            rows.append((name, row["id"], observations, reference(layers[row["id"]])))
    return rows, hashes


def fit(train, weights=None):
    vec = DictVectorizer()
    x = vec.fit_transform([state.features(r) for _, _, r, _ in train])
    y = [k for _, _, _, k in train]
    reg = LogisticRegression(alpha=1, max_iter=400, tol=1e-6)
    reg.fit(x, y, sample_weight=weights)
    if list(reg.classes_) != list(range(N)):
        raise ValueError("학습 묶음에 모든 유형이 필요합니다.")
    return {
        "version": state.VERSION, "classes": list(NAMES), "bias": reg.intercept_.tolist(),
        "weights": dict(zip(vec.feature_names_, reg.coef_.T.tolist(), strict=True)),
    }, reg.predict_proba(x)


def splits(rows):
    for source in sorted({x[0] for x in rows}):
        train = [x for x in rows if x[0] != source]
        test = [(i, x) for i, x in enumerate(rows) if x[0] == source]
        yield train, test


def classify(row, model):
    return list(state.predict(row, model).values())


def challenge(y, p):
    """Distinguish false openings from misses, including wrong dialog type."""
    guess = int(np.argmax(p))
    if guess == y:
        return "clear", 1.0
    if guess in (0, 1):
        return "false_" + NAMES[guess], 2.0
    if y in (0, 1):
        return "miss_" + NAMES[y], 1.2
    return "background_confusion", 1.0


def mine(rows):
    hard = [None] * len(rows)
    for train, test in splits(rows):
        estimator, _ = fit(train)
        for i, (_, _, obs, y) in test:
            p = classify(obs, estimator)
            kind, weight = challenge(y, p)
            hard[i] = {"probabilities": p, "kind": kind, "weight": weight}
    return hard


def weighted(rows):
    hard = mine(rows)
    model, sklearn_prob = fit(rows, [v["weight"] for v in hard])
    if not np.allclose(sklearn_prob, [classify(x[2], model) for x in rows], rtol=0, atol=1e-10):
        raise ValueError("내보낸 모델 점수가 학습 모델과 다릅니다.")
    return model, hard


def diagnostics(truth, guesses):
    t, g = np.array(truth), np.array(guesses)
    out = dict(n=len(t), correct=int(np.sum(t == g)))
    f1 = []
    for k, label in enumerate((*NAMES, "blocking")):
        ys = t == k if k < N else t < 2
        ps = g == k if k < N else g < 2
        hits, fp = int(sum(ys & ps)), int(sum(~ys & ps))
        score = 2 * hits / max(1, int(sum(ys)) + hits + fp)
        out[label] = dict(n=int(sum(ys)), hits=hits, fp=fp, f1=score)
        if k < N:
            f1.append(score)
    out["macro_f1"] = sum(f1) / N
    return out


def summarize(items):
    y = [r["truth"] for r in items]
    return {k: diagnostics(y, [r[k] for r in items]) for k in ("initial", "plain", "mined")}


def train(rows, hashes):
    oof = []
    for train, test in splits(rows):
        model, _ = weighted(train)
        base, _ = fit(train)
        for _, (name, idx, obs, y) in test:
            p = classify(obs, model)
            oof.append(dict(source=name, sample=idx, truth=y, initial=current(obs),
                            plain=int(np.argmax(classify(obs, base))), mined=int(np.argmax(p)),
                            probabilities=p))
    model, hard = weighted(rows)
    cuts = {}
    for cut in (0.5, 0.6, 0.7, 0.8, 0.9):
        chosen = [
            r["mined"] if max(r["probabilities"]) >= cut else r["initial"]
            for r in oof
        ]
        cuts[str(cut)] = diagnostics([r["truth"] for r in oof], chosen)
    for result, record in zip(hard, rows, strict=True):
        result.update(source=record[0], sample=record[1])
    audit = dict(
        classes=NAMES, features=len(model["weights"]), sources=hashes, folds=len(hashes),
        method="Leave each prior batch out. Mine only the outer training pool with inner leave-one-batch-out predictions.",
        weighting=dict(Counter(x["kind"] for x in hard)),
        held_out=summarize(oof),
        threshold_sweep=cuts,
        recent_with_role=summarize([x for x in oof if x["source"] in {
            "semantic50", "utility50", "interior50", "guarded50", "origin50"
        }]),
        note="Historical controls use each archived policy's pre-guard layer. Threshold sweeps are development estimates, not independent test results.",
        per_batch={b: summarize([r for r in oof if r["source"] == b]) for b in hashes},
    )
    return model, audit, hard, oof


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).parent)
    p.add_argument("--output", type=Path, default=state.WEIGHTS)
    p.add_argument("--audit-dir", type=Path, default=Path("artifacts/state_fit"))
    args = p.parse_args()
    model, audit, hard, oof = train(*history(args.root))
    args.output.write_text(json.dumps(model, sort_keys=True, allow_nan=False) + "\n")
    args.audit_dir.mkdir(parents=True, exist_ok=True)
    audit["weights_sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    for name, obj in (("audit", audit), ("mining", hard), ("oof", oof)):
        (args.audit_dir / f"{name}.json").write_text(
            json.dumps(obj, indent=2, allow_nan=False) + "\n"
        )
    print(audit["weighting"])
    print(audit["held_out"])


if __name__ == "__main__":
    main()

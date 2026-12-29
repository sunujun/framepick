"""Nested cross-fitting for proposals from a frozen state estimator.

The inner fit never shares a collection batch with its gate example *or*
the outer validation batch. joint50 is a chronological diagnostic: its
archived base estimates are out of sample for both models during evaluation.
"""
import hashlib
import itertools
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import joint_state
import review_joint
import train_joint_state as upstream

ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "artifacts" / "retention_fit"
RECENT = ("joint50", "20261227-030542-22936a37", "joint")
SOURCES = (*upstream.SOURCES, RECENT)
CLASSES = joint_state.CLASSES


def history():
    sources, records, images, hosts = {}, [], set(), set()
    for name, run, mode in SOURCES:
        folder = ROOT / ".local" / "comparisons" / run
        raw = (folder / "report.json").read_bytes()
        reference = (ROOT / "artifacts" / name / "layers.json").read_bytes()
        report, layers = json.loads(raw), json.loads(reference)
        arm = report["models"][-1]
        samples = {s["id"]: s for s in report["samples"]}
        if (report["status"] != "complete" or report["id"] != run or arm["id"] != mode
                or arm["status"] != "complete" or len(samples) != 50 or len(arm["rows"]) != 50
                or set(samples) != set(layers) or {r["id"] for r in arm["rows"]} != set(samples)):
            raise ValueError("Malformed archive")
        sources[name] = dict(report=hashlib.sha256(raw).hexdigest(), layers=hashlib.sha256(reference).hexdigest())
        for row in arm["rows"]:
            sample = samples[row["id"]]
            host = sample["host"].lower().strip(".").removeprefix("www.")
            sha = sample["sha256"]
            if (not host or not sha or host in hosts or sha in images or row["error"]
                    or sample["label"] != row["label"]):
                raise ValueError("Duplicate or invalid observation")
            hosts.add(host)
            images.add(sha)
            ref = layers[row["id"]]
            truth = ("search" if ref["search"] == "active" else "modal" if ref["active"]
                     else "banner" if ref["banner"] else "page")
            clean = {k: v for k, v in row.items() if k not in ("label", "host", "url")}
            records.append(dict(source=name, truth=truth, obs=clean, folder=folder, sha=sha))
    # Replay missing geometric observations from the same archived image.
    with ThreadPoolExecutor(max_workers=2) as pool:
        fs = list(pool.map(upstream.sample, [(r["folder"],r["obs"],r["sha"]) for r in records]))
    return sources, records, fs


def replay(row, probabilities):
    states = dict(zip(CLASSES, map(float, probabilities), strict=True))
    legacy = ("search" if row["search_state"] == "active" else "modal" if row["modal_active"]
              else "inline" if row["search_state"] == "inline" else "other")
    r = dict(row, state_choice=row.get("initial_state", row.get("state_choice", legacy)),
             is_banner=row.get("initial_banner", row["is_banner"]))
    for key in ("interior_box", "panel_box", "field_box", "region_kind", "element_role",
                "search_signal", "task_signal"):
        r.setdefault(key, None)
    state, banner = review_joint.resolve(r, states)
    r.update(state_choice=state, is_banner=banner)
    return r, states


def crossfit(records, features):
    groups = np.array([r["source"] for r in records])
    y = np.array([CLASSES.index(r["truth"]) for r in records])
    prior = [name for name, _, _ in upstream.SOURCES]
    current = groups == RECENT[0]
    # One model per unordered pair can furnish the two inner folds. Mapping
    # the feature names once is target-free. Sparse all-zero training columns
    # have exactly zero weight.
    x = DictVectorizer().fit_transform(features)
    outside = np.zeros((len(groups), len(CLASSES)))
    inner = {batch: np.zeros_like(outside) for batch in prior}
    for n in (1, 2):
        for pair in itertools.combinations(prior, n):
            held = np.isin(groups, pair)
            train = ~(held | current)
            lr = LogisticRegression(alpha=1/.55, max_iter=800, tol=1e-6).fit(x[train], y[train])
            assert lr.classes_.tolist() == list(range(len(CLASSES)))
            if n == 1:
                outside[held] = lr.predict_proba(x[held])
            else:
                a, b = pair
                for outer, nested in ((a,b), (b,a)):
                    ix = groups == nested
                    inner[outer][ix] = lr.predict_proba(x[ix])
    for i in np.flatnonzero(current):
        row = records[i]["obs"]
        p = joint_state.predict(row)
        assert all(abs(row["joint_"+k] - p[k]) < 1e-7 for k in CLASSES[:3])
        outside[i] = [p[k] for k in CLASSES]
        rr, _ = replay(row, outside[i])
        assert rr["state_choice"] == row["state_choice"] and rr["is_banner"] == row["is_banner"]
    return groups, outside, inner


def examples(records, probabilities):
    import retention_gate as gate
    for i, r in enumerate(records):
        if not np.any(probabilities[i]):
            continue
        row, p = replay(r["obs"], probabilities[i])
        keep, raw = gate.incumbent(row), max(p, key=p.get)
        yield dict(name=r["source"], sample=row["id"], obs=row, p=p, truth=r["truth"], keep=keep, raw=raw)


def fit(rows):
    import retention_gate as gate
    # If both proposals were wrong there is no supervised preference.
    conflicts = [r for r in rows if r["raw"] != r["keep"] and r["truth"] in (r["raw"],r["keep"])
                 and r["obs"].get("retry_status") != "changed"]
    count = len(conflicts)
    # A modest auxiliary weight on the strongest alternative when both
    # policies agreed helps estimate positional evidence beyond rare conflicts.
    weights = [1.] * count
    for r in rows:
        if r["raw"] != r["keep"] or r["obs"].get("retry_status") == "changed":
            continue
        second = sorted(CLASSES, key=r["p"].get, reverse=True)[1]
        if r["truth"] not in (r["raw"], second):
            continue
        obs = dict(r["obs"], state_choice=second if second in ("modal", "search") else "other",
                   is_banner=second == "banner")
        conflicts.append(dict(r, obs=obs, keep=second))
        weights.append(.2)
    v = DictVectorizer()
    x = v.fit_transform([gate.features(r["obs"], r["p"]) for r in conflicts])
    y = [int(r["truth"] == r["raw"]) for r in conflicts]
    lr = LogisticRegression(alpha=3., max_iter=400, tol=1e-8).fit(x,y,sample_weight=weights)
    model = dict(version=1, bias=lr.intercept_[0].item(), threshold=.55,
                 weights=dict(zip(v.feature_names_, lr.coef_[0].tolist(), strict=True)))
    pred = [gate.evaluate(r["obs"],r["p"],model)[1] for r in conflicts]
    assert np.allclose(lr.predict_proba(x)[:,1], pred, atol=6e-7)
    return model, dict(conflicts=count, override=sum(y[:count]), keep=count-sum(y[:count]), auxiliary=len(y)-count)


def metrics(rows):
    out = {"n": len(rows)}
    for key in ("keep", "raw", "decision"):
        s = dict(correct=sum(r[key] == r["truth"] for r in rows),
                 changed=sum(r[key] != r["keep"] for r in rows),
                 fixed=sum(r["keep"] != r["truth"] == r[key] for r in rows),
                 harmed=sum(r["keep"] == r["truth"] != r[key] for r in rows))
        for c in CLASSES:
            s[c] = dict(tp=sum(r[key] == c == r["truth"] for r in rows),
                        fp=sum(r[key] == c != r["truth"] for r in rows),
                        fn=sum(r[key] != c == r["truth"] for r in rows))
        out[key] = s
    return out


def run(sources, records, groups, probabilities, inner):
    import retention_gate as gate
    oof = list(examples(records, probabilities))
    results = []
    for name, _, _ in SOURCES:
        if name == RECENT[0]:
            train = [r for r in oof if r["name"] != name]
        else:
            train = list(examples(records, inner[name]))
        assert all(r["name"] not in (name, RECENT[0]) for r in train)
        classifier, _ = fit(train)
        for r in oof:
            if r["name"] != name:
                continue
            c, score, apply = gate.evaluate(r["obs"], r["p"], classifier)
            results.append(dict(source=name, sample=r["sample"], keep=r["keep"], raw=c, truth=r["truth"],
                                score=score, decision=c if apply else r["keep"]))
    assert len(results) == len(groups) == len({(r["source"], r["sample"]) for r in results})
    model, fitstats = fit(oof)
    return results, model, fitstats


def save(sources, results, model, fitstats):
    import retention_gate as gate
    gate.WEIGHTS.write_text(json.dumps(model, sort_keys=True, allow_nan=False)+"\n")
    gate.load.cache_clear()
    audit = dict(
        folds=len(sources), sources=sources,
        classes=list(CLASSES), fit=fitstats, threshold=model["threshold"],
        held_out=metrics(results),
        historical_nested=metrics([r for r in results if r["source"] != RECENT[0]]),
        chronological=metrics([r for r in results if r["source"] == RECENT[0]]),
        method=("Development estimate. 15 historical outer folds, leave one 50-screen batch out. "
                "Each inner state model excludes the outer batch and the inner batch. "
                "The recent 50 use the archived frozen base; their labels enter only the final gate refit. "
                "Earlier policy states are reconstructed from stored decisions. Older archive fields vary. "
                "Frozen upstream proposal detectors were not retrained, so this is conditional replay, "
                "not independent end-to-end evaluation. No host, sample ID or target enters features."),
        objective=("Conditional preference, not absolute state probability. Logistic regression, alpha 3. "
                   "Changed retries remain locked. Skip pairs when neither state is correct. "
                   "Auxiliary runner-up comparisons on agreements have weight 0.2. "
                   "The 0.55 acceptance bar favors retaining uncertain incumbents. "
                   "Gate designs and thresholds were explored on these development folds."),
        weights_sha256=hashlib.sha256(gate.WEIGHTS.read_bytes()).hexdigest(),
        signature=gate.signature(), base_signature=joint_state.signature(),
        by_source={name:metrics([r for r in results if r["source"] == name]) for name in sources},
        conflicts=[r for r in results if r["raw"] != r["keep"]])
    AUDIT.mkdir(exist_ok=True, parents=True)
    (AUDIT/"audit.json").write_text(json.dumps(audit, indent=2, allow_nan=False)+"\n")
    print(audit["held_out"])


def train():
    sources, records, features = history()
    groups, probabilities, inner = crossfit(records, features)
    save(sources, *run(sources, records, groups, probabilities, inner))


if __name__ == "__main__":
    train()

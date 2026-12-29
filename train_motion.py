"""Fit a temporal forest and an out-of-domain pairwise challenger to the retained state.

All captures live outside git. Archived foreground observations use batch-held-out
joint predictions. New visual-only pairs have no fabricated Qwen scores.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

import compare_store
import joint_state
import motion_gate as gate
import motion_state as state
import retention_gate
import train_retention_gate as history

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "artifacts/motion_fit"
RECENT = ("transition50", "20261227-032346-631159d2")


def read(p):
    return json.loads(p.read_bytes())


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False)+"\n")
    tmp.replace(path)


def archived():
    _, records, features = history.history()
    _, scores, _ = history.crossfit(records, features)
    rows = list(history.examples(records, scores))
    for row, record in zip(rows, records, strict=True):
        row["sha"] = record["sha"]
        row["path"] = str((record["folder"]/"images"/(row["sample"]+".jpg")).relative_to(ROOT))
    name, run = RECENT
    folder = ROOT/".local"/"comparisons"/run
    report = read(folder/"report.json")
    refs = read(ROOT/"artifacts"/name/"layers.json")
    assert report["models"][0]["id"] == "joint" and report["status"] == "complete"
    for row,s in zip(report["models"][0]["rows"], report["samples"], strict=True):
        r = {k:v for k,v in row.items() if k not in ("label","host","url")}
        ref = refs[r["id"]]
        truth = "search" if ref["search"] == "active" else "modal" if ref["active"] else "banner" if ref["banner"] else "page"
        p = joint_state.predict(r)
        rows.append(dict(name=name, sample=r["id"], obs=r, p=p, truth=truth,
                         keep=retention_gate.incumbent(r), raw=max(p,key=p.get),
                         sha=s["sha256"], path=str((folder/"images"/(r["id"]+".jpg")).relative_to(ROOT))))
    return rows


def historical_pairs(rows):
    sources = {}
    for row in rows:
        name, sid = row["name"], row["sample"]
        base = ROOT/"artifacts"/name/"data"
        if name not in sources:
            sources[name] = ({s["id"]:s for s in read(base/"provenance.json")["evidence"]},
                             read(base/"search-evidence.json"))
        catalog, events = sources[name]
        domain = catalog[sid]["domain"]
        image = ROOT/row["path"]
        assert hashlib.sha256(image.read_bytes()).hexdigest() == row["sha"]
        prev = events[sid].get("beforeImage")
        active = row["truth"] == "search"
        if prev and (active or name == RECENT[0]):
            yield domain, base/prev, image, "open" if active else "control", "archive", row
        # Static copies augment BOTH states. A zero difference cannot define the label.
        if not prev or active:
            yield domain, image, image, "stay" if active else "control", "static_copy", row


def captures():
    base = OUT/"data"
    for sample,proof in zip(read(base/"pairs.json"), read(base/"validated.json"), strict=True):
        assert (sample["kind"],sample["domain"]) == (proof["kind"],proof["domain"])
        assert hashlib.sha256((base/proof["proof"]).read_bytes()).hexdigest() == proof["proof_hash"]
        if sample["kind"] == "banner":
            frame = next(v for v in read(base/proof["proof"])["states"].values() if v["file"] == sample["after"])
            if frame["diff"]["outside"] > 0:
                continue
        assert sample["kind"] in state.KINDS
        files = [(base/sample[k]).resolve() for k in ("before","after")]
        assert all(p.is_relative_to(base) for p in files)
        for key,p in zip(("before","after"),files,strict=True):
            assert hashlib.sha256(p.read_bytes()).hexdigest() == proof[key]
        yield sample["domain"], *files, sample["kind"], "recapture", None


def extract(entry):
    domain,a,b,kind,source,ref = entry
    def fetch(p):
        return p.read_bytes() if p.suffix == ".jpg" else compare_store.normalize(p)
    left = fetch(a)
    right = left if a == b else fetch(b)
    _, x = state.features(left, right)
    if x is None:
        return None
    return dict(domain=domain, kind=kind, source=source, ref=ref, x=x,
                digests=[hashlib.sha256(i).hexdigest() for i in (left,right)])


def forest(x,y,w):
    return RandomForestClassifier(n_estimators=96, max_depth=10, min_samples_leaf=3,
             max_features="sqrt", random_state=174, n_jobs=2).fit(x,y,sample_weight=w)


def export(model):
    trees = []
    for estimator in model.estimators_:
        t = estimator.tree_
        tree = []
        for i,f in enumerate(t.feature):
            if f < 0:
                values = t.value[i,0]
                tree.append([-1, *(values/values.sum()).tolist()])
            else:
                tree.append([int(f),float(t.threshold[i]),int(t.children_left[i]),int(t.children_right[i])])
        trees.append(tree)
    return dict(version=1, classes=state.KINDS, size=int(model.n_features_in_), trees=trees)


def contrasts(records, predictions):
    for sample, probabilities in zip(records, predictions, strict=True):
        event, r = sample["kind"], sample["ref"]
        ob = dict(state.describe(probabilities), change_ratio=float(sample["x"][0]))
        if r is None or sample["source"] == "recapture":
            # The visual annotations establish search status only. No label for
            # the underlying page or any Qwen variable is inferred here.
            yield gate.features("page","search",ob), int(event in ("open","stay")), .65
            if event == "banner":
                yield gate.features("page","banner",ob), 1, .65
            if r is None:
                continue
        row, p, keep, truth = r["obs"], r["p"], r["keep"], r["truth"]
        if row.get("retry_status") == "changed":
            continue
        rival = max((k for k in p if k != keep),key=p.get)
        for c in dict.fromkeys([rival, "search"]):
            if c == keep or truth not in (c,keep):
                continue
            important = c == r["raw"] or (c == "search" and truth == c)
            w = (1. if important else .17) * (.6 if sample["source"] == "static_copy" else 1.)
            yield gate.features(keep,c,ob,row,p), int(c == truth), w


def train():
    OUT.mkdir(exist_ok=True)
    cache = OUT/"foreground.json"
    if not cache.exists():
        write(cache,archived())
    rows = read(cache)
    assert len(rows) == 850 and {r["name"] for r in rows} == {s[0] for s in history.SOURCES} | {RECENT[0]}
    entries = [*historical_pairs(rows), *captures()]
    with ThreadPoolExecutor(max_workers=3) as pool:
        raw = [r for r in pool.map(extract, entries) if r]
    recs,seen = [],set()
    # Native pairs take precedence over copies of identical frames. Attach
    # archived state evidence to an identical post-image, never by site alone.
    attached = {r["digests"][1]: r["ref"] for r in raw if r["ref"]}
    for r in sorted(raw, key=lambda z:z["source"]=="static_copy"):
        ref = attached.get(r["digests"][1])
        if not r["ref"] and ref and (r["kind"] in ("open","stay")) == (ref["truth"]=="search"):
            r["ref"] = ref
        key = tuple(r["digests"])
        if key not in seen:
            recs.append(r)
            seen.add(key)
    x = np.vstack([v["x"] for v in recs])
    groups = np.array([v["domain"] for v in recs])
    y = np.array([state.KINDS.index(v["kind"]) for v in recs])
    real = np.array([v["source"] != "static_copy" for v in recs])
    print("pairs",len(y),"real",Counter(y[real].tolist()),flush=True)
    def fit(idx):
        w = np.where(real[idx],1.,.20)
        totals = np.bincount(y[idx],weights=w,minlength=5)
        assert min(totals) > 0
        return forest(x[idx],y[idx],w/np.sqrt(totals[y[idx]]))
    probs = np.zeros((len(y),5))
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(groups[a]).isdisjoint(groups[b])
        probs[b] = fit(a).predict_proba(x[b])
    table = np.zeros((5,5),dtype=int)
    np.add.at(table,(y[real],probs[real].argmax(1)),1)
    forest_model = fit(np.arange(len(y)))
    visual = export(forest_model)
    assert np.allclose([state.score(v,visual) for v in x],forest_model.predict_proba(x))
    feats, labels, weights = zip(*contrasts(recs,probs))
    vec = DictVectorizer()
    a = vec.fit_transform(feats)
    reg = LogisticRegression(alpha=2., fit_intercept=False, max_iter=500, tol=1e-8)
    reg.fit(a,labels,sample_weight=weights)
    # A false replacement costs twice as much as an unresolved disagreement.
    model = dict(version=1, threshold=round(2/3,6),
                 weights=dict(zip(vec.feature_names_,reg.coef_[0].tolist(),strict=True)))
    assert np.allclose([gate.score(f,model) for f in feats],reg.predict_proba(a)[:,1],atol=6e-7)
    write(state.WEIGHTS,visual)
    write(gate.WEIGHTS,model)
    state.load.cache_clear()
    gate.load.cache_clear()
    counts = {s:Counter(r["kind"] for r in recs if r["source"]==s) for s in ("archive","recapture","static_copy")}
    facts = dict(counts=counts, groups=len(set(groups)), real=int(real.sum()), augmented=int((~real).sum()),
                 order=state.KINDS, folds=6, heldout_real_confusion=table.tolist(),
                 heldout_real_accuracy=float(table.trace()/table.sum()), observations=len(rows),
                 pairs_sha256=hashlib.sha256((OUT/"data/pairs.json").read_bytes()).hexdigest(),
                 threshold=model["threshold"], comparisons=len(labels), prefer_candidate=sum(labels),
                 state_signature=state.signature(), gate_signature=gate.signature(),
                 method="Motion forest scores held out by domain for gate training. Augmented static pairs on both sides excluded from forest metrics. Gate fit is conditional on frozen visual and archived out-of-batch state proposals. No inference from URL, action logs or DOM.")
    write(OUT/"audit.json",facts)
    write(OUT/"domains.json",sorted(set(groups)))
    write(OUT/"digests.json",sorted({d for r in recs for d in r["digests"]}))
    print(facts)


if __name__ == "__main__":
    train()

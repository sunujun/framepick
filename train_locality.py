"""Train the local and global branches on identical domain splits, then fuse their out-of-fold scores."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import numpy as np

import train_motion as old
import locality_state as vision
import motion_state as state
import locality_gate as gate
from concurrent.futures import ThreadPoolExecutor
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
import compare_store
import retention_gate

ROOT = old.ROOT
OUT = ROOT / "artifacts/locality_fit"
RECENT = ROOT / ".local/comparisons/20261227-034542-4ef9eaa4"
LAST = ROOT / "artifacts/motion50"
read, write = old.read, old.write


def entries():
    if not (old.OUT/"foreground.json").exists():
        write(old.OUT/"foreground.json",old.archived())
    yield from old.historical_pairs(read(old.OUT/"foreground.json"))
    yield from old.captures()
    record = read(RECENT/"report.json")
    refs = read(LAST/"layers.json")
    kinds = read(LAST/"conditions.json")
    prov = read(LAST/"data/provenance.json")["evidence"]
    for row,s,meta in zip(record["models"][0]["rows"],record["samples"],prov,strict=True):
        key=s["id"]
        assert key==row["id"]==meta["id"]
        r={k:v for k,v in row.items() if k not in ("label","host","url")}
        r.update(row["prior_surface"],predicted=row["before_transition"])
        ref=refs[key]
        truth="search" if ref["search"]=="active" else "modal" if ref["active"] else "banner" if ref["banner"] else "page"
        p={k:r["joint_"+k] for k in ("search","modal","banner")}
        p["page"]=max(0.,1-sum(p.values()))
        data=dict(name="motion50",sample=key,obs=r,p=p,truth=truth,keep=retention_gate.incumbent(r),
                  raw=max(p,key=p.get),sha=s["sha256"])
        a,b=[RECENT/"images"/(key+t) for t in (".before.jpg",".jpg")]
        for path,k in [(a,"before_sha256"),(b,"sha256")]:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==s[k]
        yield meta["domain"],a,b,kinds[key],"motion50",data


def image(path):
    return path.read_bytes() if path.suffix==".jpg" else compare_store.normalize(path)


def cache_key(raw):
    return hashlib.sha256(raw).hexdigest()


def detection(path):
    raw=image(path)
    key=cache_key(raw)
    dest=OUT/"proposals"/(key+".json")
    if not dest.exists():
        tmp=dest.with_suffix("."+str(__import__("os").getpid()))
        tmp.write_text(json.dumps(vision.locate(raw)))
        tmp.replace(dest)
    return key


def prepare():
    from concurrent.futures import ProcessPoolExecutor
    (OUT/"proposals").mkdir(parents=True,exist_ok=True)
    paths=sorted({p for _,a,b,*_ in entries() for p in (a,b)})
    detector = hashlib.sha256((ROOT/"refined_detector.py").read_bytes()+
                              (ROOT/"models/refined_regions.json").read_bytes()+
                              (ROOT/"locality_state.py").read_bytes()).hexdigest()
    marker = OUT/"detector.sha256"
    if marker.exists() and marker.read_text()!=detector:
        for f in (OUT/"proposals").glob("*.json"):
            f.unlink()
    marker.write_text(detector)
    print(len(paths),"input files",flush=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        keys=list(pool.map(detection,paths,chunksize=6))
    print(len(set(keys)),"detector passes",flush=True)


def extract(entry):
    domain,a,b,kind,source,ref = entry
    left = image(a)
    right = left if a==b else image(b)
    digests = [cache_key(i) for i in (left,right)]
    proposals = [read(OUT/"proposals"/(d+".json")) for d in digests]
    result = vision.features(left,right,proposals)
    if result is not None:
        _,x,z,info = result
        return dict(domain=domain,kind=kind,source=source,ref=ref,x=x,z=z,info=info,digests=digests)


def contrasts(records, predictions):
    for sample, probabilities in zip(records, predictions, strict=True):
        event, r = sample["kind"], sample["ref"]
        ob = dict(state.describe(probabilities), **sample["info"],
                  scene_stay=sample["scene_stay"], local_stay=sample["local_stay"],
                  change_ratio=float(sample["x"][0]))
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
    prepare()
    with ThreadPoolExecutor(max_workers=3) as pool:
        raw = [r for r in pool.map(extract, entries()) if r]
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
    available = np.array([r["z"] is not None for r in recs])
    blank = np.zeros_like(next(r["z"] for r in recs if r["z"] is not None))
    z = np.vstack([r["z"] if r["z"] is not None else blank for r in recs])
    def fit(data,idx):
        w = np.where(real[idx],1.,.20)
        totals = np.bincount(y[idx],weights=w,minlength=5)
        assert min(totals)>0,totals
        return old.forest(data[idx],y[idx],w/np.sqrt(totals[y[idx]]))
    g = np.zeros((len(y),5))
    v = np.zeros_like(g)
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(groups[a]).isdisjoint(groups[b])
        g[b] = fit(x,a).predict_proba(x[b])
        local = b[available[b]]
        v[local] = fit(z,a[available[a]]).predict_proba(z[local])
    # One convex weight from real, held-out predictions. The test batch is
    # not available to either detector, either forest, or this calibration.
    v[~available] = g[~available]
    valid = available & real
    delta = (v-g)[valid]
    target = (np.eye(5)[y]-g)[valid]
    w = 1/np.bincount(y[valid])[y[valid],None]
    alpha = float(np.clip(np.sum(delta*target*w)/max(1e-8,np.sum(delta*delta*w)),.1,.9))
    probs = g + alpha*(v-g)
    for i,r in enumerate(recs):
        r.update(scene_stay=round(float(g[i,1]),7),local_stay=round(float(v[i,1]),7) if available[i] else None)
    table = np.zeros((5,5),dtype=int)
    np.add.at(table,(y[real],probs[real].argmax(1)),1)
    visual = dict(version=1,alpha=alpha)
    for name,data,idx in [("scene",x,np.arange(len(y))),("local",z,np.flatnonzero(available))]:
        model = fit(data,idx)
        visual[name] = old.export(model)
        assert np.allclose([state.score(t,visual[name]) for t in data[idx]],model.predict_proba(data[idx]))
    feats, labels, weights = zip(*contrasts(recs,probs))
    vec = DictVectorizer()
    a = vec.fit_transform(feats)
    reg = LogisticRegression(alpha=2., fit_intercept=False, max_iter=500, tol=1e-8)
    reg.fit(a,labels,sample_weight=weights)
    # A false replacement costs twice as much as an unresolved disagreement.
    model = dict(version=1, threshold=round(2/3,6),
                 weights=dict(zip(vec.feature_names_,reg.coef_[0].tolist(),strict=True)))
    assert np.allclose([gate.score(f,model) for f in feats],reg.predict_proba(a)[:,1],atol=6e-7)
    write(vision.WEIGHTS,visual)
    write(gate.WEIGHTS,model)
    vision.load.cache_clear()
    gate.load.cache_clear()
    counts = {s:Counter(r["kind"] for r in recs if r["source"]==s) for s in ("archive","recapture","static_copy","motion50")}
    facts = dict(counts=counts, groups=len(set(groups)), real=int(real.sum()), augmented=int((~real).sum()),
                 order=state.KINDS, folds=6, heldout_real_confusion=table.tolist(),
                 heldout_real_accuracy=float(table.trace()/table.sum()), observations=900,
                 local_weight=alpha,covered_real=int(valid.sum()),covered=int(available.sum()),
                 heldout_scene=float((g[real].argmax(1)==y[real]).mean()),
                 heldout_local_covered=float((v[valid].argmax(1)==y[valid]).mean()),
                 pairs_sha256=hashlib.sha256((old.OUT/"data/pairs.json").read_bytes()).hexdigest(),
                 threshold=model["threshold"], comparisons=len(labels), prefer_candidate=sum(labels),
                 state_signature=vision.signature(), gate_signature=gate.signature(),
                 method="Scene and local scores held out by domain for gate training. Augmented static pairs on both sides excluded from forest metrics. Gate fit is conditional on frozen visual and archived out-of-batch state proposals. No inference from URL, action logs or DOM.")
    write(OUT/"audit.json",facts)
    write(OUT/"domains.json",sorted(set(groups)))
    write(OUT/"digests.json",sorted({d for r in recs for d in r["digests"]}))
    print(facts)


if __name__ == "__main__":
    train()

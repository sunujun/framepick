"""Train the local and global branches on domain-disjoint folds, then fuse their out-of-fold scores."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import numpy as np
from PIL import Image

import train_motion as old
import train_locality as history
import locality_state as neighborhood
import contest_state as vision
import motion_state as state
import contest_gate as gate
from concurrent.futures import ThreadPoolExecutor
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
import compare_store
import retention_gate

ROOT = old.ROOT
OUT = ROOT / "artifacts/contest_fit"
RECENT = ROOT / ".local/comparisons/20261227-195558-89f09121"
LAST = ROOT / "artifacts/locality50"
read, write = old.read, old.write


def entries():
    yield from history.entries()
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
        data=dict(name="locality50",sample=key,obs=r,p=p,truth=truth,keep=retention_gate.incumbent(r),
                  raw=max(p,key=p.get),sha=s["sha256"])
        a,b=[RECENT/"images"/(key+t) for t in (".before.jpg",".jpg")]
        for path,k in [(a,"before_sha256"),(b,"sha256")]:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==s[k]
        yield meta["domain"],a,b,kinds[key],"locality50",data



    folder=OUT/"data"
    seen=set()
    for r in read(folder/"pairs.json"):
        assert r["kind"]=="stay" and r["domain"] in read(history.OUT/"domains.json")
        a,b=[folder/r[k] for k in ("before","after")]
        key=a.name.split("-")[0]
        proof=read(folder/"proof"/(key+".json"))
        assert proof["domain"]==r["domain"] and proof["status"]==200
        for path in (a,b):
            assert path.resolve().is_relative_to(folder.resolve())
            q=proof["states"][path.stem.split("-")[-1]]
            assert q["focus"]["focused"] and q["focus"]["isSearch"] and q["focus"]["tag"]=="INPUT"
            assert q["sha256"]==hashlib.sha256(path.read_bytes()).hexdigest()
        # Reject redacted/blank pairs even when the DOM recorded an edit.
        x,y,w,h=proof["states"][b.stem.split("-")[-1]]["focus"]["box"]
        def crop(path):
            with Image.open(path) as im:
                return np.asarray(im.convert("RGB").crop((x,y,x+w,y+h)),dtype=np.int16)
        assert (np.abs(crop(a)-crop(b))>16).any()
        assert (a,b) not in seen
        seen.add((a,b))
        yield r["domain"],a,b,"stay","typing",None


def extract(entry):
    domain,a,b,kind,source,ref=entry
    left=history.image(a)
    right=left if a==b else history.image(b)
    digests=[history.cache_key(i) for i in (left,right)]
    def proposal(raw,key):
        p=history.OUT/"proposals"/(key+".json")
        if not p.exists():
            p=OUT/"proposals"/(key+".json")
        if p.exists():
            return read(p)
        result=neighborhood.locate(raw)
        tmp=p.with_suffix("."+str(__import__("threading").get_ident()))
        tmp.write_text(json.dumps(result))
        tmp.replace(p)
        return result
    props=[proposal(r,k) for r,k in zip((left,right),digests,strict=True)]
    result=vision.features(left,right,props)
    if result is not None:
        _,x,z,f,info=result
        return dict(domain=domain,kind=kind,source=source,ref=ref,x=x,z=z,f=f,info=info,digests=digests)


def prepare():
    (OUT/"proposals").mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        raw=[r for r in pool.map(extract,entries()) if r]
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

    return recs


def crossfit(recs):
    groups=np.array([r["domain"] for r in recs])
    y=np.array([state.KINDS.index(r["kind"]) for r in recs])
    real=np.array([r["source"]!="static_copy" for r in recs])
    typed=np.array([r["source"]=="typing" for r in recs])
    print("disjoint groups",len(set(groups)),"pairs",len(y),"typing",int(typed.sum()),flush=True)
    model={"version":1}
    split=list(GroupKFold(6).split(y,y,groups))
    def fit(data,idx):
        weights=np.where(real[idx],1.,.2)
        weights[typed[idx]]=.65
        totals=np.bincount(y[idx],weights=weights,minlength=5)
        assert min(totals)>0
        return old.forest(data[idx],y[idx],weights/np.sqrt(totals[y[idx]]))
    def branch(name,key):
        present=np.array([r[key] is not None for r in recs])
        blank=np.zeros_like(next(r[key] for r in recs if r[key] is not None))
        values=np.vstack([r[key] if r[key] is not None else blank for r in recs])
        probs=np.zeros((len(y),5))
        for a,b in split:
            assert set(groups[a]).isdisjoint(groups[b])
            valid=b[present[b]]
            if len(valid):
                probs[valid]=fit(values,a[present[a]]).predict_proba(values[valid])
        idx=np.flatnonzero(present)
        fitted=fit(values,idx)
        model[name]=old.export(fitted)
        assert np.allclose([state.score(row,model[name]) for row in values[idx]],fitted.predict_proba(values[idx]))
        return probs,present
    g,_=branch("scene","x")
    v,near=branch("local","z")
    f,inside=branch("field","f")
    def combine(base,rival,present,key):
        valid=real & present
        delta=(rival-base)[valid]
        error=(np.eye(5)[y]-base)[valid]
        w=1/np.bincount(y[valid])[y[valid],None]
        model[key]=float(np.clip(np.sum(delta*error*w)/max(1e-8,np.sum(delta*delta*w)),.05,.90))
        return np.where(present[:,None],base+model[key]*(rival-base),base)
    local=combine(g,v,near,"alpha")
    combined=combine(local,f,inside,"beta")
    for i,r in enumerate(recs):
        ob=vision.describe(g[i],v[i] if near[i] else None,f[i] if inside[i] else None,model)
        r["obs"]={**ob,**r["info"],"change_ratio":round(float(r["x"][0]),7)}
    table=np.zeros((5,5),dtype=int)
    np.add.at(table,(y[real],combined[real].argmax(1)),1)
    def acc(p,mask):
        return float((p[mask].argmax(1)==y[mask]).mean())
    info=dict(groups=len(set(groups)),real=int(real.sum()),augmented=int((~real).sum()),
        folds=len(split),order=state.KINDS,heldout_real_confusion=table.tolist(),
        heldout_scene=acc(g,real),heldout_near=acc(local,real),heldout_real_accuracy=acc(combined,real),
        typing_pairs=int(typed.sum()),typing_domains=len(set(groups[typed])),
        typing_found=int((typed & inside).sum()),typing_changed=sum(r["source"]=="typing" and bool(r["info"]["field_change"]) for r in recs),
        typing_accuracy=acc(combined,typed),typing_before=acc(local,typed),
        covered_real=int((real & near).sum()),inner_real=int((real & inside).sum()),local_weight=model["alpha"],field_weight=model["beta"])
    return model,info


def ranker(recs):
    features,truth,weights,groups=[],[],[],[]
    for r in recs:
        ref=r["ref"]
        if not ref or ref["obs"].get("retry_status")=="changed":
            continue
        features.append(gate.features(ref["obs"],r["obs"],ref["p"]))
        truth.append(ref["truth"])
        weights.append(.5 if r["source"]=="static_copy" else 1.)
        groups.append(r["domain"])
    vec=DictVectorizer()
    x=vec.fit_transform(features)
    y=np.asarray(truth)
    def estimate(idx):
        return LogisticRegression(alpha=1.5,fit_intercept=False,max_iter=800,tol=1e-8).fit(
                x[idx],y[idx],sample_weight=np.asarray(weights)[idx])
    out=np.empty_like(y)
    groups=np.array(groups)
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(groups[a]).isdisjoint(groups[b])
        out[b]=estimate(a).predict(x[b])
    reg=estimate(np.arange(len(y)))
    assert set(reg.classes_)==set(gate.STATES)
    model=dict(version=1,threshold=round(2/3,6),close_min=.5,
               weights={k:dict(zip(vec.feature_names_,w.tolist(),strict=True)) for k,w in zip(reg.classes_,reg.coef_,strict=True)})
    assert np.allclose([[gate.predict(f,model)[k] for k in reg.classes_] for f in features],reg.predict_proba(x))
    return model,dict(comparisons=len(truth),labels=Counter(truth),ranker_cv=float((out==y).mean()),
                      threshold=model["threshold"],close_min=model["close_min"])


def train():
    recs=prepare()
    visual,info=crossfit(recs)
    rank,stats=ranker(recs)
    write(vision.WEIGHTS,visual)
    write(gate.WEIGHTS,rank)
    vision.load.cache_clear()
    gate.load.cache_clear()
    counts={s:Counter(r["kind"] for r in recs if r["source"]==s) for s in sorted({r["source"] for r in recs})}
    facts=dict(**info,**stats,counts=counts,observations=len({r["ref"]["sha"] for r in recs if r["ref"]}),
               state_signature=vision.signature(),gate_signature=gate.signature(),
               pairs_sha256=hashlib.sha256((OUT/"data/pairs.json").read_bytes()).hexdigest(),
               method="Three forests, domain-grouped predictions and a multinomial surface ranker. Typing captures have visual labels only. Calibration and development use prior domains only.")
    write(OUT/"domains.json",sorted({r["domain"] for r in recs}))
    write(OUT/"digests.json",sorted({d for r in recs for d in r["digests"]}))
    write(OUT/"audit.json",facts)
    print(facts)


if __name__=="__main__":
    train()

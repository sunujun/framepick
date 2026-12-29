"""Fit visual search-result discrimination and candidate rejection on prior domains."""
from pathlib import Path
import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score

import train_contest as history
import train_motion
import retention_gate
import contest_gate
import veto_gate as gate

ROOT=history.ROOT
OUT=ROOT/"artifacts/veto_fit"
LAST=ROOT/"artifacts/contest50"
RECENT=ROOT/".local/comparisons/20261227-234609-f6d51a25"
read,write=history.read,history.write


def entries():
    yield from history.entries()
    report=read(RECENT/"report.json")
    layers=read(LAST/"layers.json")
    kinds=read(LAST/"conditions.json")
    evidence=read(LAST/"data/provenance.json")["evidence"]
    for r,s,meta in zip(report["models"][1]["rows"],report["samples"],evidence,strict=True):
        key=s["id"]
        assert key==r["id"]==meta["id"]
        row={k:v for k,v in r.items() if k not in ("label","host","url")}
        row.update(r["prior_surface"],predicted=r["before_transition"])
        t=layers[key]
        truth="search" if t["search"]=="active" else "modal" if t["active"] else "banner" if t["banner"] else "page"
        p={k:row["joint_"+k] for k in gate.STATES[:3]}
        p["page"]=max(0.,1-sum(p.values()))
        ref=dict(name="contest50",sample=key,obs=row,p=p,truth=truth,keep=retention_gate.incumbent(row),
                 raw=max(p,key=p.get),sha=s["sha256"])
        a,b=[RECENT/"images"/(key+t) for t in (".before.jpg",".jpg")]
        for path,k in [(a,"before_sha256"),(b,"sha256")]:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==s[k]
        yield meta["domain"],a,b,kinds[key],"contest50",ref


def prepare():
    OUT.mkdir(exist_ok=True,parents=True)
    labels={}
    def extract(entry):
        rec=history.extract(entry)
        if rec is not None:
            rec["path"]=entry[2]
        return rec
    with ThreadPoolExecutor(max_workers=3) as pool:
        raw=[r for r in pool.map(extract,entries()) if r]
    seen=set()
    records=[]
    attached={r["digests"][1]:r["ref"] for r in raw if r["ref"]}
    for r in sorted(raw,key=lambda r:r["source"]=="static_copy"):
        key=tuple(r["digests"])
        if key in seen:
            continue
        seen.add(key)
        ref=attached.get(key[1])
        if ref and (r["kind"] in ("open","stay"))==(ref["truth"]=="search"):
            assert ref["sha"]==key[1]
            r["ref"]=ref
            name=ref["name"]
            if name not in labels:
                folder=ROOT/"artifacts"/name
                labels[name]={s["id"]:s["label"] for s in read(folder/"dataset.json")["items"]}
            r["results"]=ref["truth"]=="search" and labels[name][ref["sample"]]=="목록"
        else:
            assert not r["ref"]
        records.append(r)
    return records


def extract_data():
    records=prepare()
    _,audit=history.crossfit(records)
    write(OUT/"domains.json",sorted({r["domain"] for r in records}))
    write(OUT/"digests.json",sorted({k for r in records for k in r["digests"]}))
    write(OUT/"motion.json",audit)
    write(OUT/"train.json",[{k:str(v) if k=="path" else v for k,v in r.items()
                            if k in ("domain","kind","source","ref","obs","results","path","digests")}
                            for r in records if r["ref"] and r["ref"]["obs"].get("retry_status")!="changed"])


def fit_visual(rows,groups):
    def pixel(r):
        return gate.layout(history.history.image(Path(r["path"])),r["obs"]["input_box"])
    with ThreadPoolExecutor(max_workers=4) as pool:
        x=np.vstack(list(pool.map(pixel,rows)))
    y=np.array([int(r["results"]) for r in rows])
    # Use each actual dialog/result screenshot once, with the same sampling
    # rule for both classes even if history also contains a static copy.
    chosen={}
    for i,r in enumerate(rows):
        if r["results"] or r["ref"]["truth"]=="modal":
            chosen.setdefault(r["digests"][1],i)
    idx=np.array(list(chosen.values()))
    def fit(ix):
        return RandomForestClassifier(n_estimators=96,max_depth=6,min_samples_leaf=3,
               class_weight="balanced",random_state=472,n_jobs=1).fit(x[ix],y[ix])
    oof=np.empty(len(rows))
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(groups[a]).isdisjoint(groups[b])
        oof[b]=fit(np.intersect1d(a,idx)).predict_proba(x[b])[:,1]
    model=fit(idx)
    forest=train_motion.export(model)
    forest["classes"]=["modal","results"]
    assert np.allclose([gate.visual(r,forest) for r in x],model.predict_proba(x)[:,1],atol=1e-7)
    for i,r in enumerate(rows):
        r["obs"]["result_score"]=round(float(oof[i]),7)
    return forest,dict(positive=int(y[idx].sum()),negative=int(len(idx)-y[idx].sum()),
            cv_auc=float(roc_auc_score(y[idx],oof[idx])),cv_correct=int(np.sum((oof[idx]>=.5)==y[idx])))


def fit_heads(rows,groups):
    features=[gate.features(r["ref"]["obs"],r["obs"],r["ref"]["p"]) for r in rows]
    vec=DictVectorizer()
    x=vec.fit_transform(features)
    truth=np.array([r["ref"]["truth"] for r in rows])
    weights=np.array([.5 if r["source"]=="static_copy" else 1. for r in rows])
    heads,stats={},{}
    for k in gate.STATES:
        y=(truth!=k).astype(int)
        def fit(idx):
            return LogisticRegression(alpha=2.,max_iter=600,tol=1e-8).fit(x[idx],y[idx],sample_weight=weights[idx])
        p=np.empty(len(rows))
        for a,b in GroupKFold(6).split(x,y,groups):
            assert set(groups[a]).isdisjoint(groups[b])
            p[b]=fit(a).predict_proba(x[b])[:,1]
        # Calibrate on prior domains. Rejecting the true candidate is more
        # expensive than retaining an extra option. Cap true losses per head.
        miss=float(np.quantile(p[y==0],.98,method="higher"))
        cuts=np.unique(p[p>=miss])
        cut=min(cuts,key=lambda c:(weights@((p>=c)*(1-y)*6+(p<c)*y),-c))
        reg=fit(np.arange(len(rows)))
        head=dict(cut=float(cut),bias=float(reg.intercept_[0]),
                  weights=dict(zip(vec.feature_names_,reg.coef_[0].tolist(),strict=True)))
        assert np.allclose([gate.probability(f,head) for f in features],reg.predict_proba(x)[:,1])
        heads[k]=head
        stats[k]=dict(cut=float(cut),correct_cases=int((y==0).sum()),wrong_cases=int(y.sum()),
             true_excluded=int(((p>=cut)&(y==0)).sum()),wrong_excluded=int(((p>=cut)&(y==1)).sum()),
             cv_auc=float(roc_auc_score(y,p)))
    # The subclass model sees only active surfaces. Empty queries are
    # neither generic dialogs nor result lists.
    masks=np.flatnonzero(np.isin(truth,["search","modal"]))
    action=np.array(["results" if r["results"] else "query" if r["ref"]["truth"]=="search"
                     else "modal" for r in rows])
    reg=LogisticRegression(alpha=2.,max_iter=600,tol=1e-8).fit(x[masks],action[masks],sample_weight=weights[masks])
    active={k:dict(bias=float(b),weights=dict(zip(vec.feature_names_,w.tolist(),strict=True)))
            for k,b,w in zip(reg.classes_,reg.intercept_,reg.coef_,strict=True)}
    assert np.allclose([[gate.active(f,{"active":active})[k] for k in reg.classes_] for f in features],
                       reg.predict_proba(x))
    return heads,stats,active,Counter(action[masks])


def fit():
    rows=read(OUT/"train.json")
    groups=np.array([r["domain"] for r in rows])
    forest,visual=fit_visual(rows,groups)
    heads,stats,active,actions=fit_heads(rows,groups)
    write(gate.WEIGHTS,dict(version=1,forest=forest,heads=heads,active=active))
    gate.load.cache_clear()
    meta=dict(domains=len(set(groups)),pairs=len(rows),folds=6,
              distinct_images=len(set(r["digests"][1] for r in rows)),
              counts=Counter(r["source"] for r in rows),visual=visual,heads=stats,actions=actions,
              gate_signature=gate.signature(),rank_signature=contest_gate.signature(),
              procedure="Six domain folds for cross-fitted inputs and development calibration, not independent test estimates. Binary result-vs-modal score conditional on those two classes. Four logistic rejection heads. Frozen contest ranker and temporal model at inference.")
    write(OUT/"audit.json",meta)
    print(meta)


if __name__=="__main__":
    extract_data()
    fit()

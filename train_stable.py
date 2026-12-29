"""Train the search/banner decision and task guard using only archived domains."""
from collections import Counter
from pathlib import Path
import hashlib
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

import train_veto as old
import train_contest as temporal
import retention_gate
import veto_gate

ROOT=old.ROOT
LAST=ROOT/"artifacts/veto50"
RECENT=ROOT/".local/comparisons/20261228-013653-fe6b57d9"
OUT=ROOT/"artifacts/stable_fit"
read,write=old.read,old.write


def recent():
    report=read(RECENT/"report.json")
    layers=read(LAST/"layers.json")
    kinds=read(LAST/"conditions.json")
    evidence=read(LAST/"data/provenance.json")["evidence"]
    assert report["status"]=="complete" and report["models"][1]["id"]=="veto"
    for row,s,meta in zip(report["models"][1]["rows"],report["samples"],evidence,strict=True):
        key=s["id"]
        assert key==row["id"]==meta["id"]
        original={k:v for k,v in row.items() if k not in ("label","host","url")}
        original.update(row["prior_surface"],predicted=row["before_transition"])
        t=layers[key]
        truth="search" if t["search"]=="active" else "modal" if t["active"] else "banner" if t["banner"] else "page"
        p={k:original["joint_"+k] for k in veto_gate.STATES[:3]}
        p["page"]=max(0.,1-sum(p.values()))
        ref=dict(name="veto50",sample=key,obs=original,p=p,truth=truth,keep=retention_gate.incumbent(original),
                 raw=max(p,key=p.get),sha=s["sha256"])
        a,b=[RECENT/"images"/(key+t) for t in (".before.jpg",".jpg")]
        for path,k in [(a,"before_sha256"),(b,"sha256")]:
            assert hashlib.sha256(path.read_bytes()).hexdigest()==s[k]
        rec=temporal.extract((meta["domain"],a,b,kinds[key],"veto50",ref))
        rec.update(path=b,results=truth=="search" and s["label"]=="목록")
        yield rec


def prepare():
    OUT.mkdir(exist_ok=True,parents=True)
    records=old.prepare()
    added=list(recent())
    assert not {r["domain"] for r in records}.intersection(r["domain"] for r in added)
    records.extend(added)
    assert len(records)==len({tuple(r["digests"]) for r in records})
    _,audit=temporal.crossfit(records)
    write(OUT/"domains.json",sorted({r["domain"] for r in records}))
    write(OUT/"digests.json",sorted({k for r in records for k in r["digests"]}))
    rows=[r for r in records if r["ref"] and r["ref"]["obs"].get("retry_status")!="changed"]
    _,visual=old.fit_visual(rows,np.array([r["domain"] for r in rows]))
    write(OUT/"inputs.json",dict(temporal=audit,visual=visual))
    labels={}
    data=[]
    for r in rows:
        ref=r["ref"]
        name=ref["name"]
        if name not in labels:
            labels[name]={s["id"]:s["label"] for s in read(ROOT/"artifacts"/name/"dataset.json")["items"]}
        data.append(dict(domain=r["domain"],source=r["source"],obs=r["obs"],ref=ref,
                         label=labels[name][ref["sample"]]))
    write(OUT/"data.json",data)
    print("training rows",len(data),Counter(r["ref"]["truth"] for r in data))


def fit(rows,head):
    import stable_gate as gate
    values,labels,groups,weights,incumbents=[],[],[],[],[]
    for r in rows:
        ref=r["ref"]
        row,obs,p=ref["obs"],r["obs"],ref["p"]
        if not row.get("predicted") or row.get("error") or row.get("review_error"):
            continue
        weight=.4 if r["source"]=="static_copy" else 1.
        if head=="rivalry":
            if ref["truth"] not in gate.PAIR:
                continue
            values.append(gate.features(row,obs,p))
            labels.append(int(ref["truth"]=="search"))
            incumbents.append(ref["keep"])
            groups.append(r["domain"])
            weights.append(weight)
        else:
            # Generate task alternatives only from observable evidence and the
            # two possible actions of the search panel, never from the label.
            tasks={row.get(k) for k in ("predicted","first","reviewer","foreground","background")}
            tasks.update(("목록","기타"))
            tasks.discard(None)
            for task in sorted(tasks):
                values.append(gate.task_features(row,obs,p,label=task))
                labels.append(int(task==r["label"]))
                groups.append(r["domain"])
                weights.append(weight/len(tasks))
    vec=DictVectorizer()
    x=vec.fit_transform(values)
    y=np.array(labels)
    groups=np.array(groups)
    def train(idx):
        return LogisticRegression(alpha=2.,max_iter=900,tol=1e-8).fit(x[idx],y[idx],sample_weight=np.array(weights)[idx])
    oof=np.zeros(len(labels))
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(groups[a]).isdisjoint(groups[b])
        oof[b]=train(a).predict_proba(x[b])[:,1]
    model=train(np.arange(len(y)))
    export=dict(weights=dict(zip(vec.feature_names_,model.coef_[0].tolist(),strict=True)),bias=float(model.intercept_[0]))
    assert np.allclose([veto_gate.probability(f,export) for f in values],model.predict_proba(x)[:,1])
    audit=dict(rows=len(values),positive=sum(labels),negative=len(values)-sum(labels),groups=len(set(groups)),
               cv_auc=float(roc_auc_score(y,oof)),cv_correct=int(((oof>=.5)==y).sum()))
    if head=="rivalry":
        # Learn how much evidence is needed to undo a banner/search choice.
        # A retained state already has a learned coefficient, so a second
        # fixed margin can count the same information twice.
        inc=np.array(incumbents)
        mask=np.isin(inc,gate.PAIR)
        curr=(inc=="search").astype(int)
        prob=np.where(curr,1.-oof,oof).round(6)
        def loss(t):
            pred=np.where(prob>=t,1-curr,curr)
            return float(np.dot(np.array(weights)[mask],(pred!=y)[mask]))
        cuts=[.5,.55,.6,.65,.7,.75,.8,.85,.9,.95]
        best=min(cuts,key=lambda t:(loss(t),t))
        export["accept"]=best
        audit.update(accept=best,competing_n=int(mask.sum()),weighted_errors=loss(best),
                     previous_margin_errors=loss(.666667))
    return export,audit


def train():
    import stable_gate as gate
    rows=read(OUT/"data.json")
    model=dict(version=1)
    audit=dict(folds=6,domains=len(set(r["domain"] for r in rows)),pairs=len(rows),
               counts=Counter(r["source"] for r in rows),prior_signature=veto_gate.signature(),
               notes="Archive only. Six domain splits for motion and list features. Development diagnostics, not test estimates. Same-frame pairs at 0.4 weight.")
    for name in ("rivalry","keep"):
        model[name],audit[name]=fit(rows,name)
    write(gate.WEIGHTS,model)
    gate.load.cache_clear()
    audit["gate_signature"]=gate.signature()
    write(OUT/"audit.json",audit)
    print(audit)


if __name__=="__main__":
    prepare()
    train()

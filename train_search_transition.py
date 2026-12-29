"""Learn appearance vs. focus and closing, never split a site across folds."""
import hashlib
import json
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold

import compare_store
import search_transition as vision
from train_joint_state import SOURCES

ROOT=Path(__file__).resolve().parent
ARCHIVES=tuple(x[0] for x in SOURCES)+("joint50","relation50","region50")


def read(p):
    return json.loads(p.read_bytes())


def evidence(root):
    seen=set()
    for group in ARCHIVES:
        base=root/"artifacts"/group/"data"
        selected={v["sourceId"]:v for v in read(base/"search-evidence.json").values() if v.get("beforeImage")}
        for path in sorted((base/"proof").glob("*.json")):
            sid=path.stem
            a=base/"before"/(sid+".png")
            b=base/"shots"/(sid+".png")
            if not a.is_file() or not b.is_file():
                continue
            proof=read(path)
            meta=read(b.with_suffix(".json"))
            domain=meta.get("domain")
            if not domain or domain in seen or meta.get("status")!=200:
                continue
            if not proof.get("beforeSha256") or not meta.get("sha256"):
                continue
            if hashlib.sha256(a.read_bytes()).hexdigest()!=proof["beforeSha256"] or hashlib.sha256(b.read_bytes()).hexdigest()!=meta["sha256"]:
                raise ValueError("캡처 무결성 검사 실패")
            pre,post=proof["before"],proof["after"]
            focus=post["focus"]
            if not proof.get("clicked") or pre['focus'].get("isSearch") or pre.get("scroll")!=post.get("scroll"):
                continue
            active=focus.get("isSearch") and focus.get("focused") and focus.get("tag") in ("INPUT","TEXTAREA")
            same=any(f.get("box")==focus.get("box") and f.get("isSearch") for f in pre["fields"])
            if sid in selected and selected[sid]["outcome"]=="active" and active:
                label="opened"
            elif same and active:
                label="focus_only"
            elif not post["fields"] and not active:
                label="no_field"
            else:
                continue
            seen.add(domain)
            yield group,domain,a,b,label


def pair(entry):
    group,domain,a,b,label=entry
    left,right=compare_store.normalize(a),compare_store.normalize(b)
    forward=vision.features(left,right)
    if forward is None:
        return []
    data=[(group,domain,label,forward)]
    if label=="opened":
        data.append((group,domain,"reversed",vision.features(right,left)))
    return data


def fit(x,y):
    return RandomForestClassifier(n_estimators=96,max_depth=7,min_samples_leaf=4,
        random_state=2026,class_weight="balanced",n_jobs=1).fit(x,y)


def export(model,minimum):
    trees=[]
    for estimator in model.estimators_:
        tree=estimator.tree_
        nodes=[]
        for i,f in enumerate(tree.feature):
            if f<0:
                counts=tree.value[i,0]
                nodes.append([-1,float(counts[1]/counts.sum()),0,0])
            else:
                nodes.append([int(f),float(tree.threshold[i]),int(tree.children_left[i]),int(tree.children_right[i])])
        trees.append(nodes)
    return dict(version=1,size=int(model.n_features_in_),minimum=minimum,trees=trees)


def train():
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows=[r for group in pool.map(pair,list(evidence(ROOT))) for r in group]
    groups,sites,kinds,features=zip(*rows)
    x=np.vstack(features)
    y=np.array([int(k=="opened") for k in kinds])
    pred=np.zeros(len(y))
    for a,b in GroupKFold(6).split(x,y,groups):
        assert set(np.array(sites)[a]).isdisjoint(np.array(sites)[b])
        pred[b]=fit(x[a],y[a]).predict_proba(x[b])[:,1]
    # Prefer precision. The current-frame policy already catches many opens.
    cuts=np.arange(.55,.96,.01)
    eligible=[c for c in cuts if np.sum((pred>=c)&(y==0))<=.025*np.sum(y==0)]
    cut=round(float(min(eligible,default=.95)),2)
    model=fit(x,y)
    weights=export(model,cut)
    assert np.allclose([vision.score(v,weights) for v in x],model.predict_proba(x)[:,1],atol=1e-9)
    vision.WEIGHTS.write_text(json.dumps(weights,separators=(",",":"),allow_nan=False)+"\n")
    info=dict(sources=sorted(set(groups)),sites=len(set(sites)),counts=Counter(kinds),minimum=cut,
              accepted=Counter(k for k,p in zip(kinds,pred) if p>=cut),folds=6,signature=vision.signature())
    out=ROOT/"artifacts"/"transition_fit"
    out.mkdir(exist_ok=True)
    (out/"domains.json").write_text(json.dumps(sorted(set(sites))))
    (out/"audit.json").write_text(json.dumps(info,indent=2))
    print(info)


if __name__=="__main__":
    train()

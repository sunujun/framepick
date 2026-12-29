"""Fit semantic panel contents and out-of-domain Qwen list error predictions."""
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

import results_gate as gate
ROOT=Path(__file__).parent
OUT=ROOT/"artifacts/results_fit"


def read(p):
    return json.loads(p.read_text())


def write(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n")


def training_set():
    meta=read(OUT/"meta.json")
    vec=read(OUT/"vectors.json")
    annotations=read(OUT/"intents.json")
    assert set(meta)==set(vec)==set(annotations)
    rows=[]
    for sha,r in meta.items():
        kind=annotations[sha]
        assert kind in gate.KINDS and (r["label"]=="목록")==(kind=="results")
        rows.append((r["domain"],vec[sha],kind,r["row"],sha))
    for r in read(OUT/"negatives.json"):
        orig=rows[r["idx"]]
        raw=(OUT/"neg"/(str(r["idx"])+".jpg")).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==r["sha"]
        rows.append((orig[0],r["vec"],"none",None,r["sha"]))
    assert len(set(r[-1] for r in rows))==len(rows)
    return rows


def train(*,local=False):
    OUT.mkdir(parents=True,exist_ok=True)
    if local:
        rows=training_set()
    else:
        # Reproducible aggregate features. No raw OCR, sites, queries, images or IDs.
        data=read(ROOT/"evaluation/training/search_contents.json")
        assert data["names"]==list(gate.NAMES)
        rows=data["rows"]
    groups=np.array([r[0] for r in rows])
    content=DictVectorizer(sparse=False)
    vector=content.fit_transform([gate.content_inputs(r[1]) for r in rows])
    target=np.array([r[2] for r in rows])
    has_qwen=np.array([bool(r[3] and r[3].get("first") and not r[3].get("first_error")) for r in rows])
    errors=np.array([int(((r[3] or {}).get("first")=="목록")!=(r[2]=="results")) for r in rows])
    idx=np.arange(len(rows))
    def fold(ids,n):
        for a,b in GroupKFold(n).split(ids,groups=groups[ids]):
            assert set(groups[ids[a]]).isdisjoint(groups[ids[b]])
            yield ids[a],ids[b]
    def export(clf,names):
        return dict(weights=[dict(zip(names,c.tolist(),strict=True)) for c in clf.coef_],
                    bias=clf.intercept_.tolist())
    def semantics(ids):
        model=LogisticRegression(alpha=1.25,max_iter=800,tol=1e-8,
              class_weight={"none":2.,"popular":4.,"results":1.6,"empty":1.}).fit(vector[ids],target[ids])
        assert tuple(model.classes_)==gate.KINDS
        return export(model,content.feature_names_)
    def crossfit(ids):
        probs={}
        for fit,test in fold(ids,5):
            m=semantics(fit)
            for i in test:
                probs[i]=gate.classify(rows[i][1],m)
        return probs
    def risk(ids,probs):
        ids=ids[has_qwen[ids]]
        vec=DictVectorizer()
        x=vec.fit_transform([gate.error_inputs(rows[i][3],probs[i]) for i in ids])
        clf=LogisticRegression(alpha=1.,max_iter=800,tol=1e-8).fit(x,errors[ids])
        return export(clf,vec.feature_names_)
    # Nested cross-fitting prevents held-out domains leaking via the semantic
    # model used to train the risk head.
    scores=crossfit(idx)
    pred=np.array([max(scores[i],key=scores[i].get) for i in idx])
    out=np.zeros(len(rows))
    for ids,test in fold(idx,5):
        model=risk(ids,crossfit(ids))
        for i in test[has_qwen[test]]:
            out[i]=gate.error_score(rows[i][3],scores[i],model)
    report=dict(domains=len(set(groups)),rows=len(rows),kinds=dict(Counter(target.tolist())),
                folds=5,kind_correct=int((pred==target).sum()),
                correct_by_kind=dict(Counter(target[pred==target].tolist())),
                qwen_rows=int(has_qwen.sum()),qwen_errors=int(errors[has_qwen].sum()),
                risk_auc=float(roc_auc_score(errors[has_qwen],out[has_qwen])),
                risk_brier=float(np.mean((out[has_qwen]-errors[has_qwen])**2)))
    model=dict(version=1,names=gate.NAMES,kind=semantics(idx),error=risk(idx,scores),
               min_support=.60,min_vote=.44)
    if local:
        old=ROOT/"artifacts/stable_fit"
        last=read(ROOT/".local/comparisons/20261228-015636-ec5a82e6/report.json")["samples"]
        domains=set(read(old/"domains.json")) | set(groups.tolist()) | {s["host"] for s in last}
        hashes=set(read(old/"digests.json")) | {r[-1] for r in rows} | {s[k] for s in last for k in ("sha256","before_sha256")}
        write(OUT/"domains.json",sorted(domains))
        write(OUT/"digests.json",sorted(hashes))
    write(gate.WEIGHTS,model)
    write(OUT/"audit.json",report)
    print(report)


if __name__=="__main__":
    train()

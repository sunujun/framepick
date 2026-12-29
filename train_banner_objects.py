"""Fit a notice banner proposal ranker, mining difficult negatives out of group."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold

import banner_objects as detector
from train_ui_detector import export
from ui_detector import iou

VALIDATION = ("interior50", "guarded50", "origin50")


def extract(manifest):
    samples = json.loads(manifest.read_text())
    rows = []
    hashes = set()
    for i, sample in enumerate(samples):
        raw = (manifest.parent.parent / sample["image"]).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in hashes or not sample["batch"]:
            raise ValueError("중복 학습 자료 또는 그룹 누락")
        hashes.add(digest)
        boxes, x = detector.extract(raw)
        rows.append((boxes, x, np.full(len(x),i)))
    return tuple(map(np.concatenate,zip(*rows, strict=True)))


def mine(p, ids, targets, eligible, limit=4):
    """Select up to four off-fold false proposals per known negative screen."""
    selected = np.zeros(len(ids), bool)
    for i in eligible:
        if targets[i]:
            continue
        ix = np.flatnonzero((ids == i) & (p >= .12))
        if ix.size:
            ranked = np.argsort(-p[ix],kind="stable")
            selected[ix[ranked[:limit]]] = True
    return selected


def fit_data(ids, overlap):
    # Fixed, sparse initial sample. Ambiguous partial matches aren't negatives.
    rng = np.random.default_rng(71)
    labels = overlap >= .55
    initial = labels.copy()
    indices = np.split(np.arange(len(ids)),np.flatnonzero(np.diff(ids))+1)
    for ix in indices:
        negative = ix[overlap[ix] < .12]
        initial[rng.choice(negative, min(13,len(negative)), replace=False)] = True
    return labels, initial, indices


def fit(x, mask, initial, labels, hard=None):
    if hard is None:
        hard = np.zeros(len(x),bool)
    if np.any(hard & (~mask | labels)):
        raise ValueError("검증용 또는 양성 후보가 오탐에 섞였습니다.")
    take = mask & (initial | hard)
    # Hard proposals come from an enriched distribution. They extend the
    # sample without treating every related anchor as independent evidence.
    weight = np.where(labels[take], 4., np.where(hard[take], .85, 1.))
    return HistGradientBoostingClassifier(
        max_depth=5, learning_rate=.115, max_iter=62, min_samples_leaf=10,
        max_leaf_nodes=14, l2_regularization=1.4, random_state=557,
        early_stopping=False,
    ).fit(x[take], labels[take], sample_weight=weight)


def train(samples, inputs):
    boxes,x,ids = inputs
    if (np.any(boxes<0) or np.any(boxes[:,2:]<=0)
            or np.any(boxes[:,:2]+boxes[:,2:]>1.000001) or not np.isfinite(x).all()):
        raise ValueError("배너 후보 경계 오류")
    groups=np.array([r["batch"] for r in samples])
    targets=np.array([bool(r["boxes"]) for r in samples])
    overlap=np.zeros(len(ids))
    for i in np.flatnonzero(targets):
        ix=ids==i
        for box in samples[i]["boxes"]:
            if (len(box)!=4 or min(box)<0 or min(box[2:])<=0
                    or max(box[0]+box[2],box[1]+box[3])>1.001):
                raise ValueError("배너 기준 위치 오류")
            overlap[ix]=np.maximum(overlap[ix],iou(boxes[ix],box))
    labels,initial,indices=fit_data(ids,overlap)
    all_screens=np.arange(len(samples))
    valid=np.isin(groups,VALIDATION)
    dev=np.flatnonzero(~valid)
    test=np.flatnonzero(valid)
    assert len(test) and not set(groups[dev]).intersection(groups[test])

    def paired(train_ids):
        oof=np.zeros(len(ids))
        folds=GroupKFold(n_splits=2,shuffle=True,random_state=114)
        for a,b in folds.split(train_ids,groups=groups[train_ids]):
            known, unseen = train_ids[a], train_ids[b]
            mask=np.isin(ids,known)
            held=np.isin(ids,unseen) & ~targets[ids]
            oof[held]=fit(x,mask,initial,labels).predict_proba(x[held])[:,1]
        hard=mine(oof,ids,targets,train_ids)
        take=np.isin(ids,train_ids)
        evidence=dict(mined=int(hard.sum()),negative_screens=len(np.unique(ids[hard])),
                      negative_total=int((~targets[train_ids]).sum()),
                      added=int((hard & ~initial).sum()), high_score=int((hard & (oof >= .8)).sum()))
        return fit(x,take,initial,labels),fit(x,take,initial,labels,hard),evidence

    def peaks(model, screens):
        take=np.isin(ids,screens)
        p=np.zeros(len(ids))
        p[take]=model.predict_proba(x[take])[:,1]
        return [(i, float(p[j]),float(overlap[j]))
                for i in screens for j in [indices[i][np.argmax(p[indices[i]])]]]

    def evaluate(data, cutoff):
        chosen=[(i,v) for i,p,v in data if p>=cutoff]
        hit=sum(int(targets[i]) for i,v in chosen)
        pos=sum(int(targets[i]) for i,p,v in data)
        loc=sum(v>=.5 for i,v in chosen)
        return dict(threshold=cutoff, n=len(data), positive=pos, tp=hit, fp=len(chosen)-hit,
                    recall=hit/max(1,pos), precision=hit/max(1,len(chosen)), iou50=loc,
                    mean_iou=sum(v for i,v in chosen)/max(1,pos))

    folds=GroupKFold(n_splits=3,shuffle=True,random_state=833)
    held=[[],[]]
    for a,b in folds.split(dev,groups=groups[dev]):
        both=paired(dev[a])
        for out,model in zip(held,both[:2],strict=True):
            out.extend(peaks(model,dev[b]))
        print("held",len(b),both[-1],flush=True)

    def calibrate(data):
        points=[evaluate(data,t/100) for t in range(10,100)]
        # Favor F0.75 for corroborated candidates, F0.40 for proposals
        # standing alone. Give a quarter of the numerator to localization.
        def select(beta):
            return max(points, key=lambda r: (
                (.75*r["tp"]+.25*r["iou50"]) / (r["positive"]*beta**2+r["tp"]+r["fp"]),
                r["precision"], r["threshold"],
            ))
        base, strict=select(.75), select(.40)
        return base["threshold"],max(base["threshold"],strict["threshold"])

    before,after,dev_hard=paired(dev)
    audit=dict(development_mining=dev_hard,
               held_out_batches=VALIDATION, screenshots=len(samples), positives=int(targets.sum()),
               proposals=len(ids), anchors_with_targets=int(labels.sum()),
               reachable=int(sum(bool(labels[ix].any()) for ix in indices)))
    for name,data,model in zip(("baseline","mined"),held,(before,after),strict=True):
        threshold,strict=calibrate(data)
        result=peaks(model,test)
        audit[name]=dict(oof_dev=evaluate(data,threshold),oof_dev_strict=evaluate(data,strict),
                         test=evaluate(result,threshold),test_strict=evaluate(result,strict),
                         batches={g:evaluate([r for r in result if groups[r[0]]==g],threshold) for g in VALIDATION})
        print(name, audit[name], flush=True)
    _,final,mined=paired(all_screens)
    audit["full_mining"]=mined
    threshold,strict=calibrate(held[1])
    model=export(final)
    model.update(version=1,width=x.shape[1],threshold=threshold,strict=strict,
                 screens=len(samples),mined=mined["mined"])
    return model,audit


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--audit",type=Path,required=True)
    parser.add_argument("--cache",type=Path)
    args=parser.parse_args()
    if args.cache:
        z=np.load(args.cache)
        inputs=z["boxes"],z["x"],z["ids"]
    else:
        inputs=extract(args.manifest)
    model,audit=train(json.loads(args.manifest.read_text()),inputs)
    audit["manifest_sha256"]=hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(model,separators=(",",":"),allow_nan=False)+"\n")
    args.audit.write_text(json.dumps(audit,indent=2,allow_nan=False)+"\n")

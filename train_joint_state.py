"""Fit the foreground distribution from historical captures, holding out whole batches."""
from pathlib import Path
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import banner_objects
import joint_state as state
import panel_contours
from train_active_state import SOURCES as PRIOR

SOURCES = PRIOR + (
    ("state50","20261227-014327-d3a28ed3","layers"),
    ("purposegate50","20261227-020345-595eadc8","purpose"),
    ("structure50","20261227-022637-4df1c571","structure"),
)


def sample(args):
    folder, row, sha = args
    raw = (folder/"images"/(row["id"]+".jpg")).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:
        raise ValueError("검증 이미지 해시 불일치")
    if "strip_box" not in row:
        strip = banner_objects.detect(raw)
        row.update(strip_box=strip["box"],strip_score=strip["score"])
    if ("panel_box" not in row and row.get("layer4")=="modal" and not row.get("interior_box")
            and (row.get("pre_guard_layer") or row).get("search_state")!="active"):
        row["panel_box"], row["panel_score"] = panel_contours.detect(raw)
    return state.features(row)


def history(root):
    seen, images, rows, groups, labels, hashes = set(),set(),[],[],[],{}
    for name,run,mode in SOURCES:
        folder = root/".local"/"comparisons"/run
        files = [folder/"report.json", root/"artifacts"/name/"layers.json"]
        hashes[name] = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
        report, ref = (json.loads(f.read_bytes()) for f in files)
        samples = {s["id"]:s for s in report["samples"]}
        arm = report["models"][-1]
        if (len(samples)!=50 or report["status"]!="complete" or report["id"]!=run or arm["id"]!=mode
                or set(ref)!=set(samples) or {r["id"] for r in arm["rows"]}!=set(samples)):
            raise ValueError(name)
        for row in arm["rows"]:
            s = samples[row["id"]]
            host = s["host"].lower().strip(".").removeprefix("www.")
            if not host or host in seen or s["sha256"] in images:
                raise ValueError("중복 화면")
            seen.add(host)
            images.add(s["sha256"])
            truth = ref[row["id"]]
            labels.append(0 if truth["search"]=="active" else 1 if truth["active"] else 2 if truth["banner"] else 3)
            groups.append(name)
            rows.append((folder,row,s["sha256"]))
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(sample,rows)),np.array(groups),np.array(labels),hashes


def fit(features,labels):
    vec = DictVectorizer()
    x = vec.fit_transform(features)
    reg = LogisticRegression(C=.55,max_iter=800,tol=1e-6).fit(x,labels)
    if list(reg.classes_)!=list(range(4)):
        raise ValueError("빈 클래스")
    return dict(version=1,classes=list(state.CLASSES),bias=reg.intercept_.tolist(),
                weights=dict(zip(vec.feature_names_,reg.coef_.T.tolist(),strict=True))),reg,vec


def train(root):
    features,groups,y,hashes = history(root)
    scores = np.empty((len(y),4))
    for g in sorted(set(groups)):
        train, test = groups!=g, groups==g
        _,reg,vec = fit([f for f,t in zip(features,train) if t],y[train])
        scores[test] = reg.predict_proba(vec.transform([f for f,t in zip(features,test) if t]))
    m,_,_ = fit(features,y)
    state.WEIGHTS.write_text(json.dumps(m,sort_keys=True,separators=(",",":"))+"\n")
    folder = root/"artifacts"/"joint_state_fit"
    folder.mkdir(exist_ok=True)
    table = np.zeros((4,4),dtype=int)
    np.add.at(table,(y,scores.argmax(1)),1)
    stats = dict(n=len(y),batches=len(hashes),classes=state.CLASSES,confusion=table.tolist(),
                 oof_accuracy=float(table.trace()/len(y)),signature=state.signature())
    print(stats)
    (folder/"audit.json").write_text(json.dumps(dict(stats,sources=hashes),indent=2))


if __name__=="__main__":
    train(Path(__file__).resolve().parent)

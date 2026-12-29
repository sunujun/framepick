"""Fit an evidence reliability head on historical 8B responses, by site batch."""
import hashlib
import json
from pathlib import Path
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import final_evidence as head
import panel_contours
from train_modal_action import SOURCES as PREVIOUS

SOURCES = (*PREVIOUS, ("purposegate50","20261227-020345-595eadc8","purpose"))
ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "artifacts" / "final_fit"


def history():
    sources,rows,seen,domains={ },[],set(),set()
    for batch,run,mode in SOURCES:
        folder=ROOT/".local"/"comparisons"/run
        raw=(folder/"report.json").read_bytes()
        report=json.loads(raw)
        arm=report["models"][-1]
        assert arm["id"]==mode and arm["status"]=="complete"
        sources[batch]=hashlib.sha256(raw).hexdigest()
        for row,sample in zip(arm["rows"],report["samples"],strict=True):
            assert sample["id"]==row["id"] and sample["label"]==row["label"]
            host=sample["host"].lower().strip(".").removeprefix("www.")
            assert sample["sha256"] not in seen and host not in domains
            seen.add(sample["sha256"])
            domains.add(host)
            if row["error"] or row["review_error"] or not row["reviewed"]:
                continue
            proposal=head.propose(row)
            if not proposal:
                continue
            obs={k:row.get(k) for k in (*head.OBS,"interior_box","modal_box","confidence")}
            if not obs["interior_box"]:
                image=(folder/"images"/(row["id"]+".jpg")).read_bytes()
                assert hashlib.sha256(image).hexdigest()==sample["sha256"]
                obs["panel_box"],_=panel_contours.detect(image)
                if obs["panel_box"] and obs["layer4"]!="modal":
                    obs["panel_box"]=None
            rows.append(dict(source=batch,sample=row["id"],obs=obs,label=proposal,
                             target=int(row["label"]==proposal)))
    return rows,sources


def fit(rows):
    v=DictVectorizer()
    x=v.fit_transform([head.features(r["obs"],r["label"]) for r in rows])
    lr=LogisticRegression(max_iter=600,tol=1e-7).fit(x,[r["target"] for r in rows])
    model=dict(version=1,bias=float(lr.intercept_[0]),margin=.85,preference_margin=.75,
               weights=dict(zip(v.feature_names_,lr.coef_[0].tolist(),strict=True)))
    assert np.allclose(lr.predict_proba(x)[:,1],[head.score(r["obs"],r["label"],model) for r in rows])
    return model


def train():
    rows,sources=history()
    held=[]
    for batch in sources:
        model=fit([r for r in rows if r["source"]!=batch])
        for r in rows:
            if r["source"]==batch:
                held.append(dict(source=batch,sample=r["sample"],category=r["label"],
                                 target=r["target"],score=head.score(r["obs"],r["label"],model)))
    model=fit(rows)
    head.WEIGHTS.write_text(json.dumps(model,sort_keys=True,allow_nan=False)+"\n")
    accepted=[r for r in held if r["score"]>=model["preference_margin" if r["category"]=="설정" else "margin"]]
    stats=dict(candidates=len(rows),correct_candidates=sum(r["target"] for r in held),
               accepted=len(accepted),correct_accepted=sum(r["target"] for r in accepted))
    AUDIT.mkdir(exist_ok=True,parents=True)
    audit=dict(folds=len(sources),sources=sources,held_out=stats,threshold=model["margin"],preference_threshold=model["preference_margin"],
               method="Leave one prior 50-screen batch out. Candidate reliability before application gates, not final accuracy. Archived policies differ.",
               weights_sha256=hashlib.sha256(head.WEIGHTS.read_bytes()).hexdigest())
    for name,obj in (("audit",audit),("oof",held)):
        (AUDIT/(name+".json")).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
    print(stats,[r for r in held if r["source"]=="purposegate50" and r["sample"]=="046"])


if __name__=="__main__":
    train()

"""Learn conditional task experts. Hold out entire historical collection runs."""
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

import joint_vote as head
from train_active_state import reference
from train_final_evidence import SOURCES as PRIOR

# Earlier fused and banner runs lack active-search reference annotations.
SOURCES = (*PRIOR[2:], ("structure50", "20261227-022637-4df1c571", "structure"))
ROOT = Path(__file__).resolve().parent
AUDIT = ROOT / "artifacts" / "joint_vote_fit"


def history():
    sources, rows, seen, domains = {}, [], set(), set()
    for batch, run, mode in SOURCES:
        raw = (ROOT / ".local" / "comparisons" / run / "report.json").read_bytes()
        ref = (ROOT / "artifacts" / batch / "layers.json").read_bytes()
        report, layers = json.loads(raw), json.loads(ref)
        arm = report["models"][-1]
        samples = {s["id"]: s for s in report["samples"]}
        if (report["status"] != "complete" or report["id"] != run or arm["id"] != mode
                or arm["status"] != "complete" or len(samples) != 50 or len(arm["rows"]) != 50
                or set(samples) != set(layers) or {r["id"] for r in arm["rows"]} != set(samples)):
            raise ValueError("Archive mismatch")
        sources[batch] = dict(report=hashlib.sha256(raw).hexdigest(), layers=hashlib.sha256(ref).hexdigest())
        for r in arm["rows"]:
            sample = samples[r["id"]]
            host = sample["host"].lower().strip(".").removeprefix("www.")
            if (sample["label"] != r["label"] or not host or host in domains
                    or not sample["sha256"] or sample["sha256"] in seen):
                raise ValueError("Bad or duplicate sample")
            domains.add(host)
            seen.add(sample["sha256"])
            if r["error"] or r["review_error"] or not r["reviewed"] or not r.get("reviewer"):
                continue
            target_layer = reference(layers[r["id"]])
            expert = ("search", "modal", "page", "page")[target_layer]
            # Evaluate routing on the archived *prediction*, never ground truth.
            state = r.get("state_choice") or ("search" if r.get("search_state") == "active"
                                             else "modal" if r.get("modal_active") else "other")
            obs = {key: r.get(key) for key in (*head.OBS, "predicted", "retry_status",
                                              "panel_box", "interior_box", "repeat_score")}
            obs["state_choice"] = state
            rows.append(dict(source=batch, sample=r["id"], obs=obs, expert=expert, target=r["label"]))
    return rows, sources


def fit(rows):
    model = dict(version=1, minimum=.72, margin=.23)
    for key in ("page", "modal"):
        pairs = [(r, label) for r in rows if r["expert"] == key for label in head.candidates(r["obs"])]
        vec = DictVectorizer()
        x = vec.fit_transform([head.features(r["obs"], label) for r, label in pairs])
        y = [int(label == r["target"]) for r, label in pairs]
        lr = LogisticRegression(alpha=2., max_iter=500, tol=1e-7).fit(x, y)
        model[key] = dict(bias=float(lr.intercept_[0]),
                          weights=dict(zip(vec.feature_names_, lr.coef_[0].tolist(), strict=True)))
        assert np.allclose(lr.predict_proba(x)[:, 1],
                           [head.score(r["obs"], label, model[key]) for r, label in pairs])
    return model


def train():
    rows, sources = history()
    held = []
    for batch in sources:
        model = fit([r for r in rows if r["source"] != batch])
        for r in rows:
            if r["source"] != batch:
                continue
            before = r["obs"]["predicted"]
            label, score, apply = head.rank(r["obs"], model)
            held.append(dict(source=batch, sample=r["sample"], target=r["target"], before=before,
                             candidate=label, score=score, after=label if apply else before, applied=apply))
    model = fit(rows)
    head.WEIGHTS.write_text(json.dumps(model, sort_keys=True, allow_nan=False)+"\n")
    stats = dict(reviewed=len(rows), applied=sum(r["applied"] for r in held),
                 before_correct=sum(r["before"] == r["target"] for r in held),
                 after_correct=sum(r["after"] == r["target"] for r in held),
                 fixed=sum(r["applied"] and r["after"] == r["target"] for r in held),
                 harmed=sum(r["applied"] and r["before"] == r["target"] for r in held))
    AUDIT.mkdir(exist_ok=True, parents=True)
    audit = dict(folds=len(sources), sources=sources, held_out=stats,
                 experts={k: sum(r["expert"] == k for r in rows) for k in ("page", "modal")},
                 minimum=model["minimum"], margin=model["margin"],
                 method="Leave one batch out. Reference layer partitions training examples only. "
                        "Replay uses archived model-predicted states and historical policies, not the new state head. "
                        "Reviewed screens only. Development analysis, not prospective performance.",
                 weights_sha256=hashlib.sha256(head.WEIGHTS.read_bytes()).hexdigest())
    for name, obj in (("audit", audit), ("oof", held)):
        (AUDIT/(name+".json")).write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n")
    print(stats, audit["experts"])
    print([r for r in held if r["source"] == "structure50" and r["applied"]])


if __name__ == "__main__":
    train()

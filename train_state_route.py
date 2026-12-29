"""Learn pre-review active screen scores using only archived first observations.

Run from the repository root. Each 50-screen collection forms a group.
Original per-screen images are needed locally. The exported model and audit
contain no URLs, screenshot contents, text from pages or reviewer votes.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

import active_state
import state_route as route
import train_active_state as source

SOURCES = (*source.SOURCES, ("state50", "20261227-014327-d3a28ed3", "layers"))


def history(root):
    rows, features, hashes = [], [], {}
    hosts, images = set(), set()
    for batch, run, mode in SOURCES:
        folder = root / ".local" / "comparisons" / run
        raw = (folder / "report.json").read_bytes()
        labels = (root / "artifacts" / batch / "layers.json").read_bytes()
        hashes[batch] = dict(report=hashlib.sha256(raw).hexdigest(),
                             labels=hashlib.sha256(labels).hexdigest())
        report, refs = json.loads(raw), json.loads(labels)
        arm = report["models"][-1]
        samples = {item["id"]: item for item in report["samples"]}
        if (report["status"] != "complete" or report["id"] != run or arm["id"] != mode
                or len(arm["rows"]) != 50 or len(samples) != 50 or refs.keys() != samples.keys()
                or set(samples) != {r["id"] for r in arm["rows"]}):
            raise ValueError("학습 실험과 화면 기준의 연결을 확인하세요.")
        for archived in arm["rows"]:
            sid = archived["id"]
            sample = samples[sid]
            host = sample["host"].lower().strip(".").removeprefix("www.")
            data = (folder / "images" / (sid+".jpg")).read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if not host or host in hosts or sha != sample["sha256"] or sha in images:
                raise ValueError("중복되거나 잘못된 이미지입니다.")
            hosts.add(host)
            images.add(sha)
            features.append(route.visual_features(data))
            # Last two fields are retained for reporting only.
            rows.append((batch, sid, route.observation(archived), source.reference(refs[sid]),
                         archived["reviewed"], archived["first"] != archived["label"]))
    return rows, np.asarray(features), hashes


def fit(rows, x):
    sem, _ = source.fit([r[:4] for r in rows])
    y = [r[3] for r in rows]
    scaler = StandardScaler().fit(x)
    reg = LogisticRegression(alpha=12, max_iter=300).fit(scaler.transform(x), y)
    weights = reg.coef_ / scaler.scale_
    bias = reg.intercept_ - weights @ scaler.mean_
    if not np.allclose([route.visual_scores(f, (weights, bias)) for f in x],
                       reg.predict_proba(scaler.transform(x)), atol=1e-9, rtol=0):
        raise ValueError("이미지 점수 변환 오류")
    return sem, (weights, bias)


def folds(rows, features):
    for batch, _, _ in SOURCES:
        mask = np.array([r[0] != batch for r in rows])
        training = [r for r in rows if r[0] != batch]
        model, image = fit(training, features[mask])
        for i in np.flatnonzero(~mask):
            group, sid, obs, truth, reviewed, wrong = rows[i]
            p = active_state.predict(obs, model)
            scores = route.visual_scores(features[i], image)
            visual = tuple(round(float(x), 6) for x in scores[:2])
            yield dict(group=group, sample=sid, first=obs["first"], truth=truth,
                       reviewed=reviewed, wrong=wrong, signals=p, visual=visual,
                       vote=route.combine(obs["first"], p, visual))


def policy(rows, pixels=True, cutoff=.30):
    extra = [r for r in rows if not r["reviewed"]]
    selected = [r for r in extra if route.combine(r["first"], r["signals"],
                r["visual"] if pixels else (0., 0.), cutoff)["request"]]
    return dict(n=len(rows), originally_skipped=len(extra), added=len(selected),
                added_open=sum(r["truth"] < 2 for r in selected),
                added_closed=sum(r["truth"] >= 2 for r in selected),
                added_first_correct=sum(not r["wrong"] for r in selected),
                skipped_open_wrong=sum(r["truth"] < 2 and r["wrong"] for r in extra),
                reached_open_wrong=sum(r["truth"] < 2 and r["wrong"] for r in selected))


def train(root, output, audit):
    rows, features, hashes = history(root)
    oof = list(folds(rows, features))
    recent = [r for r in oof if r["group"] in {name for name, _, _ in SOURCES[-5:]}]
    sem, (weights, bias) = fit(rows, features)
    data = dict(version=1, observations=sem, pixels=dict(weights=weights.tolist(), bias=bias.tolist()))
    output.write_text(json.dumps(data, sort_keys=True, allow_nan=False)+"\n")
    stats = dict(folds=len(SOURCES), sources=hashes,
                 weights_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                 method="Leave one historical collection out at a time. Only primary predictions, "
                        "geometry, pre-review OCR/roles and pixels enter the model. Class scores "
                        "use equal weights, minimum active mass .05 per source, review threshold .30 "
                        "on disagreement with 4B. These development folds informed model selection. "
                        "Archived routing policies differ. Counts measure potential review coverage, "
                        "not 8B corrections or final accuracy.",
                 grouped=policy(oof), grouped_semantic_only=policy(oof, False),
                 recent=policy(recent), recent_semantic_only=policy(recent, False),
                 recent_sweep={str(t): policy(recent, cutoff=t) for t in (.2,.25,.3,.35,.4,.5)},
                 groups={k: policy([r for r in oof if r["group"] == k]) for k,_,_ in SOURCES})
    audit.mkdir(exist_ok=True, parents=True)
    for name, payload in [("oof", oof), ("audit", stats)]:
        (audit/(name+".json")).write_text(json.dumps(payload, indent=2, allow_nan=False)+"\n")
    print(stats["grouped"], stats["recent"], stats["recent_semantic_only"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).parent)
    p.add_argument("--output", type=Path, default=route.WEIGHTS)
    p.add_argument("--audit-dir", type=Path, default=Path("artifacts/route_fit"))
    args = p.parse_args()
    train(args.root, args.output, args.audit_dir)

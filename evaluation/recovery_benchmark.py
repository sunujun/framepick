"""Fresh paired purpose-gated and recovery-assisted runs. See docs/recovery.md."""
import argparse
import shutil

import recovery
from evaluation import route_benchmark as previous

base=previous.base
WORK=base.ROOT/"artifacts/recovery"
GROUPS="nop"
COHORTS=("nop","q","r","s","qr","qs","rs","qrs","t","u","tu")
FILES=(*previous.FILES,"recovery.py","audit/recovery.mjs","evaluation/recovery_benchmark.py","package-lock.json")


def reference(groups):
    if groups not in COHORTS:
        raise ValueError("Unknown recovery cohort")
    return WORK/("reference.json" if groups==GROUPS else "reference-"+groups+".json")


def protocol(groups=GROUPS):
    return dict(model="qwen4",temperature=0,seed=42,max_steps=previous.discovery.MAX_STEPS,
                weights_sha256=previous.qa_review.MODEL.weight_sha256,
                runner_sha256=base.digest(base.ROOT/n for n in FILES),
                manifest_sha256=base.digest(base.CASES/g/n for g in groups for n in ("cases.json","oracle.mjs")),
                reference_sha256=base.digest([reference(groups)]))


def summarize(rows,method,load):
    stats=previous.summarize(rows,method,load)
    items=[r[method] for r in rows]
    stats.update(unresolved_rate=round(100*stats["unresolved"]/stats["count"],2),
                 retry_count=sum(len(i.get("retries",[])) for i in items),
                 keyboard_count=sum(bool(i.get("keyboard")) for i in items),
                 cross_checked=sum(i.get("visual",{}).get("status")=="confirmed" for i in items))
    return stats


def freeze(groups=GROUPS):
    pin=protocol(groups)["runner_sha256"]
    folder=WORK/"frozen"/pin
    for name in FILES:
        target=folder/name
        target.parent.mkdir(exist_ok=True,parents=True)
        if not target.exists():
            shutil.copyfile(base.ROOT/name,target)
    if base.digest(folder/f for f in FILES)!=pin:
        raise RuntimeError("평가 코드 사본 불일치")
    return pin


def run(groups=GROUPS,repeat=False):
    print("Frozen",freeze(groups),flush=True)
    entries=list(base.load_cases(groups,reference(groups)))
    index=WORK/("id" if groups==GROUPS else "id-"+groups)
    if repeat:
        index=index.with_name(index.name+"-repeat")
    title="같은 과제 재검사" if repeat else "재탐색과 화면 교차 검증"
    return previous.compare(entries,index,lambda:protocol(groups),summarize,title,not repeat,
                            enhanced=recovery.run_agent)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groups",choices=COHORTS,default=GROUPS)
    parser.add_argument("--repeat",action="store_true")
    run(**vars(parser.parse_args()))

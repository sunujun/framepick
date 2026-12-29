"""A prospective comparison. Both runners operate on the same previously unused pairs."""
import argparse
import json

import assertion_intent
from evaluation import scope_benchmark as scope
import scoped
from evaluation import trace_benchmark as trace
from evaluation.trace_benchmark import base, kb, route_benchmark

WORK=base.ROOT/"artifacts/conditions"
REFERENCE=WORK/"reference.json"
GROUPS=("an","ao","ap")
FILES=(*scope.FILES,"assertion_intent.py","audit/assertions.mjs","evaluation/intent_benchmark.py")


def pin(saved=None):
    digest=base.digest
    params=dict(model="qwen4",temperature=0,seed=42,max_steps=route_benchmark.discovery.MAX_STEPS,
                weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
                runner_sha256=digest(base.ROOT/f for f in FILES),
                resilient_sha256=digest(base.ROOT/f for f in kb.FILES[-3:]),
                memory_sha256=digest(base.ROOT/f for f in trace.FILES[-3:]),
                scope_sha256=digest(base.ROOT/f for f in scope.FILES[-3:]),
                intent_sha256=digest(base.ROOT/f for f in FILES[-3:]),
                manifest_sha256=digest(base.CASES/g/f for g in GROUPS
                                       for f in ("cases.json","oracle.mjs","preflight.json")),
                reference_sha256=digest([REFERENCE]))


    if saved:
        params["baseline_sha256"]=digest([base.DATA/"journeys"/saved["id"]/"report.json"])
    return params


def run(freeze,recheck=False):
    path=WORK/("id-dev" if recheck else "id")
    if path.exists():
        raise ValueError("A previous run is preserved in this slot")
    snapshot=None
    tag=WORK/("frozen-dev" if recheck else "frozen-id")
    if recheck:
        from evaluation.verify_split import verify
        original=(WORK/"id").read_text().strip()
        if verify(original)["status"]!="complete":
            raise ValueError("Unverified independent baseline")
        snapshot=json.loads((base.DATA/"journeys"/original/"report.json").read_bytes())
        current=pin()
        prior=snapshot["protocol"]
        if any(prior.get(k)!=v for k,v in current.items() if k not in ("runner_sha256","intent_sha256")):
            raise ValueError("Inputs or model changed")
        source=WORK/"frozen"/prior["runner_sha256"]
        if base.digest(source/f for f in scope.FILES)!=base.digest(base.ROOT/f for f in scope.FILES):
            raise ValueError("Baseline code changed")

    key=kb.freeze_files(WORK,FILES)
    print("Frozen",key,flush=True)
    if freeze:
        tag.write_text(key)
        return
    if tag.read_text().strip()!=key:
        raise ValueError("Runner has changed since freeze")
    entries=kb.paired_entries(GROUPS,REFERENCE)
    print(len(entries)//2,"verified pairs",flush=True)
    route_benchmark.compare(entries,path,lambda:pin(snapshot),trace.summarize,
        "검사 목적과 검증 조건의 일치"+(" · 개발용 재검사" if recheck else ""),not recheck,
        enhanced=assertion_intent.run_agent,
        baseline=scoped.run_agent,resilient=True,previous_snapshot=snapshot)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    parser.add_argument('--recheck',action='store_true')
    args=parser.parse_args()
    run(args.freeze,args.recheck)

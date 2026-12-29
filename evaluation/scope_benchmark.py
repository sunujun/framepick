"""A prospective comparison. Both runners operate on the same previously unused pairs."""
import argparse

import path_memory
import scoped
from evaluation import trace_benchmark as trace
from evaluation.trace_benchmark import base, kb, route_benchmark

WORK=base.ROOT/"artifacts/scope"
REFERENCE=WORK/"reference.json"
GROUPS=("ak","al","am")
FILES=(*trace.FILES,"audit/roving.mjs","scoped.py","audit/scoped.mjs","evaluation/scope_benchmark.py")


def pin():
    digest=base.digest
    return dict(model="qwen4",temperature=0,seed=42,max_steps=route_benchmark.discovery.MAX_STEPS,
                weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
                runner_sha256=digest(base.ROOT/f for f in FILES),
                resilient_sha256=digest(base.ROOT/f for f in kb.FILES[-3:]),
                memory_sha256=digest(base.ROOT/f for f in trace.FILES[-3:]),
                scope_sha256=digest(base.ROOT/f for f in FILES[-3:]),
                manifest_sha256=digest(base.CASES/g/f for g in GROUPS
                                       for f in ("cases.json","oracle.mjs","preflight.json")),
                reference_sha256=digest([REFERENCE]))


def run(freeze):
    key=kb.freeze_files(WORK,FILES)
    print("Frozen",key,flush=True)
    if freeze:
        (WORK/"frozen-id").write_text(key)
        return
    if (WORK/"frozen-id").read_text().strip()!=key:
        raise ValueError("Runner has changed since freeze")
    entries=kb.paired_entries(GROUPS,REFERENCE)
    print(len(entries)//2,"verified pairs",flush=True)
    route_benchmark.compare(entries,WORK/"id",pin,trace.summarize,
        "영역별 목적지 식별과 회귀 테스트",True,enhanced=scoped.run_agent,
        baseline=path_memory.run_agent,resilient=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true')
    run(parser.parse_args().freeze)

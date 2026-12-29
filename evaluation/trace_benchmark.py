"""Fresh paired comparison of the preceding release and first-attempt recovery."""
import argparse
import json
import path_memory
import resilient
from evaluation import keyboard_benchmark as kb, split_benchmark as split, route_benchmark

base=kb.base
WORK=base.ROOT/"artifacts/trace"
REFERENCE=WORK/"reference.json"
GROUPS=("ah","ai","aj")
FILES=(*kb.FILES,"audit/memory.mjs","path_memory.py","evaluation/trace_benchmark.py")


def pin(original=None):
    data=dict(model="qwen4",temperature=0,seed=42,max_steps=route_benchmark.discovery.MAX_STEPS,
                weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
                runner_sha256=base.digest(base.ROOT/f for f in FILES),
                resilient_sha256=base.digest(base.ROOT/f for f in kb.FILES[-3:]),
                memory_sha256=base.digest(base.ROOT/f for f in FILES[-3:]),
                manifest_sha256=base.digest(base.CASES/g/f for g in GROUPS
                                           for f in ("cases.json","oracle.mjs","preflight.json")),
                reference_sha256=base.digest([REFERENCE]))
    if original:
        data["baseline_sha256"]=base.digest([base.DATA/"journeys"/original["id"]/"report.json"])
    return data


def recovery_counts(rows,method):
    # A retry is allowed only after an undetermined first pass in both strategies.
    attempts=[r for r in rows if r[method].get("retries")]
    correct=sum(r[method]["reached"] and r[method]["defect"] is r["truth"] for r in attempts)
    wrong=sum(r[method]["defect"] is not None and r[method]["defect"] is not r["truth"] for r in attempts)
    eligible=sum(bool(r[method].get("retries")) or r[method]["defect"] is None for r in rows)
    def rate(n,d):
        return round(100*n/d,2) if d else None
    return dict(recovery_successes=correct,recovery_wrong=wrong,first_unresolved=eligible,
                recovery_rate=rate(correct,len(attempts)),recovery_yield=rate(correct,eligible),
                retry_coverage=rate(len(attempts),eligible))


def summarize(rows,method,load):
    return dict(split.summarize(rows,method,load),**recovery_counts(rows,method))


def run(recheck=False):
    original=None
    if recheck:
        from evaluation.verify_split import verify
        key=(WORK/"id").read_text().strip()
        verify(key)
        original=json.loads((base.DATA/"journeys"/key/"report.json").read_bytes())
        for k,v in pin().items():
            if k not in ("runner_sha256","memory_sha256") and original["protocol"][k]!=v:
                raise ValueError("Changed inputs or previous runner")
    entries=kb.paired_entries(GROUPS,REFERENCE)
    print("Frozen",kb.freeze_files(WORK,FILES),flush=True)
    print(len(entries)//2,"verified pairs",flush=True)
    route_benchmark.compare(entries,WORK/("id-dev" if recheck else "id"),lambda:pin(original),summarize,
                            "첫 화면과 조작 이력 기반 복구" + (" · 개발용 재검사" if recheck else ""),
                            not recheck,baseline=resilient.run_agent,enhanced=path_memory.run_agent,
                            resilient=True,previous_snapshot=original)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--recheck",action="store_true")
    run(**vars(ap.parse_args()))

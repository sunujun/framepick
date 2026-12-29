"""Independent, matched public UI fixes. No task-specific hints enter either strategy."""
import argparse
import json
import re
import shutil

import evidence
import resilient
from evaluation import split_benchmark as split, route_benchmark

base=split.base
WORK=base.ROOT/"artifacts/keyboard"
GROUPS=("ae","af","ag")
REFERENCE=WORK/"reference.json"
FILES=(*split.FILES,"resilient.py","audit/resilient.mjs","evaluation/keyboard_benchmark.py")
PREVIOUS="1acbc62e3c892245bc54f90c53be360a4b821fa59f2d6d095edf8a3c4f358f5f"


def pin(original=None):
    digest=base.digest
    data=dict(model="qwen4",temperature=0,seed=42,max_steps=route_benchmark.discovery.MAX_STEPS,
                weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
                runner_sha256=digest(base.ROOT/f for f in FILES),
                resilient_sha256=digest(base.ROOT/f for f in FILES[-3:]),
                manifest_sha256=digest(base.CASES/g/f for g in GROUPS
                                       for f in ("cases.json","oracle.mjs","preflight.json")),
                reference_sha256=digest([REFERENCE]))
    if original:
        data["baseline_sha256"]=digest([base.DATA/"journeys"/original["id"]/"report.json"])
    return data


def freeze():
    return freeze_files(WORK,FILES)


def freeze_files(work,files):
    key=base.digest(base.ROOT/f for f in files)
    target=work/"frozen"/key
    for f in files:
        dest=target/f
        dest.parent.mkdir(exist_ok=True,parents=True)
        if not dest.exists():
            shutil.copyfile(base.ROOT/f,dest)
    if base.digest(target/f for f in files)!=key:
        raise ValueError("Inconsistent runner snapshot")
    return key


def entries():
    return paired_entries(GROUPS,REFERENCE)


def paired_entries(groups,reference):
    prior={r["source"].casefold().split("/commit/")[0] for p in base.CASES.glob("*/cases.json")
           if p.parent.name not in groups for r in json.loads(p.read_bytes())}
    seen=set()
    names=set()
    ground=json.loads(reference.read_bytes())
    for group in groups:
        check=json.loads((base.CASES/group/"preflight.json").read_bytes())
        independent=[{k:v for k,v in ref.items() if k!="build" or "build" in check[0]}
                     for ref in ground if ref["group"]==group]
        if independent!=check:raise ValueError(f"Independent oracle mismatch in {group}")
    items=list(base.load_cases(groups,reference))
    for idx in range(0,len(items),2):
        (a,x,_,_),(b,y,_,_)=items[idx:idx+2]
        if not (a["truth"] and not b["truth"] and a["build"]=="before" and b["build"]=="after"
                and a["scenario"]==b["scenario"] and a["version"]!=b["version"]
                and a["project"]==b["project"] and a["source"]==b["source"]
                and a["source"].endswith("/commit/"+b["version"])
                and all(x[k]==y[k] for k in ("goal","width","height"))):
            raise ValueError("Unpaired defect "+a["id"])
        if not re.fullmatch("https://github.com/[^/]+/[^/]+/commit/[a-f0-9]{40}",a["source"]):
            raise ValueError("Invalid fix source")
        repo=a["source"].casefold().split("/commit/")[0]
        if repo in prior|seen or a["project"] in names:
            raise ValueError("Repeated repository "+repo)
        seen.add(repo)
        names.add(a["project"])
    if len(seen)<30:raise ValueError("At least 30 distinct fixes required")
    return items


def run(recheck=False):
    print("Frozen",freeze(),flush=True)
    data=entries()
    original=None
    if recheck:
        from evaluation.verify_split import verify
        key=(WORK/"id").read_text().strip()
        verify(key)
        original=json.loads((base.DATA/"journeys"/key/"report.json").read_bytes())
        for k,v in pin().items():
            if k not in ("runner_sha256","resilient_sha256") and original["protocol"][k]!=v:
                raise ValueError("Reference corpus or model changed")
    print(len(data)//2,"verified pairs",flush=True)
    path=WORK/("id-dev" if recheck else "id")
    title="탐색 문장과 첫 화면 · 개발용 재검사" if recheck else "키보드 탐색과 미판정 복구"
    route_benchmark.compare(data,path,lambda:pin(original),split.summarize,title,not recheck,
                            baseline=evidence.run_agent,enhanced=resilient.run_agent,resilient=True,previous_snapshot=original)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recheck",action="store_true",help="Development only. Measure the revised agent against the prior measured baseline.")
    run(**vars(parser.parse_args()))

"""Fresh paired measurement of the recovery baseline and the separated evidence strategy."""
import argparse
import json
import shutil

import evidence
import recovery
from evaluation import recovery_benchmark as previous, route_benchmark

base = previous.base
WORK = base.ROOT / "artifacts/split"
GROUPS = "vwx"
FRESH = ("y", "z", "aa")
FINAL = ("ab", "ac", "ad")
FILES = (*previous.FILES, "vl_engine.py", "evidence.py", "evaluation/split_benchmark.py", "audit/evidence.mjs")
REFERENCE = WORK / "reference.json"


def corpus(fresh, final=False):
    if final:
        return FINAL, WORK / "final.json"
    return (FRESH, WORK / "fresh.json") if fresh else (GROUPS, REFERENCE)


def protocol(fresh=False, final=False):
    groups, reference = corpus(fresh, final)
    return dict(model="qwen4", temperature=0, seed=42, max_steps=route_benchmark.discovery.MAX_STEPS,
                weights_sha256=route_benchmark.qa_review.MODEL.weight_sha256,
                runner_sha256=base.digest(base.ROOT / n for n in FILES),
                manifest_sha256=base.digest(base.CASES / g / n for g in groups
                                            for n in ("cases.json", "oracle.mjs")),
                reference_sha256=base.digest([reference]))


def summarize(rows, method, load):
    stats = previous.summarize(rows, method, load)
    items = [r[method] for r in rows]
    stats.update(model_calls=sum(i["model_calls"] for i in items),
                 browser_only=sum(not i.get("error") and i["model_calls"] == 0 for i in items))
    return stats


def freeze():
    pin = base.digest(base.ROOT / n for n in FILES)
    folder = WORK / "frozen" / pin
    for name in FILES:
        target = folder / name
        target.parent.mkdir(exist_ok=True, parents=True)
        if not target.exists():
            shutil.copyfile(base.ROOT / name, target)
    if base.digest(folder / f for f in FILES) != pin:
        raise RuntimeError("평가 코드 사본 불일치")
    return pin


def run(fresh=False, final=False, recheck=False):
    print("Frozen", freeze(), flush=True)
    entries = list(base.load_cases(*corpus(fresh or recheck,final)))
    if final:
        prior = {t["source"].split("/commit/")[0].casefold()
                 for group in (*"abcdefghijklmnopqrstuvwx", *FRESH)
                 for t in json.loads((base.CASES/group/"cases.json").read_bytes())}
        if any(row["source"].split("/commit/")[0].casefold() in prior for row, *_ in entries):
            raise ValueError("이전에 검사한 저장소가 포함됐습니다.")
    label = "동작 검증과 의미 판단 분리" if fresh else "동작 검증과 의미 판단 분리 · 재검사"
    index = "id-fresh" if fresh else "id-repeat"
    if final:
        index, label = "id-final", "동작과 대상 분리 · 최종 평가"
    elif recheck:
        index, label = "id-recheck", "다중 페이지와 포커스 · 2차 재검사"
    route_benchmark.compare(entries, WORK / index, lambda: protocol(fresh or recheck,final),
                            summarize, label, fresh or final,
                            enhanced=evidence.run_agent, baseline=recovery.run_agent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fresh", action="store_true", help="Run the second cohort")
    group.add_argument("--recheck", action="store_true", help="Recheck cohort two as development data")
    group.add_argument("--final", action="store_true", help="Run the independent final cohort")
    run(**vars(parser.parse_args()))

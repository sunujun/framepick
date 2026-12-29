"""Ask a fixed extra question on every reviewed example of three frozen runs.

Called explicitly, never as part of the production classifier or a timed trial.
Use the same normalized bytes the original model saw. Exclude raw labels from
each query and allow an interrupted local collection to resume.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import time

import compare_inference as inference
import compare_run
import compare_store
import review_utility
import vl_engine

BATCHES = (
    ("20261227-000033-60556ac6", "utility"),
    ("20261227-002808-a4696ee5", "focus"),
    ("20261227-004411-0dd56c91", "focus"),
)


def select(root):
    seen = set()
    for key, name in BATCHES:
        report = compare_store.load_report(root, key)
        model = report["models"][-1]
        if report["status"] != "complete" or model["id"] != name:
            raise ValueError("이전 비교 실행과 정책을 확인하세요.")
        samples = {s["id"]:s for s in report["samples"]}
        for r in model["rows"]:
            if not r["reviewer"] or not r["first"]:
                continue
            sample = samples[r["id"]]
            if sample["sha256"] in seen:
                raise ValueError("학습 대상 화면이 중복됩니다.")
            seen.add(sample["sha256"])
            yield key, sample, r["retry_status"]=="skip"


def collect(root, path):
    rows = list(select(root))
    pending = {(key,x["id"],x["sha256"],skip) for key,x,skip in rows}
    if path.is_file():
        for line in path.read_text().splitlines():
            item = json.loads(line)
            identity = (item["batch"],item["id"],item["sha"],item["skipped"])
            if identity not in pending or item["cue"] not in review_utility.rules.CUES:
                raise ValueError("다른 비교 실행의 결과 또는 중복된 관측이 있습니다.")
            pending.remove(identity)
    if not pending:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    inference_key = inference.PAIR[1]
    compare_run.verify([inference_key])
    with ExitStack() as stack:
        stack.enter_context(compare_run.exclusive(root))
        stack.enter_context(vl_engine.reserve_for_comparison(root))
        slot = stack.enter_context(inference._slot(inference_key, warmup=True, mapped=True))
        out = stack.enter_context(path.open("a"))
        for index,(key,s,skip) in enumerate(rows,1):
            if (key,s["id"],s["sha256"],skip) not in pending:
                continue
            raw = compare_store.model_image(root/"comparisons"/key,s)
            if hashlib.sha256(raw).hexdigest() != s["sha256"]:
                raise ValueError("화면이 수집 당시와 다릅니다.")
            body = inference.request_body(raw)
            start = time.monotonic()
            cue = review_utility.retry(slot,body)
            seconds = round(time.monotonic()-start,5)
            record = dict(batch=key,id=s["id"],sha=s["sha256"],cue=cue,seconds=seconds,skipped=skip)
            print(json.dumps(record),file=out,flush=True)
            print(f"{index}/{len(rows)} · {seconds:.2f}초",flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="기존 세 묶음의 재검토 화면에 추가 질문을 한 번씩 전송")
    parser.add_argument("output",type=Path)
    parser.add_argument("--root",type=Path,default=Path(".local"))
    args=parser.parse_args()
    collect(args.root.resolve(),args.output)

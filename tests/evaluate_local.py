"""Run local Qwen on a rendered, labelled fixture directory without opening the library.
Run from Framepick root with PYTHONPATH=. .venv/bin/python tests/evaluate_local.py run artifacts/run.json
Use 'score artifacts/run.json' only once decisions are finalized.
"""

import argparse
import hashlib
import json
import threading
from pathlib import Path
from statistics import median

import review_checks
import server
import vl_engine


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inference(path):
    # The input contains pixels and automatic OCR only. No filenames or labels.
    _, _, pixels, _ = server.decode(path.read_bytes())
    report = server.analyze(pixels)
    ctx = {"regions": report["regions"], "theme": report["theme"]}
    if hint := review_checks.layout_hint(ctx["regions"]):
        ctx["layout_hint"] = hint
    answer = vl_engine.analyze(pixels, "overview", "", threading.Event(), ctx)
    answer["result"] = review_checks.check_display(answer["result"], ctx)
    return {
        **answer,
        "image": digest(pixels),
        "ocr": digest(json.dumps(report["regions"], sort_keys=True).encode()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["run", "score"])
    p.add_argument("output", type=Path)
    p.add_argument("--images", type=Path, default=Path("artifacts/unseen"))
    p.add_argument("--labels", type=Path, default=Path("tests/unseen/cases.json"))
    args = p.parse_args()
    if args.mode == "run":
        images = sorted(args.images.glob("*.png"))
        if not images or args.output.exists():
            p.error("Missing input images or output already exists")
        data = {
            "version": vl_engine.PROMPT_VERSION,
            "model": vl_engine.MODEL,
            "labels": digest(args.labels.read_bytes()),
            "items": {},
        }
        try:
            for num, path in enumerate(images, 1):
                data["items"][path.stem] = inference(path)
                args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2))
                print(num, "/", len(images), flush=True)
        finally:
            vl_engine.shutdown()
        return
    data = json.loads(args.output.read_text())
    labels = json.loads(args.labels.read_text())
    assert digest(args.labels.read_bytes()) == data["labels"]
    assert {x["id"] for x in labels} == set(data["items"])
    primary = accepted = 0
    for row in labels:
        r = data["items"][row["id"]]["result"]
        primary += r["category"] == row["primary"]
        accepted += r["category"] in [row["primary"], *row["alternatives"]]
        print(
            row["id"],
            row["primary"],
            r["category"],
            r.get("model_category", "—"),
            r["purpose"],
        )
    print(
        data["version"],
        "primary",
        primary,
        "incl alternatives",
        accepted,
        "total",
        len(labels),
        "median ms",
        median(i["elapsed_ms"] for i in data["items"].values()),
    )


if __name__ == "__main__":
    main()

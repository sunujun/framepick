"""Compare strict screen types and elapsed time for matched local Qwen runs."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import median


def compare(before, after, label, directory):
    """Reject comparisons across different screens, OCR, labels or models."""
    data = label.read_bytes()
    labels = json.loads(data)
    ids = {r["id"] for r in labels}
    if (
        len(ids) != len(labels)
        or not ids
        or ids != {p.stem for p in directory.glob("*.png")}
    ):
        raise ValueError(f"Check image IDs for {label}")
    if before["model"] != after["model"]:
        raise ValueError("Different models")
    for doc in (before, after):
        if doc["labels"] != sha256(data).hexdigest() or set(doc["items"]) != ids:
            raise ValueError(f"Unpaired labels or IDs for {label}")
    rows = []
    for target in labels:
        key = target["id"]
        path = directory / f"{key}.png"
        left, right = before["items"][key], after["items"][key]
        if any(left[k] != right[k] for k in ("image", "ocr")):
            raise ValueError(f"Different pixels or OCR for {path}")
        for run in (left, right):
            if (
                "original" in run
                and run["original"] != sha256(path.read_bytes()).hexdigest()
            ):
                raise ValueError(f"Image changed since inference: {path}")
            if run.get("timings", {}).get("cache_n"):
                raise ValueError(f"Cached prompt for {path}")
        raw = right["result"]
        rows.append(
            {
                **target,
                "path": str(path),
                "before": left["result"]["category"],
                "after": raw["category"],
                "raw_after": raw.get("model_category") or raw["category"],
                "ms": [s["elapsed_ms"] for s in (left, right)],
                "tokens": [s["output_tokens"] for s in (left, right)],
                "findings": [len(s["result"]["findings"]) for s in (left, right)],
                "purpose": raw["purpose"],
                "cue": raw.get("cue"),
                "basis": raw.get("basis"),
            }
        )
    return rows


def summary(rows, *, legacy_before=False):
    scores = {
        field: sum(r[field] == r["primary"] for r in rows)
        for field in ("before", "after", "raw_after")
    }
    if legacy_before:
        # Score the old run within its original vocabulary, while keeping
        # the new run's strict score and its projected score separate.
        def nine(value):
            return "기타" if value == "도구" else value

        if any(r["before"] == "도구" for r in rows):
            raise ValueError("The baseline is already using the new taxonomy")
        scores["before"] = sum(r["before"] == nine(r["primary"]) for r in rows)
        scores["after_nine_types"] = sum(
            nine(r["after"]) == nine(r["primary"]) for r in rows
        )
    ms = [median(r["ms"][i] for r in rows) for i in range(2)]
    return {
        "count": len(rows),
        **scores,
        "ms": ms,
        "reduction": 1 - ms[1] / ms[0] if ms[0] else None,
        "faster": sum(r["ms"][1] < r["ms"][0] for r in rows),
        "tokens": [sum(r["tokens"][i] for r in rows) for i in range(2)],
        "findings": [sum(r["findings"][i] for r in rows) for i in range(2)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument(
        "directory", type=Path, help="Folder with PNG files and cases.json"
    )
    parser.add_argument(
        "--legacy-before",
        action="store_true",
        help="Compare a nine-type baseline against a run with 도구. Supply ten-type primary labels for both.",
    )
    args = parser.parse_args()
    rows = compare(
        json.loads(args.before.read_bytes()),
        json.loads(args.after.read_bytes()),
        args.directory / "cases.json",
        args.directory,
    )
    for r in rows:
        print(r["id"], r["primary"], r["before"], "→", r["after"], r["ms"])
    print(
        json.dumps(summary(rows, legacy_before=args.legacy_before), ensure_ascii=False)
    )


if __name__ == "__main__":
    main()

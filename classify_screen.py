"""Classify unlabeled screenshots without retaining images or running two models together."""

import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import compare_inference
import compare_jobs
import compare_lazy
import compare_run
import compare_signals
import compare_store
import vl_engine
from compare_models import CASCADE, LAZY, PAIR, QUEUED


def ready():
    return any(m["id"] == CASCADE and m["ready"] for m in compare_jobs.installed())


def signals_ready():
    return compare_signals.installed()


def from_library(data, raw, *, enhanced=False):
    return classify(
        data, lambda: compare_store.encode(io.BytesIO(raw)), enhanced=enhanced
    )


def classify(data, load, *, enhanced=False):
    with compare_run.exclusive(data), vl_engine.reserve_for_comparison(data):
        if enhanced and not signals_ready():
            raise ValueError("화면 분류기와 SigLIP 학습 파일을 확인하세요.")
        return compare_inference.on_demand(
            load(),
            compare_run.verify,
            enhanced=enhanced,
        )


def classify_many(data, paths, *, immediate=False):
    """Process one image at a time. A queued review must see exactly the same bytes."""
    if not 1 <= len(paths) <= compare_store.MAX_SAMPLES:
        raise ValueError(
            f"한 번에 1~{compare_store.MAX_SAMPLES}장의 이미지를 지정하세요."
        )
    digests = {}

    def read(index):
        raw = compare_store.normalize(paths[index])
        digest = hashlib.sha256(raw).digest()
        if digests.setdefault(index, digest) != digest:
            raise ValueError(f"{index + 1}번째 이미지가 재검토 전에 변경됐습니다.")
        return raw

    with compare_run.exclusive(data), vl_engine.reserve_for_comparison(data):
        compare_run.verify(PAIR)
        with compare_lazy.session() as engine:
            for index, result in engine.evaluate(
                read, len(paths), queued=not immediate
            ):
                yield {
                    "input": index + 1,
                    "mode": LAZY if immediate else QUEUED,
                    **result,
                }


def main():
    parser = argparse.ArgumentParser(
        prog="./framepick classify",
        description="4B로 분류하고 필요한 화면만 8B로 다시 봅니다. 여러 장은 재검토 대상을 모아서 처리합니다.",
    )
    parser.add_argument("image", type=Path, nargs="+", help="PNG, JPG 또는 WebP 이미지")
    parser.add_argument(
        "--immediate",
        action="store_true",
        help="여러 장을 입력 순서대로 즉시 재검토합니다. 모델을 여러 번 교체할 수 있습니다.",
    )
    parser.add_argument(
        "--consensus",
        action="store_true",
        help="기존 분류기와 SigLIP의 불일치를 재검토 기준에 반영",
    )
    args = parser.parse_args()
    if len(args.image) > 1:
        if args.consensus:
            parser.error(
                "불일치 반영은 한 장씩 실행하세요. 여러 장은 토큰 기준을 사용합니다."
            )
        failed = False
        for result in classify_many(
            compare_run.DATA, args.image, immediate=args.immediate
        ):
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
            failed |= bool(result["error"])
        return int(failed)
    result = classify(
        compare_run.DATA,
        lambda: compare_store.normalize(args.image[0]),
        enhanced=args.consensus,
    )
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return int(bool(result["error"]))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("분류를 중단했습니다.")
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"화면 분류 실패 · {exc}")

"""Run repeatable cross-family vision benchmarks from a local annotated manifest."""

import argparse
import fcntl
import hashlib
import json
import os
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import compare_boards
import compare_inference as inference
import compare_lazy
import compare_models
import compare_signals
import compare_store as store
import model_metrics
import setup_vl
import vl_engine
from model_config import BINARY

DATA = Path(
    os.getenv("FRAMEPICK_DATA") or Path(__file__).resolve().parent / ".local"
).resolve()
PROTOCOL = "framepick-image-primary-v1"
METHOD = (
    "스크린샷 한 장에서 대표 유형 1개를 분류합니다. 같은 이미지·질문, 모델별 1회 예열 후 화면별 1회. "
    "브라우저·OCR·모델 로딩 시간 제외. 메모리는 모델 서버의 추론 중 최대 물리 점유량입니다."
)


def _system(key):
    return subprocess.check_output(["/usr/sbin/sysctl", "-n", key], text=True).strip()


def settings(digest):
    return {
        "protocol": PROTOCOL,
        "dataset_sha256": digest,
        "prompt_sha256": hashlib.sha256(
            json.dumps(inference.request_body(b""), sort_keys=True).encode()
        ).hexdigest(),
        "machine": _system("machdep.cpu.brand_string"),
        "os": "macOS " + platform.mac_ver()[0],
        "ram_gib": int(_system("hw.memsize")) / (1024**3),
        "runtime": "llama.cpp b13599, Metal, load-mode none",
        "temperature": 0,
        "seed": inference.SEED,
        "context": inference.CONTEXT,
        "max_edge": inference.MAX_EDGE,
        "sample_interval_ms": inference.POLL_MS,
        "warmup": "one blank image, excluded",
        "metric": "proc_pid_rusage ri_phys_footprint MiB",
        "input": "screenshot only, JPEG q92, 10-way constrained JSON",
        "repeats": 1,
    }


def entry(key, order):
    m = compare_models.MODELS[compare_models.dependencies([key])[0]]
    is_cascade = key in compare_models.ROUTERS
    routing = {}
    if is_cascade:
        second = compare_models.MODELS[compare_models.PAIR[1]].files
        routing = {
            "review_revision": second.revision,
            "review_weights_sha256": second.weight_sha256,
            "review_projector_sha256": second.projector_sha256,
            "policy": inference.POLICY,
            "threshold": inference.THRESHOLD,
            "top_logprobs": inference.TOP_LOGPROBS,
            "calibration_sha256": inference.CALIBRATION_SHA,
            "trigger": "score lt threshold or missing",
            "fallback": "keep first on invalid review",
            "memory_scope": "peak sum of two resident processes per tick",
        }
    if key in compare_models.LOW_MEMORY:
        routing.update(
            scheduling="two passes" if key == compare_models.QUEUED else "immediate",
            memory_scope="one server from spawn through exit including model switches",
            warmup="initial 4B only, subsequent loads included in sample",
            latency_scope="active service including switches, wait recorded separately",
            runner_sha256=hashlib.sha256(
                Path(compare_lazy.__file__).read_bytes()
            ).hexdigest(),
        )
    if key == compare_models.CONSENSUS:
        routing.update(compare_signals.settings())
    return dict(
        id=key,
        name=compare_models.NAMES[key],
        status="pending",
        rows=[],
        load_ms=None,
        params={
            "revision": m.files.revision,
            "weights_sha256": m.files.weight_sha256,
            "projector_sha256": m.files.projector_sha256,
            "quantization": "Q4_K_M",
            "projector": "F16",
            "order": order,
            **routing,
        },
        **model_metrics.summarize([]),
        **(model_metrics.switch_stats([]) if key in compare_models.LOW_MEMORY else {}),
        **(
            {"threshold": inference.THRESHOLD, **model_metrics.routing_stats([])}
            if is_cascade
            else {}
        ),
    )


@contextmanager
def exclusive(data):
    # Don't let two benchmarks compete for Metal memory in this library.
    (data / "comparisons").mkdir(mode=0o700, parents=True, exist_ok=True)
    with (data / "comparisons" / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as e:
            raise ValueError("이미 비교 평가가 실행 중입니다.") from e
        for saved in (data / "comparisons").glob("*/report.json"):
            # Lock ownership establishes that any older "running" view is stale.
            try:
                prior = store.load_report(data, saved.parent.name)
                if prior["status"] == "running":
                    store.mark_interrupted(prior)
                    store.save(saved, prior)
            except (ValueError, OSError, TypeError, KeyError):
                continue
        yield


def begin(data, manifest, keys, title):
    return _new(data, keys, title, lambda target: store.freeze(manifest, target))


def from_board(data, board, keys, count, version):
    return _new(
        data,
        keys,
        f"보드 {board} · 확인한 화면 {count}장",
        lambda path: compare_boards.freeze(data, board, count, path, version),
    )


def replay(data, source, keys):
    if source["status"] not in ("complete", "failed"):
        raise ValueError("실행 중인 비교는 종료 후에 재실행하세요.")

    def snapshot(target):
        # Link normalized inputs, never recapture a live page or JPEG-encode it twice.
        original = data / "comparisons" / source["id"]
        samples = source["samples"]
        target.mkdir(mode=0o700)
        for sample in samples:
            name = sample["id"] + ".jpg"
            image = original / "images" / name
            if (
                not store.ID.fullmatch(sample["id"])
                or image.is_symlink()
                or image.parent.is_symlink()
            ):
                raise ValueError("잘못된 이미지 경로입니다.")
            store.model_image(original, sample)
            os.link(image, target / name)
        digest = store.dataset_digest(samples)
        if digest != source["params"]["dataset_sha256"]:
            raise ValueError("기존 입력 또는 정답이 변경됐습니다.")
        return samples, digest

    return _new(
        data,
        keys,
        source["title"][:90].removesuffix(" · 재실행") + " · 재실행",
        snapshot,
    )


def _new(data, keys, title, snapshot):
    root = data / "comparisons"
    now = datetime.now().astimezone()
    key = now.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    folder = root / key
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp)
        samples, digest = snapshot(path / "images")
        report = {
            "id": key,
            "title": title or f"화면 {len(samples)}장 · 모델 {len(keys)}개",
            "created": now.isoformat(timespec="seconds"),
            "status": "running",
            "count": len(samples),
            "protocol": METHOD,
            "params": settings(digest),
            "samples": samples,
            "error": None,
            "models": [entry(k, i) for i, k in enumerate(keys, 1)],
        }
        if compare_models.CONSENSUS in keys:
            report["protocol"] = (
                "같은 이미지로 각 방식을 독립 실행합니다. 예열과 브라우저 시간은 제외합니다. "
                "기존 방식은 4B 점수만, 불일치 반영 방식은 판단이 달라질 수 있는 구간에서 기존 화면 분류기와 "
                "SigLIP도 참고합니다. 점수가 기준 미만이거나 누락되면 8B가 같은 이미지를 다시 분류합니다. "
                "보조 분류 시간과 두 서버·보조 모델·Vision의 시점별 합산 최대 메모리를 포함합니다."
            )
            report["params"]["protocol"] = "framepick-image-disagreement-v1"
        elif compare_models.CASCADE in keys:
            report["protocol"] += (
                " 결합 방식은 4B의 유형 첫 토큰 점수가 기준 미만이거나 확인되지 않을 때만 "
                "같은 이미지를 8B가 다시 분류합니다. 메모리는 두 서버의 시점별 합계 중 최댓값입니다."
            )
            report["params"]["protocol"] = "framepick-image-primary-cascade-v1"
        if any(k in compare_models.LOW_MEMORY for k in keys):
            report["protocol"] = (
                "같은 이미지를 독립적으로 분류합니다. 교체 방식은 최초 4B 준비만 제외하고 추가 로딩과 종료 비용을 포함합니다. "
                "모아서 재검토할 때 다른 화면을 기다리는 시간은 별도입니다. "
                "메모리는 25ms마다 실행 중인 서버의 물리 점유량을 합산한 최댓값입니다."
            )
            report["params"]["protocol"] = "framepick-image-lazy-v1"
            report["params"]["warmup"] = (
                "resident models once, low-memory modes initial 4B only"
            )
        store.save(path / "report.json", report)
        path.rename(folder)
    print(f"비교 시작 · {key} · {len(samples)}장 · {digest[:12]}", flush=True)
    return report


def publish(data, report):
    if report["status"] != "complete":
        raise ValueError("완료된 비교만 MLflow에 기록할 수 있습니다.")
    if not report.get("tracking"):
        try:
            report["tracking"] = model_metrics.track(data, report)
        except Exception as exc:
            report["error"] = (
                f"측정은 완료됐습니다. MLflow 기록 재시도: ./framepick compare --track {report['id']}"
            )
            store.save(data / "comparisons" / report["id"] / "report.json", report)
            raise RuntimeError(report["error"]) from exc
        report["error"] = None
        store.save(data / "comparisons" / report["id"] / "report.json", report)
    print("MLflow", store.mlflow_url(report))


def verify(keys, checkpoint=None):
    if compare_models.CONSENSUS in keys and not compare_signals.installed():
        raise ValueError(
            "불일치 비교에는 로컬 화면 색인, 다중 유형 분류기와 SigLIP 의미 모델이 필요합니다."
        )
    required = compare_models.dependencies(keys)
    if not setup_vl.valid_runtime(BINARY):
        raise ValueError(
            "런타임이 없거나 손상됐습니다. ./framepick compare --prepare --models "
            + " ".join(required)
        )
    missing = [k for k in required if not compare_models.verify(k, checkpoint)]
    if missing:
        raise ValueError(
            "모델 설치 또는 복구가 필요합니다. ./framepick compare --prepare --models "
            + " ".join(missing)
        )


class Cancelled(Exception):
    pass


def _clock_offset():
    # macOS mach_absolute_time pauses in sleep, unlike elapsed wall time.
    return time.time() - time.monotonic()


def _auxiliary_snapshot(model):
    # Keep a concurrent model replacement from mixing two sets of weights
    # under the same comparison ID. File hashing is outside the sample clock.
    if model["id"] != compare_models.CONSENSUS:
        return None
    expected = model["params"]
    if any(expected.get(k) != v for k, v in compare_signals.settings().items()):
        raise ValueError("비교 준비 중 보조 모델이 변경됐습니다.")
    return tuple(
        (s.st_ino, s.st_size, s.st_ctime_ns)
        for s in (p.stat() for p in compare_signals.assets().values())
    )


@contextmanager
def _predictions(key, cancel, read, count, on_defer):
    if key in compare_models.LOW_MEMORY:
        with compare_lazy.session(cancel) as engine:
            yield (
                engine.slot.load_ms,
                engine.evaluate(read, count, key == compare_models.QUEUED, on_defer),
            )
    else:
        with inference.model_server(key, cancel) as (elapsed, predict):
            yield elapsed, ((i, predict(read(i))) for i in range(count))


def measure(data, report, cancel=None):
    def checkpoint():
        if cancel is not None and cancel.is_set():
            raise Cancelled

    folder = data / "comparisons" / report["id"]
    path = folder / "report.json"
    try:
        with vl_engine.reserve_for_comparison(data, checkpoint):
            if cancel is not None:
                verify([m["id"] for m in report["models"]], checkpoint)
            offset = _clock_offset()
            report["params"]["timing_check"] = "wall vs monotonic drift over 2s"
            report["params"]["timing_valid"] = True
            samples = report["samples"]
            position = {s["id"]: i for i, s in enumerate(samples)}

            def read(i):
                checkpoint()
                return store.model_image(folder, samples[i])

            for m in report["models"]:
                checkpoint()
                m["status"] = "running"
                store.save(path, report)
                print(m["name"], "불러오는 중", flush=True)
                auxiliary_snapshot = _auxiliary_snapshot(m)
                if m["id"] == compare_models.QUEUED:
                    m.update(first_done=0, waiting=0)

                def on_defer(current=m):
                    current["first_done"] += 1
                    current["waiting"] += 1
                    store.save(path, report)

                started = time.perf_counter()
                with _predictions(m["id"], cancel, read, len(samples), on_defer) as (
                    elapsed,
                    predictions,
                ):
                    m["load_ms"] = elapsed
                    m["prepare_ms"] = round((time.perf_counter() - started) * 1000, 2)
                    for index, pred in predictions:
                        sample = samples[index]
                        if abs(_clock_offset() - offset) > 2:
                            report["params"]["timing_valid"] = False
                            report["warning"] = (
                                "잠자기 또는 시스템 시간 변경이 감지됐습니다. 속도 비교는 다시 실행하세요."
                            )
                        m["rows"].append(
                            {"id": sample["id"], "label": sample["label"], **pred}
                        )
                        if m["id"] in compare_models.LOW_MEMORY:
                            if m["id"] == compare_models.QUEUED:
                                if pred["reviewed"]:
                                    m["waiting"] -= 1
                                else:
                                    m["first_done"] += 1
                                m["rows"].sort(key=lambda row: position[row["id"]])
                            m.update(model_metrics.switch_stats(m["rows"]))
                        m.update(model_metrics.summarize(m["rows"]))
                        if m["id"] in compare_models.ROUTERS:
                            m.update(model_metrics.routing_stats(m["rows"]))
                        store.save(path, report)
                        if m["done"] % 5 == 0 or m["done"] == report["count"]:
                            print(
                                m["name"],
                                f"{m['done']}/{report['count']}",
                                f"정답 {m['correct']} · 실패 {m['failed']}",
                                flush=True,
                            )
                checkpoint()
                m["batch_wall_ms"] = round((time.perf_counter() - started) * 1000, 2)
                if _auxiliary_snapshot(m) != auxiliary_snapshot:
                    raise ValueError("측정 중 보조 모델이 변경됐습니다.")
                m["status"] = "complete"
                store.save(path, report)
    except BaseException as exc:
        report["status"] = "failed"
        report["error"] = (
            "측정이 중단됐습니다. 완료한 화면까지 표시합니다. 터미널 메시지를 확인하세요."
        )
        if isinstance(exc, Cancelled) or (cancel is not None and cancel.is_set()):
            report["error"] = (
                "사용자가 비교를 중단했습니다. 완료한 화면까지 표시합니다."
            )
        elif isinstance(exc, ValueError):
            report["error"] = (
                "입력과 설치 파일을 확인하세요. 원본이나 설치 파일이 변경됐을 수 있습니다."
            )
        for m in report["models"]:
            if m["status"] == "running":
                m["status"] = "failed"
        store.save(path, report)
        if cancel is not None and cancel.is_set():
            raise Cancelled from None
        raise
    report["status"] = "complete"
    store.save(path, report)
    publish(data, report)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="./framepick compare",
        description="로컬 이미지의 대표 유형을 같은 질문으로 비교한 뒤 MLflow에 기록합니다.",
        epilog="최초 준비: ./framepick compare --prepare --models qwen4 gemma4 intern2 qwen8",
    )
    p.add_argument(
        "dataset", nargs="?", type=Path, help="로컬 스크린샷과 정답 목록 (dataset.json)"
    )
    p.add_argument(
        "--models",
        choices=list(compare_models.NAMES),
        nargs="+",
        default=None,
        help="모델 ID를 실행 순서대로 나열. cascade 동시 상주, lazy 필요할 때 로드, queued 모아서 재검토, consensus 분류 불일치 반영",
    )
    p.add_argument("--title", default="", help="실험 이름 (Framepick에서만 표시)")
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--prepare",
        action="store_true",
        help="선택한 모델과 런타임만 내려받고 해시 검증",
    )
    group.add_argument(
        "--track", metavar="RUN_ID", help="기존 결과를 재측정 없이 로컬 MLflow에 기록"
    )
    if (
        argv
        and argv[0] == "--models"
        and not any(k in argv for k in ["--prepare", "--track", "-h", "--help"])
    ):
        p.error("dataset.json을 --models 앞에 입력하세요.")
    args = p.parse_args(argv)
    if (args.prepare or args.track) and (args.dataset or args.title):
        p.error("준비·기록 모드에는 데이터셋이나 제목이 필요하지 않습니다.")
    if args.track is not None and not store.RUN_ID.fullmatch(args.track):
        p.error("비교 실험 ID를 확인하세요.")
    if args.track and args.models:
        p.error("기존 결과의 모델을 바꿀 수 없습니다.")
    if not args.prepare and not args.track and not args.dataset:
        p.error("dataset.json 경로가 필요합니다.")
    args.models = args.models or list(compare_models.MODELS)
    if (
        len(set(args.models)) != len(args.models)
        or not args.prepare
        and len(args.models) < 2
    ):
        p.error("중복되지 않는 모델을 비교하세요. 평가는 두 모델 이상 필요합니다.")
    if len(args.title) > 100 or any(not c.isprintable() for c in args.title):
        p.error("이름은 한 줄 100자 이하로 입력하세요.")
    return args


def main(argv):
    os.umask(0o077)
    args = parse_args(argv)
    with exclusive(DATA):
        if args.track:
            try:
                previous = store.load_report(DATA, args.track)
            except FileNotFoundError:
                raise ValueError(
                    "비교 기록을 찾을 수 없습니다. 실행 ID와 FRAMEPICK_DATA를 확인하세요."
                ) from None
            except (KeyError, TypeError, ValueError):
                raise ValueError("비교 기록의 형식이 올바르지 않습니다.") from None
            return publish(DATA, previous)
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise RuntimeError("현재 비교 평가는 Apple Silicon Mac에서 지원합니다.")
        if args.prepare:
            setup_vl.ensure_runtime()
            for key in compare_models.dependencies(args.models):
                compare_models.prepare(key)
            if (
                compare_models.CONSENSUS in args.models
                and not compare_signals.installed()
            ):
                print(
                    "Qwen 준비 완료. 불일치 반영에 필요한 로컬 학습 파일은 docs/model-comparison.md를 확인하세요."
                )
            return
        verify(args.models)
        report = begin(DATA, args.dataset, args.models, args.title.strip())
        measure(DATA, report)
        print(
            "결과",
            "http://127.0.0.1:"
            + os.getenv("FRAMEPICK_PORT", "4699")
            + "/compare.html?run="
            + report["id"],
        )


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        sys.exit("평가가 중단됐습니다.")
    except (ValueError, TypeError, RuntimeError, OSError) as exc:
        sys.exit(f"비교 평가 실패 · {exc}")

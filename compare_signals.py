"""Image-only evidence for selecting Qwen reviews. No site context or feedback."""

import hashlib
import json
import math
import multiprocessing as mp
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from vision import CATEGORIES

POLICY = "qwen4-multi-siglip-disagreement-v1"
CALIBRATION_SHA = "d2ed208b40483d3b215ad74ea7479c162b08d8120d4e79f8822e25bfd32f3f8a"
BASE = 0.999
AGREE = 0.95
SUPPORTED = 0.98
DISPUTED = 0.9999
CLASS_MARGIN = 0.05
SIG_MARGIN = 0.5
VOTES = ("classifier", "siglip", "classifier_gap", "siglip_gap")
FIELDS = (*VOTES, "signal_ms", "effective_threshold")


def required(score):
    # Outside this interval all possible auxiliary votes give the same decision.
    return score is not None and AGREE <= score < DISPUTED


def threshold(first, score, votes):
    if not required(score):
        return BASE
    c, s = votes["classifier"], votes["siglip"]
    cg, sg = votes["classifier_gap"], votes["siglip_gap"]
    if (
        c not in CATEGORIES
        or s not in CATEGORIES
        or any(
            type(v) not in (int, float) or not math.isfinite(v) or v < 0
            for v in (cg, sg)
        )
    ):
        raise ValueError("보조 분류 결과를 확인하세요.")
    if c == s:
        return AGREE if c == first else DISPUTED
    if (c == first and cg >= CLASS_MARGIN) or (s == first and sg >= SIG_MARGIN):
        return SUPPORTED
    return BASE


def assets():
    import screen_search
    import site_multilabel
    import site_semantic
    import site_siglip

    return {
        "index_sha256": screen_search.MODEL,
        "classifier_sha256": site_multilabel.MODEL,
        "prompts_sha256": site_semantic.MODEL,
        "encoder_sha256": site_siglip.MODEL,
    }


def installed():
    import site_siglip

    files = assets()
    return (
        sys.platform == "darwin"
        and os.getenv("FRAMEPICK_VISION") != "off"
        and (site_siglip.LIB / "mlx").is_dir()
        and all(p.is_file() for p in files.values())
        and all(
            files[k].with_suffix(".sha256").is_file()
            for k in ("classifier_sha256", "prompts_sha256")
        )
    )


def settings():
    import site_siglip

    return {
        "policy": POLICY,
        "calibration_sha256": CALIBRATION_SHA,
        "trigger": "4B score below effective threshold or missing",
        "memory_scope": "peak tick sum of Qwen pair, signal worker and Vision child",
        "agree_threshold": AGREE,
        "support_threshold": SUPPORTED,
        "dispute_threshold": DISPUTED,
        "classifier_margin": CLASS_MARGIN,
        "siglip_margin": SIG_MARGIN,
        "encoder_signature": site_siglip.signature(),
        "signal_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        **{
            k: site_siglip.DIGEST
            if k == "encoder_sha256"
            else hashlib.sha256(p.read_bytes()).hexdigest()
            for k, p in assets().items()
        },
    }


def evidence(raw):
    import numpy as np

    import screen_search as base
    import site_multilabel as multi
    import site_semantic as semantic
    import site_siglip as encoder
    import site_training as train

    pred = base.classify(raw)
    model = multi.current(pred.index)
    primary, _ = model.predict(pred, train.project(pred.index, pred.features))
    text = semantic.current(pred.index)
    sims = semantic.similarities(encoder.encode(raw), text.prompts)
    # Use the frozen training-set normalization, not the downstream web head.
    # The latter reuses classifier features and would double-count the evidence.
    scores = (semantic.centered(sims) - text.origin) / text.spread
    if not np.isfinite(scores).all():
        raise ValueError("SigLIP 점수가 유효하지 않습니다.")

    def margin(values):
        a, b = np.sort(values)[-2:]
        return round(float(b - a), 6)

    return {
        "classifier": primary.category,
        "classifier_gap": margin(primary.values),
        "siglip": CATEGORIES[int(scores.argmax())],
        "siglip_gap": margin(scores),
    }


def _worker(conn):
    with conn:
        while True:
            try:
                raw = conn.recv_bytes()
            except EOFError:
                return
            if not raw:
                return
            try:
                answer = evidence(raw)
            except (
                ValueError,
                RuntimeError,
                OSError,
                ImportError,
                ArithmeticError,
                KeyError,
                IndexError,
                TypeError,
                EOFError,
            ):
                # Never send file paths, recognized text or tracebacks back to the UI.
                answer = None
            conn.send_bytes(json.dumps(answer, allow_nan=False).encode())


class Worker:
    def __init__(self, proc, conn, cancel):
        self.pid = proc.pid
        self.conn = conn
        self.cancel = cancel

    def __call__(self, raw):
        try:
            self.conn.send_bytes(raw)
            end = time.monotonic() + 150
            while not self.conn.poll(0.1):
                if self.cancel is not None and self.cancel.is_set():
                    raise RuntimeError("보조 분류를 중단했습니다.")
                if time.monotonic() > end:
                    raise RuntimeError("보조 분류 시간이 초과됐습니다.")
            answer = json.loads(self.conn.recv_bytes(2048))
            if answer is None:
                raise ValueError("화면 분류기와 SigLIP 학습 파일, Vision을 확인하세요.")
            return answer
        except (OSError, EOFError) as e:
            raise RuntimeError("로컬 보조 분류기가 중단됐습니다.") from e


@contextmanager
def worker(cancel=None):
    # Isolate MLX allocations from other runs, including reverse-order comparisons.
    ctx = mp.get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=_worker, args=(child,), daemon=True)
    with parent, child:
        proc.start()
        child.close()
        try:
            yield Worker(proc, parent, cancel)
        finally:
            parent.close()
            proc.join(timeout=1)
            if proc.is_alive():
                proc.kill()
                proc.join()
            proc.close()

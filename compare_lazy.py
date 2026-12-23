"""Run the existing 4B → 8B policy with only one live server at a time."""

import ctypes
import threading
import time
from contextlib import ExitStack, contextmanager

import compare_inference as inference
from compare_models import PAIR

FOUR, EIGHT = PAIR


class Footprint(inference.Sampler):
    """Sample from spawn through wait(). Only the current process can contribute."""

    def __init__(self):
        self.started = False
        self.lock = threading.Lock()
        self.peak = 0
        self.closing = False

    def start(self, pid):
        super().__init__(pid)
        self._sample()
        self.worker.start()
        self.started = True

    def _sample(self, *, mandatory=False):
        with self.lock:
            data = inference.Usage()
            status = self.read(self.pids[0], 0, ctypes.byref(data))
            if status == 0 and data.physical:
                self.peak = max(self.peak, data.physical)
            elif mandatory or (self.peak and not self.closing):
                # A PID may be unreadable immediately after spawn or during exit.
                self.lost = True

    def closed(self):
        if self.started:
            self.stop.set()
            self.worker.join()

    def finish(self, release=False):
        if not release:
            self._sample(mandatory=True)
        with self.lock:
            value = self.peak_mib
            self.peak = 0
        return value


def _costs():
    return {
        "load4_ms": 0.0,
        "load8_ms": 0.0,
        "unload_ms": 0.0,
        "wait_ms": 0.0,
        "peak4_mib": None,
        "peak8_mib": None,
    }


def _elapsed(start):
    return (time.perf_counter() - start) * 1000


class OneAtATime:
    def __init__(self, cancel):
        self.cancel = cancel
        self.active = None
        self.stack = ExitStack()

    def checkpoint(self):
        if self.cancel is not None and self.cancel.is_set():
            raise RuntimeError("비교 평가를 중단했습니다.")

    def load(self, key, costs=None):
        if self.active is not None:
            raise RuntimeError("이전 모델이 아직 종료되지 않았습니다.")
        self.checkpoint()
        start = time.perf_counter()
        self.probe = Footprint()
        self.slot = self.stack.enter_context(
            inference._slot(key, self.cancel, warmup=costs is None, observe=self.probe)
        )
        self.active = key
        if costs is None:
            # Only the initial 4B gets the common warmup. Its peak is not a sample.
            self.probe.finish()
        else:
            costs["load4_ms" if key == FOUR else "load8_ms"] = round(_elapsed(start), 2)

    def release(self, costs):
        start = time.perf_counter()
        self.probe._sample(mandatory=True)
        self.probe.closing = True
        self.stack.close()  # _slot waits for process exit before returning.
        costs["unload_ms"] += round(_elapsed(start), 2)
        field = "peak4_mib" if self.active == FOUR else "peak8_mib"
        costs[field] = max(costs[field] or 0, self.probe.finish(release=True))
        self.active = None

    def ask(self, key, body, costs, *, release=False):
        self.checkpoint()
        if self.active and self.active != key:
            self.release(costs)
        if not self.active:
            self.load(key, costs)
        self.checkpoint()
        self.probe._sample(mandatory=True)
        answer = inference._query(self.slot, body, score=key == FOUR)
        if release:
            self.release(costs)
        else:
            field = "peak4_mib" if key == FOUR else "peak8_mib"
            costs[field] = self.probe.finish()
        return answer

    def complete(self, first, body, costs, start, *, elapsed=0, last=True):
        result = inference._route(
            first, lambda: self.ask(EIGHT, body, costs, release=last)
        )
        ms = elapsed + _elapsed(start)
        costs["unload_ms"] = round(costs["unload_ms"], 2)
        switch = costs["load4_ms"] + costs["load8_ms"] + costs["unload_ms"]
        return dict(
            **result,
            **costs,
            ms=round(ms, 2),
            switch_ms=round(switch, 2),
            peak_mib=max(costs["peak4_mib"], costs["peak8_mib"] or 0),
        )

    def evaluate(self, read, count, queued, on_defer=None):
        pending = []
        for i in range(count):
            self.checkpoint()
            body = inference.request_body(read(i))
            costs = _costs()
            start = time.perf_counter()
            first = self.ask(FOUR, inference._scoring_body(body), costs)
            if queued and inference.needs_review(first[2]):
                # Store no images or ground truth. read() rechecks the image digest.
                end = time.perf_counter()
                pending.append((i, first, costs, (end - start) * 1000, end))
                if on_defer is not None:
                    on_defer()
            else:
                yield i, self.complete(first, body, costs, start)
        for j, (i, first, costs, elapsed, end) in enumerate(pending):
            self.checkpoint()
            body = inference.request_body(read(i))
            costs["wait_ms"] = round(_elapsed(end), 2)
            yield (
                i,
                self.complete(
                    first,
                    body,
                    costs,
                    time.perf_counter(),
                    elapsed=elapsed,
                    last=j + 1 == len(pending),
                ),
            )


@contextmanager
def session(cancel=None):
    engine = OneAtATime(cancel)
    with engine.stack:
        engine.load(FOUR)
        yield engine

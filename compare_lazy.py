"""Run the existing 4B → 8B policy with only one live server at a time."""

import ctypes
import threading
import time
from contextlib import ExitStack, contextmanager

import compare_inference as inference
import review_evidence as evidence_policy
import review_fused as fused_policy
import review_banner
import review_search
import review_surface
import review_pixel
import review_detector
import review_spatial
import review_refined
import review_semantic
import review_utility
import review_focus
import review_origin
import review_layers
import review_purpose
import review_structure
import review_joint
import review_transition
import review_motion
import review_locality
import review_contest
import review_veto
import review_stable
import review_results
from compare_models import PAIR, WINDOW_MAX_REVIEWS, WINDOW_TARGET_MS

FOUR, EIGHT = PAIR


class Footprint(inference.Sampler):
    """Sample from spawn through wait(). Only the current process can contribute."""

    def __init__(self):
        self.started = False
        self.lock = threading.Lock()
        self.peak = 0
        self.rss = 0
        self.last_rss_mib = None
        self.closing = False
        self.helper = None

    def observe_helper(self, pid):
        with self.lock:
            self.helper = pid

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
                if self.helper:
                    # Sum at the same tick. The helper can exit between samples.
                    extra = inference.Usage()
                    if self.read(self.helper, 0, ctypes.byref(extra)) == 0:
                        data.physical += extra.physical
                        data.resident += extra.resident
                self.peak = max(self.peak, data.physical)
                # File-backed weights may be missing from phys_footprint.
                # Save both counters from the same tick. Never add the two.
                self.rss = max(self.rss, data.resident)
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
            self.last_rss_mib = round(self.rss / 1048576, 2) if self.rss else None
            self.peak = self.rss = 0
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
    def __init__(self, cancel, *, mapped=False, compact=False, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False):
        if sum((banner, fused, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results)) > 1:
            raise ValueError("오류 예측·비용 고려, UI 의미·추가 확인, 영역 보정·판정 조정, 영역 관계·선택 확대, 학습형 영역 탐지, 아이콘·입력 영역 탐지, 검색창·작업 분리, 검색창 판정, 배너 판정과 통합 판정은 따로 실행하세요.")
        self.edge_policy = review_results if results else review_stable if stable else review_veto if veto else review_contest if contest else review_locality if locality else review_motion if motion else review_transition if transition else review_joint if joint else review_structure if structure else review_purpose if purpose else review_layers if layers else review_origin if origin else review_focus if focus else review_utility if utility else review_semantic if semantic else review_refined if refined else review_spatial if spatial else review_detector if detector else review_pixel if pixel else review_surface if surface else review_search if search else review_banner
        banner = self.banner = banner or search or surface or pixel or detector or spatial or refined or semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results
        self.ocr_ready = True
        fused = fused or banner
        if fused and (not mapped or compact or calibrated or evidence):
            raise ValueError("통합 판정은 빠른 교체를 사용하는 독립적인 방식입니다.")
        self.fused = fused
        if evidence and calibrated:
            raise ValueError("근거 비교에는 유형별 기준이 이미 포함되어 있습니다.")
        self.evidence = evidence
        calibrated = calibrated or evidence
        if calibrated and (compact or not mapped):
            raise ValueError("유형별 재검토는 기본 크기와 빠른 교체에서만 사용할 수 있습니다.")
        self.calibrated = calibrated
        self.compact = compact
        self.mapped = mapped
        self.cancel = cancel
        self.active = None
        self.stack = ExitStack()

    def checkpoint(self):
        if self.cancel is not None and self.cancel.is_set():
            raise RuntimeError("비교 평가를 중단했습니다.")

    def load(self, key, costs=None, *, warmup=False):
        if self.active is not None:
            raise RuntimeError("이전 모델이 아직 종료되지 않았습니다.")
        self.checkpoint()
        start = time.perf_counter()
        self.probe = Footprint()
        self.slot = self.stack.enter_context(
            inference._slot(
                key, self.cancel, warmup=warmup, observe=self.probe,
                mapped=self.mapped, compact=self.compact,
            )
        )
        self.active = key
        if costs is None:
            # Initial loading and any benchmark warmup are outside sample time.
            self.probe.finish()
        else:
            costs["load4_ms" if key == FOUR else "load8_ms"] = round(_elapsed(start), 2)

    def _account(self, costs, *, release=False):
        field = "peak4_mib" if self.active == FOUR else "peak8_mib"
        costs[field] = max(costs[field] or 0, self.probe.finish(release=release))
        rss = self.probe.last_rss_mib
        if rss is not None:
            costs["peak_rss_mib"] = max(costs.get("peak_rss_mib", 0), rss)

    def release(self, costs):
        start = time.perf_counter()
        self.probe._sample(mandatory=True)
        self.probe.closing = True
        self.stack.close()  # _slot waits for process exit before returning.
        costs["unload_ms"] += round(_elapsed(start), 2)
        self._account(costs, release=True)
        self.active = None

    def ask(self, key, body, costs, *, release=False, raw=None):
        self.checkpoint()
        if self.active and self.active != key:
            self.release(costs)
        if not self.active:
            self.load(key, costs)
        self.checkpoint()
        self.probe._sample(mandatory=True)
        if self.edge_policy in (review_pixel, review_detector, review_spatial, review_refined, review_semantic, review_utility, review_focus, review_origin, review_layers, review_purpose, review_structure, review_joint, review_transition, review_motion, review_locality, review_contest, review_veto, review_stable, review_results) and self.banner:
            answer = self.edge_policy.primary(
                raw, lambda: fused_policy.query(self.slot, body, None, primary=True),
                self.probe.observe_helper, ocr=self.ocr_ready,
            )
        elif self.banner and not self.ocr_ready:
            obs = fused_policy.query(self.slot, body, None, primary=True)
            answer = self.edge_policy.prepare(raw, obs, ("unavailable", None, None))
            answer.update(scan_ms=0., scan_overlap_ms=0.)
        elif self.banner:
            answer = self.edge_policy.primary(
                raw, lambda: fused_policy.query(self.slot, body, None, primary=True),
                self.probe.observe_helper,
            )
        elif self.fused:
            answer = fused_policy.query(self.slot, body, None, primary=True)
        else:
            answer = inference._query(self.slot, body, score=key == FOUR)
        if release:
            self.release(costs)
        else:
            self._account(costs)
        return answer

    def observe_review(self, body, costs, last, box, strip=None, *, detected=None):
        self.checkpoint()
        if self.active == FOUR:
            self.release(costs)
        if not self.active:
            self.load(EIGHT, costs)
        self.checkpoint()
        self.probe._sample(mandatory=True)
        if detected is not None:
            answer = self.edge_policy.review(self.slot, body, detected)
        elif self.fused:
            answer = fused_policy.query(self.slot, body, box, primary=False, strip=strip)
        else:
            answer = evidence_policy.observe(self.slot, body, box, False, inference.CLASSES)
        if last:
            self.release(costs)
        else:
            self._account(costs)
        return answer

    def complete(self, first, body, costs, start, *, elapsed=0, last=True):
        if self.fused:
            policy = self.edge_policy if self.banner else fused_policy
            result = policy.finish(
                first, lambda: self.observe_review(
                    body, costs, last, first["modal_box"], first["banner_box"],
                    **({"detected": first} if policy in (review_detector, review_spatial, review_refined, review_semantic, review_utility, review_focus, review_origin, review_layers, review_purpose, review_structure, review_joint, review_transition, review_motion, review_locality, review_contest, review_veto, review_stable, review_results) else {}),
                )
            )
        elif self.evidence:
            detail = costs.pop("_observations")
            result = evidence_policy.finish(
                first, detail, lambda: self.observe_review(body, costs, last, detail["modal_box"]),
                inference.THRESHOLD, inference.review_limit(first[0], True),
            )
        else:
            result = inference._route(
                first, lambda: self.ask(EIGHT, body, costs, release=last),
                calibrated=self.calibrated,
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

    def evaluate(self, read, count, queued, on_defer=None, *, windowed=False):
        """Keep full-queue and immediate runs comparable with the bounded FIFO.

        Check age between requests. A slow request is never preempted; the
        target is a flush trigger, not an upper bound on observed latency.
        """
        if windowed and not queued:
            raise ValueError("짧게 모으기는 재검토 대기열이 필요합니다.")
        pending = []
        recent, last_review = [], 0.
        for i in range(count):
            self.checkpoint()
            raw = read(i)
            body = inference.request_body(raw)
            costs = _costs()
            start = time.perf_counter()
            if self.banner:
                first = self.ask(FOUR, body, costs, raw=raw)
                if self.edge_policy in (review_transition, review_motion, review_locality, review_contest, review_veto, review_stable, review_results):
                    previous=getattr(self,"previous",None)
                    first.update(self.edge_policy.observe(raw,lambda: previous(i) if previous else None))
                recent = [*recent[-2:], _elapsed(start)]
                required = first["reviewed"]
            elif self.fused:
                first = fused_policy.prepare(raw, self.ask(FOUR, body, costs))
                required = first["reviewed"]
            else:
                first = self.ask(FOUR, inference._scoring_body(body), costs)
                limit = inference.review_limit(first[0], self.calibrated)
                required = inference.needs_review(first[2], limit)
            if self.evidence:
                self.checkpoint()
                detail = evidence_policy.prepare(raw, body, self.slot, first, required, inference.CLASSES)
                costs["_observations"] = detail
                if detail["evidence4_ms"] is not None:
                    self.probe._sample(mandatory=True)
                    self._account(costs)
                required = required or detail["modal_trigger"]
            if queued and required:
                # Store no images or ground truth. read() rechecks the image digest.
                end = time.perf_counter()
                pending.append((i, first, costs, (end - start) * 1000, end))
                if on_defer is not None:
                    on_defer()
            else:
                yield i, self.complete(first, body, costs, start)
            if not pending:
                continue
            drain = i + 1 == count
            if windowed and not drain:
                age = _elapsed(pending[0][-1])
                if self.banner:
                    flush = review_results.flush if self.edge_policy is review_results else review_banner.flush
                    drain, early = flush(len(pending), age, recent, last_review)
                    if early:
                        for _, obs, *_ in pending:
                            obs["wait_guard"] = True
                else:
                    drain = len(pending) >= WINDOW_MAX_REVIEWS or age >= WINDOW_TARGET_MS
            if drain:
                last_review = 0.
                for index, result in self._drain(read, pending, i + 1 if windowed else None):
                    last_review = max(last_review, result.get("review_ms") or 0.)
                    yield index, result
                pending.clear()

    def _drain(self, read, pending, batch_end):
        # Charge the 4B → 8B switch to the first pending input, and closing
        # 8B to the last. The next ask(FOUR) owns any cold 4B restart.
        for j, (i, first, costs, elapsed, end) in enumerate(pending):
            if batch_end is not None:
                costs["review_batch_end"] = batch_end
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
def session(cancel=None, *, mapped=False, compact=False, warmup=True, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False):
    engine = OneAtATime(cancel, mapped=mapped, compact=compact, calibrated=calibrated, evidence=evidence, fused=fused, banner=banner, search=search, surface=surface, pixel=pixel, detector=detector, spatial=spatial, refined=refined, semantic=semantic, utility=utility, focus=focus, origin=origin, layers=layers, purpose=purpose, structure=structure, joint=joint, transition=transition, motion=motion, locality=locality, contest=contest, veto=veto, stable=stable, results=results)
    with engine.stack:
        if engine.banner:
            engine.ocr_prepare_ms, engine.ocr_ready = review_banner.warmup()
            if stable or results:
                # A failed OCR warmup must not suppress per-image retries.
                # Each policy checks the explicit OCR opt-out itself.
                engine.ocr_ready = True
        engine.load(FOUR, warmup=warmup)
        yield engine

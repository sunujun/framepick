"""Re-run a frozen benchmark without exposing commands, paths or downloads to the UI."""

import logging
from contextlib import ExitStack
from threading import Event, Lock, Thread

import compare_run as runner
import compare_signals
from compare_models import CONSENSUS, MODELS, NAMES, dependencies
from model_config import BINARY

log = logging.getLogger(__name__)


def installed():
    def ready(files):
        try:
            return (
                BINARY.is_file()
                and files.weights.stat().st_size == files.weight_size
                and files.projector.stat().st_size == files.projector_size
            )
        except OSError:
            return False

    # The worker verifies hashes before launch. Avoid hashing gigabytes on every poll.
    return [
        {
            "id": k,
            "name": name,
            "ready": all(ready(MODELS[j].files) for j in dependencies([k]))
            and (k != CONSENSUS or compare_signals.installed()),
        }
        for k, name in NAMES.items()
    ]


class Jobs:
    def __init__(self):
        self.lock = Lock()
        self.current = None
        self.worker = None
        self.cancel = None

    def start(self, data, keys, create):
        ready = {row["id"] for row in installed() if row["ready"]}
        if len(keys) < 2 or len(set(keys)) != len(keys) or not set(keys) <= ready:
            raise ValueError("설치된 모델 중 서로 다른 두 개 이상을 선택하세요.")
        with self.lock, ExitStack() as stack:
            if self.current is not None:
                raise ValueError("이미 비교 평가가 실행 중입니다.")
            stack.enter_context(runner.exclusive(data))
            report = create()
            self.current = report["id"]
            self.cancel = Event()
            lease = stack.pop_all()
            self.worker = Thread(
                target=self._run,
                args=(data, report, lease, self.cancel),
                name="framepick-comparison",
                daemon=False,
            )
            try:
                self.worker.start()
            except BaseException:
                lease.close()
                self.current = self.worker = self.cancel = None
                raise
            return report["id"]

    def _run(self, data, report, lease, cancel):
        try:
            with lease:
                runner.measure(data, report, cancel)
        except runner.Cancelled:
            pass
        except Exception:
            log.exception("로컬 모델 비교에 실패했습니다.")
        finally:
            with self.lock:
                self.current = self.worker = self.cancel = None

    def stop(self, run_id):
        with self.lock:
            if not self.current or self.current != run_id:
                raise ValueError(
                    "현재 화면에서 시작한 실행 중인 비교만 중단할 수 있습니다."
                )
            self.cancel.set()

    def shutdown(self):
        with self.lock:
            worker = self.worker
            if worker:
                self.cancel.set()
        if worker:
            worker.join()


jobs = Jobs()

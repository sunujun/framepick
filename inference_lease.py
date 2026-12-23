"""Serialize a library's CLI comparisons and its persistent web model."""

import fcntl
import os
import time
from pathlib import Path


def library():
    return Path(
        os.getenv("FRAMEPICK_DATA") or Path(__file__).resolve().parent / ".local"
    )


def acquire(data, checkpoint=None):
    """Return an open lease. Closing the handle or exiting releases the lock."""
    folder = data / "comparisons"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = (folder / ".inference").open("a")
    try:
        while True:
            if checkpoint is not None:
                checkpoint()
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return handle
            except BlockingIOError:
                if checkpoint is None:
                    raise RuntimeError(
                        "다른 화면 분석이 진행 중입니다. 완료 후 다시 시도하세요."
                    ) from None
                time.sleep(0.1)
    except BaseException:
        handle.close()
        raise


def comparison_pending(data):
    # compare_run.exclusive reserves .lock before waiting for an idle web model.
    try:
        with (data / "comparisons" / ".lock").open("rb") as file:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False

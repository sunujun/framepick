"""One restricted Playwright context per UI journey, with bounded JSON messages."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess

ROOT=Path(__file__).resolve().parent
RUNNER=ROOT/"audit/journey.mjs"


@contextmanager
def browser(folder, *, timeout=27, runner=RUNNER):
    env={k:v for k,v in os.environ.items() if k in (
        "PATH","HOME","TMPDIR","USER","LANG","PLAYWRIGHT_BROWSERS_PATH",
        "FRAMEPICK_PORT","FRAMEPICK_TRACKING_PORT","FRAMEPICK_QA_DEBUG")}
    proc=subprocess.Popen(["node",str(runner),str(folder)],cwd=ROOT,env=env,
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,start_new_session=True,
        stderr=None if os.getenv("FRAMEPICK_QA_DEBUG")=="1" else subprocess.DEVNULL)
    try:
        with selectors.DefaultSelector() as ready:
            ready.register(proc.stdout,selectors.EVENT_READ)
            def send(op,**payload):
                proc.stdin.write(json.dumps({"op":op,**payload}).encode()+b"\n")
                proc.stdin.flush()
                if not ready.select(timeout):
                    raise RuntimeError("브라우저 응답 시간이 초과되었습니다.")
                line=proc.stdout.readline(512*1024)
                if not line:
                    raise RuntimeError("브라우저가 중단되었습니다.")
                record=json.loads(line)
                if "error" in record:
                    raise RuntimeError(record["error"])
                return record
            yield send
    finally:
        try:
            proc.stdin.close()
            proc.wait(timeout=4)
        except (BrokenPipeError,subprocess.TimeoutExpired):
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
        proc.stdout.close()


def start(send, spec, mode, sid):
    return send("start",url=spec["url"],width=spec["width"],height=spec["height"],mode=mode,id=sid,
                **({"patience":True} if spec.get("_patience") else {}))


def manual(send,steps,sid):
    states=[]
    for step in steps:
        if step["action"]=="click":
            event=send("step",id=sid,selector=step["selector"],nth=step.get("nth"))
        elif step["action"]=="press":
            event=send("step",id=sid,key=step["value"])
        else:
            raise ValueError("지원하지 않는 평가 동작입니다.")
        states.append(event)
    return states

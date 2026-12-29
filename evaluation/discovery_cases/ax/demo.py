"""Prepare, verify or serve original public functional regression snapshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
from urllib.parse import quote
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/functional/ax/sites"
BUILDS = json.loads((HERE / "snapshots.json").read_text())


def prepare(stage, build):
    def fetch(path):
        out = stage / path
        if path.startswith("/") or ".." in out.parts or stage.resolve() not in out.resolve().parents:
            raise ValueError("Unexpected snapshot path")
        url = f"https://raw.githubusercontent.com/{build['repo']}/{build['commit']}/{quote(path)}"
        with urlopen(url, timeout=40) as response:
            data = response.read(4_000_001)
        if len(data) > 4_000_000:
            raise ValueError("Unexpected file size")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as fp:
            fp.write(data)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, build["paths"]))


def inspect(download=False):
    if any(p.is_symlink() for p in (ROOT, *ROOT.parents[:3])):
        raise SystemExit("Unexpected symlink")
    tasks = json.loads((HERE / "cases.json").read_text())
    if [s["port"] for s in BUILDS] != list(range(5760, 5782)) or len(tasks) != 11:
        raise SystemExit("Unexpected number of versions or ports")
    for i, build in enumerate(BUILDS):
        task = tasks[i // 2]
        version = task["versions"][i % 2]
        if (not re.fullmatch(r"[\w.-]+/[\w.-]+", build["repo"])
                or build["prefix"] not in ("", build["repo"].split("/")[1]+"/")
                or not re.fullmatch("[a-f0-9]{40}", build["commit"])
                or task["source"] != f"https://github.com/{build['repo']}/commit/{task['versions'][1]['version']}"
                or version["version"] != build["commit"]
                or not version["url"].startswith(f"http://127.0.0.1:{build['port']}/")):
            raise SystemExit("Unexpected origin")
        dest = ROOT / str(build["port"])
        if dest.is_symlink():
            raise SystemExit("Unexpected symlink")
        if download and not dest.exists():
            ROOT.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / "pages"
                prepare(stage / build["prefix"], build)
                verify(stage, build["sha256"])
                if dest.exists():
                    raise SystemExit(f"Refusing to overwrite {dest}")
                stage.rename(dest)
        verify(dest, build["sha256"])
    print("Verified 11 affected projects and 22 document roots.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 128
    with ExitStack() as stack:
        for build in BUILDS:
            port = build["port"]
            handler = partial(LocalPages, directory=str(ROOT / str(port)))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
        print("Serving 127.0.0.1 ports 5760–5781", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "serve"))
    cmd = parser.parse_args().command
    inspect(download=cmd == "prepare")
    if cmd == "serve":
        serve()

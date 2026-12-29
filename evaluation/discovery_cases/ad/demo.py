"""Prepare, verify or serve the pinned GS Sandhu Portfolio and KASH Training Platform static pages."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/discovery/ad"
SOURCES = {'4017/before': ('gssdesign/Portfolio', ('index.html', 'profile.jpg')),
 '4017/after': ('gssdesign/Portfolio', ('app.js', 'index.html', 'profile.jpg', 'styles.css')),
 '4026/before': ('kashish101997/kash-training-2026', ('index.html',)),
 '4026/after': ('kashish101997/kash-training-2026', ('index.html',))}
BUILDS = {'4017/before': (5090,
                 '74caa10036a6228f5f4209a611fe94d48a317470',
                 'aab31d8192caabddfd04f9846dfb15584ca11acd3cd1618c855f90f02c667c8c'),
 '4017/after': (5092,
                'd2dcbe50b229ec5c1a642d2f3f53bf5d756020fd',
                '3ffdf35c9d47280ca6494c8879acf9692b8dfd6bfb081feca580a62a1dea60ae'),
 '4026/before': (5094,
                 'c2430b21169dafaa7dbdb7e45350b37ac4f330c8',
                 'b8b04937a12de7eeaebea2cac4dff4c186fb1cfd3beecfa241ed97289d28e913'),
 '4026/after': (5096,
                '55d3aa035ed64a8d8d41a8e902e4ea4515089b74',
                'd0ce56ef09ea7111c09ef121297ca95f61a64ff57cff1c577570d5462e7920aa')}

def prepare_snapshot(dest, commit, expected):
    repo, files = SOURCES[dest.relative_to(ROOT).as_posix()]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in files:
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{name}"
            with urlopen(url, timeout=45) as response:
                data = response.read(5_000_001)
            if len(data) > 5_000_000:
                raise SystemExit(f"Unexpected file size for {name}")
            target = stage / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        verify(stage, expected)
        if dest.exists() or dest.is_symlink():
            raise SystemExit(f"Snapshot appeared during preparation: {dest}")
        stage.rename(dest)


def inspect(prepare=False):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise SystemExit("Unexpected symlink in discovery data directory")
    for name in ("cases.json", "oracle.mjs"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for side, (_, commit, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink() or dest.parent.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            prepare_snapshot(dest, commit, expected)
        verify(dest, expected)
    print("Verified four site snapshots, case definitions and oracle.", flush=True)


class SnapshotPages(LocalPages):
    protocol_version = "HTTP/1.1"


class SnapshotServer(ThreadingHTTPServer):
    # A fresh Chromium context opens a burst of parallel script and style requests.
    request_queue_size = 256


def serve():
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(SnapshotPages, directory=str(ROOT / side))
            server = stack.enter_context(SnapshotServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(f"http://127.0.0.1:{port}/  {side}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "serve"))
    args = parser.parse_args()
    inspect(prepare=args.command == "prepare")
    if args.command == "serve":
        serve()

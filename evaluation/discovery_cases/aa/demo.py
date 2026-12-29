"""Prepare, verify or serve the pinned Mortgage Tool Kit static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/aa"
REPO = 'BrewerIndustries/mortgage-tool-kit'
FILES = {'before': ('index.html', 'tnote-rates.js'),
 'after': ('calc.js', 'index.html', 'tnote-rates.js')}
BUILDS = {'10/before': (5064,
               '28a9c1941692692d0c0c53f38cda29489abc2e29',
               'e46c918aeeec619ed61f68b20dcab802b84385a8e40755c2e6cd215452f2e742'),
 '10/after': (5062,
              'ba78b6ea52a56d5a13f9b050c858755f7e05474f',
              '9086c9530e89cf99935488fb4448d014f103475b92cdfed3fe9cb5f89e37c3c5')}

def prepare_snapshot(dest, commit, expected):
    repo, files = REPO, FILES[dest.name]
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
    print("Verified two site snapshots, case definitions and oracle.", flush=True)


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

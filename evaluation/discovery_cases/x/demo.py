"""Prepare, verify or serve the pinned Alliance Train Schedule and Party Tales static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/x"
SOURCES = {'101': ('Vladkarok/train-conductor-lw',
         ('app.js',
          'hints.js',
          'import.js',
          'index.html',
          'occurrence.js',
          'roster.js',
          'share.js',
          'styles.css')),
 '205': ('grigoat/party-tales',
         ('css/style.css',
          'images/gallery/IMG_0312.jpg',
          'images/gallery/IMG_1255.jpg',
          'images/gallery/IMG_4208.jpg',
          'images/gallery/IMG_7201.jpg',
          'images/logo-dark.webp',
          'images/logo.png',
          'images/logo.webp',
          'index.html',
          'js/config.js',
          'js/i18n.js',
          'js/script.js'))}
BUILDS = {'101/after': (5032,
               '42e31548d9d773d33bfbad9a462a281522368a83',
               'a9b9bdb1aa5719e3cc669a755529f43ffb1a1e1e1ad46de6f4d5373044d50103'),
 '101/before': (5030,
                '10904c616eea236d912ef9cb015db56dfca5f41e',
                '0772e671ca3338b167ccdd714c3c672c28adcb968619cd2e078d3c90ef75c7b2'),
 '205/after': (5036,
               'd128a49169d8397ea36d0946e927d657ef300fab',
               'cbbf7e071dfc8b93b1a64e08921e8d412a0d7d0cf1fbff47ea444d15bf06d68f'),
 '205/before': (5034,
                '7f6e186947f393c67740a6db35d48e416bede743',
                'ebade8ce5331eae086f8827375fac8d650866801506593f460be19781fe69af2')}

def prepare_snapshot(dest, commit, expected):
    repo, files = SOURCES[dest.parent.name]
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

"""Prepare, verify or serve the pinned LUMEN Gallery static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/m"
BUILDS = {
    "before": (4938, "b216178779603f0945e1aa101326160a23fdcca4",
               "6886b14cfb2c12f8973f2fe9cf2a570fbb80e3f94f0edf0cca7ce95686fd7788"),
    "after": (4940, "fae25e8e93cd84cc54e4bade19a422ca768105a8",
               "bcbe0c1adcb88a102d9c439342e5525961e8f40b8b1b645b9a4d65d70f19083e"),
}
FILES = (
    "assets/app.js",
    "assets/favicon.svg",
    "assets/icon.svg",
    "assets/screen1.jpg",
    "assets/screen2.jpg",
    "assets/screen3.jpg",
    "assets/screen4.jpg",
    "assets/setup-wizard.png",
    "assets/style.css",
    "index.html",
)


def prepare_snapshot(dest, commit, expected):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in FILES:
            url = f"https://raw.githubusercontent.com/Stamir36/lumen-gallery/{commit}/site/{name}"
            with urlopen(url, timeout=45) as response:
                data = response.read(3_500_001)
            if len(data) > 3_500_000:
                raise SystemExit(f"Unexpected size: {name}")
            file = stage / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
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
    print("Verified both LUMEN Gallery snapshots, case definitions and oracle.", flush=True)


def serve():
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(f"http://127.0.0.1:{port}/#screenshots  {side}", flush=True)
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

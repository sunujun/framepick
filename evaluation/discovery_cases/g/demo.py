"""Prepare, verify or serve the pinned JLJ Homepage static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/g"
BUILDS = {
    "before": (4818, "750e35b7e9f86cfe0339f2763c18e34b30f318dc",
              "b0776940eb5cfe9fc8ec3f20935691f693dee8109f354a6e028a214237baaa5d"),
    "after": (4816, "ec20a5bab45c28612d43e883b854336072d6bade",
              "284792e7c6697abd35b77684c9a2f0b63b839a4902c41b3aaddc9fadb621f241"),
}
FILES = (
    "america250-workshop-mindelo-2026.jpg",
    "apu-veteran-awareness-week.jpg",
    "heroes-stand-down.jpg",
    "home-v1.css",
    "index.html",
    "jason-l-jones-portrait-2026-11-20-880w.jpg",
    "main.js",
    "mindelo-composite.jpg",
    "prasa/assets/brand/A_PRASA_Wordmark_Primary_Green.svg",
    "resource-fair.jpg",
    "style.css",
    "uatv-still.jpg",
)


def prepare_snapshot(dest, commit, expected):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in FILES:
            url = f"https://raw.githubusercontent.com/jasonlamardjones/jasonlamardjones.github.io/{commit}/{name}"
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
    print("Verified both JLJ Homepage snapshots, case definitions and oracle.", flush=True)


def serve():
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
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

"""Prepare, verify or serve the pinned Halo Quotes static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/t"
BUILDS = {
    "before": (4992, "c05da9a6505a491f7b978dee4f6955e0cbc69281",
               "e8b05bf50d6445b1d10c569851f366e4133220d5b04d4c66cb6113eb7c29b70e"),
    "after": (4994, "19dcd9a8ce7c21c2d10e9e4e1ad0f65d598b3057",
               "665ab2a617f261ef1671daea1cc72c48f827084d6a47e7eb36aef025cb80e5dd"),
}
FILES = (
    "app.js",
    "img/256x256.png",
    "img/bg-1280.jpg",
    "img/bg-1280.webp",
    "img/bg-1920.webp",
    "img/bg-960.webp",
    "index.html",
    "quotes/halo-2.json",
    "quotes/halo-3.json",
    "quotes/halo-4.json",
    "quotes/halo-5.json",
    "quotes/halo-ce.json",
    "quotes/halo-infinite.json",
    "quotes/halo-multiplayer.json",
    "quotes/halo-odst.json",
    "quotes/halo-reach.json",
    "quotes/halo-wars-2.json",
    "quotes/halo-wars.json",
    "styles.css",
)


def prepare_snapshot(dest, commit, expected):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in FILES:
            url = f"https://raw.githubusercontent.com/AndyTheNerd/Halo-Quotes/{commit}/{name}"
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
    print("Verified both Halo Quotes snapshots, case definitions and oracle.", flush=True)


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

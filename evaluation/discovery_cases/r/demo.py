"""Prepare, verify or serve the pinned Hans Cho static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/r"
BUILDS = {
    "before": (4984, "d11291eda2d15baab8b7937141682378fdf7895c",
               "70e9033e7c003f9040661a5ba28e28874279dfc42b05cf511557279425c3ec1b"),
    "after": (4986, "c99a6a0e72033d4dac80b67a44051753b1daabb3",
               "1dd2d76ed342ea8ccb4e4ecb6ed50ed6392c5e55d649b4b9637ee437461aa586"),
}
FILES = (
    "css/style.css",
    "index.html",
    "js/animations.js",
    "js/navigation.js",
    "js/theme.js",
)


def prepare_snapshot(dest, commit, expected):
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in FILES:
            url = f"https://raw.githubusercontent.com/hansbbans/personal-site/{commit}/{name}"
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
    print("Verified both Hans Cho snapshots, case definitions and oracle.", flush=True)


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

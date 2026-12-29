"""Prepare, verify or serve the pinned VTC Visualizer and Maio OS static pages."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/c"
SOURCES = {
    "vtc": ("manricheon/vtc-visualizer", ("index.html",)),
    "maio": ("targetpraks/targetpraks.github.io", ("maio-os/index.html", "maio-os/data.js")),
}
BUILDS = {
    "vtc/before": (4775, "09f5e1310fdd749c3588c79a047b2b4e52da1576",
                   "fd8eecf3052fbfbefbcb5c17ff3987d1ded21c7495c15ed20e141b0dde87753e"),
    "vtc/after": (4776, "3184cf8bd037658c7a44ddc9005d72434080a20f",
                  "40321c590d62a1f3dc552e24b1fdc3095cbbe8b05aafd00d0632af69dd0c35e1"),
    "maio/before": (4785, "5b0add28a6283ba40aef4a329cf9b7417313253d",
                    "43043ab900cc43b25f2680bf74f3cd2fd595365055916ac9d7af729fcad37ecf"),
    "maio/after": (4786, "cdbc9e6e7279be14a178a4b3dc84213ac1ae5ef5",
                   "5197910346b2399b3fd607fd3ca60da56e86b6e3917fe42488b26ec17afba8e2"),
}


def prepare_snapshot(dest, commit, expected):
    repo, files = SOURCES[dest.parent.name]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in files:
            url = f"https://raw.githubusercontent.com/{repo}/{commit}/{name}"
            with urlopen(url, timeout=45) as response:
                data = response.read(1_000_001)
            if len(data) > 1_000_000:
                raise SystemExit(f"Unexpected file size for {name}")
            (stage / Path(name).name).write_bytes(data)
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

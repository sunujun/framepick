"""Prepare, check or serve the independent 2DATO snapshots."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/discovery/u"
BUILDS = {
    "018/before": (4996, "2DATO/landing-page-2-dato", "2ba904f4019f769a17461a4a7206924597b81f16",
             ['assets/logo-2dato.png', 'index.html', 'main.js', 'styles.css'],
             "2170ffd0aa4693bb62783fcaab9f9dc8c323b386f7520c23be4da38a562046d6"),
    "018/after": (4998, "2DATO/landing-page-2-dato", "d162cda13a8f8cc5dcba5bc97faef1b488e67d70",
             ['assets/daniel-perico.jpg', 'assets/david-ardila.jpg', 'assets/logo-2dato.png', 'assets/tomas-cardenas.jpg', 'index.html', 'main.js', 'styles.css'],
             "b801a6669cfdf690ad2d315813225923742c0cf870c07083cc5bb27140f918cc"),
}


def inspect(prepare=False):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise SystemExit("Unexpected symlink")
    for name in ("cases.json", "oracle.mjs", "preflight.json"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for side, (_, repo, commit, paths, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink() or dest.parent.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / side
                from urllib.request import urlopen
                for name in paths:
                    out = stage / name
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with urlopen(f"https://raw.githubusercontent.com/{repo}/{commit}/{name}",timeout=35) as response:
                        out.write_bytes(response.read(4_000_001))
                verify(stage, expected)
                if dest.exists():
                    raise SystemExit(f"Snapshot appeared during preparation: {dest}")
                stage.rename(dest)
        verify(dest, expected)
    print("Verified both 2DATO builds, case definitions and oracle.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for side, (port, _, _, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = ""
            print(f"http://127.0.0.1:{port}/{suffix}", flush=True)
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

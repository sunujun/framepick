"""Prepare, check or serve the independent FlyRank and Prof. Volk snapshots."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/ac"
BUILDS = {
    "415/before": (5080, "srikant-90/flyrank-ai-capstone", "dd210cc9e60c40803e00d5814123f1350bfb9196",
             ['favicon.svg', 'index.html'],
             "cf93f1b964b3d8e11fd6786f1acffcd4d1cf71a445ee945fb2943edfd0916154"),
    "415/after": (5082, "srikant-90/flyrank-ai-capstone", "853080447650bf224b82471510c2ccf5486076ee",
             ['favicon.svg', 'index.html'],
             "44729c0a490427e054f5fa349c434bcc901f57fc17b7fd7cf671d2b956ac3bed"),
    "412/before": (5084, "andrewhvolk/andrewhvolk.github.io", "ba4ff4fd3388a0d53a6617d4fe27b48551c7d939",
             ['index.html', 'styles.css', 'theme.js'],
             "762cc3f71cf5ca2eed990cb7b11cb56bc1fe6f6b14cefda1762e615824c7466e"),
    "412/after": (5086, "andrewhvolk/andrewhvolk.github.io", "9a382315898ffd5e2aa318eefab75a51c9982e5a",
             ['index.html', 'styles.css', 'theme.js'],
             "b2491e1102c4f2a38dee419d29cd85267d01cb8b8bb169afdff60bae872a317b"),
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
    print("Verified both projects, four document roots, case definitions and oracle.", flush=True)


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

"""Prepare, check or serve the independent Kariri and Marketplace Legal Practice snapshots."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/o"
BUILDS = {
    "021/before": (4960, "M3X0H/kariri", "28e60c1efd4ecda6dc00c61e9d0a201d7d6c33f3",
             ['index.html', 'me.jpg'],
             "a19b53919b0ea5cb82e5c17411e66ddce9ee7f648be2d741d23b6c86bcee3daa"),
    "021/after": (4962, "M3X0H/kariri", "f1503b74141a2c36ce7e451be21de4373110faef",
             ['assets/app.js', 'assets/styles.css', 'index.html', 'me.jpg'],
             "0b28c85edc3dde08948ec91c3449031efd7403d3931cd17557916e67ca8c060c"),
    "101/before": (4964, "zegizegic-star/-", "04808c10e0f32ced183d80d48f050475e2273938",
             ['index.html', 'lawyer-photo.jpg', 'script.js', 'style.css'],
             "0786325f03ce7b43e3cd8bc73e2fe783e75ed0e12f613fc5282ada2130153e69"),
    "101/after": (4966, "zegizegic-star/-", "2053d6d935b1b116feddc32c2c156a4c96549c02",
             ['index.html', 'lawyer-photo.jpg', 'script.js', 'style.css'],
             "641b0a25b646a5e51457e1de07b183baebb21f9aa460110f2865c8fdd69f61d9"),
}


def inspect(prepare=False):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise SystemExit("Unexpected symlink")
    for name in ("cases.json", "oracle.mjs"):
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

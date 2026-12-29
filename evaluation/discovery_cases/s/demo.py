"""Prepare, check or serve the independent Talon Construction Company snapshots."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/s"
BUILDS = {
    "004/before": (4988, "Talon-Custom-Builders/talonconstruction", "68d6eadb3c4512a58052cb79990f5fb9ff52d55e",
             ['assets/hero-1024.jpg', 'assets/hero-1920.jpg', 'assets/talon-logo.png', 'css/styles.css', 'index.html', 'js/main.js'],
             "c9e84d1169b5a434aa1706c0754541d30663f3c544aa562f597decb66be7afaa"),
    "004/after": (4990, "Talon-Custom-Builders/talonconstruction", "2c5fce554500323800c4792098ee3c426a811562",
             ['assets/hero-1024.jpg', 'assets/hero-1920.jpg', 'assets/talon-logo.png', 'css/styles.css', 'index.html', 'js/main.js'],
             "a1590864f8438ea7d41e6452da761870a63c0d2444ac930fbcb49e0afd39a5e9"),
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
    print("Verified both Talon revisions, case definitions and oracle.", flush=True)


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

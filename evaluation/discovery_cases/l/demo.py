"""Prepare, check or serve the independent Montucky snapshots."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import subprocess
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/discovery/l"
FILES = ("index.html", "faq.html", "css/style.css", "js/main.js")
BUILDS = {
    "a": (4934, "e4018c9a6f29d7473159b84482ba4f61a1b43b0c",
          "f6d9eb36f115e17a30c3647c73e3561a3715762b11815a832bc5f9a6a1e3394e"),
    "b": (4936, "c975cb8ff5c9a93a50e22af7f13d658d683ffe84",
          "55a47fa767fbe5e5f674806e0c9b053d14ad84e541297563adac9c2b623c3313"),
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
    for side, (_, commit, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / side
                repo = Path(tmp) / "upstream"
                subprocess.run(["git","clone","-q","--filter=blob:none","--no-checkout",
                                "https://github.com/ksksrbiz-arch/montucky-moonshine-proposal.git", str(repo)], check=True)
                stage.mkdir()
                with tempfile.TemporaryFile(dir=tmp) as archive:
                    subprocess.run(["git","-C",str(repo),"archive",commit,"--",*FILES],
                                   stdout=archive, check=True)
                    archive.seek(0)
                    subprocess.run(["tar","-xf","-","-C",str(stage)],stdin=archive,check=True)
                verify(stage, expected)
                if dest.exists():
                    raise SystemExit(f"Snapshot appeared during preparation: {dest}")
                stage.rename(dest)
        verify(dest, expected)
    print("Verified both Montucky snapshots, case definitions and oracle.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = "faq.html"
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

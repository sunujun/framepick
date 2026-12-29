"""Prepare, check or serve the independent bylx.dev snapshots."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/j"
FILES = ("index.html", "js", "css", "script.js", "styles.css", "assets/logo",
         "assets/hero", "assets/cursor", "assets/particles")
BUILDS = {
    "a": (4924, "b4e5dfd4c6a0d9eba9fb441e126ee836e3dd9b46",
          "7f12ebc0ebb4ead50606ec6c96d3232dcad679220e553ae022da06978a931ff9"),
    "b": (4926, "63667bc279045d2a8e489f03e5e20223848c4f92",
          "c4e794403b8593b1b3d01294b2eba2628ad65739d8102d90a1035fc738f949dc"),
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
                                "https://github.com/alinelx/bylx.git", str(repo)], check=True)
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
    print("Verified both bylx.dev snapshots, case definitions and oracle.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = "#projects"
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

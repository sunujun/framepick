"""Prepare, check or serve the independent W3C and Accessible Modal Window snapshots."""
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
from snapshots import LocalPages, fetch, verify

ROOT = HERE.parents[2] / "artifacts/discovery/b"
APG = ("w3c/aria-practices", ("examples/menubar/menubar-1", "examples/js", "examples/css", "LICENSE.md"))
MODAL = ("scottaohara/accessible_modal_window", ("index.html", "assets", "LICENSE"))
BUILDS = {
    "a": (4773, APG, "dc1ed44e7fad6509d27df5a82c200a86739ebb32",
          "72b2943a23c257f1b220584e6e662bfe3e00fba104feb2e49dcda05276299fa6"),
    "b": (4774, APG, "15b87d9dbe97639d077c2e0f79179bb6dc70dc1b",
          "e8f80d2a561567acb07de261dbdc30c74b60b97b14f9cf5465590ac85fe4ca89"),
    "c": (4783, MODAL, "6f8277356c4427a3d5dbb37b7a7756710dfbc9ec",
          "8c516303f830ee133c60e12507c5ac0cffed3cda622070dd949638138b1ab31c"),
    "d": (4784, MODAL, "74af0f97505d5d64a0feb9397b519a6c0290cd2a",
          "3dcb521da9d2f338ee6db920aa4be8737c9fbaac1c5b948e413c142bbb2328db"),
}


def inspect(prepare=False):
    if ROOT.is_symlink() or (ROOT / "public").is_symlink():
        raise SystemExit("Unexpected symlink")
    for name in ("cases.json", "oracle.mjs"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for side, (_, (repo, paths), commit, expected) in BUILDS.items():
        dest = ROOT / "public" / side
        if dest.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / side
                fetch(repo, commit, stage, paths)
                verify(stage, expected)
                if dest.exists():
                    raise SystemExit(f"Snapshot appeared during preparation: {dest}")
                stage.rename(dest)
        verify(dest, expected)
    print("Verified both projects, four document roots, case definitions and oracle.", flush=True)


def serve():
    with ExitStack() as stack:
        for side, (port, project, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / "public" / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = "examples/menubar/menubar-1/menubar-1.html#code-ex-1" if project == APG else ""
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

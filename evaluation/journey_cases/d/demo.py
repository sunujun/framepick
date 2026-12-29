"""Reproduce the two focus-trap demos without rewriting existing snapshots."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from snapshots import DATA, LocalPages, fetch, verify

ROOT = DATA / "d"
BUILDS = {
    "a": (4763, "cff561c588a20c3514b8dfacf53b44eb9c25f87d",
          "a4205e9e8362b77ae9c852434740d1c54e725e57f7d35e33474dd4caa378c6b8"),
    "b": (4764, "1baf62e20f18370f3852e7f0b636052aa91063e7",
          "8886043d61a9b4b5b6e313bdaeb71fd15206bf67c53724092c03a104d7416e14"),
}


def build(work, side):
    tools = work / "tools"
    if not tools.exists():
        tools.mkdir()
        subprocess.run(["npm", "install", "--prefix", str(tools), "--no-audit", "--no-fund",
                        "--ignore-scripts", "--include=optional", "--no-save", "esbuild@0.25.5",
                        "tabbable@5.2.0"], check=True, cwd=work)
    src = tools / side
    _, commit, expected = BUILDS[side]
    fetch("focus-trap/focus-trap", commit, src, ("demo", "index.js", "LICENSE"))
    stage = work / side
    stage.mkdir()
    shutil.copyfile(src / "LICENSE", stage / "LICENSE")
    for name in ("index.html", "iframe-content.html", "style.css"):
        shutil.copyfile(src / "demo" / name, stage / name)
    # esbuild also writes relative source paths to the bundle. Keep the same cwd.
    binary = "./tools/node_modules/.bin/esbuild"
    subprocess.run([binary, f"tools/{side}/index.js", "--platform=browser", "--format=cjs",
                    f"--outfile=tools/{side}/dist/focus-trap.js"], cwd=work, check=True)
    subprocess.run([binary, f"tools/{side}/demo/js/index.js", "--bundle", "--platform=browser",
                    "--format=iife", f"--outfile={side}/demo-bundle.js"], cwd=work, check=True)
    verify(stage, expected)
    dest = ROOT / "public" / side
    dest.mkdir(parents=True, exist_ok=False)
    for file in stage.iterdir():
        (dest / file.name).hardlink_to(file)


def inspect(prepare=False):
    if ROOT.is_symlink() or (ROOT / "public").is_symlink():
        raise SystemExit("Unexpected snapshot symlink.")
    for name in ("cases.json", "oracle.mjs"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    pending = []
    for side, (_, _, expected) in BUILDS.items():
        dest = ROOT / "public" / side
        if dest.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}.")
        if prepare and not dest.exists():
            pending.append(side)
        else:
            verify(dest, expected)
    if pending:
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            for side in pending:
                build(Path(temp), side)
    print("Verified both focus-trap demos and the scenario files.", flush=True)


def serve():
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / "public" / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(f"http://127.0.0.1:{port}/#demo-ifc", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "serve"))
    cmd = parser.parse_args().command
    inspect(prepare=cmd == "prepare")
    if cmd == "serve":
        serve()

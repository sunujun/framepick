"""Prepare, check or serve the independent Okane App and portfolio snapshots."""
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

ROOT = HERE.parents[2] / "artifacts/discovery/h"
OKANE = ("education-tools-hash/for-all-children-to-learn", ("okane-app.html",))
PORTFOLIO = ("ratnajagadeesharava/ratnajagadeesharava.github.io", ("index.html", "blog.html", "post.html", "css", "js", "data"))
BUILDS = {
    "before": (4826, OKANE, "971a60655208726457d019619384826abcbf789f",
               "86b28998e608b2eb7cdc9c3abcd4ebe12d8f13302ee66ba3bbf44a8a0fcb012b"),
    "after": (4822, OKANE, "55ee4900febffb2f103e7e917042438a176dac17",
               "ddc44db2d0c75450c7786ca87d0565bc45749e722e17998a68fd754c5196262f"),
    "plain": (4828, PORTFOLIO, "883f533011b5df089c4935e90658d0b5e2972c0c",
               "9cac3a476ad59ff87b043414d169de2f4c453e5f556829db8a58df96e36da5a9"),
    "fixed": (4824, PORTFOLIO, "dc124d7cbc68205f178ae3c93a20b41e5d25f5ba",
               "97184e9c453f787d448f4bf82ba5acaa02a86908f97dad29c22582dea5bd82aa"),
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
    for side, (_, (repo, paths), commit, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / side
                if repo==OKANE[0]:
                    from urllib.request import urlopen
                    stage.mkdir()
                    with urlopen(f"https://raw.githubusercontent.com/{repo}/{commit}/okane-app.html",timeout=35) as response:
                        (stage / "okane-app.html").write_bytes(response.read(1_000_001))
                else:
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
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = "okane-app.html" if project == OKANE else ""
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

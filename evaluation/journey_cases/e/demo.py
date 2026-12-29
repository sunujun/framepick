"""Prepare, check or serve the two QR Snapper releases for local UI checks."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from snapshots import DATA, LocalPages, fetch, verify  # noqa: E402

ROOT = DATA / "e"
# Port, side, upstream revision, input tree digest, served tree digest.
SITES = (
    (4765, "before", "1a2e2f03dc4ffa29cf6584a0b27578e89ade4199",
     "436f50576514f001c96094977bd8913331b4188689e9a331a4e9ddf20ad56de0",
     "e0e18eb219bdf21f7b1fd5c2060a3d6f2e42927f1288a875d0c766e31d695431"),
    (4766, "after", "f418e127452732d823a23c398eea94708c264e3e",
     "3e6233e1505900ebe27a2904e05c76f2604325dcabf2c2bfc8b2f25550ac7a05",
     "1061b6532f31ba73adb3f74a41793c2037be18e5c6eb9646b509162d05452fd5"),
)


def prepare_site(site):
    _, side, revision, inputs, expected = site
    target = ROOT / side
    with TemporaryDirectory(dir=ROOT) as folder:
        work = Path(folder)
        fetch("PaulKinlan/qrcode", revision, work,
              ("app", "package.json", "package-lock.json", "vite.config.js", "LICENSE"))
        verify(work, inputs)
        subprocess.run(["npm", "ci", "--include=dev", "--include=optional",
                        "--ignore-scripts", "--no-audit", "--no-fund"], cwd=work, check=True)
        subprocess.run(["node", "node_modules/vite/bin/vite.js", "build"], cwd=work, check=True)
        verify(work / "dist", expected)
        # Publish only the verified distribution and upstream license.
        target.mkdir()
        (work / "LICENSE").rename(target / "LICENSE")
        (work / "dist").rename(target / "dist")


def inspect(prepare):
    if ROOT.is_symlink():
        raise SystemExit("Unexpected symlink at the snapshot root")
    if prepare:
        ROOT.mkdir(parents=True, exist_ok=True)
    for name in ("cases.json", "oracle.mjs"):
        path = ROOT / name
        contents = (HERE / name).read_bytes()
        if prepare and not path.exists() and not path.is_symlink():
            with path.open("xb") as output:
                output.write(contents)
        if path.is_symlink() or not path.is_file() or path.read_bytes() != contents:
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for site in SITES:
        _, side, _, _, expected = site
        target = ROOT / side
        if target.is_symlink() or (target / "dist").is_symlink():
            raise SystemExit(f"Unexpected symlink at {side}")
        if prepare and not target.exists():
            prepare_site(site)
        verify(target / "dist", expected)
    print("Verified QR Snapper cases and both builds.", flush=True)


class DemoPages(LocalPages):
    def end_headers(self):
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve():
    with ExitStack() as stack:
        for port, side, *_ in SITES:
            handler = partial(DemoPages, directory=str(ROOT / side / "dist"))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            Thread(target=server.serve_forever, daemon=True).start()
            print(f"{side}  http://127.0.0.1:{port}/", flush=True)
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "serve"))
    command = parser.parse_args().command
    inspect(command == "prepare")
    if command == "serve":
        serve()

"""Prepare, verify and serve pinned Hailey Device Repair site versions for local UI discovery."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Event, Thread
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / "artifacts/discovery/i"
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify  # noqa: E402

REPO = "Mangomangoman1/HDR-Industrial"
SITES = (
    (4920, "before", "0c40742b1823a8111619088cc052fae54ef7c257",
     "61bf7f198059eaa84bb40d912b16cccef029aaf9ae9eb994c32e82a6fb2bc887"),
    (4922, "after", "5830cad58806a2c81fa665ab3e049191a6b8fb86",
     "04d5aa5b19b4696427ccbe28b8937c5bcfa0ae39b8340a7d2cb5269e34de8bf7"),
)
SUFFIXES = (".html", ".js", ".css", ".svg", ".json", ".png", ".webp", ".ico", ".ttf",
            ".woff2", ".woff", ".jpg", ".mjs", "LICENSE", ".jpeg", ".gif", ".wasm", ".txt", ".avif")


def download(target, version, digest):
    url = f"https://codeload.github.com/{REPO}/tar.gz/{version}"
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / target.name
        with urlopen(url, timeout=90) as response, tarfile.open(fileobj=response, mode="r|gz") as archive:
            for entry in archive:
                if not entry.isfile() or not entry.name.endswith(SUFFIXES):
                    continue
                path = stage / entry.name.partition("/")[2]
                if stage not in path.resolve().parents:
                    raise ValueError("Invalid archive member")
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(entry) as source, path.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
        verify(stage, digest)
        if target.exists() or target.is_symlink():
            raise SystemExit(f"Existing snapshot left intact: {target}")
        stage.rename(target)


def check(prepare):
    if ROOT.is_symlink() or (ROOT / "hdr").is_symlink():
        raise SystemExit("Unexpected symlink at snapshot root")
    if prepare:
        (ROOT / "hdr").mkdir(parents=True, exist_ok=True)
    for name in ("cases.json", "oracle.mjs", "preflight.json"):
        dest, data = ROOT / name, (HERE / name).read_bytes()
        if prepare and not dest.exists() and not dest.is_symlink():
            with dest.open("xb") as f:
                f.write(data)
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != data:
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for _, side, version, digest in SITES:
        path = ROOT / "hdr" / side
        if path.is_symlink():
            raise SystemExit("Unexpected site symlink")
        if prepare and not path.exists():
            download(path, version, digest)
        verify(path, digest)
    print("Both snapshots and case records match.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for port, side, *_ in SITES:
            handler = partial(LocalPages, directory=str(ROOT / "hdr" / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            Thread(target=server.serve_forever, daemon=True).start()
            print(f"{side} http://127.0.0.1:{port}/", flush=True)
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "serve"))
    mode = parser.parse_args().command
    check(mode == "prepare")
    if mode == "serve":
        serve()

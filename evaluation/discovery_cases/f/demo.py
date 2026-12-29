"""Prepare, verify and serve pinned independent navigation site versions for local UI discovery."""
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
ROOT = HERE.parents[2] / "artifacts/discovery/f"
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify  # noqa: E402

REPOS = {'anc': 'defrank1/anc-2b01-site', 'hillard': 'AnthonyG2001/Hillard-Electric-Redesign'}
SITES = (
    (4810, 'anc', 'before', '02c0deee49e4dc9edfdb7d979db5475fb3289a73', '8764c95a88fd116c43f1a0ba3c14d01780ed6052c92c459a3fb5daf7250d0d23'),
    (4812, 'anc', 'after', 'f6e95cc00b67c87a68eb46e53104e769a5cdb4ad', 'dceafba2b555e5598764da7189650c244ef0625e521ffca139cdd174b4271724'),
    (4814, 'hillard', 'before', '5db1c4d40a7592c5f1dd5c731819762b24c63988', 'ce18abf7d185ce97e870d0a643fc6370f1cc1ef9d40eb360e9b66e0551c57b2f'),
    (4820, 'hillard', 'after', 'a7e0e2ef7f2e480e140efbb84fffcd7b9106fa40', '93b96c37263e697fce95b225337139d23267d40e5ad725d1bfb87ca19b1818c3'),
)
SUFFIXES = (".html", ".js", ".css", ".svg", ".json", ".png", ".webp", ".ico", ".ttf",
            ".woff2", ".woff", ".jpg", ".mjs", "license", ".jpeg", ".gif", ".wasm", ".txt", ".avif")


def download(target, project, version, digest):
    url = f"https://codeload.github.com/{REPOS[project]}/tar.gz/{version}"
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / target.name
        with urlopen(url, timeout=90) as response, tarfile.open(fileobj=response, mode="r|gz") as archive:
            for entry in archive:
                if not entry.isfile() or not entry.name.lower().endswith(SUFFIXES):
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
    if ROOT.is_symlink() or any((ROOT / k).is_symlink() for k in REPOS):
        raise SystemExit("Unexpected symlink at snapshot root")
    if prepare:
        for key in REPOS:
            (ROOT / key).mkdir(parents=True, exist_ok=True)
    for name in ("cases.json", "oracle.mjs", "preflight.json"):
        dest, data = ROOT / name, (HERE / name).read_bytes()
        if prepare and not dest.exists() and not dest.is_symlink():
            with dest.open("xb") as f:
                f.write(data)
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != data:
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for _, project, side, version, digest in SITES:
        path = ROOT / project / side
        if path.is_symlink():
            raise SystemExit("Unexpected site symlink")
        if prepare and not path.exists():
            download(path, project, version, digest)
        verify(path, digest)
    print("All snapshots and case records match.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for port, project, side, *_ in SITES:
            folder = ROOT / project / side
            if project == "hillard":
                folder /= "hillard-electric"
            handler = partial(LocalPages, directory=str(folder))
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

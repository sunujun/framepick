"""Prepare, verify and serve the pinned Sundara Investment Group site for local UI discovery."""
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
ROOT = HERE.parents[2] / "artifacts/discovery/v"
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify  # noqa: E402

REPOS = {'sundara': 'khalifa420x/Sundara-Investment-Group'}
SITES = (
    (5010, "sundara", "before", "68c06249a01fa43d0087aefd2cc1cd6c85b7f9c0",
     "043c5839d7180cd101689861357cf972982d0fbf9dd9645233c217641b5b2ce3"),
    (5012, "sundara", "after", "eb90c8d5d3269c62c3ee8172855f94cb031a4219",
     "8eb2b9bce657b871f567d11c3b8faf35669d42c353cfc2784fb4b9efc71e4dde"),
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

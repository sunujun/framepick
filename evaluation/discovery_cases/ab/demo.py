"""Prepare, verify and serve the pinned K to Career and Krishnasankar sites for local UI discovery."""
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
ROOT = HERE.parents[2] / "artifacts/discovery/ab"
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify  # noqa: E402

REPOS = {'career': 'rmz9dkfy5f-pixel/k-to-career-website', 'krishna': 'krishnasankar/krishnasankar.github.io'}
SITES = (
    (5070, "career", "before", "f886fef6b59b4cdf6af784cf685d5a284afc07eb",
     "462c016441d2be12ba337eb92330630c2e21db68819b3867c2ecad0816d0771c"),
    (5072, "career", "after", "5e5413d8d2723c74096993a74040990fcad40a5f",
     "0e95f44f17bfffbb8923646a793eceebe0a90a4f4661806c7ad9e10026d0576c"),
    (5074, "krishna", "before", "85313a9415977f17daf2e6969a0e85b2ebaea89d",
     "3a6836e300e89f9e9ad95be32ea605edbf354211be64fb2576b37e7efb22c8b1"),
    (5076, "krishna", "after", "536f9373cdc4a3800bc0b3a9a9ecd6a8788e3b83",
     "4779d11ba92b0bca42e9b5cc8051716b8bc2e14c82b74aa1ffa22d12b865898b"),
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

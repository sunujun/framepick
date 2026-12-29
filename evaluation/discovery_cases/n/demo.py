"""Prepare, verify and serve the pinned Singh Studio and CS Equity AI sites for local UI discovery."""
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
ROOT = HERE.parents[2] / "artifacts/discovery/n"
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify  # noqa: E402

REPOS = {'singh': 'singh-studio/studio-website', 'equity': 'MathCosine/csequityaiweb'}
SITES = (
    (4950, "singh", "before", "6618b5e8b8324c0ece99ab356e10d14a1ad6d22f",
     "ea3e40622b0530163ad17ed7d759736b4e40e3060c5de0a46309d41e656dec13"),
    (4952, "singh", "after", "2a73fa56a6a23347ef6b0d4ee9d39d790db4a014",
     "6dbb0ed23b4fb86638e8851b24b1cd1d86a8feefc3264abe72f64c9b2bd3c015"),
    (4954, "equity", "before", "9d2cffe0fdc7a94ce929111da34de5388b7b92ab",
     "4f12d4cc36826b9c0d8099a723a1f06420278eeb0a60df1bef16a7b1e6feab36"),
    (4956, "equity", "after", "66b7ea2acf44432f4fd8ce54a4af9aaa7a382737",
     "af25b583f315e2fd5e543693292dce3b1908df919dabf16b7115a936bf2ba4eb"),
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

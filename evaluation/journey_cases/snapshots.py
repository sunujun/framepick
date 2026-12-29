"""Prepare, verify or serve only the original four local UI journey projects."""
import argparse
from contextlib import ExitStack
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import threading
from urllib.request import urlopen

BUNDLE = Path(__file__).resolve().parent
DATA = BUNDLE.parents[1] / "artifacts/journeys"
GROUPS = ("a/fresh/folio", "b", "c/fresh")
# Hash every served file and relative name, including the generated dialog bundle.
SITES = {
    4757: ("a/fresh/folio/before", "d07d3c7993d038961910689dca8eb0f7fd29601ec5f46c9c5a410b61f2fa97da"),
    4758: ("a/fresh/folio/after", "18915dd761eb7ea2950e0b9ad0997656e2a6c557151c97c901af1228cca76f1b"),
    4753: ("b/public/a", "13e379874717a8bfe5af6e0e0e99588e35b6c7572798ffd9b11fb426f2c40fae"),
    4754: ("b/public/b", "9486fbbee832ab4324b8ef1f8b03b3207371f59e7d93b2897af17b4d7cb72e9c"),
    4761: ("c/fresh/stopwatch-f23fb30aeff5f1aeb5d6fe092314781d0fba1bb2",
           "33bbbd4182056febb47cd13f71829fbe97e4037650e2b07dbbd7d3632c833cbc"),
    4762: ("c/fresh/stopwatch-f4767e568dfdba3d76d1812e627ced524a94e566",
           "4e297aa48b450995094f9df8d6a2d2711cb1bf0eda5f762c98453a4b88ff23c6"),
}


def verify(root, expected):
    digest = sha256()
    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        if path.is_symlink():
            raise SystemExit(f"Unexpected symlink: {path}")
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            digest.update(sha256(path.read_bytes()).digest())
    if digest.hexdigest() != expected:
        raise SystemExit(f"Missing or different snapshot: {root}. Existing files were left intact.")


def fetch(repo, commit, dest, paths=()):
    """Extract just the requested regular files into an empty temporary workspace."""
    print(f"Fetching {repo}@{commit}", flush=True)
    url = f"https://codeload.github.com/{repo}/tar.gz/{commit}"
    with urlopen(url, timeout=60) as response, tarfile.open(fileobj=response, mode="r|gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            rel = member.name.partition("/")[2]
            if paths and not any(rel == p or rel.startswith(p + "/") for p in paths):
                continue
            out = dest / rel
            if dest not in out.resolve().parents:
                raise ValueError("Archive path outside workspace")
            out.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as source, out.open("xb") as target:
                shutil.copyfileobj(source, target)


def build(port, work, out):
    i = port % 2 == 0
    if port in (4757, 4758):
        fetch("IkramJeelani/portfolio", ("f0635645fe521336c235dbc50973bf307be78945",
              "344f667032973269d27811d1b43daaffed56a3ae")[i], out)
    elif port in (4761, 4762):
        fetch("ksdisch/stopwatch", out.name.split("-")[1], out)
    else:
        tools = work / "tools"
        if not tools.exists():
            tools.mkdir()
            subprocess.run(["npm", "install", "--prefix", str(tools), "--ignore-scripts",
                            "--no-fund", "--no-audit", "--no-save", "--include=optional",
                            "esbuild@0.25.5", "focusable-selectors@0.8.1"], cwd=tools, check=True)
            fetch("KittyGiraudel/a11y-dialog", "fb0a5b06da2c433466b834da36a3bf7a8ee82de7",
                  work, ("cypress/fixtures/base.html", "cypress/fixtures/styles.css"))
        side = out.name
        fetch("KittyGiraudel/a11y-dialog", ("b51ee5894427740109e9dce551154d11d7307d6e",
              "8fd7a7f063b4eda0f50ec78cd8f7c9a327205837")[i], tools / side, ("src", "LICENSE"))
        (out / "dialog").mkdir(parents=True)
        shutil.copyfile(tools / side / "LICENSE", out / "dialog/LICENSE")
        shutil.copyfile(work / "cypress/fixtures/base.html", out / "dialog/index.html")
        shutil.copyfile(work / "cypress/fixtures/styles.css", out / "styles.css")
        subprocess.run(["./tools/node_modules/.bin/esbuild", f"tools/{side}/src/index.ts",
                        "--bundle", "--format=iife", "--global-name=A11yDialog",
                        f"--outfile={out}/dialog/a11y-dialog.js"], cwd=work, check=True)
        fetch("biati-digital/glightbox", ("80482c7132a3e0d7b1fc12898fd8c247ca47b8f6",
              "7bc74f941d2d6df9c1eb1b7d2e517a70e1f37589")[i], out / "gallery",
              ("index.html", "demo/css", "demo/js", "demo/img", "dist/js/glightbox.js",
               "dist/css/glightbox.css", "license.md"))


def inspect(prepare=False):
    missing = []
    for group in GROUPS:
        for name in ("cases.json", "oracle.mjs"):
            rel = Path(group) / name
            dest = DATA / rel
            if prepare and not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as output:
                    output.write((BUNDLE / rel).read_bytes())
            if not dest.is_file() or dest.read_bytes() != (BUNDLE / rel).read_bytes():
                raise SystemExit(f"Missing or different {rel}. No files overwritten.")
    for port, (rel, expected) in SITES.items():
        root = DATA / rel
        if prepare and not root.exists():
            missing.append(port)
        else:
            verify(root, expected)
    if missing:
        with tempfile.TemporaryDirectory(dir=DATA) as tmp:
            for port in missing:
                rel, expected = SITES[port]
                stage = Path(tmp) / rel
                build(port, Path(tmp), stage)
                verify(stage, expected)
                root = DATA / rel
                root.parent.mkdir(parents=True, exist_ok=True)
                if root.exists():
                    raise SystemExit(f"Snapshot appeared during build: {root}")
                stage.rename(root)
    print("Verified 3 case groups and 6 local document roots.", flush=True)


class LocalPages(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)

    def log_message(self, *args):
        pass

    def send_head(self):
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(400)
            return None
        return super().send_head()


class TempoPages(LocalPages):
    protocol_version = "HTTP/1.1"


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for port, (rel, _) in SITES.items():
            handler = TempoPages if port in (4761, 4762) else LocalPages
            server = stack.enter_context(ThreadingHTTPServer(
                ("127.0.0.1", port), partial(handler, directory=str(DATA / rel))))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(f"http://127.0.0.1:{port}/  {rel}", flush=True)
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

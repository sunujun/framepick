"""Prepare, verify or serve the pinned Free for Creators and Pandion Plots static pages."""
import argparse
import json
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/discovery/p"
BUILDS = {
    "creators/before": (4970, "5fd717206c1cd94df88ea891e4c4eb7b5572b32a",
                       "98c49eccf7b87a5097fdf10b28e5037e230721d1254ec07467365c365898a3f2"),
    "creators/after": (4972, "c188d1d42cd9a40f3ca692d9c0bbeb4aee564f55",
                       "23f50bc65e393eaa904eec6ea8549bc27182efb350e15426d9b83bb8f6fe5a51"),
    "plots/before": (4974, "b9329cc963e09bb194d3b3cca60968f9f813224c",
                       "c9f474c3aa05898d724ab3424d185f4ae7e35d1f0ea8d337ff8e601624f306b6"),
    "plots/after": (4976, "22843818c3e645a619fc30b48b6dd1fb6292ce5c",
                       "86d8ffecf4265db76d55f9a646180aa3d447448cc313657e73d9cfef8eaa3243"),
}
CATEGORIES = (
    "music",
    "sound-effects",
    "stock-footage",
    "stock-photos",
    "fonts",
    "graphics-icons",
    "video-production",
    "mockups-templates",
    "3d-assets",
    "search-engines",
)
PLOTS = (
    "img/shots/guide-add-menu.png",
    "img/shots/guide-bar-style.png",
    "img/shots/guide-basics.png",
    "img/shots/guide-chart-type.png",
    "img/shots/guide-check-graph.png",
    "img/shots/guide-export.png",
    "img/shots/guide-glossary.png",
    "img/shots/guide-label-parts.png",
    "img/shots/guide-normal-curve.png",
    "img/shots/guide-palette.png",
    "img/shots/guide-stats.png",
    "img/shots/guide-toolbar.png",
    "img/shots/guide-vision-check.png",
    "img/shots/guide-which-graph.png",
    "img/shots/pandion-plots-menu.png",
    "index.html",
)


def fetch(repo, commit, name):
    with urlopen(f"https://raw.githubusercontent.com/{repo}/{commit}/{name}", timeout=45) as response:
        data = response.read(4_000_001)
    if len(data) > 4_000_000:
        raise SystemExit(f"Unexpected size for {name}")
    return data


def prepare_snapshot(dest, commit, expected):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        if dest.parent.name == "creators":
            # Reconstruct the exact deployment JSON without executing remote build scripts.
            repo = "skyzhao1223/free-for-creators"
            (stage / "index.html").write_bytes(fetch(repo, commit, "site/index.html"))
            categories = [json.loads(fetch(repo, commit, f"data/{name}.json")) for name in CATEGORIES]
            total = sum(len(c["entries"]) for c in categories)
            data = json.dumps(dict(total=total, categories=categories), ensure_ascii=False)
            (stage / "data").mkdir()
            (stage / "data/all.json").write_bytes(data.encode())
        else:
            for name in PLOTS:
                output = stage / name
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(fetch("torryscott/pandion", commit, "website/docs/" + name))
        verify(stage, expected)
        if dest.exists() or dest.is_symlink():
            raise SystemExit(f"Snapshot appeared during preparation: {dest}")
        stage.rename(dest)


def inspect(prepare=False):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise SystemExit("Unexpected symlink in discovery data directory")
    for name in ("cases.json", "oracle.mjs"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                out.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for side, (_, commit, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink() or dest.parent.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            prepare_snapshot(dest, commit, expected)
        verify(dest, expected)
    print("Verified four site snapshots, case definitions and oracle.", flush=True)


def serve():
    with ExitStack() as stack:
        for side, (port, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(f"http://127.0.0.1:{port}/  {side}", flush=True)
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

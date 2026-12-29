"""Prepare, check or serve the independent Ascend Roofing Group and Notch Apple snapshots."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
from urllib.parse import quote
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "journey_cases"))
from snapshots import LocalPages, verify

ROOT = HERE.parents[2] / "artifacts/discovery/w"
BUILDS = {
    "126/before": (5020, "sblmetalroofing-oss/Ascend-Roofing-Group", "762b12d155c1ea6dd432a5f53ace569b87c264b1",
             ['apple-touch-icon.png', 'favicon-16.png', 'favicon-32.png', 'images/20231130_153142.avif', 'images/20240307_171821.avif', 'images/DJI_20240427080531_0013_D_edited_edited.avif', 'images/IMG_4703.avif', 'images/ROOFING GROUP.png', 'images/dji_fly_20250220_134822_0091_1740023538708_photo_edited.avif', 'images/dji_fly_20250313_141642_0183_1741839576383_photo.avif', 'index.html', 'script.js', 'site.webmanifest', 'styles.css'],
             "9919eaf174f118ec66cd8b7074f7aaecfe6b8580cdd282ae393c422ece67e461"),
    "126/after": (5022, "sblmetalroofing-oss/Ascend-Roofing-Group", "884b587e50a3cf79682dc0adee4ac7809c848068",
             ['apple-touch-icon.png', 'favicon-16.png', 'favicon-32.png', 'images/20231130_153142.avif', 'images/20240307_171821.avif', 'images/DJI_20240427080531_0013_D_edited_edited.avif', 'images/IMG_4703.avif', 'images/ROOFING GROUP.png', 'images/dji_fly_20250220_134822_0091_1740023538708_photo_edited.avif', 'images/dji_fly_20250313_141642_0183_1741839576383_photo.avif', 'index.html', 'script.js', 'site.webmanifest', 'styles.css'],
             "c9563b9d177caac641bb84f7dcdc34e4f7537b1f49fa9c70b8fbe11b6775fea5"),
    "329/before": (5024, "VirajSinghChadha/notchapples-site", "ecd1d09f2558b374b2149f36deccdc57bead23ee",
             ['assets/screenshots/ai-input.webp', 'assets/screenshots/ai-result.webp', 'assets/screenshots/capture-overlay.webp', 'assets/screenshots/f1.webp', 'assets/screenshots/follow-up.webp', 'assets/screenshots/games.webp', 'assets/screenshots/history.webp', 'assets/screenshots/settings-ai.webp', 'assets/screenshots/sports-detail.webp', 'index.html'],
             "7f86f23f630dc8189b7ab16f98b53a27b0e3d8ce2c0448f8746ab81437b23470"),
    "329/after": (5026, "VirajSinghChadha/notchapples-site", "ef4c865dcdcfeab0d64538a1b1835ce4a7a2d398",
             ['assets/fonts/fonts.css', 'assets/fonts/geist-latin-ext.woff2', 'assets/fonts/geist-latin.woff2', 'assets/fonts/geist-mono-latin-ext.woff2', 'assets/fonts/geist-mono-latin.woff2', 'assets/icon-180.png', 'assets/icon-48.png', 'assets/icons/phosphor-subset.woff2', 'assets/icons/phosphor.css', 'assets/qrcode.min.js', 'assets/screenshots/ai-input.webp', 'assets/screenshots/ai-result.webp', 'assets/screenshots/capture-overlay.webp', 'assets/screenshots/f1.webp', 'assets/screenshots/follow-up.webp', 'assets/screenshots/games.webp', 'assets/screenshots/history.webp', 'assets/screenshots/settings-ai.webp', 'assets/screenshots/sports-detail.webp', 'index.html'],
             "9c2287224587148736be17a5befe88b55756e0edceae90807d6bc15ca247a5a5"),
}


def inspect(prepare=False):
    if ROOT.is_symlink() or ROOT.parent.is_symlink():
        raise SystemExit("Unexpected symlink")
    for name in ("cases.json", "oracle.mjs", "preflight.json"):
        dest = ROOT / name
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write((HERE / name).read_bytes())
        if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != (HERE / name).read_bytes():
            raise SystemExit(f"Missing or different {name}. Existing files left intact.")
    for side, (_, repo, commit, paths, expected) in BUILDS.items():
        dest = ROOT / side
        if dest.is_symlink() or dest.parent.is_symlink():
            raise SystemExit(f"Unexpected symlink for {side}")
        if prepare and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                stage = Path(tmp) / side
                for name in paths:
                    out = stage / name
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with urlopen(f"https://raw.githubusercontent.com/{repo}/{commit}/{quote(name)}", timeout=35) as response:
                        out.write_bytes(response.read(4_000_001))
                verify(stage, expected)
                if dest.exists():
                    raise SystemExit(f"Snapshot appeared during preparation: {dest}")
                stage.rename(dest)
        verify(dest, expected)
    print("Verified both projects, four document roots, case definitions and oracle.", flush=True)


def serve():
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for side, (port, _, _, _, _) in BUILDS.items():
            handler = partial(LocalPages, directory=str(ROOT / side))
            server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", port), handler))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            suffix = ""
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

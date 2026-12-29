"""Download and serve pinned static assets of twelve mobile navigation bug fixes."""
import argparse
from contextlib import ExitStack
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Event, Thread
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / 'artifacts/scope/al/pinned'
sys.path.insert(0, str(HERE.parents[1] / 'journey_cases'))
from snapshots import LocalPages, verify  # noqa: E402

ASSETS = ('.html', '.js', '.css', '.svg', '.json', '.png', '.webp', '.ico', '.ttf', '.woff2',
          '.woff', '.jpg', '.mjs', 'license', '.jpeg', '.gif', '.wasm', '.txt', '.avif')


def download(repo, commit, out, expected):
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / 'site'
        url = f'https://codeload.github.com/{repo}/tar.gz/{commit}'
        print(f'Preparing {repo}@{commit[:7]}', flush=True)
        total = 0
        with urlopen(url, timeout=90) as response, tarfile.open(fileobj=response, mode='r|gz') as archive:
            for item in archive:
                if not item.isfile() or not item.name.lower().endswith(ASSETS):
                    continue
                target = stage / item.name.partition('/')[2]
                total += item.size
                if stage not in target.resolve().parents or total > 80_000_000:
                    raise ValueError('Invalid archive or excessive snapshot size')
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, target.open('xb') as dest:
                    shutil.copyfileobj(source, dest)
        verify(stage, expected)
        if out.exists() or out.is_symlink():
            raise SystemExit(f'Refusing to replace {out}')
        stage.rename(out)


def download_homepage(repo, commit, out, expected):
    """Navigation is self-contained on this homepage. Skip the large media archive."""
    names = ('index.html', 'site.js', 'analytics.js', 'images/hero-homepage.webp')
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / 'site'
        for name in names:
            url = f'https://raw.githubusercontent.com/{repo}/{commit}/{name}'
            with urlopen(url, timeout=45) as src:
                data = src.read(1_500_001)
            if len(data) > 1_500_000:
                raise ValueError('Oversize asset')
            path = stage / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)
        verify(stage, expected)
        if out.exists() or out.is_symlink():
            raise SystemExit(f'Refusing to replace {out}')
        stage.rename(out)


def checked_sites(prepare):
    if ROOT.is_symlink():
        raise SystemExit('Unexpected symlink')
    hashes = json.loads((HERE / 'snapshots.json').read_text())
    tasks = json.loads((HERE / 'cases.json').read_text())
    assert len(tasks) == 12 and len(hashes) == 24
    if prepare:
        ROOT.mkdir(exist_ok=True, parents=True)
    for i, task in enumerate(tasks):
        source = re.fullmatch(r'https://github.com/([\w.-]+/[\w.-]+)/commit/([0-9a-f]{40})', task['source'])
        if not source or len(task['versions']) != 2 or task['versions'][1]['version'] != source[2]:
            raise ValueError('Invalid project reference')
        for j, version in enumerate(task['versions']):
            port = 5330 + 2 * i + j
            sha = version['version']
            if not re.fullmatch(r'[0-9a-f]{40}', sha) or version['url'] != f'http://127.0.0.1:{port}/':
                raise ValueError('Invalid local route')
            folder = ROOT / sha
            if folder.is_symlink():
                raise SystemExit('Unexpected symlink')
            if prepare and not folder.exists():
                fetch = download_homepage if task['id'] == 'al-repairs' else download
                fetch(source[1], sha, folder, hashes[sha])
            verify(folder, hashes[sha])
            yield port, folder


def serve(sites):
    ThreadingHTTPServer.request_queue_size = 256
    with ExitStack() as stack:
        for port, folder in sites:
            handler = partial(LocalPages, directory=str(folder))
            server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', port), handler))
            Thread(target=server.serve_forever, daemon=True).start()
            print(f'http://127.0.0.1:{port}/ {folder.name}', flush=True)
        try:
            Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('prepare', 'check', 'serve'))
    mode = parser.parse_args().command
    sites = list(checked_sites(mode == 'prepare'))
    print('Verified 24 immutable static snapshots.', flush=True)
    if mode == 'serve':
        serve(sites)

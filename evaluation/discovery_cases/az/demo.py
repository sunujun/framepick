"""Download and serve pinned static assets of eleven filter bug fixes."""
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
ROOT = HERE.parents[2] / 'artifacts/plancheck/az/pinned'
sys.path.insert(0, str(HERE.parents[1] / 'journey_cases'))
from snapshots import LocalPages, verify  # noqa: E402

ASSETS = ('.html', '.js', '.css', '.svg', '.json', '.png', '.webp', '.ico', '.ttf', '.woff2',
          '.woff', '.jpg', '.mjs', 'license', '.jpeg', '.gif', '.wasm', '.txt', '.avif')


def download(repo, commit, out, expected):
    selected = json.loads((HERE / 'files.json').read_text()).get(commit)
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / 'site'
        url = f'https://codeload.github.com/{repo}/tar.gz/{commit}'
        print(f'Preparing {repo}@{commit[:7]}', flush=True)
        total = 0
        if selected:
            for part in selected:
                target = stage / part
                if (stage not in target.resolve().parents or '..' in part or
                        not re.fullmatch(r'[a-zA-Z0-9./_-]+\.(?:html|css|js|json|png)', part)):
                    raise ValueError('Invalid static asset')
                url = f'https://raw.githubusercontent.com/{repo}/{commit}/{part}'
                with urlopen(url, timeout=30) as response:
                    data = response.read(3_000_001)
                if len(data) > 3_000_000:
                    raise ValueError('Excessive static asset size')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        else:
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


def checked_sites(prepare):
    if ROOT.is_symlink():
        raise SystemExit('Unexpected symlink')
    hashes = json.loads((HERE / 'snapshots.json').read_text())
    tasks = json.loads((HERE / 'cases.json').read_text())
    assert len(tasks) == 11 and len(hashes) == 22
    if prepare:
        ROOT.mkdir(exist_ok=True, parents=True)
    for i, task in enumerate(tasks):
        source = re.fullmatch(r'https://github.com/([\w.-]+/[\w.-]+)/commit/([0-9a-f]{40})', task['source'])
        if not source or len(task['versions']) != 2 or task['versions'][1]['version'] != source[2]:
            raise ValueError('Invalid project reference')
        for j, version in enumerate(task['versions']):
            port = 5830 + 2 * i + j
            sha = version['version']
            entry = task['versions'][0]['url'].partition(f'http://127.0.0.1:{5830+2*i}/')[2]
            if (not re.fullmatch(r'[0-9a-f]{40}', sha) or '..' in entry or
                    not re.fullmatch(r'[a-zA-Z0-9./#_-]*', entry) or version['url'] != f'http://127.0.0.1:{port}/{entry}'):
                raise ValueError('Invalid local route')
            folder = ROOT / sha
            if folder.is_symlink():
                raise SystemExit('Unexpected symlink')
            if prepare and not folder.exists():
                download(source[1], sha, folder, hashes[sha])
            verify(folder, hashes[sha])
            web = folder
            if not (web / (entry.split('#')[0] or 'index.html')).is_file():
                raise ValueError('Missing page')
            yield port, web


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
    print('Verified 22 immutable static snapshots.', flush=True)
    if mode == 'serve':
        serve(sites)

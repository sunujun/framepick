"""Only use synthetic actions and private temporary stores. No web service."""

import json
import os
import stat
import subprocess
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

import site_demonstrations as demos

URL = "http://127.0.0.1:5173/private-view"
OTHER = "http://127.0.0.1:5174/app"
SECRET = "example-private-value"


def action(**fields):
    return {
        "origin": "demo",
        "event": "click",
        "role": "button",
        "inputType": "button",
        "scope": "main",
        "box": [0.2, 0.3, 0.2, 0.08],
        "before": {"counts": {"button": 1}, "focus": False},
        "after": {"counts": {"button": 2}, "focus": True, "expanded": True},
        "delta": {"style": True, "changed": True},
        **fields,
    }


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    profile = tmp_path / "profile"
    monkeypatch.setenv("FRAMEPICK_DATA", str(profile))
    return profile / "demonstrations"


def test_nearest_demo_uses_order_and_normalizes_events():
    button = action()
    search = action(role="input", inputType="search", event="type", scope="form")
    demos.save(URL, "도구", [search, button])
    demos.save(URL, "상세", [button, search])
    demos.save(URL, "도구", [search, button])
    hover = dict(button, origin="page", event="hover")
    focus = dict(search, origin="page", event="focus")
    n, scores = demos.suggest(URL, [focus, hover])
    assert n == 6
    assert [s["category"] for s in scores] == ["도구"]
    assert 0.9 < scores[0]["score"] < 1
    assert demos.suggest(URL, [hover, focus])[1][0]["category"] == "상세"
    assert demos.suggest(URL, [action(role="link", inputType="link")]) == (6, [])
    assert demos.suggest(URL, []) == (6, [])


@pytest.mark.parametrize(
    "different",
    [
        {"box": [0.6, 0.7, 0.1, 0.05]},
        {"scope": "nav"},
        {"inputType": "summary"},
        {"after": {"counts": {"link": 10}, "focus": False}},
        {"before": {"counts": {"button": 5}}},
        {"delta": {"changed": False}},
        {"event": "toggle"},
    ],
)
def test_individual_features_influence_rank(different):
    demos.save(URL, "대시보드", [action(**different)])
    demos.save(URL, "도구", [action()])
    _, scores = demos.suggest(URL, [action(event="hover")])
    assert [s["category"] for s in scores] == ["도구", "대시보드"]
    assert scores[0]["score"] > scores[1]["score"]


def test_numeric_features_only_with_private_permissions(store):
    item = action(url=URL, text=SECRET, key=SECRET, screenshot=SECRET, value=SECRET)
    item["after"]["private"] = SECRET
    item["before"]["counts"][SECRET] = 1
    assert demos.save(URL, "도구", [item]) == 1
    (path,) = store.glob("*.json")
    assert len(path.stem) == 64 and int(path.stem, 16)
    for folder in [store.parent, store]:
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for file in [path, store / ".key"]:
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    raw = path.read_text()
    for word in (SECRET, "private-view", "127.0.0.1", "button"):
        assert word not in raw
    label, steps = json.loads(raw)["demos"][0]
    assert label == "도구"
    assert all(type(i) is int and -3 <= i <= 64 for i in steps[0])


def test_store_and_port_isolation(store, tmp_path, monkeypatch):
    demos.save(URL, "편집", [action()])
    (filename,) = store.glob("*.json")
    read = lambda url: demos.suggest(url, [action()])
    assert read("http://127.0.0.1:5173/other?tab=2")[0] == 1
    assert read(OTHER) == (0, [])
    assert read("http://localhost:5173") == (0, [])
    assert read("http://[::1]:5173") == (0, [])
    with monkeypatch.context() as mp:
        separate = tmp_path / "other-profile"
        mp.setenv("FRAMEPICK_DATA", str(separate))
        assert read(URL) == (0, [])
        demos.save(URL, "목록", [action()])
        (alternate,) = (separate / "demonstrations").glob("*.json")
        assert alternate.name != filename.name
        assert read(URL)[1][0]["category"] == "목록"
    assert read(URL)[1][0]["category"] == "편집"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://localhost:5173@host",
        "http://localhost:5173\\@host",
        "http://127.0.0.1.example.org:5199",
        "http://localhost:4829",
        "http://localhost:1023",
        "http://localhost:65536",
        "http://localhost:5173\n",
        "file:///tmp/a",
        None,
    ],
)
def test_nonlocal_never_reads_storage_or_opens_browser(url, monkeypatch):
    monkeypatch.setattr(demos, "_store", lambda *a, **k: pytest.fail("read store"))
    monkeypatch.setattr(
        demos.subprocess, "run", lambda *a, **k: pytest.fail("opened browser")
    )
    assert demos.suggest(url, [action()]) == (0, [])
    with pytest.raises(ValueError):
        demos.save(url, "도구", [action()])
    if url:
        assert demos.main([url, "--task", "도구"]) == 1


@pytest.mark.parametrize(
    "fields",
    [
        {"box": [float("nan"), 0, 0.1, 0.2]},
        {"box": [0, 0, 0, 0.25]},
        {"box": [0, 0.9, 0.1, 0.25]},
        {"role": SECRET},
        {"event": "hover"},
        {"origin": "replica"},
        {"inputType": "password"},
        {"before": {"counts": []}},
        {"after": {"focus": SECRET}},
        {"after": {"counts": {"link": -2}}},
    ],
)
def test_malformed_not_saved(store, fields):
    with pytest.raises((ValueError, TypeError)):
        demos.save(URL, "도구", [action(**fields)])
    assert not store.exists()


def test_corrupt_or_misplaced_records_never_reused_or_overwritten(store):
    demos.save(URL, "편집", [action()])
    (first,) = store.glob("*.json")
    demos.save(OTHER, "목록", [action()])
    (second,) = set(store.glob("*.json")) - {first}
    second.write_bytes(first.read_bytes())
    assert demos.suggest(OTHER, [action()]) == (0, [])
    with pytest.raises(ValueError):
        demos.save(OTHER, "도구", [action()])
    assert second.read_bytes() == first.read_bytes()
    first.chmod(0o644)
    assert demos.suggest(URL, [action()]) == (0, [])


def test_no_implicit_pruning(monkeypatch):
    monkeypatch.setattr(demos, "MAX_RECORDINGS", 1)
    demos.save(URL, "편집", [action()])
    with pytest.raises(ValueError):
        demos.save(URL, "목록", [action()])
    assert demos.suggest(URL, [action()])[1][0]["category"] == "편집"


def test_concurrent_append():
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert (
            list(pool.map(lambda _: demos.save(URL, "설정", [action()]), range(6)))
            == [1] * 6
        )
    assert demos.suggest(URL, [action()])[0] == 6


def test_cli_requires_explicit_completion_and_forget(store, monkeypatch, capsys):
    def run(command, **opts):
        assert command == ["node", str(demos.ROOT / "audit" / "demonstrate.mjs"), URL]
        assert opts["timeout"] and opts["stdout"] == subprocess.PIPE
        return result

    monkeypatch.setattr(demos.subprocess, "run", run)
    result = SimpleNamespace(returncode=2, stdout=b"")
    args = [URL, "--task", "도구"]
    assert demos.main(args) == 2
    result.returncode = 0
    result.stdout = json.dumps({"mode": "local-demo", "items": []}).encode()
    assert demos.main(args) == 2
    result.stdout = SECRET.encode()
    assert demos.main(args) == 1
    assert not store.exists()
    result.stdout = json.dumps(
        {"mode": "local-demo", "items": [action(text=SECRET)]}
    ).encode()
    assert demos.main(args) == 0
    for invalid in (
        [URL, "--for"],
        [URL],
        [*args, "--forget"],
        [URL, "--task", "기타"],
    ):
        with pytest.raises(SystemExit):
            demos.main(invalid)
    assert demos.suggest(URL, [action()])[0] == 1
    logs = capsys.readouterr()
    assert all(word not in logs.out + logs.err for word in (URL, SECRET))


def test_executable_forgets_only_requested_origin(tmp_path):
    demos.save(URL, "설정", [action()])
    demos.save(OTHER, "목록", [action()])
    wrapper = demos.ROOT / "record-action"
    assert os.access(wrapper, os.X_OK)
    subprocess.run(
        [str(wrapper), "http://127.0.0.1:5173/other", "--forget"],
        cwd=tmp_path,
        timeout=15,
        check=True,
    )
    assert demos.suggest(URL, [action()]) == (0, [])
    assert demos.suggest(OTHER, [action()])[0] == 1


def test_own_workflow_readback_and_conflicting_examples(capsys, monkeypatch):
    def no_browser(*args, **kwargs):
        pytest.fail("readback should not start a browser")

    monkeypatch.setattr(subprocess, "run", no_browser)
    assert demos.main([URL, "--list"]) == 0
    assert "저장된 시연이 없습니다" in capsys.readouterr().out
    steps = [
        action(event="type", role="input", inputType="search", value=SECRET),
        action(title=SECRET),
    ]
    demos.save(URL, "목록", steps)
    demos.save(URL, "도구", steps)
    demos.save(OTHER, "설정", [action()])
    assert demos.main([URL, "--list"]) == 0
    text = capsys.readouterr().out
    assert "검색란 입력 완료" in text and "버튼 클릭" in text and "다른 유형" in text
    assert "설정" not in text and "시연 2회" in text and "조작 4건" in text
    assert SECRET not in text and URL not in text and "127.0.0.1" not in text
    assert demos.suggest(URL, [])[0] == 4

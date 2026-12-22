"""Data integrity regressions with throwaway SQLite libraries."""

import io
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import server
import vision


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    with TestClient(server.app, headers={"x-framepick": "local"}) as c:
        yield c


def capture(client, raster=None, **options):
    buf = io.BytesIO()
    (raster or Image.new("RGB", (80, 100), "gray")).save(buf, "PNG", **options)
    res = client.post(
        "/api/import", files={"file": ("screen.png", buf.getvalue(), "image/png")}
    )
    assert res.is_success, res.text
    return res.json()["id"]


def recognize(monkeypatch, lines):
    regions = [
        {"text": t, "confidence": 0.99, "x": 0.1, "y": i * 0.01, "h": 0.01, "w": 0.2}
        for i, t in enumerate(lines)
    ]
    monkeypatch.setattr(vision, "_vision", lambda _: ([0.5] * 768, regions, True))


@pytest.mark.parametrize(
    "failed", [([], [], False), ([0.5] * 768, [], False), ([0.5] * 768, [], True)]
)
def test_rerun_does_not_erase_ocr_on_vision_failure(client, monkeypatch, failed):
    recognize(monkeypatch, ["로그인", "비밀번호"])
    i = capture(client)
    path = f"/api/screens/{i}"
    assert client.post(path, json={"notes": "보존할 메모"}).is_success
    before = client.get(path).json()
    monkeypatch.setattr(vision, "_vision", lambda _: failed)
    response = client.post(path + "/reanalyze", json={"revision": before["revision"]})
    assert response.status_code == 422
    assert "유지" in response.json()["detail"]
    assert client.get(path).json() == before
    assert client.get("/api/search", params={"q": "비밀번호"}).json() == [i]
    recognize(monkeypatch, ["로그인", "이메일"])
    assert client.post(
        path + "/reanalyze", json={"revision": before["revision"]}
    ).is_success
    assert client.get("/api/search", params={"q": "이메일"}).json() == [i]


def test_ocr_and_notes_search_soft_wraps_but_not_between_fields(client, monkeypatch):
    recognize(monkeypatch, ["작업   목록", "검색 결과", "마지막"])
    i = capture(client)
    path = f"/api/screens/{i}"
    assert client.post(path, json={"notes": "첫줄\r\n둘째줄"}).is_success

    def search(q):
        return client.get("/api/search", params={"q": q}).json()

    assert search("작업 목록 검색   결과") == [i]
    assert search("첫줄 둘째줄") == [i]
    assert search("마지막 첫줄") == []
    assert client.post(path + "/reanalyze").is_success
    assert search("목록 검색") == [i]
    assert search("첫줄 둘째줄") == [i]
    assert client.get(path).json()["notes"] == "첫줄\r\n둘째줄"


def test_board_revision_upgrade_conflict_and_pin_preservation(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path)
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    with sqlite3.connect(tmp_path / "library.sqlite3") as db:
        db.execute(
            "CREATE TABLE boards(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT UNIQUE COLLATE NOCASE, color TEXT)"
        )
        db.execute(
            "INSERT INTO boards(title,color) VALUES (?,?)",
            ("이전 이름", server.COLORS[0]),
        )
    with TestClient(server.app, headers={"x-framepick": "local"}) as c:
        server.init()

        def board():
            return c.get("/api/library").json()["boards"][0]

        assert board()["revision"] == 1
        i = capture(c)
        assert c.post(f"/api/screens/{i}", json={"boards": [1]}).is_success

        def save(name):
            return c.post("/api/boards/1", json={"title": name, "revision": 1})

        with ThreadPoolExecutor(2) as pool:
            a, b = pool.map(save, ["주문", "결제"])
        assert sorted([a.status_code, b.status_code]) == [200, 409]
        after = board()
        assert after["revision"] == 2
        assert c.post("/api/boards/1/delete", json={"revision": 1}).status_code == 409
        assert board() == after
        assert c.get(f"/api/screens/{i}").json()["boards"] == [1]
        assert c.post("/api/boards/1/delete", json={"revision": 2}).is_success
        assert c.post("/api/boards/1/delete", json={"revision": 2}).status_code == 404


def test_png_grayscale16_preserves_tones(client):
    original = np.tile(np.arange(256, dtype=np.uint16) * 257, (64, 1))
    i = capture(client, Image.fromarray(original))
    with Image.open(io.BytesIO(client.get(f"/media/{i}/image").content)) as normalized:
        assert np.array_equal(np.asarray(normalized)[:, :, 0], original // 257)


def test_display_p3_converts_before_deduplication_and_palette(client):
    ImageCms = pytest.importorskip("PIL.ImageCms")
    profile = Path("/System/Library/ColorSync/Profiles/Display P3.icc")
    if not profile.exists():
        pytest.skip("system Display P3 profile is unavailable")
    raster = Image.new("RGBA", (96, 64), (205, 100, 40, 255))
    expected = ImageCms.profileToProfile(
        raster, str(profile), ImageCms.createProfile("sRGB"), outputMode="RGB"
    )
    p3 = capture(client, raster, icc_profile=profile.read_bytes())
    plain = capture(client, raster)
    assert plain != p3
    assert capture(client, expected, icc_profile=None) == p3
    with Image.open(io.BytesIO(client.get(f"/media/{p3}/image").content)) as normalized:
        assert normalized.getpixel((0, 0)) == expected.getpixel((0, 0))
        assert "icc_profile" not in normalized.info
    color = "#" + bytes(expected.getpixel((0, 0))).hex().upper()
    assert client.get(f"/api/screens/{p3}").json()["colors"] == [color]


def test_old_search_migration_keeps_edit_history_digest_and_photo(client, monkeypatch):
    recognize(monkeypatch, ["주문", "정보"])
    i = capture(client)
    path = f"/api/screens/{i}"
    assert client.post(
        path, json={"category": "로그인", "notes": "주의\n문구"}
    ).is_success
    before = client.get(path).json()
    feedback = client.get("/api/library").json()["feedback"]
    png = client.get(f"/media/{i}/image").content
    with server.db() as c:
        c.execute("UPDATE screen_index SET search=?", ("주문\n정보 주의\n문구",))
        c.execute("PRAGMA user_version=0")

    def no_call(*_):
        pytest.fail("migration must never re-import or re-analyze images")

    monkeypatch.setattr(server, "analyze", no_call)
    monkeypatch.setattr(server, "decode", no_call)
    server.init()
    server.init()
    assert capture(client) == i
    assert client.get(path).json() == before
    assert client.get(f"/media/{i}/image").content == png
    assert client.get("/api/library").json()["feedback"] == feedback
    assert client.get("/api/search", params={"q": "주문 정보"}).json() == [i]
    assert client.get("/api/search", params={"q": "주의 문구"}).json() == [i]
    assert client.get("/api/search", params={"q": "정보 주의"}).json() == []


def test_corrupt_color_profile_and_transparent_pixels(client):
    raster = Image.new("RGBA", (40, 90), (0, 0, 0, 85))
    i = capture(client, raster, icc_profile=b"unreadable profile")
    assert client.get(f"/api/screens/{i}").json()["colors"] == ["#AAAAAA"]
    assert capture(client, Image.new("RGB", raster.size, "#AAAAAA")) == i

"""Exercise the real local API and SQLite storage in an isolated library per test."""

import io
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import server
import vision


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Patch before entering lifespan. Never create, seed or read the live library.
    monkeypatch.setattr(server, "DATA", tmp_path / "library")
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    with TestClient(server.app, headers={"x-framepick": "local"}) as local:
        yield local


def image(color="white", size=(64, 144), fmt="PNG", **save_args):
    out = io.BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size, color).save(
        out, fmt, **save_args
    )
    return out.getvalue()


def upload(client, data, *, name="sample.png", board=None):
    return client.post(
        "/api/import",
        files={"file": (name, data, "application/octet-stream")},
        data={} if board is None else {"boardId": str(board)},
    )


def create_board(client, title):
    result = client.post("/api/boards", json={"title": title})
    assert result.is_success, result.text
    return result.json()["id"]


def test_local_write_guard_and_private_responses(client):
    endpoint = "/api/boards"
    data = {"title": "테스트"}
    untrusted = {"origin": "https://elsewhere.invalid"}
    assert client.post(endpoint, headers=untrusted, json=data).status_code == 403
    del client.headers["x-framepick"]
    assert client.post(endpoint, json=data).status_code == 403
    client.headers["x-framepick"] = "local"
    assert (
        client.get("/api/library", headers={"host": "elsewhere.invalid"}).status_code
        == 400
    )
    response = client.get("/api/library")
    assert response.json()["boards"] == []
    assert "no-store" in response.headers["cache-control"]
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert client.post(
        endpoint, json=data, headers={"origin": "http://testserver"}
    ).is_success


def test_media_has_normalized_rotation_format_and_no_exif(client):
    meta = Image.Exif()
    meta[274] = 6
    meta[315] = "should not survive normalization"
    payload = image("navy", (1280, 640), "JPEG", exif=meta)
    saved = upload(client, payload, name=r"C:\private\테스트 화면.jpg")
    assert saved.is_success
    (single,) = client.get("/api/library").json()["items"]
    assert single["title"] == "테스트 화면"
    assert (single["width"], single["height"], single["platform"]) == (
        640,
        1280,
        "모바일",
    )
    assert "report" not in single and "embedding" not in single
    path = f"/media/{single['id']}/"
    raw = client.get(path + "image")
    assert raw.headers["content-type"] == "image/png"
    assert "no-store" in raw.headers["cache-control"]
    with Image.open(io.BytesIO(raw.content)) as normalized:
        assert normalized.size == (640, 1280)
        assert normalized.mode == "RGB"
        assert not normalized.getexif()
    preview = client.get(path + "thumb")
    assert preview.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(preview.content)) as thumb:
        assert thumb.size == (530, 1060)
    assert client.get(path + "report").status_code == 404


def test_invalid_files_and_missing_boards_never_reach_analysis(client, monkeypatch):
    def forbidden(*args):
        pytest.fail("unusable import reached the analyzer")

    monkeypatch.setattr(server, "analyze", forbidden)
    assert upload(client, b"not a screenshot").status_code == 422
    assert upload(client, image(size=(31, 100))).status_code == 422
    assert upload(client, image(fmt="GIF")).status_code == 422
    animation = image(
        save_all=True, append_images=[Image.new("RGBA", (64, 144), "red")]
    )
    assert upload(client, animation).status_code == 422
    assert upload(client, image(), board=999).status_code == 404
    assert upload(client, image(), board=2**65).status_code == 422
    assert client.get(f"/api/screens/{2**65}").status_code == 422
    monkeypatch.setattr(server, "MAX", 128)
    assert upload(client, b"a" * 129).status_code == 413
    assert upload(client, b"a" * 10000).status_code == 413
    assert client.get("/api/library").json()["items"] == []


def test_duplicate_pixels_preserve_labels_and_pin_without_reanalysis(
    client, monkeypatch
):
    board = create_board(client, "장바구니")
    first = upload(client, image((15, 42, 91, 0)), name="원본.png").json()
    assert first["duplicate"] is False
    screen = f"/api/screens/{first['id']}"
    assert client.post(screen, json={"title": "검토함", "category": "상세"}).is_success
    before = client.get(screen).json()

    def forbidden(*args):
        pytest.fail("duplicate reanalyzed")

    monkeypatch.setattr(server, "analyze", forbidden)
    # Different compressed payload, same pixels after compositing onto white.
    payload = image("white", fmt="WEBP", lossless=True)
    expected = {"id": first["id"], "duplicate": True}
    assert upload(client, payload, board=board).json() == expected
    after = client.get(screen).json()
    assert after["boards"] == [board]
    assert (after["title"], after["category"], after["verified"]) == (
        "검토함",
        "상세",
        1,
    )
    stale = {"revision": before["revision"], "boards": []}
    assert client.post(screen, json=stale).status_code == 409
    assert upload(client, payload, board=board).json() == expected
    assert client.get(screen).json() == after
    assert len(client.get("/api/library").json()["items"]) == 1


def test_feedback_search_and_personalization_survive_reprocessing(client, monkeypatch):
    regions = [
        {
            "text": word,
            "x": 0.1,
            "y": 0.1 + index * 0.2,
            "w": 0.4,
            "h": 0.05,
            "confidence": 0.9,
        }
        for index, word in enumerate(["로그인", "비밀번호", "Email"])
    ]
    # Stub only the optional native helper. Keep ranking and layout analysis real.
    monkeypatch.setattr(vision, "_vision", lambda img: ([0.1] * 768, regions, True))
    first = upload(client, image()).json()["id"]
    path = f"/api/screens/{first}"
    start = client.get(path).json()
    assert start["category"] == "로그인"
    assert "embedding" not in start["report"]
    update = {
        "category": "편집",
        "tags": [" 메모 ", "메모", " ", "초안"],
        "favorite": True,
        "notes": "  임시 저장 필요  ",
        "revision": start["revision"],
    }
    assert client.post(path, json=update).is_success
    assert client.post(path, json=update).status_code == 409
    assert client.post(path, json={"verify": True}).is_success
    (feedback,) = client.get("/api/library").json()["feedback"]
    assert (feedback["predicted"], feedback["actual"]) == ("로그인", "편집")
    assert json.loads(feedback["new_tags"]) == ["메모", "초안"]
    for q in ("EMAIL", "저장"):
        assert client.get("/api/search", params={"q": q}).json() == [first]
    assert client.get("/api/search", params={"q": "z" * 161}).status_code == 400
    assert client.post(path + "/reanalyze").is_success
    current = client.get(path).json()
    assert current["category"] == "편집" and current["favorite"] and current["verified"]
    assert current["notes"] == "임시 저장 필요"
    assert current["tags"] == ["메모", "초안"]
    assert not current["report"].get("personalized")  # cannot be its own neighbor
    assert current["report"]["rawCategory"] == "로그인"
    second = upload(client, image("#fefefe")).json()["id"]
    related = client.get(f"/api/screens/{second}").json()
    assert related["similar"][0]["id"] == first
    assert related["report"]["personalized"] and related["category"] == "편집"
    assert not related["verified"]  # suggestions cannot verify themselves


def test_board_constraints_atomic_edits_and_deletion(client):
    board = create_board(client, "Billing")
    assert client.post("/api/boards", json={"title": " billing "}).status_code == 409
    assert client.post("/api/boards", json={"title": "  "}).status_code == 400
    assert client.post(f"/api/boards/{board}", json={"title": "청구"}).is_success
    number = upload(client, image(), board=board).json()["id"]
    endpoint = f"/api/screens/{number}"
    state = client.get(endpoint).json()
    for edit in ({"category": "분류없음"}, {"tags": ["x" * 37]}):
        # Pin deletion must roll back even if later validation fails.
        assert client.post(endpoint, json={"boards": [], **edit}).status_code == 400
        assert client.get(endpoint).json() == state
    assert client.post(endpoint, json={"boards": [board, 999]}).status_code == 404
    assert client.post(endpoint, json={"notes": "a" * 3001}).status_code == 422
    assert client.post(endpoint, json={"verify": True}).is_success
    assert len(client.get("/api/library").json()["feedback"]) == 1
    revision = client.get(endpoint).json()["revision"]
    assert client.post(f"/api/boards/{board}/delete").is_success
    unpinned = client.get(endpoint).json()
    assert unpinned["boards"] == [] and unpinned["revision"] > revision
    assert client.post(endpoint + "/delete").is_success
    assert client.get(endpoint).status_code == 404
    assert client.get(f"/media/{number}/image").status_code == 404
    library = client.get("/api/library").json()
    assert library["boards"] == library["items"] == library["feedback"] == []
    with server.db() as con:
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
        assert con.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 0


def test_failed_analysis_and_overlapping_edit_leave_no_partial_state(
    client, monkeypatch
):
    original = server.analyze
    number = upload(client, image()).json()["id"]
    endpoint = f"/api/screens/{number}"
    before = client.get(endpoint).json()

    def interrupted(path):
        raise RuntimeError("internal information")

    with monkeypatch.context() as patch:
        patch.setattr(vision, "analyze", interrupted)
        response = upload(client, image("navy"))
        assert (
            response.status_code == 422 and "internal information" not in response.text
        )
        assert client.post(endpoint + "/reanalyze").status_code == 422
    assert client.get(endpoint).json() == before
    assert len(client.get("/api/library").json()["items"]) == 1

    def overlap(data):
        report = original(data)
        # Simulate a second editor finishing while the analyzer is busy.
        server.update(number, server.Edit(notes="keep these edits"))
        return report

    monkeypatch.setattr(server, "analyze", overlap)
    assert client.post(endpoint + "/reanalyze").status_code == 409
    state = client.get(endpoint).json()
    assert state["notes"] == "keep these edits"
    assert state["revision"] == before["revision"] + 1


def test_simultaneous_imports_preserve_both_pins_after_restart(client, monkeypatch):
    boards = [create_board(client, t) for t in ("메뉴", "탐색")]
    original = server.analyze
    both_started = Barrier(2)

    calls = []

    def measured(payload):
        calls.append(True)
        return original(payload)

    def overlapping(board):
        both_started.wait(timeout=5)
        return server.add(payload, "탐색 화면", board)

    monkeypatch.setattr(server, "analyze", measured)
    payload = image()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(overlapping, bid) for bid in boards]
        results = [task.result(timeout=10) for task in futures]
    assert len(calls) == 1
    assert results[0]["id"] == results[1]["id"]
    assert {r["duplicate"] for r in results} == {False, True}
    server.init()
    (one,) = client.get("/api/library").json()["items"]
    assert sorted(one["boards"]) == sorted(boards)
    with server.db() as con:
        assert con.execute("SELECT COUNT(*) FROM media").fetchone()[0] == 1


def test_thumbnail_revalidation_requires_current_media(client):
    i = upload(client, image()).json()["id"]
    thumb = f"/media/{i}/thumb"
    res = client.get(thumb)
    assert "private" in res.headers["cache-control"]
    assert "no-cache" in res.headers["cache-control"]
    tag = res.headers["etag"]
    headers = {"If-None-Match": '"stale", ' + tag}
    cached = client.get(thumb, headers=headers)
    assert (
        cached.status_code == 304
        and not cached.content
        and cached.headers["etag"] == tag
    )
    raw = client.get(f"/media/{i}/image", headers=headers)
    assert raw.status_code == 200 and "no-store" in raw.headers["cache-control"]
    assert client.post(f"/api/screens/{i}/delete").is_success
    assert client.get(thumb, headers=headers).status_code == 404
    other = upload(client, image("navy")).json()["id"]
    assert client.get(f"/media/{other}/thumb", headers=headers).status_code == 200


def test_revision_covers_delete_rerun_and_same_favorite(client, monkeypatch):
    i = upload(client, image()).json()["id"]
    url = f"/api/screens/{i}"
    rev = client.get(url).json()["revision"]
    saved = client.post(url, json={"revision": rev, "favorite": False})
    assert saved.json() == {"id": i, "revision": rev + 1}
    monkeypatch.setattr(
        server, "analyze", lambda _: pytest.fail("revision check must precede analysis")
    )
    for action in ("/delete", "/reanalyze"):
        assert client.post(url + action, json={"revision": rev}).status_code == 409
    assert client.get(url).json()["revision"] == rev + 1
    assert client.post(url + "/delete", json={"revision": rev + 1}).is_success


def test_upgrade_and_search_projection_lifecycle(client, monkeypatch):
    import unicodedata

    original = server.analyze
    text = "통합 검색"

    def generated(raw):
        report = original(raw)
        report["text"] = unicodedata.normalize("NFD", text)
        return report

    monkeypatch.setattr(server, "analyze", generated)
    title = unicodedata.normalize("NFD", "승인 화면")
    i = upload(client, image(), name=title + ".png").json()["id"]
    url = f"/api/screens/{i}"
    assert client.post(url, json={"notes": "메모 Straße"}).is_success

    def search(q):
        return client.get("/api/search", params={"q": q}).json()

    assert search("통합 검색") == search("STRASSE") == [i]
    assert search(unicodedata.normalize("NFD", "메모")) == [i]
    before = client.get(url).json()
    assert before["title"] == "승인 화면"
    with server.db() as con:
        con.execute("DROP TABLE screen_index")
    with monkeypatch.context() as guard:
        guard.setattr(
            server, "analyze", lambda _: pytest.fail("migration must not analyze")
        )
        server.init()
        server.init()
    assert client.get(url).json() == before
    assert search("통합 검색") == search("메모") == [i]
    assert (
        client.post(url, json={"notes": "새 메모", "category": "무효"}).status_code
        == 400
    )
    assert search("새 메모") == []
    assert client.post(url, json={"notes": "반영"}).is_success
    text = "수정된 화면"
    assert client.post(url + "/reanalyze").is_success
    assert search("반영") == search("수정된 화면") == [i]
    assert search("통합 검색") == search("메모") == []
    assert client.post(url + "/delete").is_success
    assert search("수정된 화면") == []
    with server.db() as con:
        assert con.execute("SELECT count(*) FROM screen_index").fetchone()[0] == 0


def test_same_pixels_in_parallel_encodings_share_analysis(client, monkeypatch):
    concurrent = Barrier(2)
    calls = []
    original = server.analyze

    def measured(raw):
        calls.append(1)
        return original(raw)

    monkeypatch.setattr(server, "analyze", measured)
    payloads = [image("teal", compress_level=n) for n in (1, 8)]
    assert payloads[0] != payloads[1]

    def send(payload):
        concurrent.wait(timeout=4)
        return upload(client, payload).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, payloads))
    assert sum(calls) == 1
    assert len({r["id"] for r in results}) == 1
    assert {r["duplicate"] for r in results} == {False, True}


def test_exact_retry_skips_decode_and_preserves_corrections(client, monkeypatch):
    payload = image("purple")
    i = upload(client, payload).json()["id"]
    path = f"/api/screens/{i}"
    assert client.post(
        path, json={"category": "편집", "notes": "저장", "tags": ["직접 수정"]}
    ).is_success
    old = client.get(path).json()
    assert client.post(path + "/reanalyze").is_success
    monkeypatch.setattr(
        server, "decode", lambda _: pytest.fail("exact retry must skip decoding")
    )
    assert upload(client, payload).json() == {"duplicate": True, "id": i}
    detail = client.get(path).json()
    for key in ("category", "tags", "notes", "verified"):
        assert detail[key] == old[key]
    assert len(client.get("/api/library").json()["feedback"]) == 1


def test_multi_screen_read_only_and_revision_safe(client, monkeypatch):
    assert upload(client, image()).is_success
    before = client.get("/api/library").json()
    assert not before["multiReady"] and before["multiCount"] == 0
    row = before["items"][0]
    url = f"/api/screens/{row['id']}/multi-label"
    body = {"revision": row["revision"]}
    assert client.post(url, json=body).status_code == 503
    monkeypatch.setattr(server.multi, "available", lambda: 1516)
    out = {
        "category": "목록",
        "categories": ["목록", "설정"],
        "count": 1516,
        "multiId": "public",
        "ms": 4,
    }
    monkeypatch.setattr(server.multi, "inspect_image", lambda raw: out)
    assert client.get("/api/library").json()["multiReady"]
    assert client.post(url, json=body).json() == out
    assert client.get("/api/library").json()["items"] == before["items"]
    assert not client.get("/api/library").json()["feedback"]

    def failing(raw):
        raise ValueError("PRIVATE")

    monkeypatch.setattr(server.multi, "inspect_image", failing)
    error = client.post(url, json=body)
    assert error.status_code == 422 and "PRIVATE" not in error.text

    def concurrent(raw):
        with server.db() as c:
            c.execute("UPDATE screens SET revision=revision+1 WHERE id=?", (row["id"],))
        return out

    monkeypatch.setattr(server.multi, "inspect_image", concurrent)
    assert client.post(url, json=body).status_code == 409
    assert client.post(url, json=body).status_code == 409


def test_cascade_is_read_only_and_checks_screen_revision(client, monkeypatch):
    row = upload(client, image()).json()
    route = f"/api/screens/{row['id']}/classify"
    before = client.get("/api/library").json()
    body = {"revision": before["items"][0]["revision"]}
    monkeypatch.setattr(server.classify_screen, "ready", lambda: False)
    assert client.post(route, json=body).status_code == 503
    monkeypatch.setattr(server.classify_screen, "ready", lambda: True)
    result = {"predicted": "목록", "first": "랜딩", "reviewed": True}
    called = []

    def run(*_, enhanced, calibrated, evidence, fused, banner, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results, refresh=False):
        called.append((enhanced, calibrated, evidence, fused, banner, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results))
        return result

    monkeypatch.setattr(server.classify_screen, "from_library", run)
    assert client.post(route, json={**body, "consensus": True}).status_code == 503
    monkeypatch.setattr(server.classify_screen, "signals_ready", lambda: True)
    assert client.post(route, json={**body, "consensus": True}).json() == result
    flags = ("consensus", "calibrated", "evidence", "fused", "banner", "search", "surface", "pixel", "detector", "spatial", "refined", "semantic", "utility", "focus", "origin", "layers", "purpose", "structure", "joint", "transition", "motion", "locality", "contest", "veto", "stable", "results")
    assert called == [tuple(key == "consensus" for key in flags)]
    for i, method in enumerate(flags[1:], 1):
        for other in flags[:i]:
            assert client.post(route, json={**body, method: True, other: True}).status_code == 422
        assert client.post(route, json={**body, method: True}).json() == result
    assert client.post(route, json=body).json() == result
    assert client.get("/api/library").json()["items"] == before["items"]
    assert not client.get("/api/library").json()["feedback"]
    assert called == [tuple(key == mode for key in flags) for mode in (*flags, None)]

    def replace(data, raw, *, enhanced, calibrated, evidence, fused, banner, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results, refresh=False):
        with server.db() as c:
            c.execute("UPDATE screens SET revision=revision+1 WHERE id=?", (row["id"],))
        return result

    monkeypatch.setattr(server.classify_screen, "from_library", replace)
    assert client.post(route, json=body).status_code == 409
    assert client.post(route, json=body).status_code == 409


def test_semantic_refresh_prevents_stale_hits_and_keeps_revision(client, monkeypatch):
    row = upload(client, image()).json()
    route = f"/api/screens/{row['id']}/classify"
    before = client.get("/api/library").json()["items"]
    request = {"revision": before[0]["revision"]}
    app = server.classify_screen
    monkeypatch.setattr(app, "ready", lambda: True)
    calls = []

    def classify(raw, *_, **kwargs):
        assert kwargs["semantic"]
        calls.append(raw)
        return {
            "predicted": "목록" if len(calls) == 1 else "상세",
            "retry_status": "skip",
            "error": None,
        }

    monkeypatch.setattr(app.compare_inference, "on_demand", classify)
    assert client.post(route, json={**request, "refresh": True}).status_code == 422
    request["semantic"] = True
    assert client.post(route, json=request).json()["cache_hit"] is False
    assert client.post(route, json=request).json()["cache_hit"] is True
    new = client.post(route, json={**request, "refresh": True}).json()
    assert new["predicted"] == "상세" and not new["cache_hit"]
    assert client.post(route, json=request).json()["predicted"] == "상세"
    assert len(calls) == 2
    assert client.get("/api/library").json()["items"] == before


@pytest.mark.parametrize("mode", ["transition", "motion", "locality", "contest", "veto", "stable", "results"])
def test_transition_comparison_uses_selected_image_and_does_not_write(client,monkeypatch,mode):
    previous=upload(client,image('blue')).json()
    next_screen=upload(client,image('red')).json()
    path=f"/api/screens/{next_screen['id']}/classify"
    before=client.get('/api/library').json()
    body=dict(revision=next(v["revision"] for v in before["items"] if v["id"]==next_screen["id"]),
              before_id=str(previous["id"]), **{mode:True})
    calls=[]
    def run(data,raw,**kwargs):
        assert kwargs[mode] and sum(kwargs[k] for k in ("transition","motion","locality","contest","veto","stable","results")) == 1
        calls.append((raw,kwargs["previous"]))
        return {"predicted":"기타"}
    monkeypatch.setattr(server.classify_screen,"ready",lambda:True)
    monkeypatch.setattr(server.classify_screen,"from_library",run)
    assert client.post(path,json=body).status_code==200
    assert len(calls)==1 and calls[0][0]!=calls[0][1]
    assert client.post(path,json=dict(body,transition=False,motion=False,locality=False,contest=False,veto=False,stable=False,results=False)).status_code==422
    assert client.post(path,json=dict(body,transition=True,motion=True)).status_code==422
    assert client.post(path,json=dict(body,before_id=str(next_screen["id"]))).status_code==422
    assert client.post(path,json=dict(body,before_id="9999999")).status_code==404
    assert before["items"]==client.get('/api/library').json()["items"]

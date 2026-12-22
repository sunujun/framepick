"""Exercise real routes, queue and SQLite. Never read the user's library or load weights."""

import io
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import ai_review
import server

BASE = "/api/ai"


def response(category="목록"):
    return {
        "result": {
            "category": category,
            "purpose": "항목 탐색",
            "flow": "검색 후 상세 화면 열기",
            "layout": "상단 검색창과 본문",
            "tags": ["검색"],
            "design": {
                "title": "항목 조회",
                "cta": "검색",
                "sections": [
                    {"title": "찾기", "kind": "form", "items": ["검색어"]},
                    {"title": "결과", "kind": "list", "items": ["표시할 항목"]},
                ],
            },
            "findings": [
                {
                    "area": "검색 영역",
                    "evidence": "돋보기만 보임",
                    "problem": "목적이 모호할 수 있음",
                    "fix": "레이블 추가",
                    "check": "검색 버튼을 식별할 수 있는지 확인",
                }
            ],
        },
        "elapsed_ms": 120,
        "input_tokens": 100,
        "output_tokens": 60,
    }


def upload(client, color):
    buf = io.BytesIO()
    Image.new("RGB", (80, 96), color).save(buf, format="PNG")
    r = client.post("/api/import", files={"file": ("example.png", buf.getvalue())})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path / "library")
    monkeypatch.setenv("FRAMEPICK_VISION", "off")
    fake = SimpleNamespace(
        PROMPT_VERSION="1",
        status=lambda: {"model": "test-vl", "ready": True, "message": ""},
        analyze=lambda image, variant, focus, cancel, context: response(),
        shutdown=lambda: None,
    )
    monkeypatch.setattr(ai_review, "vl_engine", fake)
    with TestClient(server.app, headers={"x-framepick": "local"}) as client:
        yield client, fake, upload(client, "navy")


def submit(c, i, **params):
    r = c.post(f"{BASE}/screens/{i}", json=params)
    assert r.status_code == 200, r.text
    return r.json()


def wait(c, job, status="done"):
    url = f"{BASE}/jobs/{job['id']}"
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        state = c.get(url).json()
        if state["status"] not in ("queued", "running"):
            assert state["status"] == status, state
            return state
        time.sleep(0.01)
    pytest.fail("background analysis did not finish")


def test_queued_race_cache_and_isolated_notes(library):
    c, engine, i = library
    observed = []
    started, release = Event(), Event()

    def infer(image, variant, focus, cancel, context):
        observed.append((image[:8], variant, focus))
        started.set()
        assert release.wait(3)
        return response()

    engine.analyze = infer
    url = f"{BASE}/screens/{i}"
    try:
        with ThreadPoolExecutor(4) as pool:
            jobs = list(pool.map(lambda _: submit(c, i, focus="  편집  "), range(4)))
        assert len({j["id"] for j in jobs}) == 1
        assert started.wait(1)
        assert submit(c, i, focus="편집", force=True)["id"] == jobs[0]["id"]
        history = c.get(url).json()
        assert history["jobs"][0]["status"] == "running"
        assert history["current_job_ids"] == [jobs[0]["id"]]
        assert c.post(f"/api/screens/{i}", json={"notes": "비공개 메모"}).is_success
    finally:
        release.set()
    done = wait(c, jobs[0])
    assert done["result"] == response()["result"] and done["elapsed_ms"] == 120
    assert submit(c, i, focus="편집") == done
    assert observed == [(b"\x89PNG\r\n\x1a\n", "overview", "편집")]
    assert wait(c, submit(c, i, focus="편집", force=True))["id"] > done["id"]
    engine.PROMPT_VERSION = "2"
    assert wait(c, submit(c, i, focus="편집"))["id"] > done["id"]
    assert len(observed) == 3
    assert c.get(f"/api/screens/{i}").json()["notes"] == "비공개 메모"
    assert "비공개 메모" not in c.get(url).text


@pytest.fixture
def held_review(library):
    c, engine, i = library
    started, release = Event(), Event()

    def infer(*args):
        started.set()
        assert release.wait(4)
        return response()

    engine.analyze = infer
    url = f"{BASE}/jobs/{submit(c, i)['id']}"
    try:
        assert started.wait(1)
        yield c, url, release
    finally:
        release.set()


@pytest.mark.parametrize("action", ["complete", "cancel", "shutdown"])
def test_job_wait_wakes_all_readers_after_commit(held_review, action):
    c, url, release = held_review
    with ThreadPoolExecutor(3) as pool:
        readers = [pool.submit(c.get, url + "?wait_ms=2000") for _ in range(2)]
        try:
            with pytest.raises(TimeoutError):
                readers[0].result(0.1)
            assert c.get(url).json()["status"] == "running"
            # Cancellation should wake readers even when the engine is still busy.
            if action == "complete":
                release.set()
            elif action == "cancel":
                assert c.post(url + "/cancel", json={}).is_success
            else:
                shutdown = pool.submit(ai_review.shutdown)
            expected = "done" if action == "complete" else "canceled"
            for reader in readers:
                assert reader.result(1).json()["status"] == expected
        finally:
            release.set()
        if action == "shutdown":
            shutdown.result(1)


def test_job_wait_is_bounded_and_times_out_with_current_status(held_review):
    c, url, _ = held_review
    assert c.get(url + "?wait_ms=2001").status_code == 422
    assert c.get(url + "?wait_ms=-1").status_code == 422
    before = time.monotonic()
    assert c.get(url + "?wait_ms=60").json()["status"] == "running"
    assert time.monotonic() - before >= 0.05


def test_cancel_queued_running_and_ignore_late_success(library):
    c, engine, i = library
    started, stopped = Event(), Event()
    seen = []

    def infer(image, variant, focus, cancel, context):
        seen.append(focus)
        if focus == "첫 번째":
            started.set()
            if cancel.wait(3):
                stopped.set()
        return response()

    engine.analyze = infer
    run = submit(c, i, focus="첫 번째")
    assert started.wait(1)
    queue = submit(c, i, focus="대기")
    assert queue["status"] == "queued"
    for job in (queue, run):
        base = f"{BASE}/jobs/{job['id']}"
        assert c.post(base + "/feedback", json={"helpful": True}).status_code == 409
        assert c.post(base + "/cancel", json={}).json()["status"] == "canceled"
    assert stopped.wait(1)
    wait(c, submit(c, i, focus="재시도"))
    assert seen == ["첫 번째", "재시도"]
    assert wait(c, run, "canceled")["result"] is None
    assert wait(c, queue, "canceled")["result"] is None


def test_report_last_success_reference_and_feedback_reset(library):
    c, engine, i = library
    engine.analyze = lambda image, variant, focus, cancel, context: response(
        "목록" if variant == "overview" else "대시보드"
    )
    a = wait(c, submit(c, i))
    b = wait(c, submit(c, i, variant="usability"))
    url = f"{BASE}/jobs/{b['id']}/feedback"

    def report():
        return c.get(BASE + "/report").json()

    assert report()["paired"]["screens"] == 1
    assert report()["overview"]["reviewed"] == 0
    assert report()["disagreements"] == [
        {"screen": i, "overview": "목록", "usability": "대시보드"}
    ]
    assert c.post(
        f"/api/screens/{i}", json={"category": "목록", "verify": True}
    ).is_success
    assert report()["overview"]["correct"] == 1
    assert report()["usability"]["correct"] == 0
    assert report()["disagreements"] == []
    feedback = {"category": "대시보드", "helpful": False, "note": "보완"}
    assert c.post(url, json=feedback).json()["feedback"] == feedback
    assert report()["paired"]["overview"]["correct"] == 0
    assert report()["usability"]["correct"] == 1
    assert report()["usability"]["votes"] == 1
    assert report()["usability"]["helpful"] == 0
    assert c.post(url, json={"helpful": True}).json()["feedback"]["helpful"]
    assert report()["usability"]["helpful"] == 1
    assert c.post(url, json={}).json()["feedback"] is None
    assert report()["usability"]["votes"] == 0
    assert report()["overview"]["correct"] == 1
    assert c.get(f"/api/screens/{i}").json()["category"] == "목록"
    wait(c, submit(c, i, focus="다른 기준"))
    assert report()["paired"]["screens"] == 0
    assert report()["overview"]["screens"] == 1
    assert report()["overview"]["input_tokens"] == 100
    assert report()["overview"]["median_ms"] == 120
    assert c.post(f"/api/screens/{i}/delete", json={}).is_success
    assert c.get(f"{BASE}/jobs/{a['id']}").status_code == 404
    assert report()["overview"]["screens"] == 0


def test_failed_recheck_and_missing_model_keep_history(library):
    c, engine, i = library
    done = wait(c, submit(c, i))

    def fail(*args):
        raise RuntimeError("분석 오류")

    engine.analyze = fail
    failed = wait(c, submit(c, i, force=True), "failed")
    assert failed["result"] is None and failed["error"] == "분석 오류"
    assert c.get(BASE + "/report").json()["overview"]["screens"] == 1
    engine.status = lambda: {"ready": False, "message": "설치 필요", "model": "test-vl"}
    assert submit(c, i) == done
    assert c.post(f"{BASE}/screens/{i}", json={"force": True}).status_code == 503
    assert c.get(f"{BASE}/screens/{i}").json()["jobs"][-1] == done
    assert c.post(f"{BASE}/jobs/{done['id']}/cancel", json={}).status_code == 409


def test_invalid_models_inputs_and_no_unauthorized_request(library):
    c, engine, i = library
    url = f"{BASE}/screens/{i}"
    assert c.get(url + "2").status_code == 404
    assert (
        c.post(url, json={}, headers={"origin": "https://example.invalid"}).status_code
        == 403
    )
    for params in ({"variant": "other"}, {"focus": "a" * 241}, {"url": "file"}):
        assert c.post(url, json=params).status_code in (400, 422)
    assert c.get(url).json()["jobs"] == []
    engine.analyze = lambda *args: {"result": {"findings": []}}
    invalid = wait(c, submit(c, i), "failed")
    assert invalid["result"] is None and invalid["error"]
    engine.analyze = lambda *args: response()
    done = wait(c, submit(c, i))
    for params in ({"category": "부적절"}, {"note": "a" * 501}, {"helpful": "yes"}):
        assert c.post(
            f"{BASE}/jobs/{done['id']}/feedback", json=params
        ).status_code in (400, 422)


def test_paired_metrics_do_not_mix_prompt_revisions_or_feedback_edits(library):
    c, engine, i = library
    a = wait(c, submit(c, i))
    engine.PROMPT_VERSION = "2"
    b = wait(c, submit(c, i, variant="usability"))
    assert c.get(BASE + "/report").json()["paired"]["screens"] == 0
    a = wait(c, submit(c, i))
    assert c.get(BASE + "/report").json()["paired"]["screens"] == 1
    feedback_a = f"{BASE}/jobs/{a['id']}/feedback"
    feedback_b = f"{BASE}/jobs/{b['id']}/feedback"
    mark = {"category": "설정", "revision": a["feedback_revision"]}
    first = c.post(feedback_a, json=mark).json()
    assert first["feedback_revision"] == 1
    assert c.post(feedback_a, json=mark).status_code == 409
    assert c.post(feedback_b, json={"category": "목록"}).is_success
    assert c.post(
        feedback_a, json={**mark, "revision": 1, "note": "메모 수정"}
    ).is_success
    assert c.get(BASE + "/report").json()["paired"]["overview"]["correct"] == 1


def test_delete_interrupts_inference_and_queue_is_bounded(library, monkeypatch):
    c, engine, i = library
    monkeypatch.setattr(ai_review, "_LIMIT", 2)
    started, stopped = Event(), Event()

    def infer(image, variant, focus, cancel, context):
        started.set()
        if cancel.wait(2):
            stopped.set()
        raise RuntimeError("종료")

    engine.analyze = infer
    first = submit(c, i)
    assert started.wait(1)
    second = submit(c, i, focus="두 번째")
    assert c.post(f"{BASE}/screens/{i}", json={"focus": "세 번째"}).status_code == 429
    assert c.post(f"/api/screens/{i}/delete", json={}).is_success
    assert stopped.wait(1)
    for item in (first, second):
        assert c.get(f"{BASE}/jobs/{item['id']}").status_code == 404


def test_interrupted_jobs_remain_canceled_on_restart(library):
    c, _engine, i = library
    done = wait(c, submit(c, i))
    ai_review.shutdown()
    with server.db() as conn:
        for status in ["running", "queued"]:
            conn.execute(
                """INSERT INTO ai_runs(screen,status,created,model,prompt_version,variant,focus)
                VALUES(?,?,?,'test-vl','1','overview','중단')""",
                (i, status, server.now()),
            )
    ai_review.init()
    jobs = c.get(f"{BASE}/screens/{i}").json()["jobs"]
    assert [j["status"] for j in jobs] == ["canceled", "canceled", "done"]
    assert jobs[-1] == done
    assert all(j["error"] for j in jobs[:2])


def test_activity_hides_sensitive_details_and_includes_latest_success(library):
    c, _engine, i = library
    done = wait(c, submit(c, i, focus="외부에 보이면 안 될 초점"))
    activity = c.get(BASE + "/activity").json()
    assert activity == {str(i): "done"}
    assert c.get("/api/library").json()["analysis"] == activity
    assert c.post(
        f"{BASE}/jobs/{done['id']}/feedback", json={"helpful": True, "note": "좋습니다"}
    ).is_success
    assert c.get(BASE + "/activity").json() == activity
    assert c.post(f"/api/screens/{i}/delete", json={}).is_success
    assert c.get(BASE + "/activity").json() == {}


def test_cache_follows_ocr_but_not_notes(library):
    c, _engine, i = library
    first = wait(c, submit(c, i))
    assert c.post(f"/api/screens/{i}", json={"notes": "수정"}).is_success
    assert submit(c, i)["id"] == first["id"]
    url = f"{BASE}/screens/{i}"
    assert c.get(url).json()["current_job_ids"] == [first["id"]]
    with server.db() as db:
        db.execute(
            "UPDATE screens SET report=json_set(report,'$.theme','다른 테마') WHERE id=?",
            (i,),
        )
    assert c.get(url).json()["current_job_ids"] == []
    second = wait(c, submit(c, i))
    assert second["id"] != first["id"]
    history = c.get(url).json()
    assert history["jobs"] == [second, first]
    assert history["current_job_ids"] == [second["id"]]


def test_history_preserves_old_results_without_offering_a_stale_cache(library):
    c, engine, i = library
    url = f"{BASE}/screens/{i}"
    old = wait(c, submit(c, i))
    engine.PROMPT_VERSION = "2"
    assert c.get(url).json()["current_job_ids"] == []
    new = wait(c, submit(c, i))
    history = c.get(url).json()
    assert history["jobs"] == [new, old]
    assert history["current_job_ids"] == [new["id"]]
    engine.status = lambda: {"model": "other-vl", "ready": True, "message": ""}
    assert c.get(url).json()["current_job_ids"] == []


def test_suggest_review_for_self_contradictory_answer_without_setting_feedback(library):
    c, engine, i = library
    payload = response("상세")
    payload["result"].update(purpose="설정", cue="설정 항목이 여러 줄로 표시됨")
    engine.analyze = lambda *args: payload
    j = wait(c, submit(c, i))
    assert j["review_candidate"] == "설정"
    assert j["result"]["category"] == "상세" and not j["feedback"]
    assert c.get(BASE + "/report").json()["overview"]["reviewed"] == 0
    history = c.get(f"{BASE}/screens/{i}").json()["jobs"][0]
    assert history == j


def test_model_scope_and_tool_taxonomy_round_trip(library):
    c, engine, i = library
    result = response("도구")
    result["result"].update(scope="조작 공간", cue="수치 아래 조작 버튼")
    engine.analyze = lambda *args: result
    job = wait(c, submit(c, i))
    assert "도구" in c.get("/api/library").json()["categories"]
    assert job["result"]["scope"] == "조작 공간"
    assert job["result"]["category"] == "도구"
    url = f"{BASE}/jobs/{job['id']}/feedback"
    assert c.post(url, json={"category": "도구", "helpful": True}).status_code == 200
    assert c.get(BASE + "/report").json()["overview"]["correct"] == 1


def test_recheck_separate_cache_and_history(library):
    c, engine, i = library
    seen = []

    def infer(image, variant, focus, cancel, context, *, verify=False):
        seen.append(verify)
        result = response()
        if verify:
            result["result"]["verification"] = {
                "initial_category": "설정",
                "finding": "유지",
                "elapsed_ms": 50,
                "input_tokens": 10,
                "output_tokens": 11,
            }
        return result

    engine.analyze = infer
    base = wait(c, submit(c, i))
    double = wait(c, submit(c, i, verify=True))
    assert double["verified"] and not base["verified"]
    assert double["result"]["verification"]["initial_category"] == "설정"
    assert double["id"] != base["id"] and seen == [False, True]
    assert submit(c, i, verify=True)["id"] == double["id"]
    assert submit(c, i)["id"] == base["id"]
    assert set(c.get(f"{BASE}/screens/{i}").json()["current_job_ids"]) == {
        double["id"],
        base["id"],
    }
    wait(c, submit(c, i, variant="usability"))
    assert c.get(f"{BASE}/report").json()["paired"]["screens"] == 0
    wait(c, submit(c, i, variant="usability", verify=True))
    assert c.get(f"{BASE}/report").json()["paired"]["screens"] == 1


def test_automatic_distinct_even_when_skipped(library):
    c, engine, i = library
    assert c.post(f"{BASE}/screens/{i}", json={"verify": "auto"}).status_code == 422
    engine.status = lambda: {"model": "local 4B", "ready": True, "message": ""}
    calls = []

    def infer(image, variant, focus, cancel, context, *, verify=False):
        calls.append(verify)
        data = response()
        if verify == "auto":
            data["result"]["triage"] = {
                "reasons": ["판단 보류"] if focus else [],
                "recheck_category": bool(focus),
                "repair_candidate": False,
            }
            if focus:
                data["result"]["verification"] = {
                    "initial_category": "설정",
                    "finding": "유지",
                    "elapsed_ms": 14,
                    "input_tokens": 111,
                    "output_tokens": 12,
                }
        return data

    engine.analyze = infer
    first = wait(c, submit(c, i))
    skipped = wait(c, submit(c, i, verify="auto"))
    normal = wait(c, submit(c, i, verify=True))
    assert skipped["automatic"] and not skipped["verified"]
    assert not first["automatic"] and not normal["automatic"]
    assert submit(c, i, verify="auto")["id"] == skipped["id"]
    assert len({first["id"], skipped["id"], normal["id"]}) == 3
    checked = wait(c, submit(c, i, verify="auto", focus="입력"))
    assert checked["automatic"] and checked["verified"]
    assert calls == [False, "auto", True, "auto"]
    assert set(c.get(f"{BASE}/screens/{i}").json()["current_job_ids"]) == {
        first["id"],
        skipped["id"],
        normal["id"],
        checked["id"],
    }
    assert c.post(f"{BASE}/screens/{i}", json={"verify": 1}).status_code == 422

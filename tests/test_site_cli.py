"""Drive the executable against a disposable API, without a Framepick library."""

import json
import os
import runpy
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

CLI = Path(__file__).resolve().parents[1] / "framepick"
ADDRESS = "http://localhost:3000"
PENDING = {"id": 41, "status": "queued", "stage": "검사 대기 중"}
ACTIVE = {"id": 41, "status": "running", "stage": "브라우저 준비 중"}
CANCELED = {"id": 41, "status": "canceled", "stage": "취소됨"}


def done(status=200, assertion=None):
    return {
        "id": 41,
        "url": ADDRESS,
        "device": "desktop",
        "status": "done",
        "elapsed_ms": 314,
        "title": "예시",
        "result": {
            "status": status,
            "assertion": assertion,
            "issues": [],
            "lighthouse": {"performance": 0, "accessibility": 82, "seo": None},
        },
    }


@pytest.fixture
def api(tmp_path):
    calls, replies = [], []
    polled = threading.Event()
    routes = {}

    class Handler(BaseHTTPRequestHandler):
        def reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            calls.append((self.command, self.path, body, self.headers))
            if (self.command, self.path) in routes:
                code, value = routes[self.command, self.path]
            else:
                code, value = (
                    replies.pop(0) if replies else (500, {"detail": "unexpected"})
                )
            data = json.dumps(value).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            if self.command == "GET" and self.path == "/api/sites/41":
                polled.set()

        do_GET = do_POST = reply

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(
            target=server.serve_forever, args=(0.02,), daemon=True
        )
        worker.start()
        port = str(server.server_port)
        kwargs = {
            "cwd": tmp_path,
            "text": True,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "env": {
                **os.environ,
                "FRAMEPICK_PORT": port,
                "HOME": str(tmp_path),
                "BROWSER": "false",
            },
        }

        def launch(*args):
            # A non-interactive shell starts background pytest with SIGINT
            # ignored. Model the foreground CLI in this test without changing
            # the actual CLI's signal policy or the parent test process.
            cmd = [sys.executable, CLI, *args]
            if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
                cmd = [
                    sys.executable,
                    "-c",
                    (
                        "import os, signal, sys; "
                        "signal.signal(signal.SIGINT, signal.SIG_DFL); "
                        "os.execv(sys.executable, sys.argv[1:])"
                    ),
                    *cmd,
                ]
            return subprocess.Popen(cmd, **kwargs)

        def run(*args):
            return subprocess.run(
                [sys.executable, CLI, *args], timeout=6, check=False, **kwargs
            )

        try:
            yield SimpleNamespace(
                calls=calls,
                replies=replies,
                routes=routes,
                run=run,
                launch=launch,
                port=port,
                polled=polled,
            )
        finally:
            server.shutdown()
            worker.join(timeout=2)


def test_check_mobile_quick_json_polls_until_done(api):
    result = done(assertion={"text": "주문 완료", "passed": True})
    result.update(device="mobile", full=False)
    result["result"]["lighthouse"] = None
    api.replies.extend([(202, PENDING), (200, ACTIVE), (200, result)])
    proc = api.run(
        "check",
        ADDRESS + "?part=private",
        "--mobile",
        "--quick",
        "--no-ai",
        "--allow-local",
        "--expect",
        "주문 완료",
        "--json",
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == result
    assert not proc.stderr
    assert [(c[0], c[1]) for c in api.calls] == [
        ("POST", "/api/sites"),
        ("GET", "/api/sites/41"),
        ("GET", "/api/sites/41"),
    ]
    assert json.loads(api.calls[0][2]) == {
        "url": ADDRESS + "?part=private",
        "device": "mobile",
        "full": False,
        "useAI": False,
        "allowLocal": True,
        "expectText": "주문 완료",
    }
    assert all(c[3]["X-Framepick"] == "local" for c in api.calls)


def test_already_done_summary_still_fetches_detail_and_reports_failed_text(api):
    result = done(assertion={"text": "환영", "passed": False})
    result["title"] = "테스트\x1b[31m"
    api.replies.extend([(202, {"id": 41, "status": "done"}), (200, result)])
    proc = api.run("check", "https://demo.invalid", "--expect", "환영")
    assert proc.returncode == 3
    assert "문구 불일치 환영" in proc.stdout
    assert "성능 0 · 접근성 82 · SEO —" in proc.stdout
    assert f"http://127.0.0.1:{api.port}/?page=web&run=41" in proc.stdout
    assert "\x1b" not in proc.stdout
    assert json.loads(api.calls[0][2]) == {
        "url": "https://demo.invalid",
        "device": "desktop",
        "full": True,
        "useAI": True,
        "allowLocal": False,
        "expectText": "환영",
    }


@pytest.mark.parametrize(
    "result,code",
    [
        (done(503), 1),
        ({"id": 41, "status": "failed", "error": "설치 필요"}, 1),
        (CANCELED, 130),
    ],
)
def test_terminal_status_never_gets_requeued(api, result, code):
    api.replies.extend([(202, PENDING), (200, result)])
    proc = api.run("check", ADDRESS, "--allow-local", "--json")
    assert proc.returncode == code
    assert json.loads(proc.stdout) == result
    assert len(api.calls) == 2


def test_ctrl_c_and_timeout_cancel_only_the_submitted_job(api):
    # The test driver can be descheduled between a poll and signalling the CLI.
    # A second GET must not consume the response reserved for POST /cancel.
    api.routes["GET", "/api/sites/41"] = (200, ACTIVE)
    api.routes["POST", "/api/sites/41/cancel"] = (200, CANCELED)
    for interrupted, expected in [(True, 130), (False, 124)]:
        api.polled.clear()
        api.replies.append((202, PENDING))
        with api.launch(
            "check",
            ADDRESS,
            "--allow-local",
            "--json",
            "--timeout",
            "15" if interrupted else "0.2",
        ) as process:
            try:
                assert api.polled.wait(4)
                if interrupted:
                    process.send_signal(signal.SIGINT)
                out, err = process.communicate(timeout=4)
            finally:
                if process.poll() is None:
                    process.kill()
        assert process.returncode == expected, err
        assert json.loads(out)["id"] == 41
        assert api.calls[-1][:2] == ("POST", "/api/sites/41/cancel")
        assert not api.replies


def test_reject_bad_arguments_before_sending_and_hide_validation_input(api):
    for opt, value in [
        ("--expect", "x" * 121),
        ("--timeout", "nan"),
        ("--timeout", "0"),
    ]:
        assert api.run("check", ADDRESS, opt, value).returncode == 2
    assert not api.calls
    api.replies.append((422, {"detail": [{"input": "private"}]}))
    proc = api.run("check", ADDRESS, "--json")
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["status"] == "failed"
    assert "private" not in proc.stdout + proc.stderr


def test_legacy_image_import_still_uses_board_and_multipart(api, tmp_path):
    (tmp_path / "page.png").write_bytes(b"image bytes")
    api.replies.extend(
        [
            (200, {"boards": [{"id": 2, "title": "등록"}]}),
            (200, {"id": 50, "duplicate": False}),
        ]
    )
    proc = api.run("--board", "등록", "page.png")
    assert proc.returncode == 0
    assert "?screen=50" in proc.stdout
    assert api.calls[0][:2] == ("GET", "/api/library")
    assert api.calls[1][:2] == ("POST", "/api/import")
    assert b'name="boardId"\r\n\r\n2' in api.calls[1][2]
    assert b"image bytes" in api.calls[1][2]


def test_summary_and_stage_output_preserve_the_report_link(api):
    report = done()
    report["result"].update(
        {
            "dom": {"headings": 3, "missingAlt": 1, "overflow": 12},
            "keyboard": {"checked": 6, "unmarked": 1},
            "category": "목록",
            "issues": [{"source": "DOM", "title": "가로 스크롤 발생", "count": 1}],
        }
    )
    api.replies.extend([(202, PENDING), (200, ACTIVE), (200, ACTIVE), (200, report)])
    proc = api.run("check", ADDRESS, "--allow-local")
    assert proc.returncode == 0
    assert proc.stderr.strip() == ACTIVE["stage"]
    assert "HTTP 200" in proc.stdout
    assert "Qwen 화면 유형 목록" in proc.stdout
    assert "가로 넘침 12px" in proc.stdout
    assert "Tab 이동 6회" in proc.stdout
    assert "[DOM] 가로 스크롤 발생" in proc.stdout
    assert f"http://127.0.0.1:{api.port}/?page=web&run=41" in proc.stdout


def test_missing_assertion_is_an_incomplete_report(api):
    api.replies.extend([(202, PENDING), (200, done())])
    proc = api.run("check", ADDRESS, "--allow-local", "--json", "--expect", "검사")
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["status"] == "failed"


@pytest.mark.parametrize(
    "status,category,verdict",
    [
        ("agree", "목록", "일치"),
        ("disagree", "상세", "불일치 · 검토 필요"),
        ("unavailable", None, "교차 확인 불가"),
    ],
)
def test_verify_ai_reports_both_candidates_without_changing_exit_code(
    api, status, category, verdict
):
    report = done()
    report["result"].update(
        category="목록", crossCheck={"category": category, "status": status}
    )
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--allow-local", "--verify-ai")
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert payload["verifyAI"] is True
    assert payload["useAI"] is True
    assert (
        f"Qwen 화면 유형 목록 · 교차 후보 {category or '미판정'} · {verdict}"
        in proc.stdout
    )


def test_verify_ai_preserves_original_json(api):
    report = done()
    report["result"].update(
        category="도구", crossCheck={"category": "편집", "status": "disagree"}
    )
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--allow-local", "--verify-ai", "--json")
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == report
    assert not proc.stderr


def test_verify_ai_conflicts_with_no_ai_before_request(api):
    proc = api.run("check", ADDRESS, "--verify-ai", "--no-ai")
    assert proc.returncode == 2
    assert "--verify-ai와 --no-ai는 함께 사용할 수 없습니다." in proc.stderr
    assert not api.calls


def test_open_targets_only_the_local_record(api, monkeypatch, capsys):
    api.replies.extend([(202, PENDING), (200, done())])
    opened = []
    monkeypatch.setenv("FRAMEPICK_PORT", api.port)
    monkeypatch.setattr("webbrowser.open", opened.append)
    check = runpy.run_path(str(CLI))["check_site"]
    assert check([ADDRESS + "?part=private", "--allow-local", "--open"]) == 0
    assert opened == [f"http://127.0.0.1:{api.port}/?page=web&run=41"]
    assert "private" not in capsys.readouterr().out


@pytest.mark.parametrize("conflict", ["--verify-ai", "--no-ai"])
def test_learned_only_rejects_conflicts_before_request(api, conflict):
    proc = api.run("check", ADDRESS, "--learned-only", conflict)
    assert proc.returncode == 2
    assert "--learned-only" in proc.stderr and conflict in proc.stderr
    assert not api.calls


def learned_report(mode):
    report = done()
    report["result"].update(
        category="상세" if mode == "primary" else "목록",
        learning={
            "mode": mode,
            "category": "상세",
            "qwen": None if mode == "primary" else "목록",
            "model": "sample",
            "ms": 30,
            "count": 123,
            "neighbors": [
                {"title": "여행지", "category": "상세", "similarity": 0.723},
                {"title": "관광\x1b안내", "category": "검색", "similarity": 0.71},
                {"title": "등산로", "category": "목록", "similarity": 0.601},
                {"title": "네 번째", "category": "기타", "similarity": 0.59},
            ],
        },
    )
    return report


@pytest.mark.parametrize("mode", ["primary", "assist", "hybrid"])
def test_learned_summary_shows_sorted_api_matches_and_mode(api, mode):
    report = learned_report(mode)
    api.replies.extend([(202, PENDING), (200, report)])
    flags = ["--learned-only"] if mode == "primary" else []
    proc = api.run("check", ADDRESS, "--allow-local", *flags)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert payload["useAI"] is True and "verifyAI" not in payload
    if mode == "primary":
        assert payload["learnedOnly"] is True
        assert "Qwen" not in proc.stdout
    else:
        assert "learnedOnly" not in payload
        assert "Qwen 분류 목록" in proc.stdout
    assert f"최종 화면 유형 {report['result']['category']}" in proc.stdout
    assert f"({mode})" in proc.stdout
    assert "학습 모델 분류 상세" in proc.stdout
    assert "분류 확률과 다릅니다" in proc.stdout
    assert "1. 여행지 · 상세 · 유사도 72.3%" in proc.stdout
    assert "2. 관광 안내 · 검색 · 유사도 71.0%" in proc.stdout
    assert "3. 등산로 · 목록 · 유사도 60.1%" in proc.stdout
    assert "네 번째" not in proc.stdout
    assert "\x1b" not in proc.stdout


def test_learned_only_json_preserves_original_matches(api):
    report = learned_report("primary")
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--allow-local", "--learned-only", "--json")
    assert proc.returncode == 0
    assert not proc.stderr
    assert json.loads(proc.stdout) == report


def test_hybrid_keeps_cross_check_and_handles_no_references(api):
    report = learned_report("hybrid")
    report["result"]["crossCheck"] = {"status": "disagree", "category": "상세"}
    report["result"]["learning"]["neighbors"] = []
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--allow-local", "--verify-ai")
    assert proc.returncode == 0
    assert "최종 화면 유형 목록 · 교차 후보 상세 · 불일치 · 검토 필요" in proc.stdout
    assert "비교할 유사 화면이 없습니다." in proc.stdout


@pytest.mark.parametrize("conflict", ["--verify-ai", "--no-ai"])
def test_multi_excludes_other_modes(api, conflict):
    proc = api.run("check", ADDRESS, "--multi-label", conflict)
    assert proc.returncode == 2 and "--multi-label" in proc.stderr and not api.calls


@pytest.mark.parametrize("extras", [[], ["설정", "도구"]])
def test_multi_request_and_output(api, extras):
    report = learned_report("primary")
    report["multiLabel"] = True
    report["result"]["categories"] = [report["result"]["category"], *extras]
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--multi-label", "--learned-only")
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert payload["multiLabel"] and payload["learnedOnly"] and payload["useAI"]
    assert "부가 유형 " + (" · ".join(extras) or "없음") in proc.stdout


@pytest.mark.parametrize("conflict", ["--verify-ai", "--no-ai"])
@pytest.mark.parametrize(
    "option",
    [
        "--siglip",
        "--semantic",
        "--focus",
        "--regions",
        "--intent",
        "--objects",
        "--interactions",
    ],
)
def test_siglip_excludes_other_modes(api, conflict, option):
    proc = api.run("check", ADDRESS, option, conflict)
    assert proc.returncode == 2 and option in proc.stderr and not api.calls


@pytest.mark.parametrize("standalone", [True, False])
def test_siglip_implies_multi_and_preserves_model(api, standalone):
    report = learned_report("primary" if standalone else "hybrid")
    report.update(multiLabel=True, siglip=True)
    result = report["result"]
    result["categories"] = [result["category"], "도구"]
    result["learning"].update(
        model="SigLIP · Web Ridge", multiId="web", siglipId="sig-v1"
    )
    api.replies.extend([(202, PENDING), (200, report)])
    flags = ["--learned-only"] if standalone else ["--multi-label", "--json"]
    proc = api.run("check", ADDRESS, "--siglip", *flags)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert payload["siglip"] is True and payload["multiLabel"] is True
    assert "semantic" not in payload
    assert payload["useAI"] and "verifyAI" not in payload
    assert payload.get("learnedOnly", False) == standalone
    if standalone:
        assert "부가 유형 도구" in proc.stdout and "SigLIP" in proc.stdout
    else:
        assert json.loads(proc.stdout) == report


@pytest.mark.parametrize("standalone", [True, False])
def test_semantic_implies_siglip_and_multi(api, standalone):
    report = learned_report("primary" if standalone else "hybrid")
    report.update(multiLabel=True, siglip=True, semantic=True)
    result = report["result"]
    result["categories"] = [result["category"], "도구"]
    result["learning"].update(
        model="SigLIP · Image + Text",
        multiId="web",
        siglipId="sig-v1",
        semantic={
            "prompts": 60,
            "weight": 0.3,
            "textId": "text-v1",
            "matches": [
                {"category": "대시보드", "similarity": 0.253086},
                {"category": "설정", "similarity": 0.212},
                {"category": "편집\x1b", "similarity": -0.1},
            ],
        },
    )
    api.replies.extend([(202, PENDING), (200, report)])
    flags = ["--learned-only"] if standalone else ["--siglip", "--json"]
    proc = api.run("check", ADDRESS, "--semantic", *flags)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert payload["semantic"] and payload["siglip"] and payload["multiLabel"]
    assert "focus" not in payload
    assert payload["useAI"] and "verifyAI" not in payload
    assert payload.get("learnedOnly", False) == standalone
    if standalone:
        assert (
            "이미지·텍스트 비교 · 설명 60개 · 유형별 평균 코사인 유사도" in proc.stdout
        )
        assert "대시보드 0.2531 · 설정 0.2120 · 편집  -0.1000" in proc.stdout
        assert "분류 확률" in proc.stdout and "\x1b" not in proc.stdout
    else:
        assert json.loads(proc.stdout) == report


@pytest.mark.parametrize(
    "info", [None, {}, {"matches": [None, {"category": "기타", "similarity": 1.7}]}]
)
def test_semantic_unavailable_preserves_fallback(api, info):
    report = learned_report("primary")
    report.update(multiLabel=True, siglip=True, semantic=True)
    if info is None:
        report["result"].pop("learning")
    else:
        report["result"]["learning"]["semantic"] = info
    report["result"]["warning"] = "기본 모델로 분류했습니다."
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--semantic")
    assert proc.returncode == 0, proc.stderr
    assert "이미지·텍스트 비교 결과가 없습니다." in proc.stdout
    assert "기본 모델로 분류했습니다." in proc.stdout


@pytest.mark.parametrize("modal", [True, False, None])
@pytest.mark.parametrize("standalone", [True, False])
def test_focus_implies_semantic_and_multi(api, modal, standalone):
    report = learned_report("primary" if standalone else "hybrid")
    report.update(multiLabel=True, siglip=True, semantic=True, focus=True)
    if modal is not None:
        report["result"]["learning"]["focus"] = {
            "modal": modal,
            "foreground": "설정" if modal else None,
            "background": "목록" if modal else None,
            "reason": "근거\x1b",
            "modelId": "focus-v1",
            "hardPairs": 3142,
            "secondary": [
                {"category": "도구", "score": 0.245, "threshold": 0.18},
                None,
            ],
        }
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run(
        "check", ADDRESS, "--focus", *(["--learned-only"] if standalone else ["--json"])
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert all(
        payload[k] for k in ("useAI", "focus", "semantic", "siglip", "multiLabel")
    )
    assert payload.get("learnedOnly", False) == standalone
    if not standalone:
        assert json.loads(proc.stdout) == report
    elif modal is None:
        assert "모달 분리·대조 학습 결과가 없습니다." in proc.stdout
    else:
        assert (
            "활성 모달 설정 · 배경 목록" if modal else "활성 모달 없음"
        ) in proc.stdout
        assert "도구 0.2450 · 기준 0.1800" in proc.stdout
        assert "3,142개" in proc.stdout and "focus-v1" in proc.stdout
        assert "\x1b" not in proc.stdout
    assert "regions" not in payload


@pytest.mark.parametrize("review", [True, False, None])
@pytest.mark.parametrize("standalone", [True, False])
def test_regions_implies_focus(api, review, standalone):
    report = learned_report("primary" if standalone else "hybrid")
    report.update(multiLabel=True, siglip=True, semantic=True, focus=True, regions=True)
    if review is not None:
        report["result"]["learning"]["regions"] = {
            "modelId": "regions-v1",
            "frames": 2,
            "shadows": 1,
            "activeCount": 12,
            "uncertainty": 0.874 if review else 0,
            "review": review,
            "items": [
                {
                    "kind": "main",
                    "box": [0, 0, 1, 1],
                    "source": "document",
                    "category": "설정\x1b",
                    "primary": True,
                },
                {
                    "kind": "frame",
                    "box": [0, 0, 0.5, 0.5],
                    "source": "iframe",
                    "category": None,
                    "primary": False,
                },
                None,
            ],
        }
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run(
        "check",
        ADDRESS,
        "--regions",
        *(["--learned-only"] if standalone else ["--json"]),
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert all(
        payload[k]
        for k in ("useAI", "regions", "focus", "semantic", "siglip", "multiLabel")
    )
    assert payload.get("learnedOnly", False) == standalone
    if not standalone:
        assert json.loads(proc.stdout) == report
    elif review is None:
        assert "영역별 분석 결과가 없습니다." in proc.stdout
    else:
        assert "주 영역 · main (document) · 설정" in proc.stdout
        assert "frame (iframe) · 미판정" in proc.stdout
        assert "iframe 2개 · Shadow DOM 1개" in proc.stdout
        assert "12장" in proc.stdout and "regions-v1" in proc.stdout
        assert ("검토 추천" in proc.stdout) == review
        assert ("0.8740" if review else "0.0000") in proc.stdout
        assert "\x1b" not in proc.stdout
    assert "intent" not in payload


@pytest.mark.parametrize(
    "purpose,name",
    [
        ("acknowledge", "안내 확인"),
        ("consent", "동의·거부"),
        ("preferences", "세부 설정"),
        ("authentication", "로그인·인증"),
        ("input", "정보 입력"),
        ("navigation", "경로 선택"),
        ("other", "기타"),
        ("unknown", "미판정"),
        (None, "해당 없음"),
        ("missing", None),
    ],
)
def test_intent_implies_regions(api, purpose, name):
    report = learned_report("primary")
    report.update(
        multiLabel=True,
        siglip=True,
        semantic=True,
        focus=True,
        regions=True,
        intent=True,
    )
    if name is not None:
        report["result"]["learning"]["intent"] = {
            "modelId": "test-intent\x1b",
            "modal": bool(purpose),
            "purpose": purpose,
            "confidence": 0.6281 if purpose else None,
            "trainingCount": 4100,
            "modalCount": 82,
            "reviewedCount": 45,
        }
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run("check", ADDRESS, "--intent", "--learned-only")
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert all(
        payload[k]
        for k in (
            "useAI",
            "intent",
            "regions",
            "focus",
            "semantic",
            "siglip",
            "multiLabel",
            "learnedOnly",
        )
    )
    if name is None:
        assert "모달 목적·부가 유형 개선 결과가 없습니다." in proc.stdout
    else:
        assert "모달 목적 " + name in proc.stdout
        assert "행동 목적 예시 82장" in proc.stdout
        assert "test-intent" in proc.stdout and "\x1b" not in proc.stdout
        assert (
            "4,100장" in proc.stdout and "82장" in proc.stdout and "45장" in proc.stdout
        )
        assert ("0.6281" in proc.stdout) == (purpose not in (None, "unknown"))
    assert "objects" not in payload


@pytest.mark.parametrize("compared", [True, False, None])
@pytest.mark.parametrize("json_only", [True, False])
def test_objects_implies_intent(api, compared, json_only):
    report = learned_report("hybrid" if json_only else "primary")
    flags = (
        "objects",
        "intent",
        "regions",
        "focus",
        "semantic",
        "siglip",
        "multiLabel",
    )
    report.update(dict.fromkeys(flags, True))
    if compared is not None:
        report["result"]["learning"]["objects"] = {
            "modelId": "objects-test\x1b",
            "trainingCount": 3411,
            "positiveCount": 902,
            "detectorCount": 12003,
            "items": [
                {"role": "button", "box": [0.3, 0.1, 0.5, 0.5], "score": 0.76123},
                None,
                {"role": "card", "score": 5},
            ],
            "transition": {
                "available": compared,
                "compared": compared,
                "reason": "matched" if compared else "already_modal",
                "before": "목록\x1b" if compared else None,
                "after": "설정" if compared else None,
                "ms": 27,
                "gapMs": 431,
                "changed": 0.492,
            },
        }
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run(
        "check", ADDRESS, "--objects", "--json" if json_only else "--learned-only"
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert all(payload[k] for k in ("useAI", *flags))
    assert payload.get("learnedOnly", False) != json_only
    assert "interactions" not in payload
    if json_only:
        assert json.loads(proc.stdout) == report
    elif compared is None:
        assert "UI 객체·모달 전후 비교 결과가 없습니다." in proc.stdout
    else:
        assert all(
            x in proc.stdout
            for x in ("objects-test", "902개", "12,003개", "27ms", "버튼 · 점수 0.7612")
        )
        assert "\x1b" not in proc.stdout and "카드 · 점수" not in proc.stdout
        assert ("이전 배경 · 목록" if compared else "첫 화면부터 모달") in proc.stdout
        assert ("캡처 간격 431ms" in proc.stdout) == compared
        assert ("바뀐 픽셀 49.2%" in proc.stdout) == compared


@pytest.mark.parametrize("applied", [True, False, None])
@pytest.mark.parametrize("json_only", [True, False])
def test_interactions_implies_objects(api, applied, json_only):
    report = learned_report("hybrid" if json_only else "primary")
    flags = (
        "interactions",
        "objects",
        "intent",
        "regions",
        "focus",
        "semantic",
        "siglip",
        "multiLabel",
    )
    report.update(dict.fromkeys(flags, True))
    if applied is not None:
        report["result"]["learning"]["interactions"] = {
            "modelId": "interaction-v1\x1b",
            "mode": "offline-observe",
            "trainingCount": 4621,
            "personalCount": 7,
            "personalSuggestions": [
                {"category": "설정\x1b", "score": 0.812},
                None,
                {"category": "비표시", "score": 8},
            ]
            if applied
            else [],
            "screens": 3134,
            "applied": applied,
            "ms": 724,
            "reviewCandidates": ["도구\x1b", "설정", None, 12],
            "settings": {"score": 0.27, "threshold": 0.285, "candidate": False},
            "relations": {
                "description": "목록 조건 조정",
                "changed": True,
                "previous": "랜딩",
                "final": "목록",
                "nearResults": 2,
                "responseEvents": 3,
                "resultChanges": 1,
                "skippedQwen": applied,
                "retainedReview": not applied,
            },
            "fieldGroups": {
                "choices": {"groups": 1, "options": 3},
                "choiceAnalysis": {"groups": 1, "options": 3},
                "purpose": {
                    "description": "검색어 입력",
                    "previous": 0.31,
                    "observation": {"links": -1, "results": 2, "removed": True},
                },
            },
            "items": [
                {
                    "event": "focus",
                    "role": "input",
                    "origin": "page",
                    "scope": "form",
                    "delta": {"changed": True, "focus": 1, "style": True},
                    "task": "조건 검색\x1b",
                    "operation": "TYPE",
                    "next": "목록\x1b",
                    "score": 0.65,
                },
                {
                    "event": "details",
                    "role": "button",
                    "origin": "replica",
                    "scope": "main",
                    "delta": {"expanded": 1, "changed": True, "revealed": 2},
                    "task": None,
                    "score": None,
                },
                {
                    "event": "hover",
                    "role": "button",
                    "origin": "page",
                    "scope": "nav",
                    "delta": {"changed": False},
                    "task": "부적절한 점수",
                    "score": 1.2,
                },
                {"event": ["focus"]},
                None,
            ]
            if applied
            else [],
        }
    api.replies.extend([(202, PENDING), (200, report)])
    proc = api.run(
        "check", ADDRESS, "--interactions", "--json" if json_only else "--learned-only"
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(api.calls[0][2])
    assert all(payload[k] for k in ("useAI", *flags))
    assert payload.get("learnedOnly", False) != json_only
    if json_only:
        assert json.loads(proc.stdout) == report
    elif applied is None:
        assert "상호작용 분석 결과가 없습니다." in proc.stdout
    else:
        assert all(
            x in proc.stdout
            for x in (
                "interaction-v1",
                "단일 선택 항목 1개 · 선택지 3개",
                "한 조건으로 계산했습니다.",
                "영역과 조작으로 추정한 작업 · 목록 조건 조정",
                "대표 유형 조정 · 랜딩 → 목록",
                "결과 영역 주변의 조작 요소 2",
                "Qwen 호출을 생략했습니다."
                if applied
                else "Qwen으로 다시 확인했습니다.",
                "학습한 행동 4,621건",
                "3,134장",
                "724ms",
                "미확정",
                "도구",
            )
        )
        assert "\x1b" not in proc.stdout and "부적절한 점수" not in proc.stdout
        assert (
            "설정 판정을 보류" in proc.stdout
            and "별도 설정 후보에서 제외" not in proc.stdout
        )
        assert (
            "링크 1개가 사라짐" in proc.stdout
            and "목록·본문 요소 2개가 나타남" in proc.stdout
        )
        assert "비표시" not in proc.stdout
        assert ("내 시연 기반 추천" in proc.stdout) == applied
        if applied:
            assert all(
                x in proc.stdout
                for x in (
                    "Playwright 탐색 3건",
                    "내 시연 기반 추천 (7건) · 자동 반영 안 함 · 설정 0.812",
                    "복사본",
                    "연결을 끊은 원본",
                    "포커스 획득",
                    "스타일 변경",
                    "관찰된 변화 없음",
                    "2개 나타남",
                    "조건 검색 0.650",
                    "예상 조작 · 입력",
                    "예상 다음 화면 · 목록",
                    "작업 미판정",
                    "분류기 · 적용",
                )
            )
        else:
            assert (
                "Playwright 탐색 0건" in proc.stdout
                and "분류기 · 미적용" in proc.stdout
            )

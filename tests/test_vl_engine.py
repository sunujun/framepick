"""Model I/O contracts. Runs without downloading a model or opening a network port."""

import base64
import io
import json
import threading

import pytest
from PIL import Image

import vl_engine as vl


def png(size=(360, 620)):
    out = io.BytesIO()
    Image.new("RGB", size, "navy").save(out, "PNG")
    return out.getvalue()


def test_real_image_payload_and_bounded_ocr():
    def row(text):
        return {
            "text": text,
            "confidence": 0.92,
            "x": 0.15,
            "y": 0.21,
            "h": 0.15,
            "w": 0.15,
        }

    ctx = {
        "theme": "다크",
        "regions": [
            row(s)
            for s in [
                "추가",
                "로그인",
                "취소",
                "취소",
                "test@example.invalid",
                "010-0000-1111",
            ]
        ],
        "notes": "개인 메모",
    }
    req = vl._body(png(), "overview", "메뉴를 확인", ctx)
    text = json.dumps(req, ensure_ascii=False)
    assert "개인 메모" not in text and "test@example.invalid" not in text
    assert "010-0000-1111" not in text
    data = req["messages"][0]["content"]
    assert data[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "다크" in data[1]["text"]
    assert data[1]["text"] != vl.prompt("usability", "메뉴를 확인")
    keys = req["response_format"]["json_schema"]["schema"]["$defs"]["Finding"][
        "properties"
    ]["evidence"]["enum"]
    assert keys == ["추가", "로그인"]


def test_long_scroll_capture_uses_sequential_strips():
    data = vl._body(png((390, 8600)), "usability", "")
    picture, guide = data["messages"][0]["content"]
    pixels = base64.b64decode(picture["image_url"]["url"].split(",")[1])
    with Image.open(io.BytesIO(pixels)) as src:
        assert 0.4 < src.width / src.height < 2.5
        assert max(src.size) <= 2400
    assert "왼쪽부터" in guide["text"]


@pytest.mark.parametrize(
    "reply",
    [
        {},
        {"choices": [{"finish_reason": "length"}]},
        {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]},
    ],
)
def test_no_partial_model_outputs(reply):
    with pytest.raises(RuntimeError, match="완성"):
        vl._parse(reply, 20)


def test_disabled_engine_and_cancellation_do_not_read_images(monkeypatch):
    monkeypatch.setenv("FRAMEPICK_AI", "off")
    assert not vl.status()["ready"]
    cancel = threading.Event()
    with pytest.raises(RuntimeError, match="꺼져"):
        vl.analyze(b"", "overview", "", cancel)
    cancel.set()
    with pytest.raises(RuntimeError, match="취소"):
        vl.analyze(b"", "overview", "", cancel)


def test_unix_socket_only(monkeypatch):
    sockets = []

    class Stub:
        def __init__(self, family, kind):
            sockets.append((family, kind))

        def settimeout(self, seconds):
            pass

        def connect(self, location):
            sockets.append(location)

    monkeypatch.setattr(vl.socket, "socket", Stub)
    vl._Connection("/tmp/qa-private.sock", 1).connect()
    assert sockets == [
        (vl.socket.AF_UNIX, vl.socket.SOCK_STREAM),
        "/tmp/qa-private.sock",
    ]


def test_compact_generation_preserves_full_review_and_original_ocr():
    labels = ["초안 1", "메시지 보내기"]
    ctx = {
        "regions": [
            {
                "text": label,
                "confidence": 0.91,
                "x": 0.2,
                "y": 0.2 + i * 0.3,
                "w": 0.15,
                "h": 0.04,
            }
            for i, label in enumerate(labels)
        ]
    }
    for mode in ("overview", "usability"):
        request = vl._body(png(), mode, "", ctx)
        assert "logit_bias" in request and all(
            b < 0 for b in request["logit_bias"].values()
        )
        schema = request["response_format"]["json_schema"]["schema"]
        assert schema["properties"]["findings"]["minItems"] == 1
        assert schema["properties"]["findings"]["maxItems"] == 1
        assert schema["$defs"]["Design"]["properties"]["sections"]["minItems"] == 2
        assert schema["$defs"]["Finding"]["properties"]["evidence"]["enum"] == labels
        assert "한 줄" in request["messages"][0]["content"][1]["text"]

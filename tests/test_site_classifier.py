"""The website classifier consumes only bounded observations, never links or stored answers."""

import base64
import io
import json
import threading

import pytest
from PIL import Image

import site_classifier as classifier


def raw(size=(1280, 800)):
    buff = io.BytesIO()
    Image.new("RGB", size, "white").save(buff, "PNG")
    return buff.getvalue()


def test_all_intents_are_exhaustive():
    assert len(classifier.ACTIONS) == len(classifier.engine.CATEGORIES)
    assert set(classifier.ACTIONS.values()) == set(classifier.engine.CATEGORIES)


@pytest.mark.parametrize("size", [(1280, 800), (390, 844)])
def test_image_is_bounded_and_preserves_aspect(size):
    pic = raw(size)
    payload = classifier._body(
        pic,
        {
            "layout": ["link Docs", "link Docs"],
            "title": "Example",
            "actions": ["below-fold"],
            "url": "private-location",
            "primary": "gold-marker",
        },
    )
    assert not payload["cache_prompt"]
    image, word = payload["messages"][0]["content"]
    assert word["text"].count("link Docs") == 1
    assert all(
        x not in word["text"] for x in ("below-fold", "private-location", "gold-marker")
    )
    with Image.open(
        io.BytesIO(base64.b64decode(image["image_url"]["url"].split(",")[1]))
    ) as thumb:
        assert thumb.width <= 864 and thumb.height <= 1024
        assert abs(thumb.width / thumb.height - size[0] / size[1]) < 0.01
        if size[0] < 864:
            assert thumb.size == size


def test_layout_avoids_reintroducing_hidden_content():
    context = json.loads(
        classifier._context(
            {"title": "top", "layout": [], "heading": ["hidden"], "actions": ["secret"]}
        )
    )
    assert context == {"title": "top"}
    bounded = json.loads(
        classifier._context({"layout": [str(i) + "x" * 500 for i in range(500)]})
    )
    assert len(bounded["visible"]) <= 14
    assert all(len(x) <= 62 for x in bounded["visible"])


def test_local_classification_does_not_persist_model_text(monkeypatch):
    c = classifier
    monkeypatch.setattr(c, "available", lambda: True)
    monkeypatch.setattr(c.engine, "_launch", lambda _: "test")
    monkeypatch.setattr(c.engine, "_release", lambda: None)

    def fake(_socket, _body, _stop):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "task": "private",
                                "intent": next(
                                    k for k, v in c.ACTIONS.items() if v == "목록"
                                ),
                            }
                        )
                    }
                }
            ],
            "timings": {"cache_n": 0},
        }

    monkeypatch.setattr(c.engine, "_request", fake)
    assert c.classify(raw(), {}, threading.Event()) == ("목록", {"cache_n": 0})
    stop = threading.Event()
    stop.set()
    with pytest.raises(RuntimeError, match="취소"):
        c.classify(raw(), {}, stop)
    assert not c.engine._serial.locked()


def test_same_visible_evidence_same_request_even_when_location_changes():
    pic = raw()
    visible = {"layout": ["in view: h1=1, link=5", "h1 Documentation"]}
    first = classifier._body(
        pic,
        {**visible, "url": "https://a.example", "actions": ["x"], "primary": "상세"},
    )
    second = classifier._body(
        pic,
        {**visible, "url": "https://b.example", "actions": ["y"], "primary": "목록"},
    )
    assert first == second
    schema = first["response_format"]["json_schema"]["schema"]
    assert set(schema["properties"]["intent"]["enum"]) == set(classifier.ACTIONS)
    assert first["temperature"] == 0
    assert first["cache_prompt"] is False


def test_unrecognized_model_output_releases_shared_engine(monkeypatch):
    c = classifier
    released = []
    monkeypatch.setattr(c, "available", lambda: True)
    monkeypatch.setattr(c.engine, "_launch", lambda _: "test")
    monkeypatch.setattr(c.engine, "_release", lambda: released.append(True))
    monkeypatch.setattr(
        c.engine,
        "_request",
        lambda *_: {"choices": [{"message": {"content": '{"intent":"unknown"}'}}]},
    )
    with pytest.raises((ValueError, KeyError)):
        c.classify(raw(), {}, threading.Event())
    assert released == [True]
    assert not c.engine._serial.locked()

import hashlib
import json
import socket
import urllib.error

from scripts import zeref_messages


class Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.payload[:limit]


def test_http_error_records_status_without_response_body(monkeypatch):
    def fail(*args, **kwargs):
        raise urllib.error.HTTPError(
            zeref_messages.GROWING_DOOR, 503, "private response text",
            hdrs=None, fp=None,
        )

    monkeypatch.setattr(zeref_messages.urllib.request, "urlopen", fail)
    result = zeref_messages.ask("message", "hello", "seed")

    assert result["status"] == "UNAVAILABLE"
    assert result["error"] == "HTTPError"
    assert result["error_class"] == "http_error"
    assert result["http_status"] == 503
    assert result["text"] is None
    assert "private response text" not in json.dumps(result)


def test_timeout_is_classified_without_exception_details(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.timeout("private timeout detail")

    monkeypatch.setattr(zeref_messages.urllib.request, "urlopen", fail)
    result = zeref_messages.ask("thought", "hello", "seed")

    assert result["status"] == "UNAVAILABLE"
    assert result["error_class"] == "timeout"
    assert result["text"] is None
    assert "private timeout detail" not in json.dumps(result)


def test_connection_failure_is_classified_without_exception_details(monkeypatch):
    def fail(*args, **kwargs):
        raise urllib.error.URLError("private resolver detail")

    monkeypatch.setattr(zeref_messages.urllib.request, "urlopen", fail)
    result = zeref_messages.ask("wish", "hello", "seed")

    assert result["status"] == "UNAVAILABLE"
    assert result["error_class"] == "connection_error"
    assert result["text"] is None
    assert "private resolver detail" not in json.dumps(result)


def test_verified_growing_reply_is_recorded_with_hash(monkeypatch):
    reply = "A small new idea for the world."
    payload = {
        "is_public_pin": False,
        "tag": "zeref-growing-123",
        "reply": reply,
        "step": 50864,
        "checkpoint_sha256": "a" * 64,
    }
    monkeypatch.setattr(
        zeref_messages.urllib.request, "urlopen",
        lambda *args, **kwargs: Response(payload),
    )
    result = zeref_messages.ask("message", "hello", "seed")

    assert result["status"] == "RECORDED"
    assert result["text"] == reply
    assert result["sha256"] == hashlib.sha256(reply.encode()).hexdigest()
    assert result["tag"] == "zeref-growing-123"
    assert result["step"] == 50864

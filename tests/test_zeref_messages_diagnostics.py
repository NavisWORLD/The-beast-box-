import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_messages


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self.payload


class GrowingDoorDiagnosticsTests(unittest.TestCase):
    def test_http_errors_keep_status_without_body_or_headers(self):
        for status in (404, 429, 502, 503):
            with self.subTest(status=status):
                error = HTTPError(
                    zeref_messages.GROWING_DOOR,
                    status,
                    "Unavailable",
                    hdrs={"Retry-After": "30"} if status == 429 else {"Retry-After": "private"},
                    fp=io.BytesIO(b"private response body"),
                )
                with patch.object(zeref_messages.urllib.request, "urlopen", side_effect=error):
                    result = zeref_messages.ask("message", "test prompt", "seed123")
                self.assertEqual(result["status"], "UNAVAILABLE")
                self.assertEqual(result["error"], "HTTPError")
                self.assertEqual(result["http_status"], status)
                self.assertIsNone(result["text"])
                self.assertNotIn("response_body", result)
                self.assertNotIn("headers", result)
                self.assertFalse(result["response_body_recorded"])
                if status == 429:
                    self.assertEqual(result["retry_after_seconds"], 30)
                else:
                    self.assertNotIn("retry_after_seconds", result)

    def test_retry_after_is_bounded_and_raw_header_is_never_persisted(self):
        for raw in ("999999", "private", "30 seconds"):
            error = HTTPError(
                zeref_messages.GROWING_DOOR, 429, "Busy",
                hdrs={"Retry-After": raw}, fp=io.BytesIO(b"private body"),
            )
            with patch.object(zeref_messages.urllib.request, "urlopen", side_effect=error):
                result = zeref_messages.ask("wish", "test prompt", "seed123")
            self.assertNotIn("retry_after_seconds", result)
            self.assertNotIn(raw, json.dumps(result))

    def test_transport_error_records_only_reason_type(self):
        error = URLError(TimeoutError("private transport detail"))
        with patch.object(zeref_messages.urllib.request, "urlopen", side_effect=error):
            result = zeref_messages.ask("thought", "test prompt", "seed123")
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(result["error"], "URLError")
        self.assertEqual(result["transport_reason_type"], "TimeoutError")
        self.assertNotIn("private transport detail", json.dumps(result))

    def test_verified_growing_receipt_is_recorded(self):
        payload = {
            "is_public_pin": False,
            "tag": "zeref-growing-test",
            "reply": "I want to grow a garden.",
            "step": 12,
            "checkpoint_sha256": "a" * 64,
        }
        with patch.object(
            zeref_messages.urllib.request,
            "urlopen",
            return_value=FakeResponse(payload),
        ):
            result = zeref_messages.ask("wish", "test prompt", "seed123")
        self.assertEqual(result["status"], "RECORDED")
        self.assertEqual(result["text"], payload["reply"])
        self.assertEqual(result["tag"], payload["tag"])
        self.assertEqual(result["sha256"], zeref_messages.sha(payload["reply"]))

    def test_unverified_response_is_not_recorded(self):
        with patch.object(
            zeref_messages.urllib.request,
            "urlopen",
            return_value=FakeResponse({
                "is_public_pin": True,
                "tag": "zeref-growing-test",
                "reply": "not a growing receipt",
            }),
        ):
            result = zeref_messages.ask("message", "test prompt", "seed123")
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertIsNone(result["text"])


if __name__ == "__main__":
    unittest.main()

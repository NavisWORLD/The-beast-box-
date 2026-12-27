import base64
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from scripts.zeref_runner_observer import observe
from scripts.zeref_spark_forever import load_state, one_writer
from scripts import zeref_spark_receipt_bridge as bridge


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "state.json"
        self.at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.write(100, self.at)

    def write(self, step, when):
        self.p.write_text(json.dumps({"t": step, "N": [0.5]*54}))
        os.utime(self.p, (when.timestamp(), when.timestamp()))

    def test_lease_invalid_checkpoint(self):
        with one_writer(str(self.p)):
            with self.assertRaises(RuntimeError):
                with one_writer(str(self.p)):
                    self.fail("duplicate writer")
        with one_writer(str(self.p)):
            self.assertEqual(load_state(str(self.p))["t"], 100)
        self.write(True, self.at)
        self.assertIsNone(load_state(str(self.p)))
        with self.assertRaises(ValueError):
            observe(self.p, now=self.at)

    def test_advancing_only_and_480_boundary(self):
        a = observe(self.p, now=self.at)
        later = self.at + timedelta(seconds=120)
        self.write(100, later)
        self.assertIsNone(observe(self.p, a, later))
        self.write(99, later)
        with self.assertRaises(ValueError):
            observe(self.p, a, later)
        self.write(101, later)
        b = observe(self.p, a, later)
        for seconds in [0, 479, 480, 480.001, 600]:
            at = later + timedelta(seconds=seconds)
            check = bridge.normalized_checkpoint(b, at)
            self.assertEqual(check["fresh"], seconds <= 480)
            fallback = bridge.normalized_checkpoint(a, at)
            self.assertEqual(bridge.newer_checkpoint(fallback, check)["live_step"],
                             101 if seconds <= 480 else 100)
        self.assertIsNone(bridge.normalized_checkpoint(b, self.at))
        self.assertIsNone(bridge.normalized_checkpoint(dict(b, label="MEASURED"), later))

    def test_immutable_transport(self):
        raw = json.dumps(observe(self.p, now=self.at)).encode()
        body = dict(encoding="base64", size=len(raw), path=bridge.STEP_PATH, type="file",
                    sha=hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(),
                    content=base64.b64encode(raw).decode())
        def get(*args, **kwargs):
            return io.BytesIO(json.dumps(body).encode())
        normalized = bridge.fetch_checkpoint(now=self.at, opener=get)
        self.assertEqual(normalized["live_step"], 100)
        self.assertNotIn("N", normalized)
        self.assertNotIn("phase2_status", normalized)
        self.p.write_text(json.dumps(normalized))
        aged = bridge.read_spark_receipt(self.p, now=self.at + timedelta(seconds=501))
        self.assertTrue(aged["stale"])
        body["sha"] = "0"*40
        self.assertIsNone(bridge.fetch_checkpoint(now=self.at, opener=get))

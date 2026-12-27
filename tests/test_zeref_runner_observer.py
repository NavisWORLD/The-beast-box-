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
from scripts.zeref_spark_forever import load_state, one_writer, checkpoint_payload
from scripts import zeref_spark_receipt_bridge as bridge


class Runner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "state.json"
        self.at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.write(100, self.at)

    def write(self, step, when):
        self.p.write_text(json.dumps(checkpoint_payload(step, [0.5]*54, now=when)))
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
        os.utime(self.p, (later.timestamp(), later.timestamp()))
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
        def get(req, **kwargs):
            if "/git/ref/" in req.full_url:
                return io.BytesIO(json.dumps({"object":{"type":"commit","sha":"a"*40}}).encode())
            self.assertTrue(req.full_url.endswith("?ref=" + "a"*40))
            return io.BytesIO(json.dumps(body).encode())
        normalized = bridge.fetch_checkpoint(now=self.at, opener=get)
        self.assertEqual(normalized["live_step"], 100)
        self.assertEqual(normalized["transport"]["source_commit"], "a"*40)
        self.assertNotIn("N", normalized)
        self.assertNotIn("phase2_status", normalized)
        self.p.write_text(json.dumps(normalized))
        aged = bridge.read_spark_receipt(self.p, now=self.at + timedelta(seconds=501))
        self.assertTrue(aged["stale"])
        body["sha"] = "0"*40
        self.assertIsNone(bridge.fetch_checkpoint(now=self.at, opener=get))

    def test_legacy_mtime_and_tampered_payload_never_fresh(self):
        self.p.write_text(json.dumps({"t": 100, "N": [0.5]*54}))
        os.utime(self.p, (self.at.timestamp(), self.at.timestamp()))
        self.assertEqual(load_state(str(self.p))["t"], 100)
        self.assertIsNone(observe(self.p, now=self.at))
        self.write(100, self.at)
        row = observe(self.p, now=self.at)
        self.assertEqual(row["clock_source"], "checkpoint_payload")
        self.assertEqual(row["pin_scope"], "pin-independent-runner")
        bad = json.loads(self.p.read_text())
        bad["checkpoint_at_utc"] = (self.at + timedelta(seconds=1)).isoformat()
        self.p.write_text(json.dumps(bad))
        with self.assertRaises(ValueError):
            observe(self.p, now=self.at + timedelta(seconds=1))
        self.assertIsNone(bridge.normalized_checkpoint(dict(row, schema=bridge.LEGACY_STEP_SCHEMA), self.at))

    def test_cadence_has_consumer_and_transport_margin(self):
        from scripts.zeref_runner_observer import PUBLISH_INTERVAL_SECONDS, PUBLICATION_BUDGET_SECONDS
        # Nominal observer interval + its bounded publish budget + 120s
        # consumer phase + another 60s replication allowance < 480s.
        self.assertLess(PUBLISH_INTERVAL_SECONDS + PUBLICATION_BUDGET_SECONDS + 120 + 60, 480)

    def test_her54_newest_immutable_and_corrupt_hash_does_not_fallback(self):
        row = {"schema":"onyxx-her54-receipt/v1", "phase2":{"status":"PASS"},
               "spark_live_step": 100, "spark_live_step_at": self.at.isoformat(),
               "generated_at_utc": self.at.isoformat()}
        raw = json.dumps(row).encode()
        body = {"type":"file","encoding":"base64","size":len(raw),
                "sha":hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(),
                "content":base64.b64encode(raw).decode()}
        calls = []
        def get(req, **kwargs):
            calls.append(req.full_url)
            self.assertEqual(req.get_header("Authorization"), "Bearer fixture")
            if "/git/ref/" in req.full_url:
                return io.BytesIO(json.dumps({"object":{"type":"commit","sha":"b"*40}}).encode())
            self.assertTrue(req.full_url.endswith("?ref="+"b"*40))
            return io.BytesIO(json.dumps(body).encode())
        valid = bridge.fetch_public_receipt(now=self.at, opener=get, token="fixture")
        self.assertEqual(valid["live_step"],100)
        self.assertEqual(valid["transport"]["source_commit"],"b"*40)
        self.assertEqual(len(calls),2)
        body["sha"] = "0"*40
        self.assertIsNone(bridge.fetch_public_receipt(now=self.at, opener=get, token="fixture"))
        self.assertEqual(len(calls),4)  # no raw CDN call after failed integrity

    def test_legacy_receipt_requires_two_verified_advancing_observations(self):
        commit, parent = "a"*40, "b"*40
        prior_at = self.at - timedelta(seconds=180)
        def row(t, when, state):
            return {"schema":bridge.LEGACY_STEP_SCHEMA,"source":"forever-checkpoint",
                    "label":"RECORDED-derived","state_sha256":state*64,"live_step":t,
                    "step_at":(when-timedelta(seconds=1)).isoformat(),"generated_at_utc":when.isoformat()}
        old, current = row(100,prior_at,"a"), row(101,self.at,"b")
        def contents(value):
            raw=json.dumps(value).encode()
            return {"path":bridge.STEP_PATH,"type":"file","encoding":"base64","size":len(raw),
                    "sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),
                    "content":base64.b64encode(raw).decode()}
        def get(req,**kwargs):
            url=req.full_url
            if "/git/ref/" in url: value={"object":{"type":"commit","sha":commit}}
            elif "/git/commits/" in url: value={"sha":commit,"parents":[{"sha":parent}]}
            elif url.endswith("?ref="+commit): value=contents(current)
            elif url.endswith("?ref="+parent): value=contents(old)
            else: raise AssertionError(url)
            return io.BytesIO(json.dumps(value).encode())
        got=bridge.fetch_checkpoint(now=self.at,opener=get)
        self.assertEqual(got["schema"],bridge.OBSERVED_STEP_SCHEMA)
        self.assertEqual(got["age_s"],180)
        self.assertEqual(got["clock_source"],"prior_verified_observation")
        self.assertEqual(got["transport"]["parent_commit"],parent)
        self.assertFalse(bridge.normalized_checkpoint(got,self.at+timedelta(seconds=301))["fresh"])
        current["live_step"]=100
        self.assertIsNone(bridge.fetch_checkpoint(now=self.at,opener=get))

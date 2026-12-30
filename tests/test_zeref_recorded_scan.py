import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import zeref_recorded_scan as q


class Coverage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.p = self.d / "bits"
        data = bytes([85]) * (q.CHUNK + 3)
        self.p.write_bytes(data)
        for k, v in dict(TABLE_SHA256=hashlib.sha256(data).hexdigest(),
                         TABLE_BYTES=len(data), TABLE_BITS=len(data)*8).items():
            mock = patch.object(q.dice, k, v)
            mock.start()
            self.addCleanup(mock.stop)
        mock = patch.object(q, "verify_origin", return_value={"shots_by_class": {}})
        mock.start()
        self.addCleanup(mock.stop)

    def test_resume_replay_without_loss(self):
        a = q.scan(self.p, 1)
        b = q.scan(self.p, 2, json.loads(json.dumps(a)))
        c = q.scan(self.p, 3, b)
        self.assertEqual(a["end_bit_exclusive"], b["start_bit"])
        self.assertEqual(b["remaining_this_pass"], 0)
        self.assertEqual(b["chunk_ones"], 12)
        self.assertEqual((c["epoch"], c["start_bit"], c["replayed"]), (1, 0, q.CHUNK*8))
        self.assertEqual(c["unique_processed"], q.dice.TABLE_BITS)
        self.assertEqual(c["previous"], b["seal"])
        effect = c["hebbian_effect"]
        self.assertEqual(effect["mode"], "shadow")
        self.assertFalse(effect["applied"])
        self.assertFalse(effect["weight_write"])
        self.assertEqual(effect["zero_norm"], 0.0)
        self.assertGreaterEqual(effect["correct_norm"], 0.0)
        self.assertEqual(effect["reduction"], "lane_mean_mod12_shadow")
        self.assertFalse(effect["production_transform"])
        self.assertEqual(effect["shuffle_count"], 32)
        self.assertGreaterEqual(effect["shuffled_norm_max"],
                                effect["shuffled_norm_mean"])
        self.assertTrue(1 <= effect["correct_norm_rank_among_shuffles"] <= 33)
        self.assertEqual(c["chunk_bits"], q.CHUNK * 8)
        self.assertEqual(c["dropped"], 0)
        self.assertEqual(q.shadow_ab(b"\x55" * 64),
                         q.shadow_ab(b"\x55" * 64))
        for malformed in ({}, {"seal": "x"}, dict(a, tick="2"),
                          dict(a, lifetime_bytes=-1)):
            with self.assertRaises(ValueError):
                q.scan(self.p, 99, malformed)
        for row in (a, dict(a, lifetime_bytes=0)):
            with self.assertRaises(ValueError):
                q.scan(self.p, 1 if row == a else 2, row)
        self.p.write_bytes(bytes(q.dice.TABLE_BYTES))
        with self.assertRaises(ValueError):
            q.scan(self.p, 4, c)

    def test_throughput_is_monotonic_sealed_and_legacy_compatible(self):
        with patch.object(q, "shadow_ab", return_value={"mode": "shadow"}):
            with patch.object(q.time, "perf_counter_ns", side_effect=[0, 10, 110, 120, 200]):
                a = q.scan(self.p, 1)
            timing = a["throughput"]
            self.assertEqual(timing["scan_elapsed_ns"], 200)
            self.assertEqual(timing["table_verify_elapsed_ns"], 100)
            self.assertEqual(timing["shadow_ab_elapsed_ns"], 80)
            self.assertEqual(timing["chunk_counts_per_second"], q.CHUNK*8*1e9/200)
            self.assertEqual(timing["table_verify_bytes_per_second"], q.dice.TABLE_BYTES*1e9/100)
            self.assertEqual(timing["shadow_ab_chunk_counts_per_second"], q.CHUNK*8*1e9/80)
            self.assertIsNone(timing["cycle_interval"])
            self.assertEqual(q.digest({k: v for k, v in a.items() if k != "seal"}), a["seal"])
            tampered = dict(a, throughput={**timing, "scan_elapsed_ns": 1})
            with self.assertRaises(ValueError):
                q.scan(self.p, 2, tampered)
            old = {k: v for k, v in a.items() if k not in ("throughput", "seal")}
            old["seal"] = q.digest(old)
            b = q.scan(self.p, 2, old, previous_generated_at_utc="2026-12-29T20:00:00Z",
                       generated_at_utc="2026-12-29T20:00:02Z")
            interval = b["throughput"]["cycle_interval"]
            self.assertEqual(interval["committed_chunk_bits"], 24)
            self.assertEqual(interval["counts_per_second"], 12)
            self.assertEqual(interval["previous_tick"], 1)
            self.assertEqual(b["previous"], old["seal"])
            self.assertEqual(b["unique_processed"], q.dice.TABLE_BITS)
            self.assertEqual(b["dropped"], 0)

    def test_unknown_clock_is_not_fabricated(self):
        with patch.object(q, "shadow_ab", return_value={"mode": "shadow"}):
            with patch.object(q.time, "perf_counter_ns", return_value=100):
                a = q.scan(self.p, 1)
            timing = a["throughput"]
            for k in ("scan_elapsed_ns", "chunk_counts_per_second", "table_verify_elapsed_ns",
                      "table_verify_bytes_per_second", "shadow_ab_elapsed_ns",
                      "shadow_ab_chunk_counts_per_second"):
                self.assertIsNone(timing[k])
            self.assertIsNone(q._cycle_interval("invalid", "invalid", 1, 2, 100))
            self.assertIsNone(q._cycle_interval("2026-12-29T20:00:00", "2026-12-29T20:00:01", 1, 2, 100))
            self.assertIsNone(q._cycle_interval("2026-12-29T20:00:02Z", "2026-12-29T20:00:01Z", 1, 2, 100))

    def test_attach_uses_verified_previous_cycle_timestamp(self):
        record = dict(tick=8, chain_head="head-8",
                      generated_at_utc="2026-12-29T20:00:00Z")
        with patch.object(q, "shadow_ab", return_value={"mode": "shadow"}):
            latest = dict(record, recorded_scan=q.scan(self.p, 8))
            (self.d / "onyxx-latest.json").write_text(json.dumps(latest))
            manifest = self.d / "onyxx-ledger-manifest.json"
            manifest.write_text(json.dumps({"head_hash": q.digest(latest)}))
            next_record = dict(tick=9, chain_head="head-9",
                               generated_at_utc="2026-12-29T20:00:02Z")
            attached = q.attach(next_record, self.d, self.p)
            self.assertEqual(attached["recorded_scan"]["throughput"]["cycle_interval"]["counts_per_second"], 12)
            self.assertEqual(attached["recorded_scan"]["previous"], latest["recorded_scan"]["seal"])

    def test_retry_uses_sealed_cursor(self):
        record = dict(tick=8, chain_head="head")
        latest = dict(record, recorded_scan=q.scan(self.p, 8))
        (self.d / "onyxx-latest.json").write_text(json.dumps(latest))
        manifest = self.d / "onyxx-ledger-manifest.json"
        manifest.write_text(json.dumps({"head_hash": q.digest(latest)}))
        with patch.object(q.time, "perf_counter_ns", side_effect=AssertionError("retry must not remeasure")):
            self.assertEqual(q.attach(record, self.d, self.p), latest)
        manifest.write_text('{"head_hash":"wrong"}')
        with self.assertRaises(ValueError):
            q.attach(dict(tick=9), self.d, self.p)

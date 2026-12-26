import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_onyxx_meta


def sample_record():
    return {
        "schema": "zeref-onyxx-layer-cycle/v1",
        "tick": 34,
        "chain_verified": True,
        "mode": "heartbeat",
        "chain_seq": 33,
        "chain_head": "a" * 64,
        "appetite": {"spark_live": None},
        "world_spark": {
            "state12": [0.1] * 12,
            "condition54": [0.2] * 54,
            "state_sha256": "b" * 64,
            "info": {"steps": 34, "p": 0.92, "activity": 0.04, "spark_max_abs": 0.18},
        },
        "her54": {
            "energy_measured": 1.2,
            "energy_deterministic": 1.19,
            "entropy54": 3.4,
            "polarity_entropy8": 2.0,
            "output_condition54": [(-0.5 if i == 0 else 0.25) for i in range(54)],
            "simulated": True,
        },
        "onyxx_sensors": None,
        "injector": None,
    }


class OnyxxMetaTests(unittest.TestCase):
    def build(self, record=None):
        return zeref_onyxx_meta.build_meta(
            record or sample_record(), "12345", "NavisWORLD/The-beast-box-", "c" * 40,
            "d" * 64, "e" * 64, generated_at="2026-12-17T03:00:00Z")

    def test_builds_live_pointer_with_verified_ledger_link(self):
        meta = self.build()
        self.assertEqual(meta["tick"], 34)
        self.assertEqual(meta["world_spark"]["steps"], 34)
        self.assertEqual(meta["her54"]["condition54_max_abs"], 0.5)
        self.assertEqual(meta["her54"]["energy_measured"], 1.2)
        self.assertTrue(meta["her54"]["simulated"])
        self.assertEqual(meta["ledger"]["record_hash"], "d" * 64)
        self.assertEqual(meta["ledger"]["prev_hash"], "e" * 64)
        self.assertTrue(meta["ledger"]["verified"])

    def test_genesis_previous_hash_is_supported(self):
        meta = zeref_onyxx_meta.build_meta(sample_record(), "1", "owner/repo", "a" * 40,
                                           "d" * 64, "genesis")
        self.assertEqual(meta["ledger"]["prev_hash"], "genesis")

    def test_missing_optional_feeds_are_not_fabricated(self):
        meta = self.build()
        self.assertEqual(meta["sensor_status"], "off")
        self.assertEqual(meta["external_spark_status"], "unavailable")
        self.assertEqual(meta["injector_status"], "unavailable")

    def test_rejects_unverified_cycle_chain(self):
        record = sample_record()
        record["chain_verified"] = False
        with self.assertRaises(ValueError):
            self.build(record)

    def test_rejects_invalid_54d_output(self):
        record = sample_record()
        record["her54"]["output_condition54"] = [0.0] * 53
        with self.assertRaises(ValueError):
            self.build(record)

    def test_rejects_bad_ledger_hash(self):
        with self.assertRaises(ValueError):
            zeref_onyxx_meta.build_meta(sample_record(), "1", "owner/repo", "a" * 40,
                                        "not-a-hash", "genesis")

    def test_cadence_and_ledger_counters_are_published(self):
        meta = zeref_onyxx_meta.build_meta(
            sample_record(), "1", "owner/repo", "a" * 40, "d" * 64, "genesis",
            ledger_counters={"total_records": 140, "total_bytes": 1115881,
                             "segment_count": 2, "active_bytes": 12345})
        self.assertEqual(meta["cadence"]["expected_interval_s"], 300)
        self.assertEqual(meta["cadence"]["stale_after_s"], 900)
        self.assertTrue(meta["cadence"]["heartbeat_never_learning"])
        self.assertEqual(meta["ledger"]["total_records"], 140)
        self.assertEqual(meta["ledger"]["segment_count"], 2)
        self.assertIsNone(meta["ledger"]["lifetime_ceiling"])
        self.assertEqual(meta["ledger"]["manifest_file"],
                         "onyxx-ledger-manifest.json")
        bare = self.build()
        self.assertIsNone(bare["ledger"]["total_records"])

    def test_live_workflow_publishes_ledger_before_meta(self):
        workflow = (ROOT / ".github/workflows/zeref-onyxx-layer.yml").read_text(encoding="utf-8")
        self.assertIn("cron: '2-57/5 * * * *'", workflow)
        publish = workflow.index("publish_result=$(python3 scripts/zeref_onyxx_publish.py")
        meta = workflow.index("python3 scripts/zeref_onyxx_meta.py \\", publish)
        self.assertLess(publish, meta)
        self.assertIn("--ledger-record-hash", workflow)
        self.assertIn("--ledger-prev-hash", workflow)
        self.assertIn('"Zeref diary loop (forever pocket)"', workflow)
        self.assertIn("onyxx-ledger-manifest.json", workflow)
        self.assertIn("--ledger-total-records", workflow)


    def test_simulated_heartbeat_is_reported_explicitly(self):
        record = sample_record()
        record["sensor_simulation"] = {
            "schema": "zeref-heartbeat-sensorium/v1",
            "mode": "simulated-heartbeat",
            "tick": 34,
            "channels": ["flow_rate", "thermal_gradient"],
            "device_measurements": False,
        }
        meta = self.build(record)
        self.assertEqual(meta["sensor_status"], "simulated_heartbeat")
        self.assertEqual(meta["sensor_simulation"]["channels"],
                         ["flow_rate", "thermal_gradient"])
        self.assertFalse(meta["sensor_simulation"]["device_measurements"])

    def test_measured_and_simulated_channels_are_reported_as_hybrid(self):
        record = sample_record()
        record["onyxx_sensors"] = {"sight": {"brightness": 0.8}, "sound": None}
        record["sensor_simulation"] = {
            "schema": "zeref-heartbeat-sensorium/v1",
            "mode": "simulated-heartbeat",
            "tick": 34,
            "channels": ["flow_rate", "thermal_gradient"],
            "device_measurements": False,
        }
        meta = self.build(record)
        self.assertEqual(meta["sensor_status"], "hybrid")


    def test_hebbian_cycle_block_is_carried_into_meta(self):
        record = sample_record()
        record["hebbian"] = {
            "applied": True, "rule": "outer-product eta 0.01",
            "weights_sha256": "f" * 64, "tick": 34, "factor": 0.5,
            "dt_eff": 1.0, "weight_delta_norm": 0.0123,
        }
        meta = self.build(record)
        self.assertEqual(meta["hebbian_status"], "applied")
        self.assertEqual(meta["hebbian"]["weight_delta_norm"], 0.0123)
        self.assertEqual(meta["hebbian"]["weights_sha256"], "f" * 64)
        self.assertIn("heartbeat is never learning", meta["hebbian"]["label"])

    def test_hebbian_absent_on_heartbeat_cycle_is_unavailable(self):
        meta = self.build()
        self.assertEqual(meta["hebbian_status"], "unavailable")
        self.assertIsNone(meta["hebbian"])

    def test_hebbian_invalid_delta_norm_is_rejected(self):
        record = sample_record()
        record["hebbian"] = {"applied": True, "weight_delta_norm": -1.0}
        with self.assertRaises(ValueError):
            self.build(record)




if __name__ == "__main__":
    unittest.main()

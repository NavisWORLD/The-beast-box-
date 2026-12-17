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
    def test_builds_live_pointer_from_real_cycle_fields(self):
        meta = zeref_onyxx_meta.build_meta(
            sample_record(), "12345", "NavisWORLD/The-beast-box-", "c" * 40,
            generated_at="2026-12-17T03:00:00Z",
        )
        self.assertEqual(meta["tick"], 34)
        self.assertEqual(meta["world_spark"]["steps"], 34)
        self.assertEqual(meta["world_spark"]["status"], "active")
        self.assertEqual(meta["her54"]["condition54_max_abs"], 0.5)
        self.assertEqual(meta["her54"]["energy_measured"], 1.2)
        self.assertTrue(meta["her54"]["simulated"])

    def test_missing_optional_feeds_are_not_fabricated(self):
        meta = zeref_onyxx_meta.build_meta(
            sample_record(), "12345", "NavisWORLD/The-beast-box-", "c" * 40,
            generated_at="2026-12-17T03:00:00Z",
        )
        self.assertEqual(meta["sensor_status"], "off")
        self.assertEqual(meta["external_spark_status"], "unavailable")
        self.assertEqual(meta["injector_status"], "unavailable")

    def test_rejects_unverified_cycle_chain(self):
        record = sample_record()
        record["chain_verified"] = False
        with self.assertRaises(ValueError):
            zeref_onyxx_meta.build_meta(record, "1", "owner/repo", "a" * 40)

    def test_rejects_invalid_54d_output(self):
        record = sample_record()
        record["her54"]["output_condition54"] = [0.0] * 53
        with self.assertRaises(ValueError):
            zeref_onyxx_meta.build_meta(record, "1", "owner/repo", "a" * 40)

    def test_live_workflow_is_scheduled_every_five_minutes(self):
        workflow = (ROOT / ".github/workflows/zeref-onyxx-layer.yml").read_text(encoding="utf-8")
        self.assertIn("cron: '2-57/5 * * * *'", workflow)
        self.assertIn("scripts/zeref_onyxx_meta.py", workflow)
        self.assertIn("python3 scripts/zeref_onyxx_publish.py", workflow)
        self.assertIn("--data-dir onyxx-data/zeref", workflow)
        self.assertIn("--out onyxx-data/zeref/onyxx-meta.json", workflow)
        self.assertNotIn("--spark-live)", workflow)


if __name__ == "__main__":
    unittest.main()

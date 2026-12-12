from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from beastbox.quantum_providers.observation import build_observation
from beastbox.quantum_providers.zeref_bridge import append_git_memory_record, apply_observation_to_zeref
from beastbox.state_family import StateFamily


class ZerefProviderBridgeTests(unittest.TestCase):
    def setUp(self):
        self.receipt = build_observation(
            provider="rigetti",
            source_class="simulator",
            backend="rigetti.sim.qvm",
            native_job_id="sim-job-001",
            circuit_sha256="b" * 64,
            shots=100,
            counts={"00": 48, "01": 2, "10": 3, "11": 47},
        )

    def test_explicit_bridge_updates_caller_owned_state_with_12_42_54_dimensions(self):
        family = StateFamily()
        record = apply_observation_to_zeref(self.receipt, family, sequence=1)
        self.assertEqual(len(record["dyn12"]), 12)
        self.assertEqual(len(record["dyn42"]), 42)
        self.assertEqual(len(record["dyn54"]), 54)
        self.assertEqual(record["dyn54"], record["dyn12"] + record["dyn42"])
        self.assertEqual(record["provider"]["source_class"], "simulator")
        self.assertFalse(record["claim_boundary"]["cross_provider_learning_proven"])
        self.assertFalse(record["claim_boundary"]["canonical_zeref_loop_modified"])

    def test_bridge_rejects_bad_receipt_before_state_change(self):
        family = StateFamily()
        broken = dict(self.receipt)
        broken["receipt_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            apply_observation_to_zeref(broken, family, sequence=1)
        self.assertEqual(family.step, 0)

    def test_git_memory_is_append_only_and_hash_chained(self):
        family = StateFamily()
        record = apply_observation_to_zeref(self.receipt, family, sequence=1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "observation-ledger.jsonl"
            first = append_git_memory_record(path, record)
            second = append_git_memory_record(path, record)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(first["sequence"], 1)
            self.assertEqual(second["sequence"], 2)
            self.assertEqual(rows[1]["parent_sha256"], rows[0]["record_sha256"])
            self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()

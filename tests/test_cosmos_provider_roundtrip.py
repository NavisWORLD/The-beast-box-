from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from beastbox.quantum_providers.roundtrip import (
    gate4_validate_execution_target,
    rotation_angle_roundtrip54,
    run_offline_roundtrip,
    translate_observation,
)


class CosmosRoundtripTests(unittest.TestCase):
    def test_provider_specific_translation_profiles_are_distinct(self):
        vector = [0.1, -0.2, 0.3, -0.4] + [0.0] * 8
        manifests = [translate_observation(name, vector) for name in ("pasqal", "quantinuum", "rigetti")]
        self.assertEqual(len({item["target_dialect"] for item in manifests}), 3)
        self.assertTrue(all(item["translation_status"] == "profile-manifest-only" for item in manifests))

    def test_full_three_provider_offline_roundtrip_updates_state_and_git_memory(self):
        vector = [0.1, -0.2, 0.3, -0.4] + [0.0] * 8
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / "cosmos-memory.jsonl"
            result = run_offline_roundtrip(initial_vector12=vector, ledger_path=ledger)
            rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(result["provider_order"], ["pasqal", "quantinuum", "rigetti"])
            self.assertEqual(result["hop_count"], 3)
            self.assertTrue(result["dimension_invariant"])
            self.assertTrue(result["gate4"]["gate4_paid_and_azure_blocked"])
            self.assertFalse(result["gate4"]["live_cloud_qpu_claimed"])
            self.assertTrue(result["gate5"]["all_stage_residuals_below_1e-12"])
            self.assertFalse(result["gate5"]["physical_rotation_executed"])
            self.assertTrue(all(hop["invariant_l2_residual"] < 1e-12 for hop in result["hops"]))
            self.assertEqual(result["final_state_step"], 3)
            self.assertEqual(len(rows), 3)
            self.assertEqual([row["sequence"] for row in rows], [1, 2, 3])
            self.assertEqual(rows[1]["parent_sha256"], rows[0]["record_sha256"])
            self.assertEqual(rows[2]["parent_sha256"], rows[1]["record_sha256"])
            self.assertTrue(all(row["bridge_record"]["execution_mode"] == "local-deterministic-simulator" for row in rows))
            self.assertFalse(result["claims"]["cloud_jobs_submitted"])
            self.assertFalse(result["claims"]["hardware_execution_proven"])

    def test_gate4_allows_only_the_explicit_local_simulator_target(self):
        receipt = gate4_validate_execution_target()
        self.assertTrue(receipt["gate4_paid_and_azure_blocked"])
        self.assertFalse(receipt["live_cloud_qpu_claimed"])
        for target in ("azure-quantum", "quantinuum-qpu", "ionq-cloud", "rigetti-qpu", "braket_sv1"):
            with self.subTest(target=target):
                with self.assertRaises(ValueError):
                    gate4_validate_execution_target(target)

    def test_gate5_54d_arcsin_sin_roundtrip_is_bounded_and_precise(self):
        vector = [((index % 19) - 9) / 9 for index in range(54)]
        receipt = rotation_angle_roundtrip54(vector)
        self.assertEqual(receipt["dimensions"], 54)
        self.assertLess(receipt["invariant_l2_residual"], 1e-12)
        self.assertFalse(receipt["physical_rotation_executed"])
        with self.assertRaises(ValueError):
            rotation_angle_roundtrip54([0.0] * 53)
        with self.assertRaises(ValueError):
            rotation_angle_roundtrip54([1.1] + [0.0] * 53)

    def test_roundtrip_rejects_duplicate_providers(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                run_offline_roundtrip(initial_vector12=[0.0] * 12, ledger_path=Path(directory) / "memory.jsonl", providers=("rigetti", "rigetti"))


if __name__ == "__main__":
    unittest.main()

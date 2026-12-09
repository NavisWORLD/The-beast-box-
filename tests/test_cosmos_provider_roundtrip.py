from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from beastbox.quantum_providers.roundtrip import run_offline_roundtrip, translate_observation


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
            self.assertEqual(result["final_state_step"], 3)
            self.assertEqual(len(rows), 3)
            self.assertEqual([row["sequence"] for row in rows], [1, 2, 3])
            self.assertEqual(rows[1]["parent_sha256"], rows[0]["record_sha256"])
            self.assertEqual(rows[2]["parent_sha256"], rows[1]["record_sha256"])
            self.assertTrue(all(row["bridge_record"]["execution_mode"] == "local-deterministic-simulator" for row in rows))
            self.assertFalse(result["claims"]["cloud_jobs_submitted"])
            self.assertFalse(result["claims"]["hardware_execution_proven"])

    def test_roundtrip_rejects_duplicate_providers(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                run_offline_roundtrip(initial_vector12=[0.0] * 12, ledger_path=Path(directory) / "memory.jsonl", providers=("rigetti", "rigetti"))


if __name__ == "__main__":
    unittest.main()

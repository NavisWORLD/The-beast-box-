from __future__ import annotations

import copy
import unittest

from beastbox.quantum_providers.observation import build_observation, verify_observation


class QuantumProviderObservationTests(unittest.TestCase):
    def setUp(self):
        self.args = {
            "provider": "rigetti",
            "source_class": "simulator",
            "backend": "rigetti.sim.qvm",
            "native_job_id": "job-123",
            "circuit_sha256": "a" * 64,
            "shots": 100,
            "counts": {"00": 48, "01": 2, "10": 3, "11": 47},
        }

    def test_build_and_verify_receipt(self):
        receipt = build_observation(**self.args)
        result = verify_observation(receipt)
        self.assertTrue(result["valid"])
        self.assertEqual(result["provider"]["provider"], "rigetti")
        self.assertEqual(result["provider"]["source_class"], "simulator")
        self.assertEqual(len(receipt["vector12"]), 12)
        self.assertFalse(receipt["claim_boundary"]["cross_provider_learning_established"])

    def test_provider_and_source_class_are_preserved(self):
        args = dict(self.args, provider="pasqal", source_class="hardware", backend="pasqal-qpu")
        receipt = build_observation(**args)
        self.assertEqual(receipt["provider"]["provider"], "pasqal")
        self.assertEqual(receipt["provider"]["source_class"], "hardware")
        self.assertTrue(verify_observation(receipt)["valid"])

    def test_all_twelve_channels_depend_only_on_observed_counts(self):
        receipt = build_observation(**self.args)
        changed_provenance = build_observation(**dict(
            self.args,
            provider="pasqal",
            backend="pasqal.simulator",
            native_job_id="different-job",
            circuit_sha256="c" * 64,
        ))
        self.assertEqual(receipt["vector12"], changed_provenance["vector12"])
        self.assertEqual(len(receipt["vector12"]), 12)
        self.assertTrue(all(-1.0 <= value <= 1.0 for value in receipt["vector12"]))

    def test_counts_must_sum_to_shots(self):
        args = dict(self.args, counts={"00": 98, "11": 1})
        with self.assertRaisesRegex(ValueError, "sum exactly"):
            build_observation(**args)

    def test_unknown_provider_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported provider"):
            build_observation(**dict(self.args, provider="unknown"))

    def test_secrets_are_rejected(self):
        args = dict(self.args, counts={"00": 100, "api_key": "never"})
        with self.assertRaisesRegex(ValueError, "secret-like"):
            build_observation(**args)

    def test_tampering_is_detected(self):
        receipt = build_observation(**self.args)
        changed = copy.deepcopy(receipt)
        changed["counts"]["00"] += 1
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            verify_observation(changed)

    def test_vector_tampering_with_resealed_receipt_is_detected(self):
        from beastbox.quantum_providers.observation import _sha256

        receipt = build_observation(**self.args)
        changed = copy.deepcopy(receipt)
        changed["vector12"][0] = 0.123
        payload = {key: value for key, value in changed.items() if key != "receipt_sha256"}
        changed["receipt_sha256"] = _sha256(payload)
        with self.assertRaisesRegex(ValueError, "deterministic transform"):
            verify_observation(changed)

    def test_zero_shots_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "shots must"):
            build_observation(**dict(self.args, shots=0))


if __name__ == "__main__":
    unittest.main()

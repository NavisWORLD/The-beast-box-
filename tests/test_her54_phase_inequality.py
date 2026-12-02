import math
import unittest

import numpy as np

from world.her54_oscillator import HER54Engine
from world.her54_phase_inequality import evaluate_sine_product, her54_phase


class HER54PhaseInequalityTests(unittest.TestCase):
    def test_phase_is_finite_and_repeatable_for_same_engine_seed(self):
        phases = []
        for _ in range(2):
            engine = HER54Engine(seed=123, noise_sigma=0.0)
            dx12, dx42 = engine._derivatives(
                engine.x12, engine.x42, engine.time, None, None
            )
            phases.append(
                her54_phase(
                    engine.x12, engine.x42, dx12, dx42,
                    engine.w12, engine.w42, omega0=1.0,
                )
            )
        self.assertTrue(math.isfinite(phases[0]))
        self.assertAlmostEqual(phases[0], phases[1], places=14)

    def test_engine_exposes_observational_diagnostic_without_advancing(self):
        engine = HER54Engine(seed=321, noise_sigma=0.0)
        time_before = engine.time
        steps_before = engine.steps
        diagnostic = engine.sine_product_diagnostic(n=0.5, p=0.5, omega0=1.0)
        self.assertIn(diagnostic["status"], {"ABOVE", "BELOW", "BOUNDARY"})
        self.assertEqual(engine.time, time_before)
        self.assertEqual(engine.steps, steps_before)

    def test_phase_tracks_12d_and_42d_state(self):
        x12 = np.ones((8, 12), dtype=float)
        x42 = np.ones((8, 42), dtype=float) * 2.0
        dx12 = np.ones_like(x12) * 0.5
        dx42 = np.ones_like(x42) * 0.5
        phase = her54_phase(
            x12, x42, dx12, dx42,
            np.ones(12) / 12, np.ones(42) / 42, omega0=1.0,
        )
        self.assertAlmostEqual(phase, math.atan2(0.5, 1.5), places=12)

    def test_inequality_above_boundary_and_below(self):
        above = evaluate_sine_product(math.pi / 2, 0.5, 1.0)
        boundary = evaluate_sine_product(math.pi / 6, 1.0, 0.5)
        below = evaluate_sine_product(0.0, 0.5, 1.0)
        self.assertEqual(above["status"], "ABOVE")
        self.assertTrue(above["condition_met"])
        self.assertEqual(boundary["status"], "BOUNDARY")
        self.assertFalse(boundary["condition_met"])
        self.assertEqual(below["status"], "BELOW")
        self.assertFalse(below["condition_met"])

    def test_periodicity(self):
        a = evaluate_sine_product(0.37, 0.2, 0.8)
        b = evaluate_sine_product(0.37 + 2.0 * math.pi, 0.2, 0.8)
        self.assertAlmostEqual(a["residual"], b["residual"], places=14)

    def test_product_outside_sine_range(self):
        always_true = evaluate_sine_product(0.0, -2.0, 1.0)
        never_true = evaluate_sine_product(math.pi / 2, 2.0, 1.0)
        self.assertTrue(always_true["condition_met"])
        self.assertFalse(never_true["condition_met"])

    def test_rejects_zero_amplitude_and_invalid_values(self):
        zeros12 = np.zeros((8, 12))
        zeros42 = np.zeros((8, 42))
        with self.assertRaisesRegex(ValueError, "amplitude"):
            her54_phase(
                zeros12, zeros42, zeros12, zeros42,
                np.ones(12), np.ones(42), omega0=1.0,
            )
        with self.assertRaises(ValueError):
            evaluate_sine_product(float("nan"), 1.0, 1.0)

    def test_rejects_wrong_shapes(self):
        with self.assertRaisesRegex(ValueError, "shape"):
            her54_phase(
                np.zeros((8, 11)), np.zeros((8, 42)),
                np.zeros((8, 11)), np.zeros((8, 42)),
                np.ones(12), np.ones(42), omega0=1.0,
            )


if __name__ == "__main__":
    unittest.main()

import unittest
from scripts.zeref_motion_receipt import measure


class TestMotion(unittest.TestCase):
    def test_motion_is_not_a_spectral_radius_claim(self):
        r = measure()
        s = r["symmetric_sine"]
        self.assertAlmostEqual(s["rho"], 1.)
        self.assertLess(s["implementation_error"], 1.e-12)
        self.assertLess(s["final_norm_sq"], s["initial_norm_sq"])
        self.assertLess(s["finite_time_log_stretch"], 0.)
        self.assertEqual(r["nonnormal_sine"]["rho"], 1.)
        self.assertGreater(r["nonnormal_sine"]["directional_gain"], 2.)
        self.assertLess(r["forced_identity"]["max_error"], 1.e-12)
        self.assertLessEqual(r["onyxx_rk4_tanh"]["peak_abs"], 1.)
        self.assertGreater(r["onyxx_rk4_tanh"]["minimum_step_frobenius"], 0.)
        self.assertEqual(r["onyxx_rk4_tanh"]["shape"], [8, 54])

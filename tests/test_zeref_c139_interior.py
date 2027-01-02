import unittest
import torch

from scripts.zeref_c139_interior import balance_loss, finite_step, retract


class InteriorTest(unittest.TestCase):
    def test_inward_slope_survives_minimum_float32_backtrack(self):
        limit = .025
        normal = torch.tensor([1., 0.])
        proposal = torch.tensor([.04, .2])
        at = torch.tensor(limit)
        self.assertEqual(at, at - 1.e-6 * 2.**-12)
        adjusted, projections = retract(proposal, [(normal, limit, at.item())])
        self.assertGreater(projections, 0)
        self.assertLess(at + adjusted[0] * 2.**-12, at)
        self.assertEqual(proposal[1], adjusted[1])
        self.assertFalse(finite_step(at.item(), .08, limit, .125))
        self.assertTrue(finite_step(.024, .12, limit, .125))
        self.assertFalse(finite_step(.024, .125001, limit, .125))
        self.assertFalse(finite_step(float("nan"), .12, limit, .125))

    def test_intersection_and_finite_guard_are_distinct(self):
        a = torch.tensor([1., 0.])
        b = torch.tensor([0., 1.])
        proposal, _ = retract(torch.ones(2), [(a,.025,.024),(b,.125,.12)])
        self.assertLess(float(a @ proposal), 0)
        self.assertLess(float(b @ proposal), 0)
        self.assertFalse(finite_step(.030, .11, .025, .125))

    def test_copying_one_source_cannot_raise_its_relative_weight(self):
        x = torch.tensor([1., 1., 2.], requires_grad=True)
        value = balance_loss(x, ["a", "a", "b"])
        torch.testing.assert_close(value, balance_loss(x[1:], ["a", "b"]))
        value.backward()
        self.assertGreater(x.grad[2], x.grad[:2].sum())

    def test_intersection_not_equal_rates(self):
        from scripts.zeref_c139_intersections import intersect
        self.assertFalse(intersect(set(),set())["meets_80"])
        self.assertFalse(intersect(set('abcde'),set('abcfgh'))["meets_80"])
        self.assertTrue(intersect(set('abcde'),set('abcd'))["meets_80"])

    def test_padding_is_not_a_drift_anchor(self):
        import sys
        from pathlib import Path
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"models"))
        from zeref_c139_residual import error
        before = torch.ones(1,2,3)
        current = torch.tensor([[[2.,2.,2.],[90.,90.,90.]]])
        self.assertEqual(error(current,before,torch.tensor([[True,False]])).item(),1.)

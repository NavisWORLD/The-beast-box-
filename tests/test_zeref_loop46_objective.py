import math
from types import SimpleNamespace

import pytest
import torch

from beastbox.zeref_loop46 import (
    LN9,
    Loop46,
    Route,
    ablation_plan,
    arm_plan,
    assert_disjoint,
    binding_loss,
    copy_audit,
    evaluate_targets,
    guard_training_associations,
    margin_stats,
    objective_coeffs,
    total_objective,
)
from models.rawrphos.architecture.model import RawrphosConfig, RawrphosLM
from scripts.zeref_objective46 import splits, train_objective_one


@pytest.fixture
def base():
    torch.manual_seed(125)
    return (
        RawrphosLM(
            RawrphosConfig(
                n_layers=46, n_heads=2, d_model=16, vocab_size=64,
                state_mode="tri", cond54=True, cond54_direct=True,
                cond_extra_dim=8, hebbian=True,
            )
        ).eval().requires_grad_(False)
    )


def stub_engine(base):
    def encode(text, add_bos=False, add_eos=False):
        ids = [2 + (ord(ch) % 58) for ch in text]
        return ([1] if add_bos else []) + ids + ([3] if add_eos else [])
    return SimpleNamespace(model=base, tokenizer=SimpleNamespace(encode=encode))


def test_binding_loss_math_and_alpha_warmup():
    own = torch.tensor([1.0], requires_grad=True)
    swap = torch.tensor([1.0 + LN9])
    loss = binding_loss(own, swap, alpha=0.1, temperature=0.5)
    assert float(loss) == pytest.approx(0.1 * 0.5 * math.log(2))
    loss.backward()
    # d/d own = alpha * sigmoid((ln9 - M)/T) = alpha/2 at M = ln9.
    assert float(own.grad) == pytest.approx(0.05)
    assert objective_coeffs(10, None)["alpha"] == 0.0
    assert objective_coeffs(10, 10)["alpha"] == 0.0
    assert objective_coeffs(110, 10)["alpha"] == pytest.approx(0.1)
    with pytest.raises(ValueError):
        binding_loss(own.detach(), swap, alpha=-1.0)


def test_ponder_beta_only_after_acquisition_measurable():
    assert objective_coeffs(500, 10, None)["beta"] == 0.0
    assert objective_coeffs(500, 10, 400)["beta"] == pytest.approx(0.001)
    parts = total_objective(
        torch.tensor(2.0), torch.tensor(3.0),
        torch.tensor([1.0]), torch.tensor([1.0 + LN9]),
        torch.tensor(1.875), step=500, opened=10, acquired=None, gamma=0.5,
    )
    assert parts["beta"] == 0.0 and float(parts["ponder"]) == 0.0
    assert float(parts["total"]) == pytest.approx(
        2.0 + 0.5 * 3.0 + float(parts["binding"]))
    assert parts["mean_margin"] == pytest.approx(LN9)


def test_hard_controller_skips_stopped_tokens():
    torch.manual_seed(46)
    loop = Loop46(8).double()
    h = torch.randn(2, 3, 8, dtype=torch.double) * 0.3
    s = torch.rand(2, 3, 54, dtype=torch.double)
    c = torch.zeros(2, 62, dtype=torch.double)
    c[0, 12] = 1.0
    m = torch.ones(2, 62, dtype=torch.bool)
    with torch.no_grad():
        loop.halt_w[-62 + 12] = 6.0
    hard = loop(h, s, c, m)
    assert hard.depth[:, 0].tolist() == [1, 4]
    # Row 0 stops at pass 1, row 1 runs all four. Executed rows shrink.
    assert hard.active_counts == (6, 3, 3, 3)
    assert hard.executed == 15 == int(hard.depth.sum())
    soft = loop(h, s, c, m, soft=True)
    assert soft.active_counts == (6, 6, 6, 6) and soft.executed == 24


def test_fit_hard_detached_j_and_write_accounting(base):
    loop = Loop46(16)
    with torch.no_grad():
        loop.w_out.fill_diagonal_(0.3)
        loop.halt_b.fill_(6.0)
    c = torch.zeros(1, 62)
    ids = torch.tensor([[1, 4, 8, 9]])
    route = Route(base, loop, c, c.bool(), "fit_hard")
    out = route(ids, targets=torch.tensor([[4, 8, 9, 3]]))
    assert route.committed_writes == 0 and route.counterfactual_forwards == 1
    assert route.executed_passes == 4
    out["loss"].backward()
    # J is detached: hard CE gives the halt head no gradient.
    assert loop.halt_w.grad is None or not loop.halt_w.grad.any()
    assert loop.halt_b.grad is None or not loop.halt_b.grad.any()
    live = Route(base, loop, c, c.bool(), "live")
    live(ids, use_cache=True)
    assert live.committed_writes == 4 and live.writes == 4
    assert live.counterfactual_forwards == 0


def test_train_objective_one_counterfactual_and_scored_guard(base):
    loop = Loop46(16)
    opt = torch.optim.SGD(loop.parameters(), lr=0.002)
    c = torch.zeros(1, 62)
    assoc = dict(id="train:Kivu1", prompt="Return the dock number for Kivu1.",
                 target="1234", swap_target="9876")
    opened, row = train_objective_one(
        stub_engine(base), loop, opt, 0, None, None, assoc, c, c.bool(),
        scored_ids=["Which dock serves Kivu1? Give only its four digits."])
    assert row["committed_writes"] == 0
    assert row["counterfactual_forwards"] == 3
    assert row["alpha"] == 0.0 and row["beta"] == 0.0
    assert row["executed_hard"] <= row["executed_soft"]
    assert row["hard_active_counts"][0] == len(row["hard_depth"])
    with pytest.raises(ValueError):
        train_objective_one(
            stub_engine(base), loop, opt, 1, opened, None, assoc, c, c.bool(),
            scored_ids=["train:Kivu1"])
    with pytest.raises(ValueError):
        train_objective_one(
            stub_engine(base), loop, opt, 1, opened, None, assoc, c, c.bool(),
            variant="shuffled")


def test_targets_are_measurements_not_blockers():
    good = evaluate_targets(
        [3.0] * 16, (14, 16), (24, 32), (13, 16),
        [[True, False]] * 14 + [[False, False]] * 2)
    assert good["all_targets_met"] and good["growth_blocker"] is False
    bad = evaluate_targets(
        [0.0, 0.1, -0.1, 0.0], (0, 4), (0, 8), (0, 4), [[False, False]] * 4)
    assert not bad["all_targets_met"]
    assert bad["corrective_education"] is True
    assert bad["growth_blocker"] is False
    assert bad["p_one_sided"] == 1.0


def test_margin_stats_splits_copy_arms_ablations():
    stats = margin_stats([2.5, 3.0, 2.8, 3.2])
    assert stats["acquisition_measurable"] and stats["target_met"]
    assert not margin_stats([0.1, -0.2, 0.05, -0.05])["acquisition_measurable"]
    assert assert_disjoint(train=["a"], dev=["b"], test=["c"])
    with pytest.raises(ValueError):
        assert_disjoint(train=["a"], test=["a"])
    with pytest.raises(ValueError):
        guard_training_associations(["x"], ["x"])
    assert copy_audit([dict(prompt="dock for Kivu1", answer="1234")])["clean"]
    assert copy_audit([dict(prompt="code 1234 for Kivu1", answer="1234")])["leaks"] == [0]
    arms = {a["name"]: a for a in arm_plan(16)}
    assert arms["bypass"]["macs_per_token"] == 0
    assert arms["ordinary"]["macs_per_token"] < arms["fixed2"]["macs_per_token"]
    assert arms["fixed2"]["macs_per_token"] < arms["fixed4"]["macs_per_token"]
    names = [a["name"] for a in ablation_plan()]
    for name in ("cond62_correct", "cond62_shuffled", "cond62_zero",
                 "no_binding", "no_hard_path", "no_ponder", "omega_bottleneck"):
        assert name in names
    groups = splits(list(range(64)))
    assert [len(groups[k]) for k in ("train", "dev", "test")] == [32, 16, 16]

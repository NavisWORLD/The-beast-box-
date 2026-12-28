import math
from types import SimpleNamespace

import pytest
import torch

from beastbox.zeref_loop46 import Loop46, Route, intervention, macs
from models.rawrphos.architecture.model import RawrphosConfig, RawrphosLM
from scripts.zeref_acquire46 import (
    FAMILIES,
    TARGET,
    binding_penalty,
    cache_example,
    design,
    objective,
    paired_stats,
    swap_margin,
    tail,
    train_pair,
    validate_design,
)


def test_binding_margin_cancels_answer_preferences_and_has_correct_gradients():
    losses = [torch.tensor(v, requires_grad=True) for v in (2.0, 3.0, 2.0, 3.0)]
    m = swap_margin(*losses)
    assert m.item() == 0
    binding_penalty(m, 0.5).backward()
    assert losses[0].grad > 0 and losses[1].grad > 0
    assert losses[2].grad < 0 and losses[3].grad < 0
    assert TARGET == math.log(9)
    ce, expected, hard = (torch.tensor(v) for v in (1.0, 2.0, 3.0))
    assert objective(ce, m.detach(), expected, hard, alpha=0, temperature=0.5, ponder=0, gamma=0.5).item() == 2.5
    with pytest.raises(ValueError):
        binding_penalty(m, 0.0)


def test_strict_split_and_random_cold_controls():
    plan = design(123456, 8)
    assert plan == design(123456, 8)
    assert {p["family"] for p in plan["train"]} == set(FAMILIES)
    assert len(plan["test"]) == 8
    plan["test"][0]["members"][0]["answer"] = plan["train"][0]["members"][0]["answer"]
    with pytest.raises(ValueError, match="split overlap"):
        validate_design(plan)
    stats = paired_stats([(False, False)] * 8, [0.0] * 8, 12)
    assert stats["p_one_sided"] == 1 and stats["pair_clustered_ci95"] == [0.0, 0.0]


def mini():
    torch.manual_seed(12)
    torch.set_num_threads(1)
    base = (
        RawrphosLM(
            RawrphosConfig(
                n_layers=46,
                n_heads=2,
                d_model=16,
                vocab_size=64,
                state_mode="tri",
                cond54=True,
                cond54_direct=True,
                cond_extra_dim=8,
                hebbian=True,
            )
        )
        .eval()
        .requires_grad_(False)
    )
    tokenizer = SimpleNamespace(encode=lambda text, **kw: [1] + [2 + ord(ch) % 59 for ch in text[:6]] + [3])
    return SimpleNamespace(model=base, tokenizer=tokenizer)


def test_hard_active_execution_and_counterfactual_no_commit():
    e = mini()
    loop = Loop46(16)
    c = torch.zeros(2, 62)
    m = torch.zeros_like(c, dtype=torch.bool)
    c[0, 12] = 1
    m[0, 12] = True
    with torch.no_grad():
        loop.halt_w[-50] = 6
    r = Route(e.model, loop, c, m, "fit_hard", commit_hebbian=False)
    r(torch.tensor([[1, 2], [1, 2]]))
    assert r.executed_histogram == [2, 0, 0, 2] and r.total_passes == 10
    assert r.last.active_counts == (4, 2, 2, 2)
    for k in (1, 2, 4):
        fixed = loop(torch.zeros(2, 2, 16), torch.zeros(2, 2, 54), c, m, soft=True, fixed=k)
        assert fixed.executed == 4 * k and fixed.depth.eq(k).all()
    assert r.writes == r.committed_writes == 0 and r.counterfactual_positions == 4
    assert r.canonical_positions == 0 and r.counterfactual_forwards == 1
    own = Route(e.model, loop, c, m, "fit_hard")
    own(torch.tensor([[1, 2], [1, 2]]))
    assert own.canonical_positions == 4 and own.writes == own.committed_writes == 0
    live = Route(e.model, loop, c, m, "live")
    live(torch.tensor([[1, 2], [1, 2]]), use_cache=True)
    assert live.canonical_positions == live.committed_writes == live.writes == 4
    assert macs(16, r.total_passes / 4) < macs(16, 4)
    assert r.peak_loop_cache_bytes > 0
    with pytest.raises(ValueError, match="fit without cache|counterfactual"):
        r(torch.tensor([[1, 2], [1, 2]]), use_cache=True)
    c2, m2 = intervention(c, m, "shuffled")
    assert torch.equal(c2, c.flip(0)) and torch.equal(m2, m.flip(0))
    c0, m0 = intervention(c, m, "zero")
    assert not c0.any() and not m0.any()


def test_native_tail_and_training_opening():
    e = mini()
    loop = Loop46(16)
    c = torch.zeros(1, 62)
    rows = [
        cache_example(e, "alpha", "omega"),
        cache_example(e, "beta", "theta"),
        cache_example(e, "alpha", "theta"),
        cache_example(e, "beta", "omega"),
    ]
    from scripts.zeref_acquire46 import encode

    ids, y = encode(e, "alpha", "omega")
    native = Route(e.model, loop, c, c.bool(), "fit_hard", tau=0.75)(ids, targets=y)
    assert torch.equal(native["logits"], tail(e, loop, rows[0], soft=False, tau=0.75)[3])
    opt = torch.optim.SGD(loop.parameters(), lr=0.002)
    opened = None
    for step in range(3):
        opened, row = train_pair(e, loop, rows, opt, step, opened, None)
        assert row["beta"] == 0
        assert row["committed_writes"] == row["canonical_tokens"]
        assert row["counterfactual_committed_writes"] == 0
        assert all(p.grad is None for p in e.model.parameters())
        if step < 2:
            assert row["alpha"] == 0
    assert opened == 1 and row["alpha"] > 0


def test_projection_keeps_original_guard_and_accepts_large_proposal():
    e = mini()
    loop = Loop46(16)
    rows = [
        cache_example(e, "alpha", "omega"),
        cache_example(e, "beta", "theta"),
        cache_example(e, "alpha", "theta"),
        cache_example(e, "beta", "omega"),
    ]
    opt = torch.optim.SGD(loop.parameters(), lr=0.002)
    # Force a finite but out-of-envelope optimizer proposal, not a new guard limit.
    original = opt.step

    def overshoot(*args, **kwargs):
        result = original(*args, **kwargs)
        with torch.no_grad():
            loop.w_hh.fill_diagonal_(0.1)
        return result

    opt.step = overshoot
    _, row = train_pair(e, loop, rows, opt, 0, None, None, project_guard=True)
    assert row["accepted"] and row["guard_proposal_bound"] > 1
    assert 0 < row["guard_projection_fraction"] < 1
    assert loop.guard() <= 0.950001


def test_ordinary_control_parameter_budget_and_true_two_hop_plan():
    from scripts.zeref_acquire46_arms import Ordinary46, design_v2

    ordinary = Ordinary46()
    assert abs(sum(p.numel() for p in ordinary.parameters()) - 229191) / 229191 < 0.001
    h = torch.randn(1, 2, 256)
    s = torch.zeros(1, 2, 54)
    c = torch.zeros(1, 62)
    tape = ordinary(h, s, c, c.bool())
    assert torch.equal(tape.h, h) and (tape.depth == 1).all()
    plan = design_v2(123, 8)
    pair = next(x for x in plan["train"] if x["family"] == "two-hop")
    assert all(
        m["hop"] in m["lesson"] and m["answer"] in m["lesson"] and m["answer"] not in m["direct"]
        for m in pair["members"]
    )
    validate_design(plan)


def test_dev_cdf_threshold_calibrates_executed_budget_without_test_data():
    from scripts.zeref_acquire46_calibrate import choose_tau

    cdf = torch.tensor([[0.5, 0.75, 0.875]] * 32)
    tau, depth = choose_tau(cdf, 2.0)
    assert 0.5 < tau <= 0.75 and depth == 2.0
    actual = 1 + (cdf < tau).sum(-1)
    assert actual.float().mean() == 2.0
    with pytest.raises(ValueError):
        choose_tau(torch.tensor([[0.8, 0.2, 0.9]]))

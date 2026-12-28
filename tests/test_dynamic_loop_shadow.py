"""Dynamic-loop shadow layer: placement, identity, halting, A/B.

Shadow only, after layer 46 and before Hebbian memory when wired.
Tests prove W_o zero is the exact current checkpoint, the halting
distribution and ponder math, the spectral guard, per-pass cache
carry, soft versus hard mismatch measurement, and the A/B shape.
"""
import dataclasses
import math

import pytest

from beastbox.dynamic_loop_shadow import (
    COND_WIDTH, TRINITY_DIM, DynamicLoopConfig, beta_at,
    compare_soft_hard, parameter_count, ponder_gradient_wrt_lambda,
    ponder_loss, run_ab_arms, run_dynamic_loop_shadow,
    run_token_batch_shadow, shuffled_cond62, spectral_norm_estimate,
    total_loss, zero_weights)

DIM = 4
OMEGA = 3
STATE = [0.25, -0.5, 0.0, 0.75]
TRINITY = [((i % 7) - 3) / 10.0 for i in range(TRINITY_DIM)]
COND = [((i % 9) - 4) / 8.0 for i in range(COND_WIDTH)]


def make_weights(w_out_scale=0.0, halt_b=0.0, cond_halt=0.0):
    weights = zero_weights(DIM, OMEGA, k_max=8, halt_b=halt_b)
    w_hh = [[0.5 if i == j else 0.0 for j in range(DIM)]
            for i in range(DIM)]
    halt_w = list(weights.halt_w)
    # cond62 segment of the halting head starts after norm(h), s, Omega.
    halt_offset = DIM + TRINITY_DIM + OMEGA
    for j in range(COND_WIDTH):
        halt_w[halt_offset + j] = cond_halt * ((j % 5) - 2)
    return dataclasses.replace(
        weights, w_hh=w_hh, halt_w=halt_w,
        bias_h=[0.05, -0.05, 0.0, 0.1],
        w_out=[[w_out_scale if i == j else 0.0 for j in range(DIM)]
               for i in range(DIM)])


def run(weights=None, config=None, mode="adaptive", phase="inference",
        cond=None, **kwargs):
    return run_dynamic_loop_shadow(
        STATE, TRINITY, COND if cond is None else cond,
        weights or make_weights(), config=config, mode=mode,
        phase=phase, **kwargs)


def test_placement_after_layer_46_before_hebbian():
    receipt = run().receipt
    assert receipt["placement"]["after_layer"] == 46
    assert receipt["placement"]["before"] == "hebbian_memory"
    assert receipt["placement"]["hebbian_applications_per_token"] == 1
    assert receipt["placement"]["hebbian_timing"] == \
        "after_loop_once_per_token"
    assert receipt["placement"]["outer_her54_identity_written"] is False
    assert receipt["trinity_dim"] == 54


def test_w_out_zero_is_exact_current_checkpoint():
    result = run()
    assert list(result.state) == STATE
    assert result.receipt["w_out_zero"] is True
    assert result.receipt["w_out_zero_identity_exact"] is True
    assert result.receipt["state_delta_l2"] == 0.0


def test_w_out_zero_blocks_loop_and_halting_influence_on_output():
    # Gradient bound, shown as function independence: with W_o zero,
    # changing the loop drive and halting bias cannot move h_out.
    calm = run(make_weights(halt_b=-5.0))
    wild = run(dataclasses.replace(
        make_weights(halt_b=5.0), bias_h=[3.0, -3.0, 2.0, -2.0],
        a_input=[[0.9 if i == j else 0.0 for j in range(DIM)]
                 for i in range(DIM)]))
    assert list(calm.state) == list(wild.state) == STATE
    assert calm.receipt["loop_delta_l2"] != wild.receipt["loop_delta_l2"]


def test_current_mode_forces_identity_despite_open_w_out():
    result = run(make_weights(w_out_scale=1.0), mode="current")
    assert list(result.state) == STATE
    assert result.receipt["w_out_zero"] is True


def test_open_w_out_moves_state_and_loop_stays_bounded():
    result = run(make_weights(w_out_scale=1.0))
    assert list(result.state) != STATE
    assert all(abs(v) <= 1.0 for v in result.trinity)
    assert all(abs(v) <= 1.0 for v in result.omega)
    assert result.receipt["loop_delta_l2"] > 0.0


def test_start_k_is_four():
    config = DynamicLoopConfig()
    assert config.k_max == 4
    assert config.fixed_k == 4
    result = run(make_weights(halt_b=-20.0))
    assert result.receipt["k_executed"] == 4
    assert result.receipt["stop_reason"] == "k_max"


def test_halting_distribution_remainder_sums_to_one():
    receipt = run(make_weights(halt_b=-1.0)).receipt
    assert sum(receipt["k_distribution"]) == pytest.approx(1.0)
    assert receipt["k_distribution_sum"] == pytest.approx(1.0)
    assert len(receipt["k_distribution"]) == receipt["k_executed"]
    assert len(receipt["halting_lambdas"]) == receipt["k_executed"]
    assert all(0.0 < v < 1.0 for v in receipt["halting_lambdas"])
    assert 1.0 <= receipt["expected_passes"] <= receipt["k_executed"]
    assert receipt["halt_entropy_nats"] >= 0.0


def test_expected_passes_and_entropy_match_distribution():
    receipt = run(make_weights(halt_b=0.0),
                  config=DynamicLoopConfig(halt_threshold=0.9)).receipt
    dist = receipt["k_distribution"]
    assert receipt["expected_passes"] == pytest.approx(
        sum((i + 1) * q for i, q in enumerate(dist)))
    assert receipt["halt_entropy_nats"] == pytest.approx(
        -sum(q * math.log(q) for q in dist if q > 0.0))


def test_cond62_feeds_halting_head_ablation():
    weights = make_weights(cond_halt=0.05)
    correct = run(weights).receipt["halting_lambdas"]
    zero = run(weights, cond=[0.0] * COND_WIDTH,
               present_mask=[False] * COND_WIDTH
               ).receipt["halting_lambdas"]
    shuffled = run(weights, cond=shuffled_cond62(COND)
                   ).receipt["halting_lambdas"]
    assert correct != zero
    assert correct != shuffled


def test_halting_prior_holds_lambda_while_w_out_opens():
    receipt = run(make_weights(halt_b=20.0),
                  config=DynamicLoopConfig(halting_prior_lambda=0.25)
                  ).receipt
    assert receipt["halting_lambdas"] == [0.25] * receipt["k_executed"]
    assert receipt["halting_prior_lambda"] == 0.25


def test_beta_warmup_starts_at_zero():
    assert beta_at(0, 100, 0.01) == 0.0
    assert beta_at(50, 100, 0.01) == pytest.approx(0.005)
    assert beta_at(100, 100, 0.01) == pytest.approx(0.01)
    assert beta_at(500, 100, 0.01) == pytest.approx(0.01)
    assert ponder_loss(0.01, 2.5) == pytest.approx(0.025)
    assert total_loss(3.0, 0.01, 2.5) == pytest.approx(3.025)


def test_ponder_gradient_always_pushes_earlier_halting():
    gradient = ponder_gradient_wrt_lambda([0.2, 0.3, 0.4, 0.5])
    assert all(g <= 0.0 for g in gradient)
    assert gradient[0] < 0.0
    assert gradient[-1] == 0.0
    # Numeric check against E[K] from the remainder distribution.
    def expected(lambdas):
        dist, survival = [], 1.0
        for lam in lambdas:
            dist.append(survival * lam)
            survival *= (1.0 - lam)
        dist[-1] += survival
        return sum((i + 1) * q for i, q in enumerate(dist))

    base = [0.2, 0.3, 0.4, 0.5]
    for m in range(4):
        bumped = list(base)
        bumped[m] += 1e-6
        numeric = (expected(bumped) - expected(base)) / 1e-6
        assert gradient[m] == pytest.approx(numeric, abs=1e-4)


def test_training_soft_mixture_runs_all_passes():
    receipt = run(make_weights(w_out_scale=1.0), phase="training").receipt
    assert receipt["k_executed"] == 4
    assert receipt["stop_reason"] == "soft_mixture_all_passes"
    assert receipt["selected_pass"] is None
    assert sum(receipt["k_distribution"]) == pytest.approx(1.0)


def test_inference_hard_stop_selects_pass():
    receipt = run(make_weights(halt_b=20.0),
                  config=DynamicLoopConfig(k_min=2)).receipt
    assert receipt["k_executed"] == 2
    assert receipt["selected_pass"] == 2
    assert receipt["stop_reason"] == "halt_threshold"


def test_soft_hard_mismatch_is_measured():
    report = compare_soft_hard(
        STATE, TRINITY, COND, make_weights(w_out_scale=1.0, halt_b=0.0))
    assert report["label"] == "SHADOW"
    assert report["output_delta_l2"] >= 0.0
    assert report["hard_k_executed"] >= 1
    assert report["soft_expected_passes"] >= 1.0
    assert "soft_receipt" in report and "hard_receipt" in report


def test_fixed_mode_same_compute_delta_distribution():
    receipt = run(make_weights(halt_b=20.0), mode="fixed").receipt
    assert receipt["k_executed"] == 4
    assert receipt["k_distribution"] == [0.0, 0.0, 0.0, 1.0]
    assert receipt["expected_passes"] == 4.0
    assert receipt["halt_entropy_nats"] == 0.0


def test_ordinary_layer_control_is_parameter_matched():
    weights = make_weights(w_out_scale=1.0)
    loop = run(weights).receipt
    ordinary = run(weights, mode="ordinary_layer").receipt
    assert ordinary["k_executed"] == 1
    assert ordinary["parameter_count"] == loop["parameter_count"]
    assert ordinary["parameter_count"] == parameter_count(weights)


def test_device_k_budget_and_latency_budget():
    receipt = run(make_weights(halt_b=-20.0),
                  config=DynamicLoopConfig(k_max=8, device_k_budget=2)
                  ).receipt
    assert receipt["effective_k_max"] == 2
    assert receipt["k_executed"] == 2
    ticks = iter([0.0, 0.001, 1.0, 1.0, 1.0])
    receipt = run(make_weights(halt_b=-20.0),
                  config=DynamicLoopConfig(latency_budget_ms=10.0),
                  clock=lambda: next(ticks)).receipt
    assert receipt["stop_reason"] == "latency_budget"
    assert receipt["latency_budget_exceeded"] is True
    assert sum(receipt["k_distribution"]) == pytest.approx(1.0)


def test_spectral_guard_rejects_and_accepts():
    weights = dataclasses.replace(
        make_weights(),
        w_hh=[[2.0 if i == j else 0.0 for j in range(DIM)]
              for i in range(DIM)])
    with pytest.raises(ValueError, match="spectral guard"):
        run(weights)
    assert spectral_norm_estimate(
        [[1.0, 0.0], [0.0, 1.0]]) == pytest.approx(1.0, abs=1e-6)
    assert spectral_norm_estimate(
        [[0.0, -1.0], [1.0, 0.0]]) == pytest.approx(1.0, abs=1e-6)
    assert run().receipt["spectral"]["passed"] is True


def test_per_pass_cache_carries_stopped_tokens():
    tokens = [{"state": STATE, "trinity": TRINITY},
              {"state": [0.1, 0.2, -0.3, 0.4], "trinity": TRINITY}]
    report = run_token_batch_shadow(
        tokens, COND, make_weights(halt_b=20.0),
        config=DynamicLoopConfig(k_min=1))
    assert report["token_count"] == 2
    assert report["hebbian_applications_per_token"] == 1
    assert report["cache_estimated_bytes_float64"] > 0
    assert report["per_pass_cache"][0]["cache_entries"] == 2
    # Strong halting stops both at pass 1, so nothing carries.
    assert report["carried_entries_total"] == 0
    slow = run_token_batch_shadow(
        tokens, COND, make_weights(halt_b=-20.0))
    assert slow["k_distribution_by_token"] == [4, 4]
    assert len(slow["per_pass_cache"]) == 4
    assert slow["cache_entries_total"] == 8


def test_receipt_shape_and_shadow_labels():
    receipt = run(present_mask=[True] * COND_WIDTH).receipt
    for key in ("schema", "label", "live_routing", "pin_changed",
                "training_dispatched", "placement", "mode", "phase",
                "w_out_zero", "k_executed", "halting_lambdas",
                "k_distribution", "expected_passes", "halt_entropy_nats",
                "ponder_loss", "state_delta_l2", "spectral", "cond62",
                "cache", "latency_ms"):
        assert key in receipt
    assert receipt["label"] == "SHADOW"
    assert receipt["live_routing"] is False
    assert receipt["pin_changed"] is False
    assert receipt["training_dispatched"] is False
    assert receipt["cond62"]["feeds_halting"] is True
    assert receipt["cache"]["estimated_bytes_float64"] > 0


def test_validation_fails_closed():
    with pytest.raises(ValueError, match="exactly 62"):
        run(cond=COND[:-1])
    with pytest.raises(ValueError, match="54D"):
        run_dynamic_loop_shadow(STATE, TRINITY[:-1], COND, make_weights())
    with pytest.raises(ValueError, match="mode"):
        run(mode="live")
    with pytest.raises(ValueError, match="halting_prior_lambda"):
        run(config=DynamicLoopConfig(halting_prior_lambda=1.5))
    mask = [True] * COND_WIDTH
    mask[3] = False
    cond = list(COND)
    cond[3] = 0.25
    with pytest.raises(ValueError, match="exact zeros"):
        run(cond=cond, present_mask=mask)


def test_shuffled_cond62_keeps_multiset_breaks_slots():
    shuffled = shuffled_cond62(COND)
    assert sorted(shuffled) == sorted(COND)
    assert shuffled != COND


def test_ab_harness_twelve_arms_not_measured():
    report = run_ab_arms(STATE, TRINITY, COND,
                         make_weights(w_out_scale=1.0))
    assert report["arm_count"] == 12
    assert report["current_identity_exact"] is True
    assert report["live_effect_claimed"] is False
    assert report["placement"] == {"after_layer": 46,
                                   "before": "hebbian_memory"}
    combos = {(arm["mode"], arm["cond62_variant"])
              for arm in report["arms"]}
    assert combos == {(mode, variant)
                      for mode in ("current", "fixed", "adaptive",
                                   "ordinary_layer")
                      for variant in ("correct", "shuffled", "zero")}
    for arm in report["arms"]:
        assert arm["metric_status"] == "NOT_MEASURED"
        assert arm["metrics"] == {"copy": None, "recollection": None,
                                  "door": None, "nll": None}
        assert arm["nll_per_expected_pass"] is None
        assert sum(arm["receipt"]["k_distribution"]) == \
            pytest.approx(1.0)


def test_ab_harness_records_scorer_and_loss_per_compute():
    def scorer(state, mode, variant):
        return {"copy": 1.0, "recollection": 0.5, "door": 2, "nll": 4.0}

    report = run_ab_arms(STATE, TRINITY, COND,
                         make_weights(w_out_scale=1.0), scorer=scorer)
    for arm in report["arms"]:
        assert arm["metric_status"] == "MEASURED_BY_CALLER_SCORER"
        assert arm["metrics"]["nll"] == 4.0
        expected = arm["receipt"]["expected_passes"]
        assert arm["nll_per_expected_pass"] == pytest.approx(4.0 / expected)
    fixed = next(arm for arm in report["arms"]
                 if arm["mode"] == "fixed"
                 and arm["cond62_variant"] == "correct")
    assert fixed["nll_per_expected_pass"] == pytest.approx(1.0)

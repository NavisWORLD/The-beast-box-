"""Dynamic-loop shadow layer: identity, bounds, halting, guard, A/B.

Shadow only. These tests prove the layer starts as an exact observer
(alpha zero identity), stays bounded, receipts its halting math, and
rejects a spectrally unsafe block. No live routing is tested because
none exists in the module.
"""
import math

import pytest

from beastbox.dynamic_loop_shadow import (
    COND_WIDTH, DynamicLoopConfig, DynamicLoopWeights,
    run_ab_arms, run_dynamic_loop_shadow, shuffled_cond62,
    spectral_norm_estimate)

DIM = 4
STATE = [0.25, -0.5, 0.0, 0.75]
COND = [((i % 9) - 4) / 8.0 for i in range(COND_WIDTH)]


def make_weights(scale=0.5, halt_b=0.0):
    w_state = [[scale if i == j else 0.0 for j in range(DIM)]
               for i in range(DIM)]
    w_cond = [[0.01 * ((i + j) % 5 - 2) for j in range(COND_WIDTH)]
              for i in range(DIM)]
    return DynamicLoopWeights(
        w_state=w_state, w_cond=w_cond,
        bias=[0.05, -0.05, 0.0, 0.1],
        halt_w=[0.3, -0.2, 0.1, 0.0], halt_b=halt_b)


def test_alpha_zero_default_is_exact_identity():
    result = run_dynamic_loop_shadow(STATE, COND, make_weights())
    assert list(result.state) == STATE
    assert result.receipt["alpha"] == 0.0
    assert result.receipt["alpha_zero_identity_exact"] is True
    assert result.receipt["state_delta_l2"] == 0.0
    assert result.receipt["state_delta_max_abs"] == 0.0


def test_alpha_zero_identity_at_bounds_and_any_cond():
    state = [1.0, -1.0, 0.0, -0.0]
    for cond in (COND, [0.0] * COND_WIDTH, shuffled_cond62(COND)):
        result = run_dynamic_loop_shadow(
            state, cond, make_weights(scale=1.0),
            config=DynamicLoopConfig(alpha=0.0, k_max=16))
        assert list(result.state) == state


def test_alpha_zero_mode_forces_identity_despite_config_alpha():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(),
        config=DynamicLoopConfig(alpha=0.9), mode="alpha_zero")
    assert list(result.state) == STATE
    assert result.receipt["alpha"] == 0.0


def test_nonzero_alpha_moves_state_and_stays_bounded():
    weights = make_weights(scale=1.0)
    weights = DynamicLoopWeights(
        w_state=weights.w_state,
        w_cond=[[10.0] * COND_WIDTH for _ in range(DIM)],
        bias=[5.0] * DIM, halt_w=weights.halt_w, halt_b=0.0)
    result = run_dynamic_loop_shadow(
        STATE, COND, weights,
        config=DynamicLoopConfig(alpha=1.0, k_max=32, halt_threshold=1.0))
    assert list(result.state) != STATE
    assert all(abs(v) <= 1.0 for v in result.state)
    assert result.receipt["bounded"] is True
    assert result.receipt["output_max_abs"] <= 1.0


def test_halting_distribution_sums_and_expected_k_bounds():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=-1.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=8))
    receipt = result.receipt
    assert sum(receipt["halt_distribution"]) == pytest.approx(1.0)
    assert receipt["halt_distribution_sum"] == pytest.approx(1.0)
    assert len(receipt["halt_distribution"]) == receipt["k_executed"]
    assert len(receipt["halt_probabilities"]) == receipt["k_executed"]
    assert all(0.0 < p < 1.0 for p in receipt["halt_probabilities"])
    assert 1.0 <= receipt["expected_k"] <= receipt["k_executed"]
    assert receipt["halt_entropy_nats"] >= 0.0


def test_halting_entropy_matches_distribution():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=0.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=8, halt_threshold=0.9))
    dist = result.receipt["halt_distribution"]
    expected = -sum(q * math.log(q) for q in dist if q > 0.0)
    assert result.receipt["halt_entropy_nats"] == pytest.approx(expected)
    expected_k = sum((i + 1) * q for i, q in enumerate(dist))
    assert result.receipt["expected_k"] == pytest.approx(expected_k)


def test_strong_halt_signal_stops_at_k_min():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=20.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=8, k_min=2))
    assert result.receipt["k_executed"] == 2
    assert result.receipt["stop_reason"] == "halt_threshold"


def test_weak_halt_signal_runs_to_k_max():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=-20.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=6))
    assert result.receipt["k_executed"] == 6
    assert result.receipt["stop_reason"] == "k_max"
    assert sum(result.receipt["halt_distribution"]) == pytest.approx(1.0)


def test_fixed_mode_runs_exactly_fixed_k_with_delta_distribution():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=20.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=8, fixed_k=3),
        mode="fixed")
    assert result.receipt["k_executed"] == 3
    assert result.receipt["halt_distribution"] == [0.0, 0.0, 1.0]
    assert result.receipt["expected_k"] == 3.0
    assert result.receipt["halt_entropy_nats"] == 0.0
    assert result.receipt["stop_reason"] == "fixed_k"


def test_device_k_budget_caps_k_max():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=-20.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=16, device_k_budget=3))
    assert result.receipt["effective_k_max"] == 3
    assert result.receipt["k_executed"] == 3


def test_spectral_guard_rejects_expansive_block():
    with pytest.raises(ValueError, match="spectral guard"):
        run_dynamic_loop_shadow(
            STATE, COND, make_weights(scale=2.0),
            config=DynamicLoopConfig(alpha=0.5))
    assert spectral_norm_estimate(
        [[2.0, 0.0], [0.0, 0.5]]) == pytest.approx(2.0, abs=1e-6)


def test_spectral_guard_accepts_identity_and_rotation():
    identity = [[1.0 if i == j else 0.0 for j in range(DIM)]
                for i in range(DIM)]
    assert spectral_norm_estimate(identity) == pytest.approx(1.0, abs=1e-6)
    rotation = [[0.0, -1.0], [1.0, 0.0]]
    assert spectral_norm_estimate(rotation) == pytest.approx(1.0, abs=1e-6)
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(scale=1.0),
        config=DynamicLoopConfig(alpha=0.5))
    assert result.receipt["spectral"]["passed"] is True
    assert result.receipt["spectral"]["limit"] == 1.0


def test_receipt_shape_and_shadow_labels():
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(),
        config=DynamicLoopConfig(alpha=0.25),
        present_mask=[True] * COND_WIDTH)
    receipt = result.receipt
    for key in ("schema", "label", "live_routing", "pin_changed",
                "training_dispatched", "mode", "alpha", "k_executed",
                "halt_probabilities", "halt_distribution", "expected_k",
                "halt_entropy_nats", "state_delta_l2",
                "state_delta_max_abs", "spectral", "cond62",
                "latency_ms"):
        assert key in receipt
    assert receipt["label"] == "SHADOW"
    assert receipt["live_routing"] is False
    assert receipt["pin_changed"] is False
    assert receipt["training_dispatched"] is False
    assert receipt["cond62"]["width"] == COND_WIDTH
    assert receipt["cond62"]["present_count"] == COND_WIDTH
    assert receipt["latency_ms"] >= 0.0


def test_latency_budget_stops_and_receipts():
    ticks = iter([0.0, 0.001, 1.0, 1.0, 1.0])
    result = run_dynamic_loop_shadow(
        STATE, COND, make_weights(halt_b=-20.0),
        config=DynamicLoopConfig(alpha=0.5, k_max=8,
                                 latency_budget_ms=10.0),
        clock=lambda: next(ticks))
    assert result.receipt["stop_reason"] == "latency_budget"
    assert result.receipt["latency_budget_exceeded"] is True
    assert sum(result.receipt["halt_distribution"]) == pytest.approx(1.0)


def test_cond62_validation_fails_closed():
    with pytest.raises(ValueError, match="exactly 62"):
        run_dynamic_loop_shadow(STATE, COND[:-1], make_weights())
    bad = list(COND)
    bad[0] = 1.5
    with pytest.raises(ValueError, match=r"\[-1, 1\]"):
        run_dynamic_loop_shadow(STATE, bad, make_weights())
    mask = [True] * COND_WIDTH
    mask[3] = False
    cond = list(COND)
    cond[3] = 0.25
    with pytest.raises(ValueError, match="exact zeros"):
        run_dynamic_loop_shadow(STATE, cond, make_weights(),
                                present_mask=mask)


def test_config_validation_fails_closed():
    with pytest.raises(ValueError, match="alpha"):
        run_dynamic_loop_shadow(
            STATE, COND, make_weights(),
            config=DynamicLoopConfig(alpha=1.5))
    with pytest.raises(ValueError, match="mode"):
        run_dynamic_loop_shadow(STATE, COND, make_weights(), mode="live")


def test_shuffled_cond62_keeps_multiset_breaks_slots():
    shuffled = shuffled_cond62(COND)
    assert sorted(shuffled) == sorted(COND)
    assert shuffled != COND
    assert len(shuffled) == COND_WIDTH


def test_ab_harness_receipt_shape_nine_arms_not_measured():
    report = run_ab_arms(
        STATE, COND, make_weights(),
        config=DynamicLoopConfig(alpha=0.5, fixed_k=3))
    assert report["schema"] == "beastbox-dynamic-loop-shadow-ab/v1"
    assert report["label"] == "SHADOW"
    assert report["live_effect_claimed"] is False
    assert report["arm_count"] == 9
    assert report["alpha_zero_identity_exact"] is True
    combos = {(arm["mode"], arm["cond62_variant"])
              for arm in report["arms"]}
    assert combos == {(mode, variant)
                      for mode in ("fixed", "dynamic", "alpha_zero")
                      for variant in ("correct", "shuffled", "zero")}
    for arm in report["arms"]:
        assert arm["metric_status"] == "NOT_MEASURED"
        assert arm["metrics"] == {"copy": None, "recollection": None,
                                  "door": None, "nll": None}
        assert arm["receipt"]["label"] == "SHADOW"
        assert sum(arm["receipt"]["halt_distribution"]) == \
            pytest.approx(1.0)
    shuffled = [arm for arm in report["arms"]
                if arm["cond62_variant"] == "shuffled"]
    assert all(arm["cond62_label"] == "DERIVED" for arm in shuffled)


def test_ab_harness_records_caller_scorer_metrics():
    def scorer(state, mode, variant):
        return {"copy": 1.0, "recollection": 0.5, "door": 2,
                "nll": 3.25, "ignored": True}

    report = run_ab_arms(
        STATE, COND, make_weights(),
        config=DynamicLoopConfig(alpha=0.5), scorer=scorer)
    for arm in report["arms"]:
        assert arm["metric_status"] == "MEASURED_BY_CALLER_SCORER"
        assert arm["metrics"] == {"copy": 1.0, "recollection": 0.5,
                                  "door": 2, "nll": 3.25}

"""Measurement contracts only: versioned readout must not change motion."""
import json
import math

import numpy as np
import pytest

from scripts.zeref_motion_receipt import spectral_guard
from world.her54_oscillator import HER54Engine, condition_measurements


def test_entropy_is_not_amplitude_or_temporal_novelty():
    state = np.full(54, 0.25)
    m = condition_measurements(state)
    tiny = condition_measurements(state * 1e-100)
    assert m["entropy54_nats"] == pytest.approx(math.log(54))
    assert tiny["entropy54_nats"] == pytest.approx(m["entropy54_nats"])
    assert tiny["amplitude_rms"] == pytest.approx(2.5e-101, abs=0)
    assert tiny["amplitude_mean_abs"] < m["amplitude_mean_abs"]
    zero = condition_measurements(np.zeros(54))
    assert zero["entropy54_nats"] is None
    assert zero["entropy54_status"] == "zero_mass"
    assert zero["amplitude_peak_abs"] == 0
    assert m["window"]["samples"] == 1
    assert m["window"]["condition_rms_delta"] is None
    flipped = condition_measurements(-state, state, elapsed_s=0.01)
    assert flipped["entropy54_nats"] == pytest.approx(m["entropy54_nats"])
    assert flipped["window"] == {
        "samples": 2, "elapsed_s": 0.01, "condition_rms_delta": 0.5}
    with pytest.raises(ValueError):
        condition_measurements(state, state, elapsed_s=0.0)
    with pytest.raises(ValueError):
        condition_measurements([float("nan")] * 54)


def _legacy_step(engine, drive12, drive42, apply_noise):
    """The pre-v2 RK4/noise/fold recurrence, as an independent replay oracle."""
    ext12 = engine._bounded_drive(drive12, (8, 12))
    ext42 = engine._bounded_drive(drive42, (8, 42))
    h, t = engine.dt * engine.step_scale, engine.time
    k1 = engine._derivatives(engine.x12, engine.x42, t, ext12, ext42)
    k2 = engine._derivatives(engine.x12 + 0.5*h*k1[0],
                             engine.x42 + 0.5*h*k1[1],
                             t + 0.5*h, ext12, ext42)
    k3 = engine._derivatives(engine.x12 + 0.5*h*k2[0],
                             engine.x42 + 0.5*h*k2[1],
                             t + 0.5*h, ext12, ext42)
    k4 = engine._derivatives(engine.x12 + h*k3[0], engine.x42 + h*k3[1],
                             t + h, ext12, ext42)
    engine.x12 += (h/6.0)*(k1[0] + 2.0*k2[0] + 2.0*k3[0] + k4[0])
    engine.x42 += (h/6.0)*(k1[1] + 2.0*k2[1] + 2.0*k3[1] + k4[1])
    pre_noise = engine._energy_metric(engine.x12, engine.x42)
    if apply_noise and engine.noise_sigma:
        engine.x12 += engine.rng.normal(0.0, engine.noise_sigma, engine.x12.shape)
        engine.x42 += engine.rng.normal(0.0, engine.noise_sigma, engine.x42.shape)
    pre_fold = engine._energy_metric(engine.x12, engine.x42)
    engine.x12 = np.tanh(engine.x12)
    engine.x42 = np.tanh(engine.x42)
    engine.time += h
    engine.steps += 1
    return pre_noise, pre_fold


def test_energy_stages_and_trajectory_are_exact_against_legacy_replay():
    live, reference = HER54Engine(seed=7), HER54Engine(seed=7)
    for i in range(32):
        drive = 0.2 * np.sin(i)
        ext12, ext42 = np.full((8, 12), drive), np.full((8, 42), -drive)
        prior = live.snapshot()
        assert prior.measurement_v2["energy"]["rk4_pre_noise"] is None
        apply_noise = i % 2 == 0
        nxt = live.step(ext12, ext42, apply_noise=apply_noise)
        legacy_rk4, legacy_noisy = _legacy_step(reference, ext12, ext42, apply_noise)
        assert np.array_equal(live.x12, reference.x12)
        assert np.array_equal(live.x42, reference.x42)
        assert live.rng.bit_generator.state == reference.rng.bit_generator.state
        assert live.steps == reference.steps
        if i == 5:
            live.e_target = live._energy_metric(live.x12, live.x42)
            reference.e_target = reference._energy_metric(reference.x12, reference.x42)
        v2 = nxt.measurement_v2
        assert v2["schema"] == "beastbox-her54-measurement/v2"
        assert (v2["label"], v2["state_label"]) == ("DERIVED", "SIMULATED")
        assert v2["condition"]["window"]["samples"] == 2
        assert v2["condition"]["window"]["condition_rms_delta"] == pytest.approx(
            np.sqrt(np.mean((prior.condition54 - nxt.condition54)**2)))
        e = v2["energy"]
        assert e["prior_post_fold"] == prior.energy_measured
        assert e["rk4_pre_noise"] == legacy_rk4 == nxt.energy_deterministic
        assert e["post_noise_pre_fold"] == legacy_noisy
        assert e["post_fold"] == nxt.energy_measured <= e["post_noise_pre_fold"]
        assert e["noise_applied"] is apply_noise
        if not apply_noise:
            assert e["post_noise_pre_fold"] == e["rk4_pre_noise"]
        json.dumps(v2, allow_nan=False)


def test_spectral_radius_does_not_claim_contraction_for_shear():
    p = np.array([[1.0, 2.0], [0.0, 1.0]])
    result = spectral_guard(p)
    assert result["rho"] == 1.0
    assert result["sigma_max"] == pytest.approx(1 + math.sqrt(2))
    assert result["strict_global_contraction_sufficient"] is False
    assert spectral_guard(0.5 * np.eye(2))["strict_global_contraction_sufficient"]
    assert not spectral_guard(np.eye(2))["strict_global_contraction_sufficient"]
    with pytest.raises(ValueError):
        spectral_guard([[1.0, float("nan")], [0.0, 1.0]])
    with pytest.raises(ValueError):
        spectral_guard([[1.0, 2.0]])


def test_actual_onyxx_bridge_carries_v2_without_changing_restore_schema():
    from scripts.zeref_onyxx_layer import run_her54_bridge, _canonical_hash
    from scripts.zeref_onyxx_meta import build_meta
    first, state = run_her54_bridge([0.0]*54, cycle_tick=1)
    second, next_state = run_her54_bridge([0.0]*54, state, cycle_tick=2)
    assert state["schema"] == next_state["schema"] == "zeref-her54-state/v1"
    assert second["parent_state_sha256"] == first["output_state_sha256"]
    assert second["output_state_sha256"] == _canonical_hash(next_state)
    assert second["measurement_v2"]["energy"]["prior_post_fold"] == first["energy_measured"]
    record = {
        "schema": "zeref-onyxx-layer-cycle/v1",
        "chain_verified": True, "tick": 2, "chain_seq": 2,
        "chain_head": "a"*64, "mode": "heartbeat", "appetite": {},
        "her54": second,
        "world_spark": {"condition54": [0.0]*54, "state12": [0.0]*12,
                        "info": {"steps": 2, "p": 1.0}},
    }
    meta = build_meta(record, "1", "owner/repo", "a"*40,
                      "b"*64, "genesis", generated_at="2026-12-27T00:00:00Z")
    assert meta["her54"]["measurement_v2"] == second["measurement_v2"]
    record["her54"] = dict(second)
    record["her54"].pop("measurement_v2")
    old_meta = build_meta(record, "1", "owner/repo", "a"*40,
                          "b"*64, "genesis", generated_at="2026-12-27T00:00:00Z")
    assert old_meta["her54"]["measurement_v2"] is None

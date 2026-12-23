"""Contract tests for the prime-spectral projection definition.

Bounds, centering, diversity, deterministic recompute and the decay
schedule are the contract. The gate stays unconditioned and the mouth
is not wired by this module; the receipt must say so.
"""
import json
import math
from pathlib import Path

import numpy as np
import pytest

from world.prime_spectral_projection import (
    BODY_WIDTH,
    FEATURE_WIDTH,
    PRIME_BASIS,
    PrimeSpectralState,
    bias_at,
    conditioning_receipt,
    decay_half_life,
    project_distribution,
    raw_features,
    synapse_matrix,
)

ROOT = Path(__file__).resolve().parents[1]
RECORDED_JOBS = {"ibm_fez": 1479, "ibm_kingston": 295,
                 "ibm_marrakesh": 322, "ibm_torino": 6}


def test_prime_basis_and_shapes():
    assert PRIME_BASIS == (2, 3, 5, 7, 11, 13)
    assert raw_features(1).shape == (FEATURE_WIDTH,)
    assert synapse_matrix().shape == (BODY_WIDTH, FEATURE_WIDTH)
    assert np.max(np.abs(synapse_matrix())) <= 1.0 / FEATURE_WIDTH


def test_uniform_distribution_projects_to_zero_and_no_drive():
    phi = project_distribution([25, 25, 25, 25])
    assert np.allclose(phi, 0.0, atol=1e-15)  # uniform cancels to zero
    state = PrimeSpectralState(phi)
    out = state.run(16)
    assert np.allclose(out["first_b"], 0.0)
    assert np.allclose(out["N"], 0.0)


def test_projection_bounded_centered_and_diverse():
    distributions = [
        [1479, 295, 322, 6],
        [40, 50, 20, 40, 20, 30, 26, 30],
        [100, 1, 1, 1],
        [1, 1, 1, 100],
        [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130],
    ]
    phis = [project_distribution(d) for d in distributions]
    for phi in phis:
        assert phi.shape == (54,)
        assert np.isfinite(phi).all()
        assert np.max(np.abs(phi)) <= 1.0
        b0 = bias_at(phi, 0)
        assert abs(float(np.mean(b0))) < 1e-12  # centered exactly
        assert np.max(np.abs(b0)) <= 1.0
    for i in range(len(phis)):
        for j in range(i + 1, len(phis)):
            assert np.linalg.norm(phis[i] - phis[j]) > 0.05


def test_bias_decays_on_schedule_while_hebbian_learns():
    phi = project_distribution(RECORDED_JOBS)
    b0 = bias_at(phi, 0)
    for t in (1, 7, 14, 64):
        assert np.allclose(bias_at(phi, t), b0 * 0.95 ** t)
    assert abs(np.linalg.norm(bias_at(phi, 14)) / np.linalg.norm(b0) - 0.5) < 0.05
    assert decay_half_life(0.95) == pytest.approx(math.log(2) / -math.log(0.95))
    state = PrimeSpectralState(phi, eta=0.01)
    p_before = state.P.copy()
    for _ in range(500):
        out = state.step()
        assert np.max(np.abs(out["N"])) <= 1.0
        assert np.max(np.abs(out["b_t"])) <= 1.0
    assert not np.allclose(state.P, p_before)  # Hebbian P learned
    assert np.linalg.norm(state.P, ord=2) <= 1.0 + 1e-9  # rho(P) <= 1


def test_deterministic_recompute_and_label_carried_exactly():
    one = conditioning_receipt(RECORDED_JOBS, label="RECORDED", source="test")
    two = conditioning_receipt(RECORDED_JOBS, label="RECORDED", source="test")
    assert one == two
    assert one["label"] == "RECORDED"
    assert one["gate_conditioned"] is False
    assert one["mouth_wired"] is False
    assert len(one["phi54"]) == 54
    assert len(one["condition54_prime"]) == 54
    assert len(one["b0"]) == 42 and len(one["N42"]) == 42
    assert one["condition54_max_abs"] <= 1.0
    assert abs(one["b0_mean"]) < 1e-12
    with pytest.raises(ValueError):
        conditioning_receipt(RECORDED_JOBS, label="LIVE_QUANTUM", source="test")


def test_counts_mapping_order_is_canonical():
    shuffled = {"111": 30, "000": 40, "010": 20, "001": 50,
                "110": 26, "011": 40, "101": 30, "100": 20}
    ordered = dict(sorted(shuffled.items()))
    assert np.allclose(project_distribution(shuffled),
                       project_distribution(ordered), atol=0.0)


def test_landed_receipt_recomputes_from_recorded_source():
    after = json.loads((ROOT / "evidence/zeref-recorded-boom-001/respark/after.json")
                       .read_text(encoding="utf-8"))
    jobs = after["spark"]["heart_seed_latest"]["jobs_per_device"]
    assert jobs == RECORDED_JOBS
    landed = json.loads((ROOT / "evidence/zeref-prime-spectral/receipt.json")
                        .read_text(encoding="utf-8"))
    recomputed = conditioning_receipt(
        jobs, label="RECORDED",
        source="evidence/zeref-recorded-boom-001/respark/after.json "
               "spark.heart_seed_latest.jobs_per_device")
    for key in ("phi54", "b0", "N42", "condition54_prime"):
        # Float recompute tolerance: libm cos/log may differ by an ulp
        # across platforms. The receipt hash covers the canonical input
        # and parameters, so it must match exactly.
        assert np.allclose(landed[key], recomputed[key], rtol=0.0, atol=1e-12)
    assert landed["receipt_sha256"] == recomputed["receipt_sha256"]
    assert landed["input_counts"] == {k: jobs[k] for k in sorted(jobs)}

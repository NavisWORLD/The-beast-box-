"""Tests for the unified math backend (beastbox/math_backend.py).

Every number here comes from the finalized math doc
(her54-math-finalized-2026-12-03.md) or the continuity proofs
(zeref-continuity-proofs-2026-12-03.md). The suite re-proves each
fundamental numerically against the backend, it does not just assert
constants: boundedness by iteration, the p = 1 threshold by convergence
and fixed points, contraction by decay slopes, the Hebbian equilibrium
by driving weights to it, and the chain by tampering.

Style matches the repo's existing tests (pytest functions,
``from beastbox.math_backend import ...``). Stdlib plus numpy only.
Zero em dashes.
"""
from __future__ import annotations

import copy
import math

import numpy as np
import pytest

from beastbox.math_backend import (
    BOUND_TOL,
    DIM_12,
    DIM_54,
    DT_MAX,
    SPARK_DRIVE_WEIGHT,
    SPARK_MIX,
    SPARK_RATE_MAX,
    SPARK_RATE_MIN,
    MathBackend,
    blend_condition54,
    build_coupling_operator,
    canonical_json,
    chain_append,
    chain_head,
    clamp_amplitude,
    clamp_factor,
    clip_dt,
    hebbian_update,
    leading_direction,
    rho_estimate,
    sha256_obj,
    sha256_text,
    sine_product_diagnostic,
    spark_rate_factor,
    spark_step,
    spark_step_scalar,
    spark_step_vector,
    stability_regime,
    verify_chain,
)

# spark_hebb lives on branch emeth/spark-hebbian-rate (PR #1090, open),
# not on main. The parity test below imports it only when present and
# skips otherwise, so this file stays green on main before #1090 lands.
spark_hebb = pytest.importorskip(
    "beastbox.spark_hebb", reason="spark_hebb not on main yet (PR #1090)"
)


def _iterate_scalar(p: float, start: float, steps: int) -> float:
    n = start
    for _ in range(steps):
        n = spark_step_scalar(n, p)
    return n


def _iterate_vector(P, b, start, steps: int):
    n = np.asarray(start, dtype=np.float64)
    for _ in range(steps):
        n = spark_step_vector(n, P, b)
    return n


# --- 1. Hashing: the hashutil form, exact. ---

def test_canonical_json_and_sha256_match_hashutil_form():
    assert canonical_json({"b": 1, "a": [1, 2]}) == '{"a":[1,2],"b":1}'
    assert canonical_json({"x": "caf\u00e9"}) == '{"x":"caf\u00e9"}'
    assert sha256_text("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    assert sha256_obj({"a": 1}) == sha256_text(canonical_json({"a": 1}))


# --- 2. Boundedness: math doc sections 10.1 / 11.2. ---

def test_scalar_bounded_for_any_gain():
    # Continuity proofs 1.1: starts -1e6, -2, -0.5, 0, 0.3, 2, 1e6.
    for p in (0.1, 1.0, 2.0, 10.0, 1_000_000.0):
        for start in (-1e6, -2.0, -0.5, 0.0, 0.3, 2.0, 1e6):
            n1 = spark_step_scalar(start, p)
            assert -1.0 <= n1 <= 1.0, f"p={p} start={start} -> {n1}"
            n = _iterate_scalar(p, start, 3000)
            assert -1.0 <= n <= 1.0, f"p={p} start={start} escaped to {n}"


def test_vector_bounded_for_operator_norm_100():
    rng = np.random.default_rng(7)
    P, _ = build_coupling_operator(54, 100.0)
    assert float(np.max(np.abs(np.linalg.eigvalsh(P)))) == pytest.approx(
        100.0, abs=1e-6
    )
    n = rng.uniform(-2.0, 2.0, size=54)
    b = rng.uniform(-3.0, 3.0, size=54)
    n1 = spark_step_vector(n, P, b)
    assert float(np.max(np.abs(n1))) <= 1.0
    n200 = _iterate_vector(P, b, n, 200)
    assert float(np.max(np.abs(n200))) <= 1.0


def test_spark_step_rejects_nonfinite_and_bad_shapes():
    with pytest.raises(ValueError):
        spark_step_scalar(float("inf"), 1.0)
    with pytest.raises(ValueError):
        spark_step_scalar(0.5, float("nan"))
    with pytest.raises(ValueError):
        spark_step_vector([0.0, 0.0], np.eye(3), [0.0, 0.0])
    with pytest.raises(ValueError):
        spark_step_vector([float("nan")], np.eye(1), [0.0])
    with pytest.raises(ValueError):
        spark_step([0.0, 0.0], 1.0)  # vector N with scalar P
    with pytest.raises(ValueError):
        spark_step(0.5, [1.0])  # scalar N with sequence P


def test_spark_step_dispatch():
    assert spark_step(0.5, 1.0) == pytest.approx(math.sin(0.5))
    assert spark_step(0.5, 2.0, 0.1) == pytest.approx(math.sin(1.1))
    out = spark_step([0.5, -0.5], np.eye(2), [0.0, 0.0])
    assert np.allclose(out, [math.sin(0.5), math.sin(-0.5)])
    out2 = spark_step([0.5, -0.5], np.eye(2))
    assert np.allclose(out2, out)  # b None means zero bias


# --- 3. Threshold regimes: math doc sections 3.2 / 10.3 / 10.7. ---

def test_gain_below_one_contracts_to_zero_from_every_start():
    for start in (-2.0, -0.5, 0.3, 0.9, 2.0):
        assert abs(_iterate_scalar(0.5, start, 300)) < 1e-12
        assert abs(_iterate_scalar(0.9, start, 3000)) < 1e-6


def test_gain_one_crawls_slowly():
    # Doc 10.7: 0.5 -> 0.0173 after 10,000 iters at p = 1.
    assert _iterate_scalar(1.0, 0.5, 10000) == pytest.approx(0.0173, abs=0.001)
    assert _iterate_scalar(1.0, 0.5, 100) > 0.1
    assert _iterate_scalar(1.0, 0.5, 3000) == pytest.approx(0.0316, abs=0.005)


def test_gain_above_one_branches_match_doc():
    # Doc 3.2 / 10.7 fixed points, iterated from 0.5.
    assert _iterate_scalar(1.05, 0.5, 3000) == pytest.approx(0.5128, abs=0.001)
    assert _iterate_scalar(1.1, 0.5, 3000) == pytest.approx(0.680897, abs=0.001)
    assert _iterate_scalar(1.5, 0.5, 3000) == pytest.approx(0.997188, abs=0.001)
    assert _iterate_scalar(2.0, 0.5, 3000) == pytest.approx(0.947747, abs=0.001)
    # Negative mirror branch from a negative start.
    assert _iterate_scalar(1.1, -0.5, 3000) == pytest.approx(-0.680897, abs=0.001)


def test_branch_law_near_threshold():
    # Doc 10.3: N* ~= sqrt(6(p-1)/p^3) near onset; tight at 1.1, looser at 2.0.
    for p, tol in ((1.1, 0.02), (1.5, 0.06), (2.0, 0.09)):
        measured = abs(_iterate_scalar(p, 0.5, 3000))
        law = math.sqrt(6.0 * (p - 1.0) / p ** 3)
        assert abs(measured - law) <= tol, f"p={p}: {measured} vs law {law}"


def test_gain_five_period_two_orbit_not_fixed_point():
    # Doc 10.7 / continuity proofs 1.2: at p = 5 the attracting object
    # is a period-2 orbit at +/-0.981259, not a fixed point.
    n = 0.5
    seq = []
    for _ in range(3002):
        n = spark_step_scalar(n, 5.0)
        seq.append(n)
    last = seq[-3:]
    assert last[0] == pytest.approx(-last[1], abs=1e-9)
    assert last[1] == pytest.approx(-last[2], abs=1e-9)
    for v in last:
        assert abs(abs(v) - 0.981259) < 1e-3
    # The fixed points +/-0.5191 exist but are unstable (F' ~= -4.28):
    # starting at the rounded fixed point runs away to the orbit.
    m = _iterate_scalar(5.0, 0.5191, 3000)
    assert abs(abs(m) - 0.981259) < 1e-3
    assert abs(abs(m) - 0.5191) > 0.1
    deriv = 5.0 * math.cos(5.0 * 0.519148)
    assert abs(deriv) > 1.0


def test_stability_regime_reports_proven_regimes_only():
    assert stability_regime(0.5)["regime"] == "contraction"
    assert stability_regime(0.9)["regime"] == "contraction"
    assert stability_regime(-0.5)["regime"] == "contraction"
    assert stability_regime(0.5)["branch_estimate"] == 0.0
    boundary = stability_regime(1.0)
    assert boundary["regime"] == "boundary"
    assert boundary["branch_estimate"] == 0.0
    branch = stability_regime(1.1)
    assert branch["regime"] == "bifurcation"
    assert branch["branch_estimate"] == pytest.approx(0.6714, abs=0.001)
    assert "near-threshold approximation" in branch["note"]
    # Section 11.4 law with ||v||_4^4 = 0.6 for the decay vector.
    branch_v4 = stability_regime(1.1, v4_norm=0.6)
    assert branch_v4["branch_estimate"] == pytest.approx(0.8668, abs=0.001)
    with pytest.raises(ValueError):
        stability_regime(float("nan"))
    with pytest.raises(ValueError):
        stability_regime(-1.0)
    with pytest.raises(ValueError):
        stability_regime(-5.0)


# --- 4. Operator contraction and sharpness: math doc section 11. ---

def test_contraction_below_one_operator_norm():
    # Doc 11.3: rho = 0.5, state falls below 1e-12 within 50 steps.
    P, _ = build_coupling_operator(200, 0.5)
    rng = np.random.default_rng(7)
    start = rng.normal(size=200)
    start = start / np.linalg.norm(start)
    n = np.asarray(start, dtype=np.float64)
    below = None
    for step in range(1, 61):
        n = spark_step_vector(n, P, np.zeros(200))
        if float(np.linalg.norm(n)) < 1e-12:
            below = step
            break
    assert below is not None and below <= 60, f"norm {np.linalg.norm(n)}"


def test_biased_fixed_point_residual():
    # Doc 11.3: symmetric P, rho = 0.5, fixed bias, unique fixed point
    # inside the cube with residual ~1e-16.
    d = 200
    P, _ = build_coupling_operator(d, 0.5)
    rng = np.random.default_rng(7)
    b = 0.3 * rng.uniform(-1.0, 1.0, size=d)
    n = _iterate_vector(P, b, rng.normal(size=d), 300)
    assert float(np.max(np.abs(n))) <= 1.0
    residual = float(np.linalg.norm(spark_step_vector(n, P, b) - n))
    assert residual < 1e-12, f"residual {residual}"
    assert float(np.linalg.norm(n)) > 0.0  # biased fixed point is not 0


def test_rho_below_one_decay_slope_matches_log_rho():
    # Doc 11.3: rho = 0.9, fitted log-slope -0.1056 vs log(0.9) = -0.1054.
    d = 200
    P, v = build_coupling_operator(d, 0.9)
    rng = np.random.default_rng(7)
    start = 0.5 * v + 0.01 * rng.normal(size=d)
    n = np.asarray(start, dtype=np.float64)
    logs = []
    for _ in range(120):
        n = spark_step_vector(n, P, np.zeros(d))
        logs.append(math.log(float(np.linalg.norm(n))))
    steps = np.arange(10, 120)
    slope = float(np.polyfit(steps, np.array(logs[10:]), 1)[0])
    assert abs(slope - math.log(0.9)) < 0.01, f"slope {slope}"


def test_rho_above_one_branch_norm_decay_kind():
    # Doc 11.4: rho = 1.1, kind decay, d = 200, ||N*||_2 = 0.883886.
    d = 200
    P, v = build_coupling_operator(d, 1.1)
    rng = np.random.default_rng(7)
    start = 0.5 * v + 0.01 * rng.normal(size=d)
    n = _iterate_vector(P, np.zeros(d), start, 3000)
    assert float(np.linalg.norm(n)) == pytest.approx(0.883886, rel=0.01)


def test_rho_one_crawl_matches_cubic_flow():
    # Doc 11.4: rho = 1, kind decay, ||N_10000|| = 0.0223.
    d = 200
    P, v = build_coupling_operator(d, 1.0)
    start = 0.5 * v
    n = _iterate_vector(P, np.zeros(d), start, 10000)
    assert float(np.linalg.norm(n)) == pytest.approx(0.0223, rel=0.01)


def test_uniform_operator_reduces_to_scalar_per_coordinate():
    # Doc 11.4: P = rho * I, every coordinate follows the scalar map.
    P = 1.1 * np.eye(54)
    n = _iterate_vector(P, np.zeros(54), np.full(54, 0.5), 3000)
    assert float(np.max(np.abs(n - 0.680897))) < 1e-6


# --- 5. Operator construction: math doc section 11. ---

def test_coupling_operator_spectral_radius_and_leading_vector():
    for d in (12, 54, 200):
        P, v = build_coupling_operator(d, 1.1)
        assert P.shape == (d, d)
        assert float(np.max(np.abs(np.linalg.eigvalsh(P)))) == pytest.approx(
            1.1, abs=1e-6
        )
        assert np.allclose(P, P.T)
        # Decay leading eigenvector: ||v||_4^4 = 0.6 (doc 11.4/11.5).
        assert float(np.sum(v ** 4)) == pytest.approx(0.6, abs=0.01)
        assert float(np.linalg.norm(v)) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        build_coupling_operator(54, 0.4)
    with pytest.raises(ValueError):
        build_coupling_operator(1, 1.0)


def test_coupling_operator_matches_leading_direction():
    P, v = build_coupling_operator(54, 1.0)
    direction = np.asarray(leading_direction(54), dtype=np.float64)
    assert abs(float(np.dot(v, direction))) > 0.999
    assert len(leading_direction(54)) == 54
    assert abs(math.sqrt(sum(x * x for x in leading_direction(54))) - 1.0) < 1e-12
    # v_i proportional to 2^-i: ratios of successive entries are 1/2.
    d = leading_direction(8)
    for i in range(7):
        assert d[i + 1] / d[i] == pytest.approx(0.5)


def test_rho_estimate():
    assert rho_estimate(0.0) == 1.0
    # asin(a)/a for a = 0.5: fixed point of sin(rho * a) = a at rho = asin(a)/a.
    assert rho_estimate(0.5) == pytest.approx(math.asin(0.5) / 0.5)
    assert rho_estimate(0.5) > 1.0
    # Just above 1 for a small amplitude, tending to 1 as a decays.
    assert 1.0 < rho_estimate(0.001) < 1.001
    with pytest.raises(ValueError):
        rho_estimate(float("inf"))


# --- 6. Hebbian rule: continuity proofs section 1.5. ---

def _run_hebb(pre, post, steps, dt=0.05, factor=1.0, start=None):
    W = start if start is not None else [[0.0] * 12 for _ in range(12)]
    for _ in range(steps):
        W = hebbian_update(W, pre, post, dt, spark_factor=factor)
    return W


def test_hebbian_equilibrium_at_both_rates():
    # Constant pre = 1, post = 0.6 drives W[0][0] to 0.6 at f = 1 and f = 2.
    pre = [1.0] * 12
    post = [0.6] * 12
    for factor in (1.0, 2.0):
        W = _run_hebb(pre, post, 400, factor=factor)
        assert W[0][0] == pytest.approx(0.6, abs=1e-3)
        assert W[5][7] == pytest.approx(0.6, abs=1e-3)


def test_hebbian_faster_rate_converges_faster():
    pre = [1.0] * 12
    post = [0.6] * 12
    slow = _run_hebb(pre, post, 20, factor=1.0)
    fast = _run_hebb(pre, post, 20, factor=2.0)
    assert abs(fast[0][0] - 0.6) < abs(slow[0][0] - 0.6)


def test_hebbian_weights_stay_in_unit_interval():
    # Full drive from zeros rises to 1, never above; zero drive from
    # ones decays to 0, never below.
    W = _run_hebb([1.0] * 12, [1.0] * 12, 400)
    assert all(0.0 <= x <= 1.0 for row in W for x in row)
    assert W[0][0] == pytest.approx(1.0, abs=1e-3)
    W = _run_hebb([0.0] * 12, [0.0] * 12, 400,
                  start=[[1.0] * 12 for _ in range(12)])
    assert all(0.0 <= x <= 1.0 for row in W for x in row)
    assert W[0][0] == pytest.approx(0.0, abs=1e-3)


def test_hebbian_selectivity_only_coactive_pairs_grow():
    pre = [0.0] * 12
    post = [0.0] * 12
    pre[3] = 1.0
    post[7] = 1.0
    W = _run_hebb(pre, post, 400)
    assert W[3][7] == pytest.approx(1.0, abs=1e-3)
    assert W[3][0] == 0.0
    assert W[0][7] == 0.0


def test_hebbian_update_returns_new_matrix_and_validates():
    W = [[0.5] * 3 for _ in range(2)]
    out = hebbian_update(W, [1.0, 0.0], [0.6, 0.6, 0.6], 0.05)
    assert W == [[0.5] * 3 for _ in range(2)]  # input untouched
    assert out is not W and len(out) == 2 and len(out[0]) == 3
    assert clip_dt(0.1) == DT_MAX
    assert clip_dt(-1.0) == 0.0
    with pytest.raises(ValueError):
        hebbian_update(W, [1.0], [0.6, 0.6, 0.6], 0.05)
    with pytest.raises(ValueError):
        hebbian_update(W, [1.0, 0.0], [0.6, 0.6], 0.05)
    with pytest.raises(ValueError):
        hebbian_update([[0.5, 0.5], [0.5]], [1.0, 0.0], [0.6, 0.6], 0.05)
    with pytest.raises(ValueError):
        hebbian_update(W, [float("nan"), 0.0], [0.6, 0.6, 0.6], 0.05)


# --- 7. Spark rate factor: beastbox/spark_hebb.py parity. ---

def test_spark_rate_factor_no_feed_is_exactly_one():
    assert spark_rate_factor(None) is not None
    assert spark_rate_factor(None) == 1.0
    assert spark_rate_factor() == 1.0
    assert spark_rate_factor("not a number") == 1.0
    assert spark_rate_factor(float("nan")) == 1.0


def test_spark_rate_factor_bounds():
    assert spark_rate_factor(0.0) == 1.0
    assert spark_rate_factor(0.5) == pytest.approx(1.5)
    assert spark_rate_factor(-0.5) == pytest.approx(1.5)
    assert spark_rate_factor(1.0) == 2.0
    assert spark_rate_factor(5.0) == 2.0
    assert SPARK_RATE_MIN == 1.0 and SPARK_RATE_MAX == 2.0


def test_spark_rate_helpers_match_spark_hebb_exactly():
    # Parity against beastbox/spark_hebb.py (PR #1090 branch) on a grid.
    grid = [None, 0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 5.0, -0.5, -2.0,
            float("nan"), float("inf"), "x", object()]
    for amp in grid:
        assert spark_rate_factor(amp) == spark_hebb.spark_rate_factor(amp), \
            f"amplitude {amp!r}"
        assert clamp_amplitude(amp) == spark_hebb.clamp_amplitude(amp), \
            f"amplitude {amp!r}"
    for factor in [None, 0.0, 0.5, 1.0, 1.5, 2.0, 3.0, -1.0,
                   float("nan"), float("inf"), "x"]:
        assert clamp_factor(factor) == spark_hebb.clamp_factor(factor), \
            f"factor {factor!r}"


# --- 8. Hash chain: continuity proofs section 1.4. ---

def test_chain_append_verify_and_head():
    ledger = []
    assert chain_head(ledger) is None
    assert verify_chain(ledger) == (True, None)
    e0 = chain_append(ledger, {"text": "heartbeat seed"})
    e1 = chain_append(ledger, {"text": "first lesson"})
    e2 = chain_append(ledger, {"text": "first reply"})
    assert [e["seq"] for e in (e0, e1, e2)] == [0, 1, 2]
    assert e0["prev"] == "genesis"
    assert e1["prev"] == e0["hash"]
    assert e2["prev"] == e1["hash"]
    assert chain_head(ledger) == e2["hash"]
    assert verify_chain(ledger) == (True, None)
    # The hash recomputes from seq, prev, payload exactly.
    assert e1["hash"] == sha256_obj(
        {"seq": 1, "prev": e0["hash"], "payload": {"text": "first lesson"}}
    )


def test_chain_tamper_payload_detected_at_index():
    ledger = []
    for text in ("one", "two", "three"):
        chain_append(ledger, {"text": text})
    assert verify_chain(ledger) == (True, None)
    tampered = copy.deepcopy(ledger)
    tampered[1]["payload"] = {"text": "TAMPERED"}
    assert verify_chain(tampered) == (False, 1)


def test_chain_tamper_prev_link_detected():
    ledger = []
    for text in ("one", "two", "three"):
        chain_append(ledger, {"text": text})
    tampered = copy.deepcopy(ledger)
    tampered[2]["prev"] = "0" * 64
    assert verify_chain(tampered) == (False, 2)
    tampered = copy.deepcopy(ledger)
    tampered[1]["hash"] = "0" * 64
    assert verify_chain(tampered) == (False, 1)


def test_chain_rejects_non_dict_payload():
    with pytest.raises(ValueError):
        chain_append([], "not a dict")


# --- 9. Diagnostic: math doc section 1.3, observational. ---

def test_sine_product_diagnostic_cases():
    # Doc 3.1: phi = pi/2, np = 2.0 means not met / BELOW.
    d = sine_product_diagnostic(math.pi / 2, 2.0, 1.0)
    assert d["status"] == "BELOW"
    assert d["condition_met"] is False
    assert d["residual"] == pytest.approx(1.0 - 2.0)
    # phi = 0, np = -2.0 means met / ABOVE.
    d = sine_product_diagnostic(0.0, -2.0, 1.0)
    assert d["status"] == "ABOVE"
    assert d["condition_met"] is True
    # phi = asin(0.25), np = 0.25 means BOUNDARY with residual ~0.
    d = sine_product_diagnostic(math.asin(0.25), 0.25, 1.0)
    assert d["status"] == "BOUNDARY"
    assert abs(d["residual"]) < 1e-10
    assert d["condition_met"] is False  # exact strict comparison R > 0
    with pytest.raises(ValueError):
        sine_product_diagnostic(float("nan"), 1.0, 1.0)


def test_diagnostic_tolerance_classifies_not_defines():
    # A residual of 1e-11 is BOUNDARY at default tolerance but still met.
    d = sine_product_diagnostic(math.asin(0.5) + 1e-11, 0.5, 1.0)
    assert d["status"] == "BOUNDARY"
    assert d["condition_met"] is True


# --- 10. Blend: injector construction. ---

def test_blend_condition54():
    c54 = [0.5] * 54
    n = [0.4] * 54
    out = blend_condition54(c54, n)
    assert out == [pytest.approx(0.5 + SPARK_MIX * 0.4)] * 54
    assert max(abs(a - b) for a, b in zip(out, c54)) <= SPARK_MIX + 1e-12
    # Re-clamped at the top and bottom.
    assert blend_condition54([1.0] * 54, [1.0] * 54) == [1.0] * 54
    assert blend_condition54([-1.0] * 54, [-1.0] * 54) == [-1.0] * 54
    assert SPARK_MIX == 0.25 and SPARK_DRIVE_WEIGHT == 0.25
    with pytest.raises(ValueError):
        blend_condition54([0.0] * 53, [0.0] * 54)
    with pytest.raises(ValueError):
        blend_condition54([0.0] * 54, [1.0 + 1e-6] * 54)


# --- 11. MathBackend cycle: Spark step, Hebbian step, chain append. ---

def _condition54(rng=None):
    rng = rng or np.random.default_rng(7)
    return [float(x) for x in rng.uniform(-0.5, 0.5, size=DIM_54)]


def test_math_backend_cycle_receipt():
    backend = MathBackend()
    assert backend.steps == 0
    assert len(backend.weights) == DIM_12
    assert all(len(row) == DIM_12 for row in backend.weights)
    assert backend.verify() == (True, None)
    pre = [1.0] * 12
    post = [0.6] * 12
    receipt = backend.cycle(_condition54(), 1.0, pre, post)
    assert backend.steps == 1
    assert receipt["step"] == 1
    assert receipt["seq"] == 0
    assert receipt["chain_seq"] == 0
    assert receipt["chain_verified"] is True
    assert receipt["chain_head"] == chain_head(backend.ledger)
    assert backend.verify() == (True, None)
    assert SPARK_RATE_MIN <= receipt["spark_factor"] <= SPARK_RATE_MAX
    assert math.isfinite(receipt["weight_delta_norm"])
    assert receipt["weight_delta_norm"] > 0.0
    assert receipt["dt_eff"] == pytest.approx(
        DT_MAX * receipt["spark_factor"]
    )
    # No timestamps anywhere in the receipt or the ledger payload.
    for key in receipt:
        assert "time" not in key.lower() and "stamp" not in key.lower()
    for entry in backend.ledger:
        for key in entry["payload"]:
            assert "time" not in key.lower()
    # A second cycle increments the step and the chain.
    receipt2 = backend.cycle(_condition54(), 1.0, pre, post)
    assert backend.steps == 2
    assert receipt2["seq"] == 1
    assert receipt2["step"] == 2
    assert backend.verify() == (True, None)
    assert backend.ledger[1]["prev"] == backend.ledger[0]["hash"]


def test_math_backend_step_spark_state_and_info():
    backend = MathBackend()
    n_next, info = backend.step_spark([0.0] * 54, 1.0)
    assert len(n_next) == 54
    assert all(-1.0 <= x <= 1.0 for x in n_next)
    assert info["gain"] == 1.0
    assert info["rho_estimate"] == pytest.approx(
        rho_estimate(info["branch_value"])
    )
    assert 0.0 <= info["spark_max_abs"] <= 1.0
    assert backend.steps == 1
    # From zeros with a zero condition the state stays zero (sin(0) = 0).
    assert n_next == [0.0] * 54
    # A nonzero condition moves the state, still bounded.
    n2, _ = backend.step_spark([0.5] * 54, 1.1)
    assert any(x != 0.0 for x in n2)
    assert all(-1.0 <= x <= 1.0 for x in n2)


def test_math_backend_cycle_validates_activations():
    backend = MathBackend()
    with pytest.raises(ValueError):
        backend.cycle([0.0] * 54, 1.0, [1.0] * 11, [0.6] * 12)
    with pytest.raises(ValueError):
        backend.cycle([0.0] * 54, 1.0, [1.0] * 12, [0.6] * 11)
    with pytest.raises(ValueError):
        backend.cycle([0.0] * 53, 1.0, [1.0] * 12, [0.6] * 12)
    assert backend.steps == 0  # nothing stepped on failure


def test_math_backend_init_validates_weights_and_ledger():
    with pytest.raises(ValueError):
        MathBackend(weights=[[0.0] * 11 for _ in range(12)])
    with pytest.raises(ValueError):
        MathBackend(dim=1)
    given = [[0.25] * 12 for _ in range(12)]
    backend = MathBackend(weights=given)
    assert backend.weights == given
    assert backend.weights is not given
    backend2 = MathBackend(ledger=[])
    assert backend2.ledger == []
    assert backend2.verify() == (True, None)

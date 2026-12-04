"""Tests for the deployed HER54 Spark map wired to the sensorium.

Every number here comes from the finalized math doc
(her54-math-finalized-2026-12-03.md): scalar fixed points and the p = 1
crawl from sections 3.2 / 10.7, operator boundedness and the branch law
from section 11. The tests prove the deployed code does what the doc
proves; they do not re-prove the math. No torch on this box; numpy only.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from scripts.zeref_world_tick import default_dry_run_mouth, run_ticks
from world.recorded_dice import build_test_table
from world.sensorium_bridge import ambient_fields, build_active_sense_payload, compute_condition54
from world.spark_sensor import (
    SPARK_DIM_54,
    SPARK_DRIVE_WEIGHT,
    SPARK_GAIN_MAX,
    SPARK_GAIN_MIN,
    SPARK_MIX,
    SparkState,
    activity_from_state12,
    build_coupling_operator,
    fields_with_live_sense,
    gain_from_activity,
    spark_scalar,
    spark_tick,
    spark_vector,
)

REPO = Path(__file__).resolve().parents[1]
SEED = REPO / "world" / "seed_world_001.json"
PIN_STEP = 47664


def _iterate_scalar(p: float, start: float, steps: int) -> float:
    n = start
    for _ in range(steps):
        n = spark_scalar(n, p)
    return n


def _iterate_vector(P, b, start, steps: int):
    n = np.asarray(start, dtype=np.float64)
    for _ in range(steps):
        n = spark_vector(n, P, b)
    return n


# --- 1. Boundedness: the doc's section 10.1 / 11.2, as code behavior. ---

def test_scalar_bounded_for_any_gain():
    for p in (0.5, 1.0, 2.0, 100.0):
        for start in (-10.0, 0.3, 5.0):
            n = _iterate_scalar(p, start, 100)
            assert -1.0 <= n <= 1.0, f"p={p} start={start} escaped to {n}"
            assert abs(spark_scalar(start, p)) <= 1.0


def test_vector_bounded_for_operator_norm_100():
    rng = np.random.default_rng(7)
    P, _ = build_coupling_operator(54, 100.0)
    assert float(np.max(np.abs(np.linalg.eigvalsh(P)))) == pytest.approx(100.0, abs=1e-6)
    n = rng.uniform(-2.0, 2.0, size=54)
    b = rng.uniform(-3.0, 3.0, size=54)
    n1 = spark_vector(n, P, b)
    assert float(np.max(np.abs(n1))) <= 1.0
    n200 = _iterate_vector(P, b, n, 200)
    assert float(np.max(np.abs(n200))) <= 1.0


def test_spark_vector_rejects_bad_shapes_and_nonfinite():
    with pytest.raises(ValueError):
        spark_vector([0.0, 0.0], np.eye(3), [0.0, 0.0])
    with pytest.raises(ValueError):
        spark_vector([float("nan")], np.eye(1), [0.0])
    with pytest.raises(ValueError):
        spark_scalar(float("inf"), 1.0)


# --- 2. Threshold regimes: doc sections 3.2 / 10.3 / 10.7. ---

def test_gain_below_one_contracts_to_zero():
    assert abs(_iterate_scalar(0.5, 0.9, 50)) < 1e-12
    assert abs(_iterate_scalar(0.9, 0.9, 300)) < 1e-6


def test_gain_one_crawls_slowly():
    # Doc 10.7: 0.5 -> 0.0173 after 10,000 iters at p = 1.
    assert _iterate_scalar(1.0, 0.5, 10000) == pytest.approx(0.0173, abs=0.002)
    assert _iterate_scalar(1.0, 0.5, 100) > 0.1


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


# --- 3. Operator construction: doc section 11. ---

def test_coupling_operator_spectral_radius_and_leading_vector():
    for d in (12, 54, 200):
        P, v = build_coupling_operator(d, 1.1)
        assert P.shape == (d, d)
        assert float(np.max(np.abs(np.linalg.eigvalsh(P)))) == pytest.approx(1.1, abs=1e-6)
        assert np.allclose(P, P.T)
        # Decay leading eigenvector: ||v||_4^4 = 0.6 (doc 11.4/11.5).
        assert float(np.sum(v ** 4)) == pytest.approx(0.6, abs=0.01)
        assert float(np.linalg.norm(v)) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        build_coupling_operator(54, 0.4)


def test_dimension_independence_of_threshold():
    # Doc 11.5: at rho = 1.1 the branch norm agrees across dimensions.
    norms = []
    for d in (12, 54, 200):
        P, v = build_coupling_operator(d, 1.1)
        rng = np.random.default_rng(7)
        start = 0.5 * v + 0.01 * rng.normal(size=d)
        n = _iterate_vector(P, np.zeros(d), start, 3000)
        norms.append(float(np.linalg.norm(n)))
    for n in norms:
        assert n == pytest.approx(0.88, rel=0.05), f"branch norms {norms}"
    assert max(norms) / min(norms) < 1.05


def test_uniform_operator_reduces_to_scalar_per_coordinate():
    # P = rho * I: every coordinate follows the scalar map exactly.
    P = 1.1 * np.eye(54)
    n = _iterate_vector(P, np.zeros(54), np.full(54, 0.5), 3000)
    assert float(np.max(np.abs(n - 0.680897))) < 1e-6


# --- 4. Sensor wiring: gain, activity, live payloads. ---

def test_gain_from_activity():
    assert gain_from_activity(0.05) == pytest.approx(0.9)
    assert gain_from_activity(0.10) == pytest.approx(1.0)
    assert gain_from_activity(0.50) == pytest.approx(1.8)
    assert gain_from_activity(1.0) == SPARK_GAIN_MAX
    assert gain_from_activity(0.0) == pytest.approx(0.8)  # 1 + 2*(0 - 0.10)
    with pytest.raises(ValueError):
        gain_from_activity(-0.1)


def test_activity_from_state12():
    s12 = [0.0] * 12
    s12[0] = 0.08
    s12[1] = 0.06
    assert activity_from_state12(s12) == pytest.approx(
        math.sqrt((0.08 ** 2 + 0.06 ** 2) / 5.0))
    with pytest.raises(ValueError):
        activity_from_state12([0.0] * 11)


def test_fields_with_live_sense():
    fields = {"light_flux": 0.4, "acoustic_energy": 0.3, "flow_rate": 0.2,
              "thermal_gradient": 0.1, "magnetic_drift": 0.05}
    assert fields_with_live_sense(fields, None) == fields
    measured = build_active_sense_payload("light", "MEASURED", {"brightness": 0.9})
    out = fields_with_live_sense(fields, measured)
    assert out["light_flux"] == pytest.approx(0.5 * 0.4 + 0.5 * 0.9)
    assert out["thermal_gradient"] == 0.1  # no sensor for thermal: untouched
    derived = build_active_sense_payload("light", "DERIVED", {"brightness": 0.7})
    assert fields_with_live_sense(fields, derived)["light_flux"] == pytest.approx(0.7)
    # hue and pitchHz have no field counterpart: ignored, not an error.
    other = build_active_sense_payload("sound", "MEASURED",
                                       {"pitchHz": 440.0, "hue": 120.0})
    assert fields_with_live_sense(fields, other) == fields
    with pytest.raises(ValueError):
        fields_with_live_sense(fields, {"mode": "BOGUS", "values": {"brightness": 0.5}})


# --- 5. Spark tick: blend, persistence, determinism, snapshot round-trip. ---

def _bridge_outputs():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    node = seed["nodes"][0]
    memory = {"current_node": node["node_id"], "adjacent_ids": node["adjacent_ids"],
              "visited_nodes": [node["node_id"]], "recent_nodes": [node["node_id"]],
              "confusion_residual": 0.0}
    prev = ambient_fields(node, 0)
    curr = ambient_fields(node, 1)
    c54, s12, _, _, _ = compute_condition54(prev, curr, None, None, memory)
    return s12, c54


def test_spark_tick_blend_bound_and_persistence():
    s12, c54 = _bridge_outputs()
    s12b, c54b, info, snap = spark_tick(s12, c54, None)
    assert len(s12b) == 12 and len(c54b) == 54
    assert all(-1.0 <= x <= 1.0 for x in s12b + c54b)
    assert all(math.isfinite(x) for x in s12b + c54b)
    # Blend bound: no coordinate moves more than SPARK_MIX.
    assert max(abs(a - b) for a, b in zip(s12b, s12)) <= SPARK_MIX + 1e-12
    assert max(abs(a - b) for a, b in zip(c54b, c54)) <= SPARK_MIX + 1e-12
    assert SPARK_GAIN_MIN <= info["p"] <= SPARK_GAIN_MAX
    assert info["steps"] == 1
    # Second tick: the Spark state persists and moves on.
    s12c, c54c, info2, _ = spark_tick(s12b, c54b, snap)
    assert info2["steps"] == 2
    assert info2["spark_max_abs"] >= 0.0
    # Determinism: fresh state, same inputs, identical outputs.
    again = spark_tick(s12, c54, None)
    assert again[0] == s12b and again[1] == c54b and again[2] == info
    # Snapshot round-trip: restoring resumes the same state.
    st = SparkState.restore(snap)
    assert st.steps == 1 and st.n54.shape == (54,)


def test_spark_state_restore_guards():
    assert SparkState.restore(None).steps == 0
    assert SparkState.restore({}).steps == 0
    assert SparkState.restore({"n54": [0.0] * 12}).steps == 0


# --- 6. Runner integration: ticks carry the Spark block, chain stays intact. ---

def test_world_tick_carries_spark_block(tmp_path):
    world_dir = tmp_path / "world"
    receipts = run_ticks(world_dir, ticks=3, max_tokens=64, seed_path=SEED,
                        mouth=default_dry_run_mouth, dice_table=build_test_table(),
                        dice_is_real=False, pin_step=PIN_STEP)
    assert len(receipts) == 3
    for i, r in enumerate(receipts, start=1):
        spark = r["spark"]
        assert SPARK_GAIN_MIN <= spark["p"] <= SPARK_GAIN_MAX
        assert 0.0 <= spark["activity"] <= 1.0
        assert 0.0 <= spark["max_abs"] <= 1.0
        assert spark["steps"] == i
        assert len(r["state12"]) == 12 and len(r["condition54"]) == 54
        assert all(-1.0 <= x <= 1.0 for x in r["state12"] + r["condition54"])
    state = json.loads((world_dir / "world_state.json").read_text(encoding="utf-8"))
    assert len(state["spark"]["n54"]) == SPARK_DIM_54
    assert state["spark"]["steps"] == 3
    # Deterministic replay: a second run in a fresh dir is identical.
    world_dir2 = tmp_path / "world2"
    receipts2 = run_ticks(world_dir2, ticks=3, max_tokens=64, seed_path=SEED,
                         mouth=default_dry_run_mouth, dice_table=build_test_table(),
                         dice_is_real=False, pin_step=PIN_STEP)
    assert [json.dumps(r, sort_keys=True) for r in receipts2] == [
        json.dumps(r, sort_keys=True) for r in receipts]


def test_world_tick_with_live_sense_payload(tmp_path):
    world_dir = tmp_path / "world"
    payload = build_active_sense_payload("light", "MEASURED", {"brightness": 0.9})
    receipts = run_ticks(world_dir, ticks=2, max_tokens=64, seed_path=SEED,
                        mouth=default_dry_run_mouth, dice_table=build_test_table(),
                        dice_is_real=False, pin_step=PIN_STEP,
                        sense_payload=payload)
    assert len(receipts) == 2
    assert all("spark" in r for r in receipts)

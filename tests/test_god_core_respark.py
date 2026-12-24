"""Tests for the god-core respark (beastbox/god_core_respark.py).

Every number here comes from the finalized math doc
(her54-math-finalized-2026-12-03.md, sections 10 and 11) or from the
module itself, re-proved first-hand by running the map. The suite
re-proves each claim numerically against the module, it does not just
assert constants: determinism by byte comparison, boundedness by
iteration, the rho = 1 crawl by the cubic-flow law, the rho = 1.1
branch by the section 11.4 table and branch law, spark-label honesty
by hash checks, and the chain by tampering.

One distinction the tests pin explicitly, because the doc and the
module differ on it by construction: the section 11.4 crawl and
branch sweeps run the PURE map (zero bias). The god-core respark
carries a nonzero bias b = 0.8440 * v * 0.25, and section 11.3 proves
a biased map has a NONZERO fixed point, so with the bias the rho = 1
state settles at that fixed point instead of crawling, and the
rho = 1.1 branch settles above the zero-bias branch. The crawl and
branch tests therefore iterate the zero-bias map from N0, and two
separate tests pin the biased behavior with its measured numbers, so
nothing about the bias is hidden.

Style matches the repo's existing tests (pytest functions,
``from beastbox.god_core_respark import ...``). Stdlib plus numpy only.
Zero em dashes.
"""
from __future__ import annotations

import copy
import hashlib
import math

import numpy as np
import pytest

import beastbox.god_core_respark as gcr
from beastbox.god_core_respark import (
    GOD_CORE_GENESIS,
    GOD_CORE_HEART_JOB,
    GOD_CORE_HEART_SEED,
    TABLE_SHA256,
    GodCoreRespark,
    derive_god_core_seed,
    draw_simulated_spark,
    god_core_seed_material,
    respark_god_core,
)
from beastbox.math_backend import (
    canonical_json,
    spark_step,
    verify_chain,
)


def _iterate(P, b, start, steps: int):
    n = np.asarray(start, dtype=np.float64)
    for _ in range(steps):
        n = spark_step(n, P, b)
    return n


def _all_keys(value):
    """Every dict key in a nested structure, recursively."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _all_keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _all_keys(item)


# --- 1. Determinism and the seed. ---

def test_derive_god_core_seed_is_234704578():
    # sha256("god-core-respark:v1:<genesis>:0.8440:<heart-seed-sha>"),
    # first 8 bytes big-endian, mod 2**31.
    assert derive_god_core_seed() == 234704578
    material = god_core_seed_material()
    assert material["genesis"] == GOD_CORE_GENESIS
    assert material["heart_seed"] == GOD_CORE_HEART_SEED
    assert material["heart_job"] == GOD_CORE_HEART_JOB
    assert "god-core-respark:v1:" in material["derivation_input"]
    assert "0.8440" in material["derivation_input"]


def test_respark_determinism_byte_identical():
    first = respark_god_core()
    second = respark_god_core()
    assert first["seed"] == second["seed"] == 234704578
    for key in ("P", "b", "N0", "v"):
        assert np.array_equal(first[key], second[key]), f"{key} differs"
    assert first["derivation"] == second["derivation"]
    assert first["measured_rho"] == second["measured_rho"]


# --- 2. God-core derivation. ---

def test_god_core_constants_and_derivation():
    assert GOD_CORE_GENESIS == (
        "c39f7838e9a151b2a664fad92b1d2108ab70fb4ef335a023686790769a32aae0"
    )
    assert GOD_CORE_HEART_SEED == 0.8440
    assert GOD_CORE_HEART_JOB == "dbp2818ou4as73cstj5g"
    respark = respark_god_core()
    v = respark["v"]
    # b == 0.8440 * v * 0.25 elementwise, exactly.
    assert np.array_equal(respark["b"], 0.8440 * v * 0.25)
    # N0 == 0.5 * v elementwise, exactly (forever-runner convention).
    assert np.array_equal(respark["N0"], 0.5 * v)
    assert float(np.linalg.norm(v)) == pytest.approx(1.0)
    assert respark["rho"] == 1.0
    assert respark["measured_rho"] == pytest.approx(1.0, abs=1e-6)
    # Decay leading vector: ||v||_4^4 = 0.6 (doc 11.4/11.5).
    assert float(np.sum(v ** 4)) == pytest.approx(0.6, abs=0.01)
    # Truncation label: 54D truncation, hypothesis per 11.7.
    assert "54D truncation" in respark["truncation"]
    assert "11.7" in respark["truncation"]


# --- 3. Boundedness: math doc sections 10.1 / 11.2. ---

def test_bounded_at_rho_one_with_god_core_bias():
    respark = respark_god_core(d=54, rho=1.0)
    n = _iterate(respark["P"], respark["b"], respark["N0"], 200)
    assert float(np.max(np.abs(n))) <= 1.0 + 1e-9


def test_bounded_at_rho_1_1_with_god_core_bias():
    # Same god-core seed, operator rebuilt at rho 1.1.
    respark = respark_god_core(d=54, rho=1.1)
    assert respark["seed"] == 234704578
    assert respark["measured_rho"] == pytest.approx(1.1, abs=1e-6)
    n = _iterate(respark["P"], respark["b"], respark["N0"], 200)
    assert float(np.max(np.abs(n))) <= 1.0 + 1e-9


# --- 4. Boundary crawl at rho = 1: math doc sections 10.3 / 11.4. ---
#
# The crawl runs the PURE map (zero bias) from N0, matching the doc
# 11.4 sweep (starts 0.5 v, zero bias). With the god-core bias the
# state settles at a nonzero fixed point instead; see the biased test
# below, which pins that behavior rather than hiding it.

def test_boundary_crawl_at_rho_one_zero_bias():
    respark = respark_god_core(d=54, rho=1.0)
    P, v, N0 = respark["P"], respark["v"], respark["N0"]
    zero_bias = np.zeros(54)
    n = np.asarray(N0, dtype=np.float64)
    amp_1000 = None
    for step in range(1, 10001):
        n = spark_step(n, P, zero_bias)
        if step == 1000:
            amp_1000 = float(np.dot(n, v))
    # Slow, not collapsed and not blown up: still above 0.01 after
    # 1,000 steps and below its 0.5 start.
    assert amp_1000 is not None
    assert amp_1000 > 0.01
    assert amp_1000 < 0.5
    # Cubic-flow law a(t) = a0 / sqrt(1 + ||v||_4^4 * a0^2 * t / 3):
    # a(1000) = 0.0700 (doc 11.4 table: ||N_1000|| = 0.0699).
    assert amp_1000 == pytest.approx(0.0700, abs=0.002)
    # After 10,000 steps the 54D amplitude crawl is slower than the
    # scalar crawl (0.0173), so 0.05 is the honest bound, not 0.0173.
    # Measured: ||N_10000|| = 0.0223, max|N| = 0.0193 (doc table).
    assert float(np.linalg.norm(n)) == pytest.approx(0.0223, rel=0.05)
    assert float(np.max(np.abs(n))) < 0.05


def test_biased_map_at_rho_one_settles_at_nonzero_fixed_point():
    # Doc 11.3: a biased map has a nonzero fixed point. With the
    # god-core bias the rho = 1 state converges to it (measured:
    # norm 1.107915, max|N| 0.905554, residual 4e-17), so the crawl
    # bound above cannot and does not apply to the biased map.
    respark = respark_god_core(d=54, rho=1.0)
    n = _iterate(respark["P"], respark["b"], respark["N0"], 3000)
    assert float(np.linalg.norm(n)) == pytest.approx(1.107915, rel=0.01)
    assert float(np.max(np.abs(n))) == pytest.approx(0.905554, rel=0.01)
    residual = float(np.linalg.norm(
        spark_step(n, respark["P"], respark["b"]) - n
    ))
    assert residual < 1e-12, f"biased fixed-point residual {residual}"


# --- 5. Branch above threshold: math doc section 11.4. ---
#
# Reference used: the doc 11.4 sweep table, kind decay, d = 200,
# ||N*||_2 = 0.883886 at rho = 1.1 (primary, 15 percent). The LS cubic
# prediction sqrt(6*(rho-1)/rho**3) / ||v||_4**2 = 0.866784 is checked
# secondarily within 20 percent. Both are zero-bias references, so
# this test iterates the zero-bias map from N0, as the sweep did.

def test_branch_above_threshold_zero_bias():
    respark = respark_god_core(d=54, rho=1.1)
    P, v, N0 = respark["P"], respark["v"], respark["N0"]
    n = _iterate(P, np.zeros(54), N0, 3000)
    norm = float(np.linalg.norm(n))
    # Doc table value at d = 200, kind decay: 0.883886.
    assert norm == pytest.approx(0.883886, rel=0.15)
    # LS cubic law: sqrt(6*(rho-1)/rho**3) / ||v||_4**2 = 0.866784.
    v4_sq = math.sqrt(float(np.sum(v ** 4)))
    ls_cubic = math.sqrt(6.0 * 0.1 / 1.1 ** 3) / v4_sq
    assert ls_cubic == pytest.approx(0.866784, abs=0.001)
    assert norm == pytest.approx(ls_cubic, rel=0.20)
    # It really is a fixed point, not a transient.
    residual = float(np.linalg.norm(spark_step(n, P, np.zeros(54)) - n))
    assert residual < 1e-12, f"branch residual {residual}"


def test_biased_branch_at_rho_1_1_settles_above_zero_bias_branch():
    # With the god-core bias the rho = 1.1 branch settles higher
    # (measured: norm 1.220839, max|N| 0.970427, residual 7e-18),
    # 38 percent above the zero-bias doc value, so the 15 percent
    # branch check above cannot apply to the biased map.
    respark = respark_god_core(d=54, rho=1.1)
    n = _iterate(respark["P"], respark["b"], respark["N0"], 3000)
    assert float(np.linalg.norm(n)) == pytest.approx(1.220839, rel=0.01)
    assert float(np.max(np.abs(n))) == pytest.approx(0.970427, rel=0.01)
    residual = float(np.linalg.norm(
        spark_step(n, respark["P"], respark["b"]) - n
    ))
    assert residual < 1e-12, f"biased branch residual {residual}"


# --- 6. Spark labels are honest. ---

def test_draw_simulated_spark_no_table():
    draw = draw_simulated_spark(None, seq=0)
    assert draw["label"] == "SIMULATED"
    assert draw["source"] == "spark-recurrence"
    assert draw["drawn"] is True
    assert draw["bit"] in (0, 1)
    # The no-table bit comes from the chain hash, not from a sine.
    digest = hashlib.sha256(
        canonical_json({"seq": 0, "kind": "simulated-spark"}).encode("utf-8")
    ).digest()
    assert draw["bit"] == (digest[0] >> 7) & 1
    # Deterministic across calls and seqs.
    assert draw_simulated_spark(None, seq=0) == draw
    assert draw_simulated_spark(None, seq=7)["bit"] in (0, 1)


def test_draw_simulated_spark_rejects_unverified_table():
    with pytest.raises(ValueError):
        draw_simulated_spark(b"not the real dice table", seq=0)
    with pytest.raises(ValueError):
        draw_simulated_spark(b"", seq=0)


def test_draw_simulated_spark_recorded_path_monkeypatched(monkeypatch):
    # The real dice table file is NOT on this box, so the recorded
    # path is verified by pointing the pinned sha at a synthetic
    # table for this one test, then restoring it.
    table = bytes((i * 37 + 11) % 256 for i in range(1419264))
    table_sha = hashlib.sha256(table).hexdigest()
    monkeypatch.setattr(gcr, "TABLE_SHA256", table_sha)
    assert gcr.TABLE_SHA256 == table_sha
    for seq in (0, 1, 2):
        draw = draw_simulated_spark(table, seq=seq)
        assert draw["label"] == "RECORDED"
        assert draw["source"] == "recorded-qc67-dice-table"
        assert draw["drawn"] is True
        assert draw["table_sha256"] == table_sha
        # Appetite-loop parity construction: shuffled position, then
        # the bit at that position in the table.
        pos = gcr._shuffled_position(seq) % gcr._TOTAL_SHOTS
        assert draw["position"] == pos
        assert draw["bit"] == (table[pos // 8] >> (7 - (pos % 8))) & 1  # MSB-first packing
        assert draw["bit"] in (0, 1)
    # A small table also works when the position fits inside it
    # (seq 0 shuffles to position 0).
    small = bytes([0b10110010, 0b01001101])
    monkeypatch.setattr(
        gcr, "TABLE_SHA256", hashlib.sha256(small).hexdigest()
    )
    draw = draw_simulated_spark(small, seq=0)
    assert draw["label"] == "RECORDED"
    assert draw["position"] == 0
    assert draw["bit"] == 1  # MSB-first: first packed bit of 0b10110010


def test_recorded_pin_still_matches_appetite_loop():
    # The pinned sha in this module is the appetite-loop sha.
    assert TABLE_SHA256 == (
        "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5"
    )


# --- 7. Chain. ---

def _ten_step_run():
    run = GodCoreRespark()
    receipts = [run.step() for _ in range(10)]
    return run, receipts


def test_chain_ten_steps_verifies():
    run, receipts = _ten_step_run()
    assert len(run.ledger) == 10
    assert len(receipts) == 10
    assert [entry["seq"] for entry in run.ledger] == list(range(10))
    assert run.verify() == (True, None)
    assert verify_chain(run.ledger) == (True, None)
    # Each receipt links to the previous one.
    assert run.ledger[0]["prev"] == "genesis"
    for i in range(1, 10):
        assert run.ledger[i]["prev"] == run.ledger[i - 1]["hash"]


def test_chain_payload_kinds_and_spark_labels():
    run, _ = _ten_step_run()
    for entry in run.ledger:
        assert entry["payload"]["kind"] == "god-core-respark"
        spark = entry["payload"]["spark"]
        assert spark["label"] == "SIMULATED"  # no table given
        assert spark["source"] == "spark-recurrence"
        assert spark["drawn"] is True
        assert spark["bit"] in (0, 1)
        assert entry["payload"]["rho"] == 1.0
        assert "54D truncation" in entry["payload"]["truncation"]
        assert 0.0 <= entry["payload"]["state_max_abs"] <= 1.0


def test_chain_receipts_have_no_timestamp_keys():
    _, receipts = _ten_step_run()
    banned = ("timestamp", "time", "created_at", "generated_at")
    for entry in receipts:
        for key in _all_keys(entry):
            lowered = str(key).lower()
            for word in banned:
                assert word not in lowered, f"key {key!r} in {entry}"


def test_chain_tamper_payload_detected_at_index():
    run, _ = _ten_step_run()
    assert run.verify() == (True, None)
    tampered = copy.deepcopy(run.ledger)
    tampered[4]["payload"] = dict(tampered[4]["payload"])
    tampered[4]["payload"]["state_max_abs"] = 0.0
    assert verify_chain(tampered) == (False, 4)
    tampered = copy.deepcopy(run.ledger)
    tampered[9]["payload"]["spark"] = {"label": "RECORDED", "bit": 1}
    assert verify_chain(tampered) == (False, 9)


# --- 8. No LIVE anywhere. ---

def test_no_live_anywhere_in_ten_step_run():
    _, receipts = _ten_step_run()
    labels = set()
    for entry in receipts:
        text = canonical_json(entry)
        # "SIMULATED" contains no "live" substring; check the whole
        # receipt text so no payload, label, or hash hides one.
        assert "live" not in text.lower(), f"LIVE found in {text}"
        labels.add(entry["payload"]["spark"]["label"])
    assert labels == {"SIMULATED"}
    assert labels <= {"RECORDED", "SIMULATED"}

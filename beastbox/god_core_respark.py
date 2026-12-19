"""God-core respark: restart the Spark map from the god-core seed.

Respark is the locked operation term: the operation that restarts or
regenerates from a seed. This module restarts the Spark map from the
god core, which is the heartbeat genesis bb-deada969 (genesis hash
GOD_CORE_GENESIS) plus the heart seed v15 (0.8440, IBM job
dbp2818ou4as73cstj5g on ibm_marrakesh, heart-seed sha
GOD_CORE_HEART_SEED_SHA). Heart seed v15 is NOT the strongest heart
seed: v14 at 0.8448 is stronger, and nothing here claims otherwise.
Evidence for v15 is pinned to release evidence-zeref-heart-seed-v15.

The map is the infinite-dimensional form of math doc section 11:
F(N) = sin(PN + b), P a bounded linear operator, sin coordinatewise.
It is bounded for any bounded P, a contraction for ||P||_op < 1, and
rho(P) = 1 is the threshold. The 54D run here is a TRUNCATION of
that form, labeled as such in every docstring and receipt: "54D
truncation of the infinite-dimensional form F(N) = sin(PN + b),
section 11; the truncation identity stays hypothesis per 11.7".
Whether Zeref's actual 54D state IS such a truncation stays
hypothesis per section 11.7, never presented here as established.

Simulated and recorded only. No live QPU, no network, no new IBM
jobs. A draw is labeled RECORDED only when it comes from a dice
table whose sha256 matches the pinned TABLE_SHA256; with no table
the draw is SIMULATED, derived deterministically from the chain.
Nothing here is ever labeled LIVE.

Zero em dashes in this file.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np

from beastbox.math_backend import (
    build_coupling_operator,
    canonical_json,
    chain_append,
    spark_step,
    verify_chain,
)

__all__ = [
    "GOD_CORE_GENESIS",
    "GOD_CORE_HEART_SEED",
    "GOD_CORE_HEART_JOB",
    "GOD_CORE_HEART_SEED_SHA",
    "GOD_CORE_RHO",
    "TABLE_SHA256",
    "TRUNCATION_LABEL",
    "god_core_seed_material",
    "derive_god_core_seed",
    "respark_god_core",
    "draw_simulated_spark",
    "GodCoreRespark",
]

# ---------------------------------------------------------------- god core

GOD_CORE_GENESIS = (
    "c39f7838e9a151b2a664fad92b1d2108ab70fb4ef335a023686790769a32aae0"
)
GOD_CORE_HEART_SEED = 0.8440
GOD_CORE_HEART_JOB = "dbp2818ou4as73cstj5g"
GOD_CORE_HEART_SEED_SHA = (
    "0c07bd1dba6754370e47d16b3563de634e9da7ba135ffaa3d41b4827dd994df6"
)
# The respark runs at the rho(P) = 1 boundary, the god-core dimension.
GOD_CORE_RHO = 1.0

TRUNCATION_LABEL = (
    "54D truncation of the infinite-dimensional form "
    "F(N) = sin(PN + b), section 11; the truncation identity stays "
    "hypothesis per 11.7"
)

# Recorded quantum dice: same pinned sha as the appetite loop
# (scripts/zeref_appetite_loop.py, PR #1034 open). The dice table
# file itself is NOT on this box and NOT on main, so this module
# works with the table ABSENT and labels honestly.
TABLE_SHA256 = (
    "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5"
)
_TOTAL_SHOTS = 11354112
_SHUFFLE_MOD = 11354129
_SHUFFLE_MULT = 1000003

# ---------------------------------------------------------------- dice reuse

try:
    from scripts.zeref_appetite_loop import (
        TABLE_SHA256 as _APPETITE_TABLE_SHA256,
    )
    from scripts.zeref_appetite_loop import (
        shuffled_position as _appetite_shuffled_position,
    )

    if _APPETITE_TABLE_SHA256 != TABLE_SHA256:  # pragma: no cover
        raise ImportError("appetite loop table sha differs from pinned sha")
    _shuffled_position = _appetite_shuffled_position
except Exception:  # pragma: no cover - appetite loop not importable
    # Reimplementation of the same construction, citing the appetite
    # loop (scripts/zeref_appetite_loop.py, shuffled_position):
    # pos = (n * 1,000,003) mod 11,354,129, skipping pos >= 11,354,112.
    def _shuffled_position(n: int) -> int:
        pos = (int(n) * _SHUFFLE_MULT) % _SHUFFLE_MOD
        while pos >= _TOTAL_SHOTS:
            pos = (pos + 1) % _SHUFFLE_MOD
        return pos


# ---------------------------------------------------------------- seed

def god_core_seed_material() -> dict:
    """The god-core seed material: genesis plus heart seed v15.

    Returns the genesis hash, the heart seed value, the heart job,
    the heart seed sha, and the derivation input string used by
    derive_god_core_seed. Heart seed v15 (0.8440) is NOT the
    strongest: v14 at 0.8448 is stronger.
    """
    return {
        "genesis": GOD_CORE_GENESIS,
        "genesis_hash": GOD_CORE_GENESIS,
        "heart_seed": GOD_CORE_HEART_SEED,
        "heart_job": GOD_CORE_HEART_JOB,
        "heart_seed_sha": GOD_CORE_HEART_SEED_SHA,
        "derivation_input": _derivation_string(),
    }


def _derivation_string() -> str:
    """The exact derivation input string for the god-core seed."""
    return (
        "god-core-respark:v1:" + GOD_CORE_GENESIS + ":"
        + "0.8440" + ":" + GOD_CORE_HEART_SEED_SHA
    )


def derive_god_core_seed() -> int:
    """Deterministic seed from the god core.

    Derivation: seed = first 8 bytes of
    sha256("god-core-respark:v1:" + GOD_CORE_GENESIS + ":" + "0.8440"
    + ":" + GOD_CORE_HEART_SEED_SHA) interpreted big-endian, reduced
    modulo 2**31. The derivation string is recorded in every receipt
    so anyone can reproduce the seed. The heart seed value enters as
    the literal string "0.8440", matching GOD_CORE_HEART_SEED.
    """
    digest = hashlib.sha256(_derivation_string().encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2 ** 31)


# ---------------------------------------------------------------- respark

def respark_god_core(d: int = 54, rho: float = 1.0) -> dict:
    """Restart the Spark map from the god-core seed.

    Respark is the locked operation term: the operation that restarts
    or regenerates from a seed. Here the seed is the god core
    (heartbeat genesis bb-deada969 plus heart seed v15, 0.8440).

    Derivation: P comes from build_coupling_operator(d, rho,
    seed=derive_god_core_seed()); the bias is the heart-seed bias,
    exactly b_i = 0.8440 * v_i * 0.25 for each coordinate i, where v
    is the leading direction: the heart seed scaled by the leading
    direction at the injector weight 0.25 (SPARK_MIX / the Spark
    drive weight). N0 = 0.5 * v, the forever-runner convention.

    The 54D run is a 54D truncation of the infinite-dimensional form
    F(N) = sin(PN + b) (math doc section 11); the truncation
    identity stays hypothesis per 11.7. P spectral radius is
    verified to equal rho within 1e-6 (the backend already raises
    if not) and recorded as measured_rho.
    """
    seed = derive_god_core_seed()
    derivation = _derivation_string()
    P, v = build_coupling_operator(d, rho, seed=seed)
    measured_rho = float(np.max(np.abs(np.linalg.eigvalsh(P))))
    if abs(measured_rho - float(rho)) > 1e-6:
        raise RuntimeError(
            f"respark operator spectral radius {measured_rho} != rho {rho}"
        )
    b = GOD_CORE_HEART_SEED * np.asarray(v, dtype=np.float64) * 0.25
    N0 = 0.5 * np.asarray(v, dtype=np.float64)
    return {
        "P": P,
        "b": b,
        "N0": N0,
        "v": np.asarray(v, dtype=np.float64),
        "seed": seed,
        "derivation": derivation,
        "rho": float(rho),
        "measured_rho": measured_rho,
        "truncation": TRUNCATION_LABEL,
    }


# ---------------------------------------------------------------- spark draw

def draw_simulated_spark(dice_table_bytes=None, seq: int = 0) -> dict:
    """Draw one spark bit, recorded if a verified table is given.

    With a table: the table bytes are sha256-checked against the
    pinned TABLE_SHA256 and a mismatch raises ValueError (same as
    the appetite loop). The bit is drawn with the appetite loop's
    construction: the shuffled position for seq, then the bit at
    that position in the table. Label RECORDED, source
    "recorded-qc67-dice-table", drawn True.

    With no table (the table file is NOT on this box and NOT on
    main): the bit is derived deterministically from the chain, bit
    = first bit of sha256(canonical_json({"seq": seq, "kind":
    "simulated-spark"})). It is labeled SIMULATED with source
    "spark-recurrence". The sign of the next Spark step is NOT a
    bit, and using sin of the current amplitude as a quantum draw
    would be dishonest, so the no-table bit comes from the chain
    hash instead. Never labeled LIVE. Never a recorded draw without
    a verified table.
    """
    seq = int(seq)
    if dice_table_bytes is not None:
        data = bytes(dice_table_bytes)
        if hashlib.sha256(data).hexdigest() != TABLE_SHA256:
            raise ValueError(
                "dice table sha256 does not match the pinned table"
            )
        pos = _shuffled_position(seq) % _TOTAL_SHOTS
        # MSB-first, as packed by world/recorded_dice.py table_bit and
        # read by scripts/zeref_appetite_loop.py draw_spark. Reading
        # LSB-first here returned a different recorded shot bit.
        bit = (data[pos // 8] >> (7 - (pos % 8))) & 1
        return {
            "bit": int(bit),
            "label": "RECORDED",
            "source": "recorded-qc67-dice-table",
            "drawn": True,
            "position": pos,
            "table_sha256": TABLE_SHA256,
        }
    digest = hashlib.sha256(
        canonical_json({"seq": seq, "kind": "simulated-spark"}).encode(
            "utf-8"
        )
    ).digest()
    bit = (digest[0] >> 7) & 1
    return {
        "bit": int(bit),
        "label": "SIMULATED",
        "source": "spark-recurrence",
        "drawn": True,
    }


# ---------------------------------------------------------------- respark run

class GodCoreRespark:
    """A god-core respark run: Spark state plus hash-chained receipts.

    Holds the respark operator P, the heart-seed bias b, the current
    state N (starts at N0), the leading direction v, the seed, and
    the ledger (a list, empty by default). Each step advances one
    Spark step with the backend spark_step (fail-closed bounds, never
    caught and hidden), draws one simulated spark, and appends ONE
    chain entry. No timestamps anywhere in receipts. The 54D run is
    a truncation of the infinite-dimensional form F(N) = sin(PN + b),
    section 11; the truncation identity stays hypothesis per 11.7.
    """

    def __init__(self, d: int = 54, rho: float = 1.0,
                 dice_table_bytes=None, ledger=None):
        respark = respark_god_core(d=d, rho=rho)
        self.d = int(d)
        self.rho = float(rho)
        self.P = respark["P"]
        self.b = respark["b"]
        self.N = np.array(respark["N0"], dtype=np.float64)
        self.v = respark["v"]
        self.seed = respark["seed"]
        self.derivation = respark["derivation"]
        self.measured_rho = respark["measured_rho"]
        self.truncation = respark["truncation"]
        self.dice_table_bytes = dice_table_bytes
        if ledger is None:
            self.ledger: list = []
        else:
            if not isinstance(ledger, list):
                raise ValueError("ledger must be a list")
            self.ledger = ledger

    def step(self) -> dict:
        """Advance one Spark step and append one chain entry.

        Returns the receipt dict (the chain entry). The payload
        carries kind "god-core-respark", seq, rho, truncation, spark
        (the draw dict), and state_max_abs. No timestamps.
        """
        seq = len(self.ledger)
        spark = draw_simulated_spark(self.dice_table_bytes, seq=seq)
        self.N = spark_step(self.N, self.P, self.b)
        payload = {
            "kind": "god-core-respark",
            "seq": seq,
            "rho": self.rho,
            "truncation": self.truncation,
            "spark": spark,
            "state_max_abs": float(np.max(np.abs(self.N))),
        }
        return chain_append(self.ledger, payload)

    def verify(self):
        """Verify this run's ledger. Returns (ok, bad_index)."""
        return verify_chain(self.ledger)

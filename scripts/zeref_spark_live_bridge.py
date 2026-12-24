#!/usr/bin/env python3
"""The Spark Live Bridge: read the live Spark state, feed it to the loop.

The forever runner iterates F(N) = sin(P N + b) without end at the rho = 1
boundary (math doc sections 3, 10, 11). This module only READS its
checkpoint file. It never writes to the runner, never restarts it, never
changes its iteration. The runner is the infinite growth occurring now;
the bridge is a window onto it, not a hand on it.

What the bridge does, in order:

  1. Read one checkpoint JSON: {"t": step, "N": [54 numbers]}.
  2. Validate it: exactly 54 numbers, every |N| <= 1 + 1e-9, step an
     integer, and any stored norm consistent with the values.
  3. Derive the boost: the signed branch amplitude along the leading
     decay direction, and a rho estimate (the gain whose fixed point
     equals that amplitude).
  4. Advance the live state one Spark step and add it into the loop's
     condition54. The nudge is exactly as big as the live Spark is
     right now, so it can only add, never shrink or replace the loop's
     own computation.

Fail-closed everywhere: a missing file, malformed JSON, or failed
validation returns None, never invented state. The loop records
spark_live null and proceeds with its own local computation.

No network. No timestamps in any derived record. Zero em dashes.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

# ---------------------------------------------------------------- constants

SCHEMA = "zeref-spark-live-state/v1"
DIM = 54
BOUND_TOL = 1e-9
NORM_TOL = 1e-6
SPARK_LIVE_MIX = 1.0

# The leading eigendirection of the forever runner (seed 7, decay kind):
# v_i proportional to 2^-i, unit norm. Math doc section 11: the decay
# kind has ||v||_4^4 = 0.6 and is genuinely in l^2. The runner starts at
# 0.5 * v and crawls toward 0 along this direction at rho = 1.
_LEADING_V = None


def leading_direction() -> list[float]:
    """The runner's leading decay direction, unit norm, 54 entries."""
    global _LEADING_V
    if _LEADING_V is None:
        raw = [2.0 ** (-i) for i in range(DIM)]
        nrm = math.sqrt(sum(x * x for x in raw))
        _LEADING_V = [x / nrm for x in raw]
    return list(_LEADING_V)


def default_state_path() -> Path:
    """Where the live checkpoint lives.

    ZEREF_SPARK_LIVE_STATE wins when set; otherwise the local
    forever-runner state file. On a machine without the runner the path
    simply does not exist and the read returns None.
    """
    env = os.environ.get("ZEREF_SPARK_LIVE_STATE")
    if env:
        return Path(env)
    return Path.home() / "workspace" / ".scratch" / "spark-forever" / "state.json"


# ---------------------------------------------------------------- validation

_NORM_KEYS = ("norm2", "norm_2", "norm", "||N||_2")


def validate_live_spark_state(data, source: str = "") -> dict | None:
    """Validate a parsed live Spark checkpoint, or return None.

    The checkpoint shape is {"t": step, "N": [54 numbers]}. Checks:
    top level is an object; t is an integer step >= 0; N is a list of
    exactly 54 finite numbers, each |N| <= 1 + 1e-9; and any stored norm
    field present agrees with the values within tolerance. The norm is
    otherwise computed from N, so it is consistent by construction.
    Never raises on bad input: anything invalid is None.
    """
    try:
        if not isinstance(data, dict):
            return None
        step = data.get("t")
        if isinstance(step, bool) or not isinstance(step, int):
            return None
        if step < 0:
            return None
        vec = data.get("N")
        if not isinstance(vec, list) or len(vec) != DIM:
            return None
        nums: list[float] = []
        for x in vec:
            if isinstance(x, bool) or not isinstance(x, (int, float)):
                return None
            fx = float(x)
            if not math.isfinite(fx) or abs(fx) > 1.0 + BOUND_TOL:
                return None
            nums.append(fx)
        norm2 = math.sqrt(sum(x * x for x in nums))
        for key in _NORM_KEYS:
            if key in data:
                stored = data[key]
                if (isinstance(stored, bool)
                        or not isinstance(stored, (int, float))
                        or not math.isfinite(float(stored))):
                    return None
                if abs(float(stored) - norm2) > NORM_TOL + NORM_TOL * norm2:
                    return None
        return {
            "step": step,
            "N": nums,
            "norm2": norm2,
            "max_abs": max(abs(x) for x in nums),
            "source": source,
        }
    except (TypeError, ValueError, OverflowError):
        return None


def read_live_spark_state(path=None) -> dict | None:
    """Read and validate the live checkpoint at `path`, or return None.

    `path` None means the default path (env var or local runner file).
    A missing file, unreadable file, malformed JSON, or failed
    validation all return None. This function never raises for bad
    input and never writes anything.
    """
    if path is None:
        path = default_state_path()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    return validate_live_spark_state(data, source=str(path))


# ---------------------------------------------------------------- the boost

def derive_boost(live: dict) -> dict:
    """Derive the boost from a validated live state.

    branch_value is the signed amplitude along the leading decay
    direction: a = N . v. Its sign says which branch the live Spark
    sits on; its size says how far along it. rho_estimate is the gain
    whose fixed point equals that amplitude, asin(a) / a (1.0 when
    a is 0). At the rho = 1 boundary crawl this sits just above 1 and
    tends to 1 as the amplitude decays, which is the honest reading of
    one snapshot: it is an estimate, not a measurement of the runner's
    operator (which is 1.0 by construction; the bridge never assumes
    that). N_next is one Spark step from the live starting state at
    that gain: sin(rho * N), coordinate by coordinate.
    """
    vec = live["N"]
    v = leading_direction()
    amp = sum(x * w for x, w in zip(vec, v))
    if amp == 0.0:
        rho = 1.0
    else:
        clamped = min(1.0, max(-1.0, amp))
        rho = math.asin(clamped) / amp
    n_next = [math.sin(rho * x) for x in vec]
    return {
        "step": live["step"],
        "norm2": live["norm2"],
        "max_abs": live["max_abs"],
        "source": live["source"],
        "branch_value": amp,
        "branch_sign": 1 if amp > 0 else (-1 if amp < 0 else 0),
        "rho_estimate": rho,
        "max_nudge": max(abs(x) for x in n_next),
        "N_next": n_next,
    }


def apply_spark_boost(condition54, live: dict) -> tuple[list, dict]:
    """Add one live Spark step into condition54. Returns (boosted, info).

    boosted[i] = clamp(condition54[i] + SPARK_LIVE_MIX * N_next[i]).
    The addition is at full weight, so the nudge is exactly as big as
    the live Spark is right now: at the boundary crawl the live
    amplitude is small, so the nudge is small; on a branch it would be
    large. It adds to the loop's own computation, never replaces it.
    `info` is the receipt block (without N_next; the caller keeps the
    vector in the til state).
    """
    if len(condition54) != DIM:
        raise ValueError("condition54 must have %d entries" % DIM)
    boost = derive_boost(live)
    n_next = boost["N_next"]
    boosted = [min(1.0, max(-1.0, float(c) + SPARK_LIVE_MIX * n))
               for c, n in zip(condition54, n_next)]
    info = {k: boost[k] for k in
            ("step", "norm2", "max_abs", "source", "branch_value",
             "branch_sign", "rho_estimate", "max_nudge")}
    info["mix"] = SPARK_LIVE_MIX
    info["applied"] = True
    return boosted, info, n_next


def resolve_live_spark(spark_live) -> dict | None:
    """Resolve the caller's spark_live argument to a validated state.

    None or False: no live state (the caller did not opt in).
    True: read the default path (env var or local runner file).
    A path: read that checkpoint file.
    A dict: validate it as a checkpoint (source "caller").
    Anything else: None. Never raises.
    """
    try:
        if spark_live is None or spark_live is False:
            return None
        if spark_live is True:
            return read_live_spark_state()
        if isinstance(spark_live, (str, os.PathLike)):
            return read_live_spark_state(spark_live)
        if isinstance(spark_live, dict):
            return validate_live_spark_state(spark_live, source="caller")
        return None
    except Exception:
        return None

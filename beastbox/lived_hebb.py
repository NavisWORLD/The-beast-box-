"""Co-firing of the shared dyn12 state with a recorded exchange.

The rule is lived-hebb-v1. It is not the cosmetic CST outer matrix and it is
not a guest thread's fast weights. Text becomes a computed drive by a fixed
hash of its bytes. That drive is not a sensor measurement.
"""
from __future__ import annotations

import hashlib
import math
import os
from typing import Any, Mapping, Sequence

from .dyn12 import update_dyn12
from .lived_events import BASIS, reduce_sensor
from .spark_hebb import clamp_factor

RULE = "lived-hebb-v1"
PROJECTION = "text-drive-dyn12-v1"
VERSION = 1
DT_MAX = 0.05
BLEND = 0.05
_HALF = 0.5
DRIVE_SCALE = 1.0 / 16.0
RETAIN = 0.86

# Lived engine tune (Cory, 2026-11-12), behind BEASTBOX_LIVED_TUNE=on (default off).
# Chat drive +-1/4, memory 0.86 -> 0.93, Hebbian feedback 0.05 -> 0.2. It is its own
# rule name, recorded on every exchange it steps, so replay always uses the rule an
# event was written with and old chains replay exactly. The drive stays "computed"
# (a fixed hash of the text bytes, not a sensor and not meaning).
TUNED_RULE = "lived-hebb-v1-tuned"
TUNE_FLAG = "BEASTBOX_LIVED_TUNE"
PARAMS = {
    RULE: {"drive_scale": DRIVE_SCALE, "retain": RETAIN, "blend": BLEND},
    TUNED_RULE: {"drive_scale": 1.0 / 4.0, "retain": 0.93, "blend": 0.2},
}
RULES = frozenset(PARAMS)


def active_rule() -> str:
    return TUNED_RULE if os.environ.get("BEASTBOX_LIVED_TUNE", "off") == "on" else RULE


def initial_weights() -> list[list[float]]:
    return [[0.0 for _ in range(12)] for _ in range(12)]


def clip_dt(dt: float) -> float:
    value = float(dt)
    if value < 0.0:
        return 0.0
    if value > DT_MAX:
        return DT_MAX
    return value


def text_drive(text: str, scale: float = DRIVE_SCALE) -> list[float]:
    raw = text.encode("utf-8")
    drive: list[float] = []
    for index in range(12):
        digest = hashlib.sha256(f"{PROJECTION}\n{index}\n".encode("utf-8") + raw).digest()
        unit = int.from_bytes(digest[:8], "big") / float(2**64)
        drive.append((unit * 2.0 - 1.0) * scale)
    return drive


APPLIED_THRESHOLD = 1e-12


def update_weights_with_receipt(
    weights: Sequence[Sequence[float]],
    pre: Sequence[float],
    post: Sequence[float],
    dt: float,
    spark_factor: float = 1.0,
) -> tuple[list[list[float]], dict[str, Any]]:
    """One lived-hebb-v1 step plus intended and applied delta receipt.

    Intended is the unclipped update norm. Applied is the norm after
    the [0, 1] weight clip. A study event can therefore receipt a
    nonzero intended delta and a zero applied delta when the matrix
    is saturated, instead of calling mode alone applied learning.
    """
    step = clip_dt(dt) * clamp_factor(spark_factor)
    out: list[list[float]] = []
    intended_sq = 0.0
    applied_sq = 0.0
    clipped = 0
    for i in range(12):
        row: list[float] = []
        for j in range(12):
            current = float(weights[i][j])
            intended = step * (
                _HALF * float(pre[i]) * float(post[j]) - _HALF * current)
            unclipped = current + intended
            nxt = min(1.0, max(0.0, unclipped))
            if nxt != unclipped:
                clipped += 1
            intended_sq += intended * intended
            applied_sq += (nxt - current) ** 2
            row.append(nxt)
        out.append(row)
    intended_norm = math.sqrt(intended_sq)
    applied_norm = math.sqrt(applied_sq)
    receipt = {
        "intended_delta_norm": intended_norm,
        "applied_delta_norm": applied_norm,
        "applied": applied_norm > APPLIED_THRESHOLD,
        "applied_threshold": APPLIED_THRESHOLD,
        "clip_fraction": clipped / 144.0,
        "zero_reason": None if applied_norm > APPLIED_THRESHOLD else (
            "saturated_or_zero_delta" if intended_norm > APPLIED_THRESHOLD
            else "zero_intended_delta"),
    }
    return out, receipt


def update_weights(
    weights: Sequence[Sequence[float]],
    pre: Sequence[float],
    post: Sequence[float],
    dt: float,
    spark_factor: float = 1.0,
) -> list[list[float]]:
    """One lived-hebb-v1 weight step, optionally Spark-rate-modulated.

    step = clip_dt(dt) * clamp_factor(spark_factor). The factor scales
    the WHOLE update term, so the equilibrium W = pre * post is
    unchanged for any positive factor. spark_factor defaults to 1.0,
    which is the plain rule exactly. The factor is clamped to [1, 2]
    (beastbox/spark_hebb.py), so the effective step is at most
    2 * DT_MAX and the [0, 1] clip still bounds every weight.
    """
    weights_out, _receipt = update_weights_with_receipt(
        weights, pre, post, dt, spark_factor=spark_factor)
    return weights_out


def _hebb_drive(weights: Sequence[Sequence[float]], state: Sequence[float]) -> list[float]:
    drive: list[float] = []
    for i in range(12):
        total = 0.0
        for j in range(12):
            total += float(weights[i][j]) * float(state[j])
        drive.append(total / 12.0)
    return drive


def _step12(state: list[float], drive: list[float], step: int, retain: float) -> list[float]:
    """v1 goes through the sealed beastbox/dyn12.py unchanged; the tuned rule uses the same
    published formula with its own memory (retain) term. dyn12.py itself is sealed evidence."""
    if retain == RETAIN:
        return update_dyn12(state, drive, step=step)
    if len(state) != 12:
        raise ValueError("dyn12 state must contain exactly 12 scalars")
    d = list(drive) or [0.0]
    return [
        math.tanh(retain * float(x) + 0.14 * float(d[i % len(d)]) + 0.015 * math.sin((step + 1) * (i + 1) * 0.17320508075688773))
        for i, x in enumerate(state)
    ]


def recorded_transition(
    state: Sequence[float],
    weights: Sequence[Sequence[float]],
    text: str,
    dt: float,
    step: int,
    *,
    use_weights: bool = True,
    rule: str = RULE,
    spark_factor: float = 1.0,
) -> dict[str, Any]:
    if rule not in PARAMS:
        raise ValueError("unknown lived hebb rule")
    params = PARAMS[rule]
    pre = [abs(float(item)) for item in state]
    base = text_drive(text, params["drive_scale"])
    if use_weights:
        hebb = _hebb_drive(weights, state)
        mixed = [base[i] + params["blend"] * hebb[i] for i in range(12)]
    else:
        mixed = list(base)
    nxt = _step12(list(state), mixed, int(step), params["retain"])
    post = [abs(float(item)) for item in nxt]
    factor = clamp_factor(spark_factor)
    weights_out, hebb_receipt = update_weights_with_receipt(
        weights, pre, post, dt, spark_factor=factor)
    return {
        "state12": nxt,
        "weights": weights_out,
        "hebbian_receipt": hebb_receipt,
        "drive": mixed,
        "pre_activation": pre,
        "post_activation": post,
        "dt": clip_dt(dt),
        "dt_eff": clip_dt(dt) * factor,
        "spark_factor": factor,
        "drive_label": "computed",
        "rule": rule,
        "basis": BASIS,
        "version": VERSION,
        "projection": PROJECTION,
    }


def replay_weights(initial_state: Sequence[float], events: Sequence[Mapping[str, Any]]) -> list[list[float]]:
    """Walk a chain from its initial twelve and return the weight matrix."""
    state = [float(item) for item in initial_state]
    weights = initial_weights()
    for body in events:
        kind = body.get("kind")
        if kind == "exchange" and body.get("label") == "RECORDED" and body.get("hebb_rule") in RULES:
            stepped = recorded_transition(
                state, weights, str(body.get("text") or ""), body.get("dt", 0.0), int(body["sequence"]),
                rule=body["hebb_rule"],
                spark_factor=body.get("spark_factor", 1.0),
            )
            weights = stepped["weights"]
            state = stepped["state12"]
        elif kind == "sensor":
            _feelings, _drive, state, _mask = reduce_sensor(
                {"state12": state}, body["sample"], step=int(body["sequence"]),
            )
    return weights


def tick_trace_spend(weights, pre, post, spark_factor: float = 1.0,
                     eta: float = 0.005, cap: float = 0.01):
    """Spend a tick trace into carried 12x12 lived weights, bounded.

    delta = eta * spark_factor * outer(post_centered_unit, pre_centered),
    delta norm capped at cap, weights clipped to [0, 1] as lived-hebb-v1.
    Returns (new_weights, receipt). This is the carried lived matrix
    only; it never writes pinned serving weights.
    """
    factor = clamp_factor(spark_factor)
    pre_c = [float(v) for v in pre]
    post_c = [float(v) for v in post]
    if len(pre_c) != 12 or len(post_c) != 12:
        raise ValueError("tick trace spend needs 12-wide pre and post")
    pre_mean = sum(pre_c) / 12.0
    post_mean = sum(post_c) / 12.0
    pre_c = [v - pre_mean for v in pre_c]
    post_c = [v - post_mean for v in post_c]
    post_norm = math.sqrt(sum(v * v for v in post_c))
    receipt = {"schema": "zeref-tick-synapse-carried/v1", "eta": eta,
               "cap": cap, "spark_factor": factor, "applied": False,
               "delta_norm": 0.0, "intended_delta_norm": 0.0,
               "pinned_serving_write": False,
               "label": "carried lived 12x12 only, never pinned serving weights"}
    if post_norm == 0.0 or all(v == 0.0 for v in pre_c):
        receipt["zero_reason"] = "absent_or_stale_tick"
        return [list(row) for row in weights], receipt
    post_unit = [v / post_norm for v in post_c]
    delta = [[eta * factor * post_unit[i] * pre_c[j] for j in range(12)]
             for i in range(12)]
    intended = math.sqrt(sum(v * v for row in delta for v in row))
    receipt["intended_delta_norm"] = intended
    scale = cap / intended if intended > cap else 1.0
    out = []
    applied_sq = 0.0
    for i in range(12):
        row = []
        for j in range(12):
            current = float(weights[i][j])
            nxt = min(1.0, max(0.0, current + delta[i][j] * scale))
            applied_sq += (nxt - current) ** 2
            row.append(nxt)
        out.append(row)
    receipt["delta_norm"] = math.sqrt(applied_sq)
    receipt["applied"] = receipt["delta_norm"] > 0.0
    return out, receipt

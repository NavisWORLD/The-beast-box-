"""Step signal for cond62 slots 54-61: bounded, labeled, fail closed.

Cory order 2026-12-25: plug sparks and steps into weights when she
learns. Spark slots 18-53 already train and serve through
beastbox.spark_signal. The step counters (pin step, cycle, forever
runner t, round phase, lessons) were receipts only and never reached
the conditioning vector. This module is the one pure producer that
fills the eight new slots, shared by training, guest serving, owner
Talk, and the Onyxx layer publish, so all of them see the identical
transform.

Slot allocation (8 values, cond62 indices 54-61):
  54 pin step      tanh(log10(max(step, 1) / 14000))          DERIVED
  55 cycle         tanh(log10(max(cycle, 1) / 10))            DERIVED
  56 runner t      tanh((log10(max(t, 1)) - 9) / 2)           RECORDED-derived
  57 runner phase  0.5 sin(2 pi (t mod 1e6) / 1e6)            RECORDED-derived
  58 runner phase  0.5 cos(2 pi (t mod 1e6) / 1e6)            RECORDED-derived
  59 round phase   0.5 sin(2 pi (phase_steps mod 320) / 320)  DERIVED
  60 round phase   0.5 cos(2 pi (phase_steps mod 320) / 320)  DERIVED
  61 lessons       tanh(log10(max(lessons, 1) / 1000))         DERIVED

Every value is in (-1, 1) by construction; phase values are in
[-0.5, 0.5]. Absent, stale, or invalid counters are exact zeros with
mask False and a sidecar label, never a fake measured zero and never
a held-last value dressed as fresh. Runner slots 56-58 are present
only with a fresh attestation (explicit fresh flag, or an age inside
the stale bound); without freshness evidence they fail closed.
Round phase definition (2026-12-26): during training phase_steps is
the real in-round applied index. Outside training no round is
running, so serving derives phase_steps from the pin position within
its cycle under the lineage contract: fraction of the current cycle
interval completed, times 320. A pin exactly on a cycle boundary is
fraction 0, the start of the next cycle, which is the same phase the
first training batch of a round carries. The sidecar counters name
the source (applied_in_round, kept_fraction, or pin_cycle_position)
so a serving phase is never dressed as a running round. The value
stays inside the trained applied range [0, 320), and training keeps
sampling the real applied index through this same producer, so no
distribution change is introduced.
Presence, labels, raw counters, and ages travel in the sidecar,
never encoded as cond magnitudes. No network in this module. No live
quantum claim and no consciousness claim: these are classical
counters through bounded transforms.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

SCHEMA = "beastbox-step-signal/v1"
TRANSFORM_ID = "step-signal-log10-v1"
SLOT_RANGE = "54-61"
STALE_AFTER_S = 1800.0  # matches scripts/zeref_spark_receipt_bridge FRESH_S
ROUND_STEPS = 320
RUNNER_PHASE_PERIOD = 1000000

SLOT_MAP = [
    {"slot": 54, "name": "pin_step", "label": "DERIVED",
     "transform": "tanh(log10(max(step,1)/14000))"},
    {"slot": 55, "name": "cycle", "label": "DERIVED",
     "transform": "tanh(log10(max(cycle,1)/10))"},
    {"slot": 56, "name": "runner_t", "label": "RECORDED-derived",
     "transform": "tanh((log10(max(t,1))-9)/2)"},
    {"slot": 57, "name": "runner_phase_sin", "label": "RECORDED-derived",
     "transform": "0.5*sin(2*pi*(t mod 1000000)/1000000)"},
    {"slot": 58, "name": "runner_phase_cos", "label": "RECORDED-derived",
     "transform": "0.5*cos(2*pi*(t mod 1000000)/1000000)"},
    {"slot": 59, "name": "round_phase_sin", "label": "DERIVED",
     "transform": "0.5*sin(2*pi*(phase_steps mod 320)/320)"},
    {"slot": 60, "name": "round_phase_cos", "label": "DERIVED",
     "transform": "0.5*cos(2*pi*(phase_steps mod 320)/320)"},
    {"slot": 61, "name": "lessons", "label": "DERIVED",
     "transform": "tanh(log10(max(lessons,1)/1000))"},
]
LABELS = [entry["label"] for entry in SLOT_MAP]


def _counter(value: Any) -> float | None:
    """A usable counter value, or None. Bools and non-finite rejected."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    if not math.isfinite(out) or out < 0:
        return None
    return out


def pin_step_value(step: float) -> float:
    return math.tanh(math.log10(max(float(step), 1.0) / 14000.0))


def cycle_value(cycle: float) -> float:
    return math.tanh(math.log10(max(float(cycle), 1.0) / 10.0))


def runner_t_value(t: float) -> float:
    return math.tanh((math.log10(max(float(t), 1.0)) - 9.0) / 2.0)


def runner_phase_values(t: float) -> tuple[float, float]:
    theta = 2.0 * math.pi * (float(t) % RUNNER_PHASE_PERIOD) / RUNNER_PHASE_PERIOD
    return 0.5 * math.sin(theta), 0.5 * math.cos(theta)


def round_phase_values(applied_in_round: float) -> tuple[float, float]:
    theta = 2.0 * math.pi * (float(applied_in_round) % ROUND_STEPS) / ROUND_STEPS
    return 0.5 * math.sin(theta), 0.5 * math.cos(theta)


def lessons_value(lessons: float) -> float:
    return math.tanh(math.log10(max(float(lessons), 1.0) / 1000.0))


def expected_steps(cycle: int) -> int:
    """Training-step lineage contract, mirrored from the 006 trainer.

    Cycles 1-5 added 64 updates, 6-38 added 512, 39-44 added 160,
    45 onward add 320, on a 14128 base. Pin 54704 is cycle 114 and
    candidate 55024 is cycle 115 under this contract.
    """
    cycle = int(cycle)
    if cycle <= 5:
        return 14000 + 128 + 64 * cycle
    if cycle < 39:
        return 14000 + 128 + 64 * 5 + 512 * (cycle - 5)
    if cycle < 45:
        return expected_steps(38) + 160 * (cycle - 39 + 1)
    return expected_steps(44) + 320 * (cycle - 45 + 1)


def cycle_from_step(step: Any) -> int | None:
    """Cycle for a pin step under the lineage contract, or None.

    Exact when the step lands on a cycle boundary (54704 gives 114);
    otherwise the last completed cycle at or below the step. DERIVED.
    """
    value = _counter(step)
    if value is None or value < expected_steps(1):
        return None
    lo, hi = 1, 2
    while expected_steps(hi) <= value:
        lo, hi = hi, hi * 2
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if expected_steps(mid) <= value:
            lo = mid
        else:
            hi = mid
    return lo


def cycle_position(step: Any) -> dict[str, Any] | None:
    """Pin position within its cycle interval, DERIVED, or None.

    Returns the completed cycle, the fraction of the current cycle
    interval completed in [0, 1), and the phase_steps equivalent in
    [0, 320). A step exactly on a cycle boundary is fraction 0 of
    the next cycle. A step inside an interval (a growing checkpoint
    between boundaries) advances the fraction linearly, so the phase
    is continuous across the boundary: fraction approaches 1 just
    before a boundary and wraps to 0 at it, matching the training
    applied index wrapping at 320.
    """
    value = _counter(step)
    if value is None:
        return None
    completed = cycle_from_step(value)
    if completed is None:
        return None
    lo = float(expected_steps(completed))
    hi = float(expected_steps(completed + 1))
    if hi <= lo:
        return None
    fraction = (value - lo) / (hi - lo)
    if not 0.0 <= fraction < 1.0:
        return None
    return {"cycle": completed,
            "cycle_position_fraction": fraction,
            "phase_steps": fraction * ROUND_STEPS}


def _sidecar(*, presence: str, applied: bool, vector: list[float],
             mask: list[bool], slot_presence: list[str],
             counters: dict[str, Any], runner_age_s: float | None,
             reason: str | None = None) -> dict[str, Any]:
    sidecar: dict[str, Any] = {
        "schema": SCHEMA,
        "transform": TRANSFORM_ID,
        "slots": SLOT_RANGE,
        "presence": presence,
        "applied": applied,
        "mask8": mask,
        "slot_presence": slot_presence,
        "labels": list(LABELS),
        "slot_map": [dict(entry) for entry in SLOT_MAP],
        "counters": counters,
        "runner_age_seconds": runner_age_s,
        "stale_after_seconds": STALE_AFTER_S,
        "norm": math.sqrt(sum(v * v for v in vector)),
        "label": ("step slots 54-61: pin step, cycle, round phase and "
                  "lessons DERIVED; runner t and phase RECORDED-derived "
                  "when fresh, exact zeros labeled ABSENT or STALE "
                  "otherwise; no live quantum, no consciousness claim"),
    }
    if reason is not None:
        sidecar["reason"] = reason
    return sidecar


def absent_step_signal(presence: str = "ABSENT",
                       reason: str | None = None) -> dict[str, Any]:
    """Exact zeros, mask all False, labeled. Never a fake measured zero."""
    if presence not in ("ABSENT", "STALE", "INVALID"):
        raise ValueError("absent_step_signal presence must be ABSENT, STALE, or INVALID")
    vector = [0.0] * 8
    mask = [False] * 8
    return {"vector8": vector,
            "sidecar": _sidecar(
                presence=presence, applied=False, vector=vector, mask=mask,
                slot_presence=[presence] * 8,
                counters={"pin_step": None, "cycle": None, "runner_t": None,
                          "applied_in_round": None, "lessons": None,
                          "round_phase_source": None,
                          "cycle_position_fraction": None},
                runner_age_s=None, reason=reason)}


def step_signal(*, pin_step: Any = None, cycle: Any = None,
                runner_t: Any = None, runner_age_s: Any = None,
                runner_fresh: Any = None,
                applied_in_round: Any = None, kept_fraction: Any = None,
                lessons: Any = None,
                round_phase_source: Any = None,
                cycle_position_fraction: Any = None,
                stale_after_s: float = STALE_AFTER_S) -> dict[str, Any]:
    """Step vector8 plus sidecar from raw counters, fail closed per slot.

    Runner slots need freshness evidence: runner_fresh True, or a
    runner_age_s inside stale_after_s. runner_fresh False or an older
    age zeroes slots 56-58 labeled STALE. No freshness evidence at all
    zeroes them labeled ABSENT. Round phase comes from
    applied_in_round, else kept_fraction times 320, else absent zeros.
    Callers outside training pass the pin cycle position equivalent
    as applied_in_round with round_phase_source pin_cycle_position
    (see counters_from_pin); the counters sidecar records the source
    and fraction so the definition is auditable per receipt.
    """
    vector = [0.0] * 8
    mask = [False] * 8
    slot_presence = ["ABSENT"] * 8

    step = _counter(pin_step)
    if step is not None and step > 0:
        vector[0] = pin_step_value(step)
        mask[0] = True
        slot_presence[0] = "PRESENT"
    elif pin_step is not None:
        slot_presence[0] = "INVALID"

    cyc = _counter(cycle)
    if cyc is not None and cyc > 0:
        vector[1] = cycle_value(cyc)
        mask[1] = True
        slot_presence[1] = "PRESENT"
    elif cycle is not None:
        slot_presence[1] = "INVALID"

    runner = _counter(runner_t)
    age = _counter(runner_age_s)
    if runner is not None and runner > 0:
        if runner_fresh is False or (age is not None and age > stale_after_s):
            slot_presence[2] = slot_presence[3] = slot_presence[4] = "STALE"
        elif runner_fresh is True or age is not None:
            vector[2] = runner_t_value(runner)
            vector[3], vector[4] = runner_phase_values(runner)
            mask[2] = mask[3] = mask[4] = True
            slot_presence[2] = slot_presence[3] = slot_presence[4] = "PRESENT"
        # No freshness evidence: slots stay ABSENT zeros, fail closed.
    elif runner_t is not None:
        slot_presence[2] = slot_presence[3] = slot_presence[4] = "INVALID"

    applied = _counter(applied_in_round)
    phase_source = None
    if applied is not None:
        phase_source = (round_phase_source if round_phase_source in
                        ("applied_in_round", "pin_cycle_position")
                        else "applied_in_round")
    if applied is None:
        frac = _counter(kept_fraction)
        if frac is not None and frac <= 1.0:
            applied = frac * ROUND_STEPS
            phase_source = "kept_fraction"
        elif kept_fraction is not None:
            slot_presence[5] = slot_presence[6] = "INVALID"
    if applied is not None:
        vector[5], vector[6] = round_phase_values(applied)
        mask[5] = mask[6] = True
        slot_presence[5] = slot_presence[6] = "PRESENT"
    elif applied_in_round is not None and slot_presence[5] == "ABSENT":
        slot_presence[5] = slot_presence[6] = "INVALID"

    taught = _counter(lessons)
    if taught is not None and taught > 0:
        vector[7] = lessons_value(taught)
        mask[7] = True
        slot_presence[7] = "PRESENT"
    elif lessons is not None:
        slot_presence[7] = "INVALID"

    if any(not math.isfinite(v) or abs(v) > 1.0 for v in vector):
        raise ValueError("step vector escaped [-1, 1]")
    applied_any = any(mask)
    if all(mask):
        presence = "PRESENT"
    elif applied_any:
        presence = "PARTIAL"
    elif "STALE" in slot_presence:
        presence = "STALE"
    elif "INVALID" in slot_presence:
        presence = "INVALID"
    else:
        presence = "ABSENT"
    position_fraction = _counter(cycle_position_fraction)
    if position_fraction is not None and position_fraction >= 1.0:
        position_fraction = None
    counters = {
        "pin_step": int(step) if step is not None else None,
        "cycle": int(cyc) if cyc is not None else None,
        "runner_t": int(runner) if runner is not None else None,
        "applied_in_round": applied,
        "lessons": int(taught) if taught is not None else None,
        "round_phase_source": phase_source if applied is not None else None,
        "cycle_position_fraction": (position_fraction
                                    if phase_source == "pin_cycle_position"
                                    else None),
    }
    return {"vector8": vector,
            "sidecar": _sidecar(
                presence=presence, applied=applied_any, vector=vector,
                mask=mask, slot_presence=slot_presence, counters=counters,
                runner_age_s=age)}


def apply_to_cond(cond: Sequence[float],
                  signal: Mapping[str, Any]) -> list[float]:
    """Copy of cond with step slots filled from a step signal result.

    A 54-wide cond grows to 62 by appending vector8. A 62-wide cond
    has slots 54-61 overwritten, so a stale or absent signal writes
    exact zeros and can never leak a previous vector into the model.
    Slots 0-53 are never touched.
    """
    vec = [float(v) for v in cond]
    if len(vec) < 54:
        raise ValueError("cond vector must have at least 54 slots")
    vector8 = [float(v) for v in signal["vector8"]]
    if len(vector8) != 8:
        raise ValueError("step signal vector8 must have 8 values")
    if any(not math.isfinite(v) or abs(v) > 1.0 for v in vector8):
        raise ValueError("step signal vector8 must be finite in [-1, 1]")
    if len(vec) == 54:
        return vec + vector8
    vec[54:62] = vector8
    return vec


def counters_from_pin(pin: Any) -> dict[str, Any]:
    """Public counters from a rawrphos-public-pin dict, or empty.

    Pin step is the promoted training_steps. Cycle is DERIVED from
    the lineage contract. Lessons are the promotion ledger count
    S_taught_lessons when present. Round phase outside training is
    the pin cycle position equivalent (see cycle_position), labeled
    pin_cycle_position in the sidecar, never a claim that a round is
    running. Anything malformed is omitted, never invented.
    """
    if not isinstance(pin, Mapping):
        return {}
    out: dict[str, Any] = {}
    step = _counter(pin.get("training_steps"))
    if step is not None and step > 0:
        out["pin_step"] = int(step)
        cyc = cycle_from_step(step)
        if cyc is not None:
            out["cycle"] = cyc
        position = cycle_position(step)
        if position is not None:
            out["applied_in_round"] = position["phase_steps"]
            out["round_phase_source"] = "pin_cycle_position"
            out["cycle_position_fraction"] = (
                position["cycle_position_fraction"])
    promo = pin.get("promotion")
    ledger = promo.get("ledger_accounting") if isinstance(promo, Mapping) else None
    if isinstance(ledger, Mapping):
        taught = _counter(ledger.get("S_taught_lessons"))
        if taught is not None and taught > 0:
            out["lessons"] = int(taught)
    return out


def sample_virtual_counters(u_step: float, u_runner: float, *,
                            parent_step: float, current_t: float,
                            applied_in_round: float,
                            parent_cycle: float | None = None,
                            parent_lessons: float | None = None) -> dict[str, Any]:
    """Virtual step counters for one training row, from two uniforms.

    The virtual pin step is log-uniform on [14000, parent_step * 4]
    and the virtual runner t is log-uniform on [1e8, current_t * 4],
    both independent of the row text, so the model learns the step
    slots as a clock it can read rather than a label for content.
    Cycle and lessons follow the virtual step by the parent empirical
    ratios (cycle per step, lessons per step), so the eight slots
    stay mutually consistent at every virtual age. Round phase is the
    real in-round applied index. Uniforms must lie in [0, 1).
    """
    for name, u in (("u_step", u_step), ("u_runner", u_runner)):
        if isinstance(u, bool) or not isinstance(u, (int, float)) \
                or not math.isfinite(float(u)) or not 0.0 <= float(u) < 1.0:
            raise ValueError(f"{name} must be a uniform in [0, 1)")
    parent = _counter(parent_step)
    current = _counter(current_t)
    if parent is None or parent < 14000:
        raise ValueError("parent_step must be at least 14000")
    if current is None or current < 1e8:
        raise ValueError("current_t must be at least 1e8")
    step_lo, step_hi = 14000.0, parent * 4.0
    virtual_step = math.exp(math.log(step_lo)
                            + float(u_step) * (math.log(step_hi) - math.log(step_lo)))
    t_lo, t_hi = 1e8, current * 4.0
    virtual_t = math.exp(math.log(t_lo)
                         + float(u_runner) * (math.log(t_hi) - math.log(t_lo)))
    if parent_cycle is not None and _counter(parent_cycle):
        cycle_ratio = float(parent_cycle) / parent
    else:
        cycle_ratio = 114.0 / 54704.0  # pin 54704, cycle 114 fallback
    if parent_lessons is not None and _counter(parent_lessons):
        lessons_ratio = float(parent_lessons) / parent
    else:
        lessons_ratio = 5749.0 / 54704.0  # pin ledger fallback
    return {
        "pin_step": virtual_step,
        "cycle": max(1.0, virtual_step * cycle_ratio),
        "runner_t": virtual_t,
        "runner_fresh": True,  # virtual draw, labeled in the receipt
        "applied_in_round": float(applied_in_round),
        "lessons": max(1.0, virtual_step * lessons_ratio),
        "step_sample_range": [step_lo, step_hi],
        "runner_sample_range": [t_lo, t_hi],
    }

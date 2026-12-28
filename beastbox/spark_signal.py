"""Spark signal for cond54 slots 18-53: bounded, labeled, fail closed.

Slots 18-53 were exact zeros in every training row and masked at serving,
so the cond_in columns behind them never received gradient. This module is
the one pure producer that fills them, shared by training, guest serving,
and the Onyxx layer publish, so all three see the identical transform.

Slot allocation (36 values, cond54 indices 18-53):
  18-29  spark state block: 12D state y derived from one Rigetti
         rigetti.sim.qvm tick's counts (SIMULATED, not a QPU).
  30-41  spark derivative block: (y_t - y_{t-1}) / 2 in feature space,
         scaled by nominal_dt / dt when that ratio is inside [0.5, 2],
         never differenced across a gap (SIMULATED).
  42-53  respark block: r = 0.92 r + 0.08 (2u - 1) per channel, u from
         beastbox.quantum_feed.respark (RECORDED-derived draws, never a
         new measurement).

Per channel, causal homeostatic normalization over the tick sequence:
  m: EMA mean, eta 0.02, prior 0, clipped to [-1, 1].
  v: EMA of (y - m_prev)^2, priors state 0.25, derivative 0.01,
     respark 0.02, clipped at use to floors/caps state [0.02, 1],
     derivative [0.0005, 0.25], respark [0.005, 1/3].
  z = clip((y - m_prev) / sqrt(clip(v_prev)), -4, 4).
  x = tanh(kappa * alpha * w_block * z), kappa 4, alpha 0.2,
      weights state 0.7, derivative 1.0, respark 0.35.
Every x is in (-1, 1) by construction; the vector norm is under 6.

Absent, stale, or invalid input is exact zeros with mask False and a
sidecar label, never a fake measured zero. Presence, source labels, tick
age, norm, and saturation fraction travel in the sidecar, never encoded
as cond magnitudes. No network in this module.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Sequence

SCHEMA = "beastbox-spark-signal/v1"
TRANSFORM_ID = "spark-signal-homeostatic-v1"
SLOT_RANGE = "18-53"
ALPHA = 0.2
KAPPA = 4.0
ETA = 0.02
WARMUP_TICKS = 50
NOMINAL_DT_S = 60.0
STALE_AFTER_S = 180.0  # 3 nominal ticks; older than this fails closed
SATURATION_ABS = 0.95

# block name -> (cond54 slot start, weight, v prior, v floor, v cap, source)
BLOCKS = {
    "state": (18, 0.7, 0.25, 0.02, 1.0, "SIMULATED"),
    "derivative": (30, 1.0, 0.01, 0.0005, 0.25, "SIMULATED"),
    "respark": (42, 0.35, 0.02, 0.005, 1.0 / 3.0, "RECORDED-derived"),
}
BLOCK_ORDER = ("state", "derivative", "respark")
LABELS = {
    "state": "Rigetti SIMULATED (rigetti.sim.qvm, not QPU)",
    "derivative": "Rigetti SIMULATED (rigetti.sim.qvm, not QPU)",
    "respark": "RECORDED-derived/SIMULATED-respark",
}


def _clip(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def tick_state12(row: Mapping[str, Any]) -> list[float]:
    """12D spark state y in [-1, 1]^12 from one Rigetti tick's counts.

    Channels 0, 1, 3, 4, 5 reuse beastbox.routing.rigetti_quantum_features
    exactly (p_bit0, p_bit1, odd_parity, entropy, zz_correlation). The rest
    are the same kind of count-derived summaries on the 3-bit outcomes:
    p_bit2, the other two pairwise zz correlations, mean Hamming weight,
    corner difference and corner mass, and the largest outcome share.
    No field is invented: every channel is a function of counts and shots
    already recorded on the tick. Raises ValueError on a malformed tick.
    """
    from .routing import rigetti_quantum_features

    if not isinstance(row, Mapping):
        raise ValueError("spark tick must be a mapping")
    growth = row.get("growth_source")
    record = growth if isinstance(growth, Mapping) else row
    counts = record.get("counts")
    shots = record.get("shots")
    # rigetti_quantum_features validates target, counts, and shots.
    feats = rigetti_quantum_features(
        {"target": record.get("target", "rigetti.sim.qvm"),
         "counts": counts, "shots": shots})
    width = len(next(iter(counts)))
    if width != 3:
        raise ValueError("spark signal state12 needs 3-bit tick counts")

    def p_bit(i: int) -> float:
        return sum(v for k, v in counts.items() if k[i] == "1") / shots

    def zz(i: int, j: int) -> float:
        return sum(v * (1 if k[i] == k[j] else -1)
                   for k, v in counts.items()) / shots

    weight = sum(v * k.count("1") for k, v in counts.items()) / shots
    corner_diff = (counts.get("000", 0) - counts.get("111", 0)) / shots
    corner_mass = (counts.get("000", 0) + counts.get("111", 0)) / shots
    max_share = max(counts.values()) / shots
    y = [
        feats["p_bit0"],
        feats["p_bit1"],
        2.0 * p_bit(2) - 1.0,
        feats["odd_parity"],
        feats["entropy"],
        feats["zz_correlation"],
        zz(0, 1),
        zz(1, 2),
        2.0 * weight / 3.0 - 1.0,
        corner_diff,
        2.0 * corner_mass - 1.0,
        2.0 * max_share - 1.0,
    ]
    if any(not math.isfinite(v) or abs(v) > 1.0 + 1e-6 for v in y):
        raise ValueError("spark state12 channel outside [-1, 1]")
    return [_clip(float(v), -1.0, 1.0) for v in y]


def _tick_parts(item: Any) -> tuple[list[float], float | None, int | None]:
    """(state12, at_epoch or None, tick number or None) for one input.

    Accepts a recorded tick row, a counts record, or a bare 12-vector.
    Raises ValueError when the item cannot be read as a spark tick.
    """
    if isinstance(item, Mapping):
        y = tick_state12(item)
        at = item.get("at_epoch")
        tick = item.get("tick")
        return (y,
                float(at) if isinstance(at, (int, float))
                and not isinstance(at, bool) and math.isfinite(float(at))
                else None,
                int(tick) if isinstance(tick, int)
                and not isinstance(tick, bool) else None)
    if isinstance(item, Sequence) and not isinstance(item, (str, bytes)):
        y = [float(v) for v in item]
        if len(y) != 12 or any(not math.isfinite(v) or abs(v) > 1.0 + 1e-6
                               for v in y):
            raise ValueError("spark feature vector must be 12 finite values in [-1, 1]")
        return [_clip(v, -1.0, 1.0) for v in y], None, None
    raise ValueError("spark tick must be a tick row, counts record, or 12-vector")


def _sidecar(*, presence: str, applied: bool, vector: list[float],
             mask: list[bool], blocks: dict[str, dict[str, Any]],
             tick: int | None, at_epoch: float | None,
             age_seconds: float | None, dt_seconds: float | None,
             ticks_seen: int, reason: str | None = None) -> dict[str, Any]:
    norm = math.sqrt(sum(v * v for v in vector))
    saturated = sum(1 for v in vector if abs(v) > SATURATION_ABS)
    sidecar: dict[str, Any] = {
        "schema": SCHEMA,
        "transform": TRANSFORM_ID,
        "slots": SLOT_RANGE,
        "alpha": ALPHA,
        "kappa": KAPPA,
        "eta": ETA,
        "presence": presence,
        "applied": applied,
        "mask36": mask,
        "blocks": blocks,
        "norm": norm,
        "saturation_fraction": saturated / 36.0,
        "tick": tick,
        "tick_at_epoch": at_epoch,
        "age_seconds": age_seconds,
        "dt_seconds": dt_seconds,
        "ticks_seen": ticks_seen,
        "warmup": bool(applied and ticks_seen <= WARMUP_TICKS),
        "label": ("spark state/derivative SIMULATED (rigetti.sim.qvm, "
                  "not QPU); respark RECORDED-derived"),
    }
    if reason is not None:
        sidecar["reason"] = reason
    return sidecar


def _block_receipt(name: str, presence: str, mask: list[bool],
                   values: list[float]) -> dict[str, Any]:
    start, weight, _prior, _floor, _cap, source = BLOCKS[name]
    return {
        "slots": f"{start}-{start + 11}",
        "presence": presence,
        "source": source if presence not in ("ABSENT",) else "NONE",
        "label": LABELS[name] if presence not in ("ABSENT",) else "absent, masked zero",
        "weight": weight,
        "mask": mask,
        "norm": math.sqrt(sum(v * v for v in values)),
    }


def absent_signal(presence: str = "ABSENT", reason: str | None = None,
                  *, tick: int | None = None, at_epoch: float | None = None,
                  age_seconds: float | None = None,
                  ticks_seen: int = 0) -> dict[str, Any]:
    """Exact zeros, mask all False, labeled. Never a fake measured zero."""
    if presence not in ("ABSENT", "STALE", "INVALID"):
        raise ValueError("absent_signal presence must be ABSENT, STALE, or INVALID")
    vector = [0.0] * 36
    mask = [False] * 36
    blocks = {}
    for name in BLOCK_ORDER:
        receipt = _block_receipt(name, presence, [False] * 12, [0.0] * 12)
        if presence != "ABSENT":
            # Stale or invalid still names the source that failed closed.
            receipt["source"] = BLOCKS[name][5]
            receipt["label"] = LABELS[name]
        blocks[name] = receipt
    return {"vector36": vector,
            "sidecar": _sidecar(presence=presence, applied=False,
                                vector=vector, mask=mask, blocks=blocks,
                                tick=tick, at_epoch=at_epoch,
                                age_seconds=age_seconds, dt_seconds=None,
                                ticks_seen=ticks_seen, reason=reason)}


def _default_respark_uniforms(seed: str, position: int) -> list[float]:
    """12 respark uniforms u in [0, 1) for one tick position.

    Uses beastbox.quantum_feed.respark, the one strict door for
    RECORDED-derived draws, with the same per-channel position scheme as
    quantum_feed.channel_respark (position * 100003 + channel).
    """
    from .quantum_feed import respark

    return [float(respark(seed, position * 100003 + j,
                          f"spark-signal:ch{j}")["uniform"])
            for j in range(12)]


def spark_signal_series(
        ticks: Sequence[Any], *, now: float | None = None,
        stale_after_s: float = STALE_AFTER_S,
        nominal_dt_s: float = NOMINAL_DT_S,
        respark_seed: str | None = None,
        respark_uniforms: Callable[[str, int], list[float]] | None = None,
) -> list[dict[str, Any]]:
    """One causal signal per input tick, oldest to newest.

    Entry i is computed only from ticks up to i, so a training bank can
    pair each row with the signal as of its own tick. The last entry is
    stale-checked against now when now is given; earlier entries are
    historical and are not stale-checked. An invalid tick yields exact
    zeros labeled INVALID at its position, freezes the statistics, and
    breaks the derivative chain for the next tick.
    """
    if respark_seed is None:
        from .quantum_feed import DEFAULT_SEED
        respark_seed = DEFAULT_SEED
    uniforms_fn = respark_uniforms or _default_respark_uniforms

    # Per-channel EMA state across the 36 raw channels.
    mean = [0.0] * 36
    var: list[float] = []
    for name in BLOCK_ORDER:
        var.extend([BLOCKS[name][2]] * 12)
    respark_r = [0.0] * 12
    prev_y: list[float] | None = None
    prev_at: float | None = None
    prev_tick: int | None = None
    out: list[dict[str, Any]] = []
    items = list(ticks)

    for index, item in enumerate(items):
        try:
            y, at, tick = _tick_parts(item)
        except (ValueError, TypeError, KeyError):
            out.append(absent_signal(
                "INVALID", "tick failed validation; statistics frozen",
                ticks_seen=index))
            prev_y, prev_at, prev_tick = None, None, None
            respark_r = [0.0] * 12
            continue

        dt = (at - prev_at) if (at is not None and prev_at is not None) else None
        regressed = (dt is not None and dt <= 0) or (
            tick is not None and prev_tick is not None and tick <= prev_tick)
        if regressed:
            out.append(absent_signal(
                "INVALID", "tick timestamp or number regressed; statistics frozen",
                tick=tick, at_epoch=at, ticks_seen=index))
            prev_y, prev_at, prev_tick = None, None, None
            respark_r = [0.0] * 12
            continue
        tick_gap = (tick is not None and prev_tick is not None
                    and tick - prev_tick != 1)
        time_gap = dt is not None and not (0.5 * nominal_dt_s <= dt
                                           <= 2.0 * nominal_dt_s)
        derivative_ok = prev_y is not None and not tick_gap and not time_gap
        if prev_y is None or tick_gap or (dt is not None
                                          and dt > 2.0 * nominal_dt_s):
            respark_r = [0.0] * 12  # reset after any gap, never replayed

        if derivative_ok:
            ratio = (nominal_dt_s / dt) if dt else 1.0
            derivative = [_clip((y[j] - prev_y[j]) / 2.0 * ratio, -1.0, 1.0)
                          for j in range(12)]
        else:
            derivative = [0.0] * 12

        position = tick if tick is not None else index
        uniforms = uniforms_fn(respark_seed, position)
        if len(uniforms) != 12 or any(
                not math.isfinite(float(u)) or not 0.0 <= float(u) < 1.0
                for u in uniforms):
            raise ValueError("respark uniforms must be 12 values in [0, 1)")
        respark_r = [0.92 * respark_r[j] + 0.08 * (2.0 * float(uniforms[j]) - 1.0)
                     for j in range(12)]

        raw = y + derivative + list(respark_r)
        vector: list[float] = []
        for block_index, name in enumerate(BLOCK_ORDER):
            _start, weight, _prior, floor, cap, _source = BLOCKS[name]
            for j in range(12):
                c = block_index * 12 + j
                if name == "derivative" and not derivative_ok:
                    vector.append(0.0)
                    continue
                z = _clip((raw[c] - mean[c])
                          / math.sqrt(_clip(var[c], floor, cap)), -4.0, 4.0)
                vector.append(math.tanh(KAPPA * ALPHA * weight * z))

        # Statistics update after z, on present ticks only. The derivative
        # block updates only when the derivative itself is present.
        for block_index, name in enumerate(BLOCK_ORDER):
            if name == "derivative" and not derivative_ok:
                continue
            for j in range(12):
                c = block_index * 12 + j
                resid = raw[c] - mean[c]
                mean[c] = _clip((1.0 - ETA) * mean[c] + ETA * raw[c],
                                -1.0, 1.0)
                var[c] = (1.0 - ETA) * var[c] + ETA * resid * resid

        mask = [True] * 12 + [derivative_ok] * 12 + [True] * 12
        ticks_seen = index + 1
        warm = ticks_seen <= WARMUP_TICKS
        if derivative_ok:
            deriv_presence = "WARMUP" if warm else "PRESENT"
        elif prev_y is None:
            deriv_presence = "ABSENT"
        else:
            deriv_presence = "INVALID"
        blocks = {
            "state": _block_receipt(
                "state", "WARMUP" if warm else "PRESENT",
                mask[0:12], vector[0:12]),
            "derivative": _block_receipt(
                "derivative", deriv_presence, mask[12:24], vector[12:24]),
            "respark": _block_receipt(
                "respark", "WARMUP" if warm else "PRESENT",
                mask[24:36], vector[24:36]),
        }
        if deriv_presence == "ABSENT":
            blocks["derivative"]["reason"] = (
                "no previous tick; derivative never differenced across a gap")
        elif deriv_presence == "INVALID":
            blocks["derivative"]["reason"] = (
                "tick gap or dt outside [0.5, 2] nominal; derivative masked")
        age = (float(now) - at) if (now is not None and at is not None
                                    and index == len(items) - 1) else None
        out.append({"vector36": vector,
                    "sidecar": _sidecar(
                        presence="WARMUP" if warm else "PRESENT",
                        applied=True, vector=vector, mask=mask, blocks=blocks,
                        tick=tick, at_epoch=at, age_seconds=age,
                        dt_seconds=dt, ticks_seen=ticks_seen)})
        prev_y, prev_at, prev_tick = y, at, tick

    if out and now is not None:
        last = out[-1]["sidecar"]
        age = last["age_seconds"]
        if last["applied"] and age is not None and age < 0:
            out[-1] = absent_signal(
                "INVALID",
                "latest spark tick is ahead of the producer/consumer clock",
                tick=last["tick"], at_epoch=last["tick_at_epoch"],
                age_seconds=age, ticks_seen=last["ticks_seen"])
        elif last["applied"] and age is not None and age > stale_after_s:
            out[-1] = absent_signal(
                "STALE",
                f"latest spark tick age {age:.1f}s exceeds {stale_after_s:.0f}s",
                tick=last["tick"], at_epoch=last["tick_at_epoch"],
                age_seconds=age, ticks_seen=last["ticks_seen"])
    return out


def spark_signal(ticks: Sequence[Any], **kwargs: Any) -> dict[str, Any]:
    """Signal for the latest tick in the sequence, or labeled zeros."""
    items = list(ticks) if ticks is not None else []
    if not items:
        return absent_signal("ABSENT", "no spark ticks available")
    return spark_signal_series(items, **kwargs)[-1]


def apply_to_cond54(cond54: Sequence[float],
                    signal: Mapping[str, Any]) -> list[float]:
    """Copy of cond54 with slots 18-53 filled from a spark signal result.

    Slots 0-17 are never touched. A signal that is not applied writes
    exact zeros into 18-53, so stale or absent can never leak a previous
    vector into the model.
    """
    vec = [float(v) for v in cond54]
    if len(vec) < 54:
        raise ValueError("cond54 vector must have at least 54 slots")
    vector36 = [float(v) for v in signal["vector36"]]
    if len(vector36) != 36:
        raise ValueError("spark signal vector36 must have 36 values")
    vec[18:54] = vector36
    return vec


def published_block(result: Mapping[str, Any]) -> dict[str, Any]:
    """The transport shape every consumer reads, with exact age fields.

    Carries tick_at_epoch and stale_after_s beside vector36 so any
    consumer can age the block at use time and fail closed past the
    bound, instead of trusting an applied flag minted by a slower
    transport cycle. Labels stay exact per block: state and
    derivative SIMULATED, respark RECORDED-derived.
    """
    sidecar = result["sidecar"]
    return {"vector36": list(result["vector36"]),
            "slots": sidecar["slots"],
            "applied": sidecar["applied"],
            "presence": sidecar["presence"],
            "norm": sidecar["norm"],
            "saturation_fraction": sidecar["saturation_fraction"],
            "tick": sidecar["tick"],
            "tick_at_epoch": sidecar["tick_at_epoch"],
            "tick_age_seconds": sidecar["age_seconds"],
            "stale_after_s": STALE_AFTER_S,
            "mask36": sidecar["mask36"],
            "blocks": sidecar["blocks"],
            "label": sidecar["label"],
            "transform": sidecar["transform"],
            "schema": sidecar["schema"]}

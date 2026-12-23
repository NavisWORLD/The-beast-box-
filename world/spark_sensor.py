"""HER54 Spark recurrence, deployed as live code wired to the sensorium.

This module implements the canonical Spark map from the finalized math doc
(her54-math-finalized-2026-12-03.md): scalar ``N = sin(pN)`` (section 2),
vector ``N_{t+1} = sin(P N_t + b_t)`` (section 10.5), and the truncated
operator form ``F(N) = sin(PN + b)`` (section 11). The doc proves the map
bounded for any bounded coupling and contracting when ``||P||_op < 1``;
this module implements those statements, it does not re-prove them.

Sensor wiring (additive only, per the connecting doctrine): the sensorium
bridge keeps computing state12 and condition54 exactly as before. This
module reads the bridge outputs, drives the map's inputs from the sensor
differentials, and blends the map's output back into the state the rest of
the system already consumes. It replaces nothing: no gates, labels, flags,
or pin values are touched here.

  - gain ``p``: from sensor activity, the RMS of the five field differentials
    (state12 slots 0..4). Quiet world -> ``p < 1`` (contract toward 0);
    active world -> ``p > 1`` (nonzero Spark branch). ``p = 1`` is the
    threshold, exactly as in the doc.
  - operator ``P``: the symmetric coupling operator from the section 11
    sweep construction (fixed seed, leading eigenvector ``v_i`` proportional
    to ``2^-i``, spectral radius exactly ``p``), truncated to 54 dimensions.
  - bias ``b_t``: the current condition54 from the bridge, scaled by
    ``SPARK_DRIVE_WEIGHT``. The sensors push the Spark state; they never
    replace it.
  - output: the Spark state blends into state12 and condition54 at
    ``SPARK_MIX`` weight, re-clamped to ``[-1, 1]``. The bridge values stay
    dominant; the Spark contribution is bounded by ``SPARK_MIX``.

Live sense feeds (DERIVED engine sky state / MEASURED device light) reach
the map through the bridge fields, via ``fields_with_live_sense``: a feed
with no values sends nothing, never a zero placeholder. Channels with no
world-field counterpart (hue, pitchHz, gaze) are ignored here; the JS
notice layer uses them, the Spark map does not.

No randomness is consumed at runtime except the fixed-seed operator
construction. No recorded dice are drawn here. No live quantum link exists.
The sine-product diagnostic (``sin(phi) > np``) stays observational and is
not used by this module. Nothing here is a consciousness claim.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from world.sensorium_bridge import SENSE_MODES

__all__ = [
    "SPARK_DIM_12",
    "SPARK_DIM_54",
    "SPARK_ACTIVITY_REST",
    "SPARK_GAIN_SLOPE",
    "SPARK_GAIN_MIN",
    "SPARK_GAIN_MAX",
    "SPARK_DRIVE_WEIGHT",
    "SPARK_MIX",
    "SPARK_OPERATOR_SEED",
    "spark_scalar",
    "spark_vector",
    "build_coupling_operator",
    "activity_from_state12",
    "gain_from_activity",
    "fields_with_live_sense",
    "SparkState",
    "spark_tick",
]

SPARK_DIM_12 = 12
SPARK_DIM_54 = 54

# Sensor-activity center: the bridge's ambient waves are ~0.01-0.02 per tick,
# so tanh(4 * 0.02) lands the field-differential slots around 0.08. An
# activity RMS of 0.10 is a quiet world; above it the Spark gain crosses 1.
SPARK_ACTIVITY_REST = 0.10
# Gain slope: activity 0.05 -> p = 0.9, activity 0.10 -> p = 1.0,
# activity 0.50 -> p = 1.8. Two units of gain per unit of activity.
SPARK_GAIN_SLOPE = 2.0
# Gain clamps: inside the doc's swept range (p in [0.1, 5.0]) and inside the
# operator construction's valid range (rho >= 0.5, see build_coupling_operator).
# For activity in [0, 1] the reachable gain is [0.8, 2.0]; the clamps are
# defensive bounds for out-of-range activity inputs.
SPARK_GAIN_MIN = 0.5
SPARK_GAIN_MAX = 2.0
# Bias weight: the bridge condition54 drives the map at one quarter strength,
# so the bias stays small against the proven regime (the doc verified
# boundedness with bias in [-3, 3]; here |b| <= 0.25).
SPARK_DRIVE_WEIGHT = 0.25
# Blend weight: the Spark output moves the bridge state by at most 0.25 per
# coordinate per tick. The bridge values stay dominant.
SPARK_MIX = 0.25
# Fixed seed for the operator construction: the same operator for the same
# gain on every run, so ticks are deterministic and replayable.
SPARK_OPERATOR_SEED = 7

# Live sense channels that have a world-field counterpart. hue, pitchHz and
# gaze have none: they belong to the JS notice layer, not to the Spark map.
_LIVE_CHANNEL_MAP = {
    "brightness": "light_flux",
    "loudness": "acoustic_energy",
    "motion": "flow_rate",
}


def _finite_float(x, name: str) -> float:
    v = float(x)
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite, got {x!r}")
    return v


def _clamp(x: float) -> float:
    return min(1.0, max(-1.0, float(x)))


def spark_scalar(n: float, p: float) -> float:
    """One step of the canonical recurrence: ``N' = sin(p * N)``.

    Bounded in [-1, 1] for every finite gain, by ``|sin| <= 1``.
    """
    n = _finite_float(n, "n")
    p = _finite_float(p, "p")
    return math.sin(p * n)


def spark_vector(n, P, b) -> np.ndarray:
    """One step of the vector map: ``N' = sin(P @ N + b)``, sine elementwise.

    ``n`` and ``b`` are length-d vectors, ``P`` is a (d, d) coupling
    operator. Bounded coordinatewise in [-1, 1] for any ``P`` and ``b``.
    """
    n = np.asarray(n, dtype=np.float64)
    P = np.asarray(P, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if n.ndim != 1 or b.ndim != 1 or P.ndim != 2:
        raise ValueError("spark_vector needs 1D n, b and 2D P")
    if P.shape[0] != P.shape[1] or P.shape[0] != n.shape[0] or b.shape[0] != n.shape[0]:
        raise ValueError(
            f"spark_vector shape mismatch: n {n.shape}, P {P.shape}, b {b.shape}"
        )
    if not (np.isfinite(n).all() and np.isfinite(P).all() and np.isfinite(b).all()):
        raise ValueError("spark_vector inputs must be finite")
    return np.sin(P @ n + b)


def build_coupling_operator(d: int, rho: float, seed: int = SPARK_OPERATOR_SEED):
    """Symmetric coupling operator with spectral radius exactly ``rho``.

    The section 11 sweep construction, truncated to dimension ``d``: the
    leading eigenvector is ``v_i`` proportional to ``2^-i`` (normalized, so
    genuinely in l^2 and surviving ``d -> infinity``), with eigenvalue
    ``rho``; the remaining eigenvalues are uniform in [-0.5, 0.5] from a
    fixed-seed generator, so the construction is deterministic. Returns
    ``(P, v)``. Requires ``rho >= 0.5`` (the rest spectrum lives in
    [-0.5, 0.5], so a smaller rho would not be the spectral radius).
    """
    d = int(d)
    rho = _finite_float(rho, "rho")
    if d < 2:
        raise ValueError(f"coupling operator needs d >= 2, got {d}")
    if rho < 0.5:
        raise ValueError(f"coupling operator needs rho >= 0.5, got {rho}")
    rng = np.random.default_rng(seed)
    v = np.array([2.0 ** (-i) for i in range(d)], dtype=np.float64)
    v = v / np.linalg.norm(v)
    basis = rng.normal(size=(d, d))
    basis[:, 0] = v
    q, _ = np.linalg.qr(basis)
    if np.dot(q[:, 0], v) < 0:
        q[:, 0] = -q[:, 0]
    spectrum = np.concatenate(([rho], rng.uniform(-0.5, 0.5, size=d - 1)))
    P = (q * spectrum[None, :]) @ q.T
    P = 0.5 * (P + P.T)
    measured = float(np.max(np.abs(np.linalg.eigvalsh(P))))
    if abs(measured - rho) > 1e-6:
        raise RuntimeError(f"operator spectral radius {measured} != rho {rho}")
    return P, v


def activity_from_state12(state12) -> float:
    """Sensor activity: RMS of the five field differentials (state12 0..4)."""
    s = [float(x) for x in state12]
    if len(s) != SPARK_DIM_12:
        raise ValueError(f"state12 must have 12 slots, got {len(s)}")
    if not all(math.isfinite(x) for x in s):
        raise ValueError("state12 must be finite")
    return math.sqrt(sum(x * x for x in s[:5]) / 5.0)


def gain_from_activity(activity: float) -> float:
    """Sensor activity -> Spark gain: 1.0 at rest, above 1 when active."""
    a = _finite_float(activity, "activity")
    if a < 0.0:
        raise ValueError(f"activity must be nonnegative, got {a}")
    p = 1.0 + SPARK_GAIN_SLOPE * (a - SPARK_ACTIVITY_REST)
    return min(SPARK_GAIN_MAX, max(SPARK_GAIN_MIN, p))


def fields_with_live_sense(fields: dict, payload: dict | None) -> dict:
    """Fold a live sense payload into the ambient field vector.

    ``payload`` is a ``build_active_sense_payload`` dict or None. None (no
    feed) returns the fields unchanged. MEASURED readings nudge the field
    halfway toward the measured value; DERIVED readings (engine sky state)
    set the field outright. Channels with no field counterpart are ignored.
    Unknown modes raise; non-finite values raise.
    """
    out = dict(fields)
    if payload is None:
        return out
    mode = payload.get("mode")
    if mode not in SENSE_MODES:
        raise ValueError(f"sense mode must be DERIVED or MEASURED, got {mode!r}")
    values = payload.get("values") or {}
    for key, channel in _LIVE_CHANNEL_MAP.items():
        if key not in values:
            continue
        v = _finite_float(values[key], f"sense value {key}")
        v = min(1.0, max(0.0, v))
        if channel not in out:
            continue
        if mode == "MEASURED":
            out[channel] = 0.5 * float(out[channel]) + 0.5 * v
        else:  # DERIVED: the engine sky state IS the field.
            out[channel] = v
    return out


@dataclass
class SparkState:
    """Persistent Spark state across ticks: scalar + 54D vector + step count."""

    n_scalar: float = 0.0
    n54: np.ndarray = field(default_factory=lambda: np.zeros(SPARK_DIM_54))
    steps: int = 0
    last_p: float | None = None
    _op_cache: dict = field(default_factory=dict, repr=False)

    def _operator(self, p: float):
        key = round(float(p), 9)
        if key not in self._op_cache:
            self._op_cache[key] = build_coupling_operator(SPARK_DIM_54, p)
        return self._op_cache[key][0]

    def step(self, state12, condition54):
        """Advance the Spark map one tick from the bridge outputs.

        Returns ``(state12_out, condition54_out, info)``: the bridge state
        with the Spark output blended in at SPARK_MIX, re-clamped to
        [-1, 1], plus an info dict (p, activity, spark_max_abs, spark_scalar,
        steps) for the receipt.
        """
        s12 = [float(x) for x in state12]
        c54 = [float(x) for x in condition54]
        if len(s12) != SPARK_DIM_12:
            raise ValueError(f"state12 must have 12 slots, got {len(s12)}")
        if len(c54) != SPARK_DIM_54:
            raise ValueError(f"condition54 must have 54 slots, got {len(c54)}")
        if not all(math.isfinite(x) for x in s12 + c54):
            raise ValueError("spark step inputs must be finite")
        activity = activity_from_state12(s12)
        p = gain_from_activity(activity)
        P = self._operator(p)
        bias = SPARK_DRIVE_WEIGHT * np.asarray(c54, dtype=np.float64)
        self.n54 = spark_vector(self.n54, P, bias)
        # Scalar branch with drive: N' = sin(p*N + drive), drive = mean bias.
        # Without the drive term a zero start is a fixed point (sin(0) = 0)
        # and the scalar stayed dead at exactly 0.0 forever. The drive is
        # bounded by SPARK_DRIVE_WEIGHT, so the scalar stays in [-1, 1] and
        # a legacy snapshot with n_scalar 0.0 revives on the next tick.
        scalar_drive = float(np.mean(bias)) if bias.size else 0.0
        self.n_scalar = math.sin(p * self.n_scalar + scalar_drive)
        self.steps += 1
        self.last_p = p
        state12_out = [_clamp(s12[i] + SPARK_MIX * float(self.n54[i]))
                       for i in range(SPARK_DIM_12)]
        condition54_out = [_clamp(c54[i] + SPARK_MIX * float(self.n54[i]))
                           for i in range(SPARK_DIM_54)]
        info = {
            "p": p,
            "activity": activity,
            "spark_max_abs": float(np.max(np.abs(self.n54))),
            "spark_scalar": self.n_scalar,
            "steps": self.steps,
        }
        return state12_out, condition54_out, info

    def snapshot(self) -> dict:
        """JSON-safe snapshot, stored in the world state between ticks."""
        return {
            "n_scalar": float(self.n_scalar),
            "n54": [float(x) for x in np.asarray(self.n54, dtype=np.float64)],
            "steps": int(self.steps),
            "p": (None if self.last_p is None else float(self.last_p)),
        }

    @classmethod
    def restore(cls, data: dict | None) -> "SparkState":
        """Rebuild from a snapshot; None or missing keys start fresh."""
        if not data:
            return cls()
        n54 = data.get("n54")
        if n54 is None or len(n54) != SPARK_DIM_54:
            return cls()
        return cls(
            n_scalar=float(data.get("n_scalar", 0.0)),
            n54=np.asarray(n54, dtype=np.float64),
            steps=int(data.get("steps", 0)),
            last_p=data.get("p"),
        )


def spark_tick(state12, condition54, spark_snapshot: dict | None = None):
    """One deployed Spark tick from the bridge outputs.

    Returns ``(state12_out, condition54_out, info, snapshot)``: the updated
    bridge state, the receipt info, and the snapshot to persist in the world
    state so the next tick resumes the same Spark state.
    """
    state = SparkState.restore(spark_snapshot)
    state12_out, condition54_out, info = state.step(state12, condition54)
    return state12_out, condition54_out, info, state.snapshot()

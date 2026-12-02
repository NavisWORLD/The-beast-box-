"""HER54 phase and sine/product inequality diagnostics.

The phase is a derived observable over the existing 8 x 12 and 8 x 42
state arrays. It is telemetry only: it does not feed back into the oscillator.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np


def her54_phase(
    x12: np.ndarray,
    x42: np.ndarray,
    dx12: np.ndarray,
    dx42: np.ndarray,
    w12: np.ndarray,
    w42: np.ndarray,
    omega0: float,
    *,
    amplitude_epsilon: float = 1e-12,
) -> float:
    """Return a deterministic scalar phase in radians from HER54 state.

    q is the mean of the weighted 12D and 42D projections. qdot is formed
    identically from the deterministic state derivative. The derivative is
    normalized by a fixed, caller-declared reference angular frequency.
    """
    arrays = (x12, x42, dx12, dx42, w12, w42)
    if not all(np.isfinite(np.asarray(a, dtype=np.float64)).all() for a in arrays):
        raise ValueError("HER54 phase inputs must be finite")
    if not math.isfinite(float(omega0)) or omega0 <= 0.0:
        raise ValueError("omega0 must be finite and positive")
    if not math.isfinite(float(amplitude_epsilon)) or amplitude_epsilon < 0.0:
        raise ValueError("amplitude_epsilon must be finite and nonnegative")

    x12 = np.asarray(x12, dtype=np.float64)
    x42 = np.asarray(x42, dtype=np.float64)
    dx12 = np.asarray(dx12, dtype=np.float64)
    dx42 = np.asarray(dx42, dtype=np.float64)
    w12 = np.asarray(w12, dtype=np.float64)
    w42 = np.asarray(w42, dtype=np.float64)

    if x12.ndim != 2 or x12.shape[1] != 12:
        raise ValueError("x12 must have shape (entities, 12)")
    if x42.ndim != 2 or x42.shape[1] != 42:
        raise ValueError("x42 must have shape (entities, 42)")
    if dx12.shape != x12.shape or dx42.shape != x42.shape:
        raise ValueError("state derivatives must match their state array shapes")
    if x12.shape[0] != x42.shape[0] or x12.shape[0] == 0:
        raise ValueError("12D and 42D arrays must have the same nonzero entity count")
    if w12.shape != (12,) or w42.shape != (42,):
        raise ValueError("w12 and w42 must have shapes (12,) and (42,)")

    q12 = float(np.mean(x12 @ w12))
    q42 = float(np.mean(x42 @ w42))
    dq12 = float(np.mean(dx12 @ w12))
    dq42 = float(np.mean(dx42 @ w42))
    q = 0.5 * (q12 + q42)
    qdot_normalized = 0.5 * (dq12 + dq42) / float(omega0)

    if math.hypot(q, qdot_normalized) <= amplitude_epsilon:
        raise ValueError("HER54 phase undefined: projected state amplitude is too small")
    return math.atan2(qdot_normalized, q)


def evaluate_sine_product(
    phase_rad: float,
    n: float,
    p: float,
    *,
    tolerance: float = 1e-10,
) -> dict[str, Any]:
    """Evaluate the proposed condition sin(phase_rad) > n * p.

    Boundary classification uses tolerance; condition_met remains the exact
    strict comparison so the diagnostic never silently changes the inequality.
    """
    values = (phase_rad, n, p, tolerance)
    if not all(math.isfinite(float(v)) for v in values):
        raise ValueError("phase_rad, n, p, and tolerance must be finite")
    if tolerance < 0.0:
        raise ValueError("tolerance must be nonnegative")

    sine_value = math.sin(float(phase_rad))
    product_np = float(n) * float(p)
    residual = sine_value - product_np
    if residual > tolerance:
        status = "ABOVE"
    elif residual < -tolerance:
        status = "BELOW"
    else:
        status = "BOUNDARY"
    return {
        "phase_rad": float(phase_rad),
        "sine_phase": sine_value,
        "n": float(n),
        "p": float(p),
        "product_np": product_np,
        "residual": residual,
        "status": status,
        "condition_met": residual > 0.0,
    }

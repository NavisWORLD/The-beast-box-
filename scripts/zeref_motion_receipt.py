"""Deterministic numerical checks for two distinct BEAST BOX dynamics."""
import json
import math

import numpy as np

from beastbox.math_backend import build_coupling_operator, spark_step_vector
from beastbox.unified_math_backend import her54_step
from world.her54_oscillator import HER54Engine


def spectral_guard(operator):
    """Sine boundedness does not imply contraction at unit spectral radius."""
    p = np.asarray(operator, dtype=np.float64)
    if p.ndim != 2 or p.shape[0] == 0 or p.shape[0] != p.shape[1]:
        raise ValueError("operator must be a nonempty square matrix")
    if not np.isfinite(p).all():
        raise ValueError("operator must contain finite values")
    sigma_max = float(np.linalg.norm(p, 2))
    rho = float(np.max(np.abs(np.linalg.eigvals(p))))
    if not math.isfinite(sigma_max) or not math.isfinite(rho):
        raise ArithmeticError("nonfinite spectral diagnostic")
    return {"rho": rho, "sigma_max": sigma_max,
            "strict_global_contraction_sufficient": sigma_max < 1.0 - 1e-12}


def measure(steps=512):
    p, lead = build_coupling_operator(54, 1.)
    x = 0.9 * lead
    start = float(x @ x)
    oracle = her54_step(x.tolist(), p.tolist(), [0.] * 54)
    error = float(np.max(np.abs(spark_step_vector(x, p) - oracle)))
    growth = []
    # Tangent along the leading eigenvector, renormalized every step.
    u = lead.copy()
    for _ in range(steps):
        tangent = np.cos(p @ x) * (p @ u)
        stretch = np.linalg.norm(tangent)
        growth.append(math.log(stretch))
        u = tangent / stretch
        y = spark_step_vector(x, p)
        if not (np.max(np.abs(y)) <= 1 and y @ y < x @ x):
            raise ArithmeticError("Lyapunov decrease lost at machine precision")
        x = y

    shear = np.eye(54)
    shear[0, 1] = 2.
    tangent = np.linalg.svd(shear, full_matrices=False)[2][0]
    eps = 1.e-6
    gain = float(np.linalg.norm(spark_step_vector(eps*tangent, shear)) / eps)
    # A bounded periodic drive, constructed to give +a and -a exactly.
    a = 0.5
    drive = np.zeros(54)
    drive[0] = math.asin(a) + a
    z = np.zeros(54)
    z[0] = a
    periodic_error = 0.
    for i in range(steps):
        z = np.sin(z + (-1 if i % 2 == 0 else 1)*drive)
        periodic_error = max(periodic_error, float(abs(z[0] - (-a if i % 2 == 0 else a))))

    osc = HER54Engine(seed=7)
    high = 0.
    min_move = math.inf
    for _ in range(steps):
        prev = np.concatenate([osc.x12, osc.x42], axis=1)
        osc.step(apply_noise=False)
        state = np.concatenate([osc.x12, osc.x42], axis=1)
        if not np.isfinite(state).all():
            raise ArithmeticError("nonfinite oscillator")
        high = max(high, float(np.abs(state).max()))
        min_move = min(min_move, float(np.linalg.norm(state-prev)))
    return {"steps": steps, "seed": 7, "label": "DERIVED numerical diagnostic",
            "symmetric_sine": {**spectral_guard(p),
                "initial_norm_sq":start, "final_norm_sq":float(x@x),
                "finite_time_log_stretch":sum(growth)/steps, "implementation_error":error},
            "nonnormal_sine": {**spectral_guard(shear),
                "directional_gain":gain},
            "forced_identity": {"amplitude":a, "period":2, "max_error":periodic_error},
            "onyxx_rk4_tanh": {"peak_abs":high, "minimum_step_frobenius":min_move,
                "shape":list(state.shape), "noise":False}}


if __name__ == "__main__":
    print("HER54_MOTION=" + json.dumps(measure(), allow_nan=False, sort_keys=True))

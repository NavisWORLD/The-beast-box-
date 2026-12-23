"""Deterministic quality labels for Growing Zeref held-out NLL measurements.

Lower NLL is better. These labels are diagnostic only and never promote the
growing branch to the public pin.
"""
from __future__ import annotations

import hashlib
import math


METRICS = ("set_a_nll", "set_b_nll")


def round_seed(base_seed: str, round_number: int, parent_sha256: str) -> int:
    if not base_seed or not parent_sha256:
        raise ValueError("base seed and parent checkpoint hash are required")
    if type(round_number) is not int or round_number < 0:
        raise ValueError("round number must be a non-negative integer")
    digest = hashlib.sha256(f"{base_seed}|round={round_number}|parent={parent_sha256}".encode()).hexdigest()
    return int(digest[:12], 16)


def compare_nll(before: dict, after: dict, tolerance: float = 1e-9) -> dict:
    """Compare fixed held-out NLL sets without hiding mixed outcomes."""
    if tolerance < 0 or not math.isfinite(tolerance):
        raise ValueError("tolerance must be finite and non-negative")

    deltas = {}
    for key in METRICS:
        old = float(before[key])
        new = float(after[key])
        if not math.isfinite(old) or not math.isfinite(new):
            raise ValueError(f"{key} values must be finite")
        deltas[key] = new - old

    values = tuple(deltas.values())
    non_regression = all(delta <= tolerance for delta in values)
    any_improvement = any(delta < -tolerance for delta in values)
    any_regression = any(delta > tolerance for delta in values)

    if non_regression and any_improvement:
        status = "improved"
    elif any_regression and not any_improvement:
        status = "regressed"
    elif any_improvement and any_regression:
        status = "mixed"
    else:
        status = "flat"

    return {
        "status": status,
        "deltas_after_minus_before": deltas,
        "non_regression": non_regression,
        "promotion_eligible": False,
        "promotion_note": "Diagnostic only. The growing branch never promotes the public pin.",
    }

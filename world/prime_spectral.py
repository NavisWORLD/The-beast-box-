"""Additive prime-power feature layer for HER54.

This is an exploratory arithmetic feature map, not a Fontaine A_inf
construction, a p-adic period-ring implementation, or a physical spectrum.
It preserves the existing HER54 engine and supplies an optional 54D drive.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np

FEATURE_SCHEMA = "beastbox-prime-spectral-her54/v1"
PRIME_BASIS = (2, 3, 5, 7, 11, 13)
CORE_WIDTH = 12
HARMONIC_WIDTH_PER_PRIME = 7
FEATURE_WIDTH = CORE_WIDTH + len(PRIME_BASIS) * HARMONIC_WIDTH_PER_PRIME


def _is_prime(value: int) -> bool:
    if isinstance(value, bool) or not isinstance(value, int) or value < 2:
        return False
    if value % 2 == 0:
        return value == 2
    divisor = 3
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


def arithmetic_prime_power_derivative(prime: int, exponent: int) -> int:
    """Return the arithmetic derivative of p**m: m*p**(m-1)."""
    if not _is_prime(prime):
        raise ValueError("prime must be an integer prime")
    if isinstance(exponent, bool) or not isinstance(exponent, int) or exponent < 1:
        raise ValueError("exponent must be a positive integer")
    return exponent * (prime ** (exponent - 1))


def multiply_first_order_jets(
    left: tuple[float, float], right: tuple[float, float]
) -> tuple[float, float]:
    """Multiply value/derivative pairs using the first-order product rule."""
    a, da = map(float, left)
    b, db = map(float, right)
    if not all(math.isfinite(x) for x in (a, da, b, db)):
        raise ValueError("jet components must be finite")
    return a * b, da * b + a * db


def encode_prime_power(
    prime: int, exponent: int, prime_basis: Sequence[int] = PRIME_BASIS
) -> np.ndarray:
    """Encode p**m as 12 arithmetic core + 42 harmonic features.

    The first 12 channels hold valuation/derivative pairs for the six
    configured primes. The remaining 42 channels hold seven deterministic
    log-prime harmonic features per prime. This is a bounded feature map,
    not a claim that integers are physical frequency or temperature signals.
    """
    if not _is_prime(prime):
        raise ValueError("prime must be an integer prime")
    if isinstance(exponent, bool) or not isinstance(exponent, int) or exponent < 1:
        raise ValueError("exponent must be a positive integer")
    basis = tuple(prime_basis)
    if len(basis) != 6 or len(set(basis)) != 6 or any(not _is_prime(p) for p in basis):
        raise ValueError("prime_basis must contain six distinct primes")
    if prime not in basis:
        raise ValueError("prime must belong to prime_basis")

    derivative = arithmetic_prime_power_derivative(prime, exponent)
    valuation_signal = exponent / (exponent + 1.0)
    derivative_signal = derivative / (derivative + 1.0)
    amplitude = math.log1p(derivative) / (1.0 + math.log1p(derivative))

    core = [0.0] * CORE_WIDTH
    harmonics = [0.0] * (len(basis) * HARMONIC_WIDTH_PER_PRIME)
    prime_index = basis.index(prime)
    core[2 * prime_index] = valuation_signal
    core[2 * prime_index + 1] = derivative_signal

    phase = math.log(prime)
    offset = prime_index * HARMONIC_WIDTH_PER_PRIME
    for harmonic in range(1, HARMONIC_WIDTH_PER_PRIME + 1):
        harmonics[offset + harmonic - 1] = (
            amplitude * math.cos(harmonic * phase)
        )

    features = np.asarray(core + harmonics, dtype=np.float64)
    if features.shape != (FEATURE_WIDTH,) or not np.isfinite(features).all():
        raise ArithmeticError("prime-spectral encoder produced an invalid feature vector")
    if np.any(np.abs(features) > 1.0):
        raise ArithmeticError("prime-spectral feature escaped the unit interval")
    return features


def drive_her54(engine, prime: int, exponent: int, *, apply_noise: bool = False):
    """Advance an existing HER54Engine with the optional 54D feature drive.

    The caller owns the engine and its persistence. No checkpoint, pin,
    memory ledger, or production state is written by this adapter.
    """
    features = encode_prime_power(prime, exponent)
    drive12 = np.tile(features[:CORE_WIDTH], (8, 1))
    drive42 = np.tile(features[CORE_WIDTH:], (8, 1))
    configured_noise_sigma = engine.noise_sigma
    if not apply_noise:
        engine.noise_sigma = 0.0
    try:
        snapshot = engine.step(drive12, drive42)
    finally:
        engine.noise_sigma = configured_noise_sigma
    return {
        "schema": FEATURE_SCHEMA,
        "prime": prime,
        "exponent": exponent,
        "integer": prime ** exponent,
        "arithmetic_derivative": arithmetic_prime_power_derivative(prime, exponent),
        "feature_sha256": __import__("hashlib").sha256(
            features.tobytes()
        ).hexdigest(),
        "feature_vector": features.tolist(),
        "her54_steps": engine.steps,
        "her54_energy": float(snapshot.energy_measured),
        "her54_entropy54": float(snapshot.entropy54),
        "her54_output_condition54": snapshot.condition54.tolist(),
        "execution_mode": "local-numerical-simulation",
        "simulated": True,
        "physical_hardware_execution": False,
    }

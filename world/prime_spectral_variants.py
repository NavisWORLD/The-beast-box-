"""Experimental Prime-Spectral/HER54 variants.

This module is deliberately separate from world.prime_spectral and the
production HER54 defaults. It exposes explicit raw and balanced feature
representations plus a dimension-normalized Gaussian kernel for A/B tests.
No production checkpoint, pin, memory ledger, or persistent state is written.
"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Sequence

import numpy as np

PRIME_BASIS = (2, 3, 5, 7, 11, 13)
ARITHMETIC_WIDTH = 12
HARMONIC_MODES_PER_PRIME = 7
HARMONIC_WIDTH = len(PRIME_BASIS) * HARMONIC_MODES_PER_PRIME
FEATURE_WIDTH = ARITHMETIC_WIDTH + HARMONIC_WIDTH
VARIANT_SCHEMA = "beastbox-prime-spectral-balanced-experiment/v1"


def _finite_array(value, *, shape=None, label="array") -> np.ndarray:
    result = np.asarray(value, dtype=np.float64)
    if shape is not None and result.shape != shape:
        raise ValueError(f"{label} must have shape {shape}, got {result.shape}")
    if not np.isfinite(result).all():
        raise ValueError(f"{label} must contain only finite values")
    return result


def arithmetic_derivative(n: int, basis: Sequence[int] = PRIME_BASIS) -> int:
    """Arithmetic derivative for nonnegative integers composed from basis primes.

    Implements delta(0)=delta(1)=0 and the Leibniz extension
    delta(n)=n*sum(m_k/p_k) for n=product(p_k**m_k).
    Inputs containing primes outside the configured basis are rejected.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a nonnegative integer")
    primes = tuple(basis)
    if len(primes) != 6 or len(set(primes)) != 6:
        raise ValueError("basis must contain six distinct primes")
    if any(isinstance(p, bool) or not isinstance(p, int) or p < 2 for p in primes):
        raise ValueError("basis entries must be prime integers")
    for p in primes:
        if any(p % divisor == 0 for divisor in range(2, math.isqrt(p) + 1)):
            raise ValueError("basis entries must be prime integers")
    if n in (0, 1):
        return 0

    remainder = n
    derivative = Fraction(0, 1)
    for prime in primes:
        exponent = 0
        while remainder % prime == 0:
            remainder //= prime
            exponent += 1
        derivative += Fraction(n * exponent, prime)
    if remainder != 1:
        raise ValueError("n contains a prime factor outside the configured basis")
    if derivative.denominator != 1:
        raise ArithmeticError("arithmetic derivative was unexpectedly nonintegral")
    return derivative.numerator


def prime_power_jet(prime: int, exponent: int) -> tuple[int, int]:
    """Return (p**m, delta(p**m)); exponent zero represents the unit 1."""
    if prime not in PRIME_BASIS:
        raise ValueError("prime must belong to PRIME_BASIS")
    if isinstance(exponent, bool) or not isinstance(exponent, int) or exponent < 0:
        raise ValueError("exponent must be a nonnegative integer")
    value = prime ** exponent
    derivative = 0 if exponent == 0 else exponent * prime ** (exponent - 1)
    return value, derivative


def multiply_jets(
    left: tuple[float, float], right: tuple[float, float]
) -> tuple[float, float]:
    """Dual-number/first-order-jet multiplication."""
    a, da = map(float, left)
    b, db = map(float, right)
    if not all(math.isfinite(v) for v in (a, da, b, db)):
        raise ValueError("jet components must be finite")
    return a * b, da * b + a * db


def build_prime_spectral(
    exponents: Sequence[int], t: float, *, eps: float = 1e-12
) -> dict:
    """Build raw 12D arithmetic + 42D harmonic features and a balanced variant.

    The raw representation is the baseline for this experiment. The balanced
    variant applies signed log1p compression to the arithmetic half, then
    independently L2-normalizes each half. It does not replace production
    world.prime_spectral.encode_prime_power.
    """
    if len(exponents) != len(PRIME_BASIS):
        raise ValueError("exactly six prime exponents are required")
    if not math.isfinite(float(t)):
        raise ValueError("t must be finite")
    if not math.isfinite(eps) or eps <= 0:
        raise ValueError("eps must be finite and positive")

    arithmetic = []
    harmonics = []
    for prime, exponent in zip(PRIME_BASIS, exponents):
        value, derivative = prime_power_jet(prime, exponent)
        arithmetic.extend((float(value), float(derivative)))
        for mode in range(1, HARMONIC_MODES_PER_PRIME + 1):
            harmonics.append(math.sin(2.0 * math.pi * mode * math.log(prime) * float(t)))

    arithmetic_raw = _finite_array(arithmetic, shape=(ARITHMETIC_WIDTH,), label="arithmetic block")
    harmonic_raw = _finite_array(harmonics, shape=(HARMONIC_WIDTH,), label="harmonic block")
    arithmetic_compressed = np.sign(arithmetic_raw) * np.log1p(np.abs(arithmetic_raw))
    arithmetic_balanced = arithmetic_compressed / max(float(np.linalg.norm(arithmetic_compressed)), eps)
    harmonic_balanced = harmonic_raw / max(float(np.linalg.norm(harmonic_raw)), eps)
    raw = np.concatenate((arithmetic_raw, harmonic_raw))
    balanced = np.concatenate((arithmetic_balanced, harmonic_balanced))

    return {
        "schema": VARIANT_SCHEMA,
        "raw": raw,
        "arithmetic_raw": arithmetic_raw,
        "harmonic_raw": harmonic_raw,
        "balanced": balanced,
        "arithmetic_balanced": arithmetic_balanced,
        "harmonic_balanced": harmonic_balanced,
        "raw_shape": tuple(raw.shape),
        "balanced_shape": tuple(balanced.shape),
    }


def gaussian_kernel(states, sigma: float = 0.5, *, dimension_normalized: bool = False) -> np.ndarray:
    """Gaussian affinity; normalized mode uses sigma_eff=sigma*sqrt(d)."""
    matrix = np.asarray(states, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] < 1 or matrix.shape[1] < 1:
        raise ValueError("states must be a nonempty rank-2 matrix")
    if not np.isfinite(matrix).all():
        raise ValueError("states must contain only finite values")
    if not math.isfinite(sigma) or sigma <= 0:
        raise ValueError("sigma must be finite and positive")
    effective_sigma = sigma * math.sqrt(matrix.shape[1]) if dimension_normalized else sigma
    delta = matrix[:, None, :] - matrix[None, :, :]
    distance_squared = np.sum(delta * delta, axis=-1)
    kernel = np.exp(-distance_squared / (2.0 * effective_sigma ** 2))
    np.fill_diagonal(kernel, 1.0)
    return kernel


def therium_operator(
    x_i, p_t, n_t: float, weight, *, beta: float = 0.1
) -> np.ndarray:
    """Bounded experimental connective operator: beta*n*tanh(W@(P-X))."""
    x = _finite_array(x_i, label="x_i")
    p = _finite_array(p_t, shape=x.shape, label="p_t")
    w = _finite_array(weight, shape=(x.size, x.size), label="weight")
    if not math.isfinite(n_t) or abs(n_t) > 1.0:
        raise ValueError("n_t must be finite and in [-1,1]")
    if not math.isfinite(beta) or beta < 0:
        raise ValueError("beta must be finite and nonnegative")
    result = beta * n_t * np.tanh(w @ (p - x))
    if np.max(np.abs(result), initial=0.0) > beta + 1e-12:
        raise ArithmeticError("Therium bound violated")
    return result


def hebbian_step(weight, pre, post, dt: float, spark_value: float) -> tuple[np.ndarray, float, float]:
    """Experimental bounded Hebbian update with an explicit effective rate."""
    w = np.asarray(weight, dtype=np.float64)
    pre_v = np.asarray(pre, dtype=np.float64)
    post_v = np.asarray(post, dtype=np.float64)
    if w.shape != (pre_v.size, post_v.size):
        raise ValueError("weight shape must match pre/post vector sizes")
    if not all(np.isfinite(v).all() for v in (w, pre_v, post_v)):
        raise ValueError("Hebbian inputs must be finite")
    if not math.isfinite(dt) or not 0.0 <= dt <= 1.0:
        raise ValueError("dt must be in [0,1]")
    if not math.isfinite(spark_value):
        raise ValueError("spark_value must be finite")
    if np.any(w < 0.0) or np.any(w > 1.0):
        raise ValueError("initial weights must be in [0,1]")
    if np.any(pre_v < 0.0) or np.any(pre_v > 1.0) or np.any(post_v < 0.0) or np.any(post_v > 1.0):
        raise ValueError("pre/post activations must be in [0,1]")
    modulation = 1.0 + min(1.0, abs(spark_value))
    effective_rate = dt * modulation
    delta = effective_rate * (0.5 * np.outer(pre_v, post_v) - 0.5 * w)
    updated = np.clip(w + delta, 0.0, 1.0)
    return updated, effective_rate, float(np.linalg.norm(updated - w, ord="fro"))

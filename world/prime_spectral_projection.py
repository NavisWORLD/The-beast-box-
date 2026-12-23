"""Prime-spectral projection: recorded distribution to bounded bias b_t.

Definition (2026-12-22, Cory finisher lane). This module is the named
prime-spectral theory in code. It is classical arithmetic on a recorded
or simulated probability distribution. It is not a live quantum link,
not entanglement, and not a consciousness claim. Labels are carried
through unchanged: a SIMULATED distribution stays SIMULATED and a
RECORDED distribution stays RECORDED.

Exact math
----------
Prime basis Q = (2, 3, 5, 7, 11, 13). A distribution p over outcomes
n = 0..K-1 is read as a distribution over integers m = n + 1, so m >= 1
and log(m) and prime valuations are defined for every outcome.

Raw feature map f(m) in R^54, in two blocks:

1. Core 12 channels. For each prime q in Q, with v_q(m) the exponent of
   q in m (the q-adic valuation):
       core[q, 0] = v_q(m) / (1 + v_q(m))            in [0, 1)
       core[q, 1] = (v_q(m) / q) / (1 + v_q(m) / q)  in [0, 1)
   The second channel is the bounded form of the arithmetic-derivative
   log term: delta(m) / m = sum over q of v_q(m) / q, so each prime
   contributes exactly v_q(m) / q before bounding.

2. Harmonic 42 channels. For each prime q in Q and harmonic h = 1..7:
       harm[q, h] = cos(2 * pi * h * ln(m) / ln(q))  in [-1, 1]
   This is a Fourier channel in log scale whose period is ln(q): the
   phase advances by exactly 2*pi when m is multiplied by q. These are
   the log-prime channels.

Projection. phi(p) in R^54 is the centered expectation
       phi(p) = 0.5 * (E_p[f(m)] - E_uniform_K[f(m)])
so phi(uniform) = 0 exactly, and every coordinate lies in [-1, 1]
because each raw coordinate lies in an interval of length at most 2.

Prime-spectral synapses. S in R^(42x54) is deterministic, no RNG:
       S[i, j] = (1/54) * cos(2 * pi * (i+1) * (j+1) / 97)
97 is prime, so no row or column aliases onto a shorter period. Every
entry satisfies |S[i, j]| <= 1/54, hence |S phi|_i <= 1 for any phi in
[-1, 1]^54 by the triangle inequality.

Bias and state. With gain g = 0.5 and decay lambda in (0, 1):
       b_t = g * lambda^t * (S phi - mean(S phi))   in R^42
       N(t+1) = sin(P N(t) + b_t)                   in R^42
mean(b_t) = 0 exactly (centered), |b_t|_i <= 1 by the bound above, and
|N(t)|_i <= 1 for all t because sin is bounded by 1. The bias decays
geometrically with half-life ln(2) / -ln(lambda) steps while the
Hebbian matrix P in R^(42x42) learns:
       P <- P + eta * N(t+1) N(t)^T,  then rescale so ||P||_2 <= 1
which keeps the spectral radius rho(P) <= 1.

Initial state is the prime projection itself, one-shot Hebbian style:
N(0) = phi[12:] (the 42 harmonic body channels) and P(0) = u u^T with
u = phi[12:] / ||phi[12:]||, the outer product Hebbian learning of
that one pattern, so ||P(0)||_2 = 1 and P(0) N(0) = N(0). A uniform
distribution gives phi = 0, hence N(0) = 0, P(0) = 0 and b_t = 0: no
deviation from uniform, no drive, stated plainly. The recorded
distribution therefore enters as a decaying prime-spectral bias on a
state it seeded, and the learned Hebbian state is what remains. That
is the whole claim.

Conditioning receipt. condition54_prime = concat(phi[:12], N) in
R^54, bounded coordinatewise by 1, matching the 12 core plus 42 body
layout of the existing condition54 contract. This module emits the
receipt path only. It does not feed the mouth and does not condition
the gate: gate scoring stays unconditioned exactly as today until the
mouth wire is landed in its own reviewed change (see
docs/PRIME_SPECTRAL_AND_CATECHISM_2026-12-22.md for the exact
remaining wire).
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Mapping, Sequence

import numpy as np

SCHEMA = "beastbox-prime-spectral-projection/v1"
PRIME_BASIS = (2, 3, 5, 7, 11, 13)
HARMONICS_PER_PRIME = 7
CORE_WIDTH = 12
BODY_WIDTH = 42
FEATURE_WIDTH = CORE_WIDTH + BODY_WIDTH
SYNAPSE_PERIOD = 97
DEFAULT_GAIN = 0.5
DEFAULT_DECAY = 0.95
DEFAULT_ETA = 0.01
LABELS = ("RECORDED", "SIMULATED", "MEASURED", "DERIVED")


def _valuation(m: int, q: int) -> int:
    v = 0
    while m % q == 0:
        m //= q
        v += 1
    return v


def raw_features(m: int) -> np.ndarray:
    """f(m) in R^54 for integer m >= 1, as defined in the module docstring."""
    if isinstance(m, bool) or not isinstance(m, int) or m < 1:
        raise ValueError("m must be a positive integer")
    out = np.zeros(FEATURE_WIDTH, dtype=np.float64)
    for idx, q in enumerate(PRIME_BASIS):
        v = _valuation(m, q)
        out[2 * idx] = v / (1.0 + v)
        term = v / q
        out[2 * idx + 1] = term / (1.0 + term)
        offset = CORE_WIDTH + idx * HARMONICS_PER_PRIME
        log_ratio = math.log(m) / math.log(q)
        for h in range(1, HARMONICS_PER_PRIME + 1):
            out[offset + h - 1] = math.cos(2.0 * math.pi * h * log_ratio)
    return out


def probabilities_from_counts(counts: Sequence[float] | Mapping[str, float]) -> np.ndarray:
    """Normalize counts to a probability vector.

    A mapping is read in sorted-key order, so a bitstring counts dict
    such as {"000": 40, "001": 50} has one canonical outcome order and
    the receipt recomputes identically.
    """
    if isinstance(counts, Mapping):
        values = [counts[key] for key in sorted(counts)]
    else:
        values = list(counts)
    if len(values) < 2:
        raise ValueError("a distribution needs at least two outcomes")
    arr = np.asarray(values, dtype=np.float64)
    if arr.shape != (len(values),) or not np.isfinite(arr).all():
        raise ValueError("counts must be finite numbers")
    if np.any(arr < 0) or arr.sum() <= 0:
        raise ValueError("counts must be nonnegative with positive total")
    return arr / arr.sum()


def project_distribution(counts: Sequence[float] | Mapping[str, float]) -> np.ndarray:
    """phi(p) in R^54: centered prime-spectral projection of a distribution."""
    p = probabilities_from_counts(counts)
    k = len(p)
    features = [raw_features(n + 1) for n in range(k)]
    # math.fsum is exactly rounded and summation-order independent, so
    # the projection recomputes identically across BLAS builds and a
    # uniform distribution cancels to exactly zero.
    expected = np.array([
        math.fsum(float(p[n]) * float(features[n][j]) for n in range(k))
        for j in range(FEATURE_WIDTH)])
    uniform = np.array([
        math.fsum(float(features[n][j]) for n in range(k)) / k
        for j in range(FEATURE_WIDTH)])
    phi = 0.5 * (expected - uniform)
    if phi.shape != (FEATURE_WIDTH,) or not np.isfinite(phi).all():
        raise ArithmeticError("prime-spectral projection produced an invalid vector")
    if np.any(np.abs(phi) > 1.0):
        raise ArithmeticError("prime-spectral projection escaped the unit bound")
    return phi


def synapse_matrix() -> np.ndarray:
    """S in R^(42x54), deterministic: (1/54) cos(2 pi (i+1)(j+1) / 97)."""
    i = np.arange(1, BODY_WIDTH + 1, dtype=np.float64)[:, None]
    j = np.arange(1, FEATURE_WIDTH + 1, dtype=np.float64)[None, :]
    return np.cos(2.0 * math.pi * i * j / SYNAPSE_PERIOD) / FEATURE_WIDTH


def bias_at(phi: np.ndarray, t: int, *, gain: float = DEFAULT_GAIN,
            decay: float = DEFAULT_DECAY) -> np.ndarray:
    """b_t in R^42: centered, bounded by 1, decaying as decay**t."""
    phi = np.asarray(phi, dtype=np.float64)
    if phi.shape != (FEATURE_WIDTH,) or not np.isfinite(phi).all():
        raise ValueError("phi must be 54 finite numbers")
    if isinstance(t, bool) or not isinstance(t, int) or t < 0:
        raise ValueError("t must be a nonnegative integer")
    if not (0.0 < gain <= 0.5):
        raise ValueError("gain must lie in (0, 0.5] to keep |b_t| <= 1")
    if not (0.0 < decay < 1.0):
        raise ValueError("decay must lie in (0, 1)")
    drive = synapse_matrix() @ phi
    return gain * (decay ** t) * (drive - drive.mean())


def decay_half_life(decay: float = DEFAULT_DECAY) -> float:
    if not (0.0 < decay < 1.0):
        raise ValueError("decay must lie in (0, 1)")
    return math.log(2.0) / -math.log(decay)


class PrimeSpectralState:
    """N(t+1) = sin(P N(t) + b_t) with Hebbian P and decaying prime bias."""

    def __init__(self, phi: np.ndarray, *, gain: float = DEFAULT_GAIN,
                 decay: float = DEFAULT_DECAY, eta: float = DEFAULT_ETA):
        phi = np.asarray(phi, dtype=np.float64)
        if phi.shape != (FEATURE_WIDTH,) or not np.isfinite(phi).all():
            raise ValueError("phi must be 54 finite numbers")
        if eta < 0 or not math.isfinite(eta):
            raise ValueError("eta must be finite and nonnegative")
        self.phi = phi
        self.gain = float(gain)
        self.decay = float(decay)
        self.eta = float(eta)
        self.N = phi[CORE_WIDTH:].copy()
        body_norm = float(np.linalg.norm(self.N))
        if body_norm > 0:
            u = self.N / body_norm
            self.P = np.outer(u, u)
        else:
            self.P = np.zeros((BODY_WIDTH, BODY_WIDTH), dtype=np.float64)
        self.t = 0

    def step(self) -> dict:
        b = bias_at(self.phi, self.t, gain=self.gain, decay=self.decay)
        nxt = np.sin(self.P @ self.N + b)
        if self.eta:
            self.P = self.P + self.eta * np.outer(nxt, self.N)
            norm = float(np.linalg.norm(self.P, ord=2))
            if norm > 1.0:
                self.P = self.P / norm
        self.N = nxt
        self.t += 1
        return {"t": self.t, "b_t": b, "N": self.N.copy()}

    def run(self, steps: int) -> dict:
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
            raise ValueError("steps must be a positive integer")
        first_b = None
        last_b = None
        for _ in range(steps):
            out = self.step()
            if first_b is None:
                first_b = out["b_t"]
            last_b = out["b_t"]
        return {"steps": steps, "first_b": first_b, "last_b": last_b, "N": self.N.copy()}


def conditioning_receipt(counts: Sequence[float] | Mapping[str, float], *,
                         label: str, source: str, steps: int = 64,
                         gain: float = DEFAULT_GAIN, decay: float = DEFAULT_DECAY,
                         eta: float = DEFAULT_ETA) -> dict:
    """Recomputable receipt: distribution to phi to b_t to condition54.

    The label is carried through exactly. gate_conditioned and
    mouth_wired are False in this receipt path by contract; the gate
    stays unconditioned as today.
    """
    if label not in LABELS:
        raise ValueError(f"label must be one of {LABELS}, carried through exactly")
    if not isinstance(source, str) or not source:
        raise ValueError("source must name where the distribution came from")
    if isinstance(counts, Mapping):
        ordered = {key: float(counts[key]) for key in sorted(counts)}
        count_values = list(ordered.values())
    else:
        ordered = None
        count_values = [float(v) for v in counts]
    p = probabilities_from_counts(counts)
    phi = project_distribution(counts)
    state = PrimeSpectralState(phi, gain=gain, decay=decay, eta=eta)
    result = state.run(steps)
    condition54 = np.concatenate((phi[:CORE_WIDTH], result["N"]))
    canonical = {
        "schema": SCHEMA, "label": label, "source": source,
        "counts": ordered if ordered is not None else count_values,
        "steps": steps, "gain": gain, "decay": decay, "eta": eta,
        "prime_basis": list(PRIME_BASIS),
    }
    digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "schema": SCHEMA,
        "label": label,
        "source": source,
        "prime_basis": list(PRIME_BASIS),
        "outcomes": len(p),
        "shots": float(sum(count_values)),
        "probabilities": [float(v) for v in p],
        "phi54": [float(v) for v in phi],
        "phi_max_abs": float(np.max(np.abs(phi))),
        "b0": [float(v) for v in result["first_b"]],
        "b_last": [float(v) for v in result["last_b"]],
        "b0_mean": float(np.mean(result["first_b"])),
        "b0_max_abs": float(np.max(np.abs(result["first_b"]))),
        "decay": decay,
        "decay_half_life_steps": decay_half_life(decay),
        "steps": steps,
        "N42": [float(v) for v in result["N"]],
        "N_max_abs": float(np.max(np.abs(result["N"]))),
        "condition54_prime": [float(v) for v in condition54],
        "condition54_max_abs": float(np.max(np.abs(condition54))),
        "hebbian_P_spectral_norm": float(np.linalg.norm(state.P, ord=2)),
        "gate_conditioned": False,
        "mouth_wired": False,
        "receipt_sha256": digest,
    }

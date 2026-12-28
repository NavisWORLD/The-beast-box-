"""Dynamic-loop additive shadow layer for Zeref. Shadow only.

Exact placement in the full house, when wired later: after layer 46,
before Hebbian memory. Hebbian memory applies after the loop, once per
token, never per pass. Nothing here routes live traffic, changes a
pin, or dispatches training. Callers tap a copy of the house state,
run this layer beside the house, and keep the receipt.

Math (full derivation in docs/DYNAMIC_LOOP_SHADOW_2026-12-27.md):

    h_k, s_k, Omega_k = L(h_{k-1} + A h_0 + e_k, s_{k-1})
    lambda_k = sigmoid(w^T [norm(h_k); s_k; Omega_k; c] + b)
    p_k      = lambda_k * prod_{j<k} (1 - lambda_j), last K remainder
    training:  h_out = h_0 + W_o sum_k p_k (h_k - h_0)
    inference: hard stop at cumulative p threshold, selected pass
    loss     = LM loss + beta * E[K],  E[K] = sum_k k p_k

s is the 54D Trinity state. e_k is a per-pass embedding, A a learned
input projection, c is cond62. The same block L, same weights, runs
every pass. Start K = 4.

W_o is zero-initialised, so h_out = h_0 exactly: the current
checkpoint, bit for bit, whatever the loop and halting head do. That
zero also blocks gradient into the loop and halting head through the
output, while the ponder term beta * E[K] still pushes lambda toward
early halting. Beta therefore warms up from 0 (beta_at), and halting
can be held at a prior (halting_prior_lambda) while W_o opens.
A and e_k start small or zero (zero_weights).

s_out and Omega_out: soft-weighted sum_k p_k s_k in training,
selected pass in hard inference. The outer HER54 identity is never
written by this layer; s is Trinity state, kept separate, and the
receipt says so.

Per-pass cache: each pass caches per-token keys and state. A token
that hard-stops early carries its last keys and state forward into
later pass snapshots instead of recomputing. Receipts carry cache
entry counts and a byte estimate.

Boundedness: h, s and Omega updates pass through tanh, so each stays
in [-1, 1] componentwise. Spectral guard: sigma_max of the state
matrix of L is estimated by deterministic power iteration on W^T W
and rejected past the limit, keeping rho <= limit up to the estimate.
"""
from __future__ import annotations

import hashlib
import math
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

SCHEMA = "beastbox-dynamic-loop-shadow/v2"
AB_SCHEMA = "beastbox-dynamic-loop-shadow-ab/v2"
COND_WIDTH = 62
TRINITY_DIM = 54
PLACEMENT_AFTER_LAYER = 46
MODES = ("adaptive", "fixed", "current", "ordinary_layer")
COND_VARIANTS = ("correct", "shuffled", "zero")
METRIC_KEYS = ("copy", "recollection", "door", "nll")


@dataclass(frozen=True)
class DynamicLoopConfig:
    """Shadow knobs. Defaults: start K = 4, safe observer settings."""

    k_max: int = 4
    k_min: int = 1
    fixed_k: int = 4
    halt_threshold: float = 0.99
    spectral_limit: float = 1.0
    device_k_budget: Optional[int] = None
    latency_budget_ms: Optional[float] = None
    beta: float = 0.0
    halting_prior_lambda: Optional[float] = None

    def effective_k_max(self) -> int:
        if self.device_k_budget is None:
            return self.k_max
        return min(self.k_max, self.device_k_budget)


@dataclass(frozen=True)
class DynamicLoopWeights:
    """Shared loop block L plus input, halting and output projections.

    Shapes, d = state width, o = Omega width:
      a_input   d by d        learned A on h_0
      pass_embeddings  k_max by d, e_k per pass
      w_hh d by d, w_hs d by 54, bias_h d      L state update
      w_sh 54 by d, w_ss 54 by 54, bias_s 54   L Trinity update
      w_oh o by d, w_os o by 54, bias_o o      Omega readout per pass
      halt_w  length d + 54 + o + 62, halt_b scalar
      w_out d by d            W_o, zero-initialised
    """

    a_input: Sequence[Sequence[float]]
    pass_embeddings: Sequence[Sequence[float]]
    w_hh: Sequence[Sequence[float]]
    w_hs: Sequence[Sequence[float]]
    bias_h: Sequence[float]
    w_sh: Sequence[Sequence[float]]
    w_ss: Sequence[Sequence[float]]
    bias_s: Sequence[float]
    w_oh: Sequence[Sequence[float]]
    w_os: Sequence[Sequence[float]]
    bias_o: Sequence[float]
    halt_w: Sequence[float]
    halt_b: float
    w_out: Sequence[Sequence[float]]


@dataclass(frozen=True)
class DynamicLoopResult:
    state: tuple
    trinity: tuple
    omega: tuple
    receipt: dict = field(default_factory=dict)


def zero_weights(dim: int, omega_dim: int, k_max: int = 4,
                 halt_b: float = 0.0) -> DynamicLoopWeights:
    """Zero-init start: W_o, A and e_k exactly zero, block at rest.

    With W_o = 0 the output is the current checkpoint exactly. A and
    e_k zero means the loop input starts as h_{k-1} unchanged.
    """
    def zeros(rows, cols):
        return [[0.0] * cols for _ in range(rows)]

    return DynamicLoopWeights(
        a_input=zeros(dim, dim),
        pass_embeddings=zeros(k_max, dim),
        w_hh=zeros(dim, dim), w_hs=zeros(dim, TRINITY_DIM),
        bias_h=[0.0] * dim,
        w_sh=zeros(TRINITY_DIM, dim),
        w_ss=zeros(TRINITY_DIM, TRINITY_DIM),
        bias_s=[0.0] * TRINITY_DIM,
        w_oh=zeros(omega_dim, dim), w_os=zeros(omega_dim, TRINITY_DIM),
        bias_o=[0.0] * omega_dim,
        halt_w=[0.0] * (dim + TRINITY_DIM + omega_dim + COND_WIDTH),
        halt_b=float(halt_b),
        w_out=zeros(dim, dim))


def parameter_count(weights: DynamicLoopWeights) -> int:
    """Trainable scalars in the block. The ordinary-layer control arm
    applies these same weights once, so it is parameter-matched by
    construction; only the pass count differs."""
    total = 0
    for matrix in (weights.a_input, weights.pass_embeddings, weights.w_hh,
                   weights.w_hs, weights.w_sh, weights.w_ss, weights.w_oh,
                   weights.w_os, weights.w_out):
        total += sum(len(row) for row in matrix)
    total += len(weights.bias_h) + len(weights.bias_s)
    total += len(weights.bias_o) + len(weights.halt_w) + 1
    return total


def beta_at(step: int, warmup_steps: int, beta_max: float) -> float:
    """Ponder coefficient schedule: linear warmup from exactly 0.

    While W_o is still near zero, beta must stay near zero too, or the
    ponder term collapses depth to one pass before the loop receives
    any output gradient.
    """
    if step < 0 or warmup_steps < 0:
        raise ValueError("step and warmup_steps must be non-negative")
    if warmup_steps == 0:
        return float(beta_max)
    if step >= warmup_steps:
        return float(beta_max)
    return float(beta_max) * (step / warmup_steps)


def ponder_loss(beta: float, expected_k: float) -> float:
    return float(beta) * float(expected_k)


def total_loss(lm_loss: float, beta: float, expected_k: float) -> float:
    return float(lm_loss) + ponder_loss(beta, expected_k)


def ponder_gradient_wrt_lambda(lambdas: Sequence[float]) -> list:
    """d E[K] / d lambda_m for the remainder distribution.

    E[K] = 1 + sum_{k=2..K} prod_{j<k} (1 - lambda_j), so each
    derivative is minus a product of survival terms: always <= 0.
    The ponder term alone therefore always pushes lambda up, toward
    earlier halting. That is the collapse pressure beta warmup and
    the halting prior exist to hold back while W_o opens.
    """
    values = [float(v) for v in lambdas]
    gradient = []
    for m in range(len(values)):
        survival_before = 1.0
        for j in range(m):
            survival_before *= (1.0 - values[j])
        tail = 0.0
        survival_between = 1.0
        for k in range(m + 2, len(values) + 1):
            # term prod_{j<k, j != m} (1 - lambda_j), survival_before
            # factored out; survival_between covers m < j < k.
            tail += survival_between
            survival_between *= (1.0 - values[k - 1])
        gradient.append(-survival_before * tail)
    return gradient


def _finite_vector(name: str, values: Sequence[float]) -> list:
    out = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} holds a non-finite value")
        out.append(number)
    return out


def _finite_matrix(name: str, rows: Sequence[Sequence[float]],
                   n_rows: int, n_cols: int) -> list:
    matrix = [_finite_vector(name + " row", row) for row in rows]
    if len(matrix) != n_rows or any(len(row) != n_cols for row in matrix):
        raise ValueError(f"{name} must be {n_rows} by {n_cols}")
    return matrix


def _validate_config(config: DynamicLoopConfig) -> None:
    if config.k_max < 1:
        raise ValueError("k_max must be at least 1")
    if not 1 <= config.k_min <= config.k_max:
        raise ValueError("k_min must sit inside [1, k_max]")
    if config.fixed_k < 1:
        raise ValueError("fixed_k must be at least 1")
    if not 0.0 < config.halt_threshold <= 1.0:
        raise ValueError("halt_threshold must sit inside (0, 1]")
    if not math.isfinite(config.spectral_limit) \
            or config.spectral_limit <= 0:
        raise ValueError("spectral_limit must be positive and finite")
    if config.device_k_budget is not None and config.device_k_budget < 1:
        raise ValueError("device_k_budget must be at least 1 when set")
    if config.latency_budget_ms is not None and (
            not math.isfinite(config.latency_budget_ms)
            or config.latency_budget_ms <= 0):
        raise ValueError("latency_budget_ms must be positive when set")
    if not math.isfinite(config.beta) or config.beta < 0:
        raise ValueError("beta must be finite and non-negative")
    if config.halting_prior_lambda is not None and not (
            0.0 < config.halting_prior_lambda < 1.0):
        raise ValueError("halting_prior_lambda must sit inside (0, 1)")


def _validate_cond62(cond62: Sequence[float],
                     present_mask: Optional[Sequence[bool]]) -> tuple:
    cond = _finite_vector("cond62", cond62)
    if len(cond) != COND_WIDTH:
        raise ValueError(f"cond62 must hold exactly {COND_WIDTH} values")
    for value in cond:
        if abs(value) > 1.0 + 1e-6:
            raise ValueError("cond62 values must sit inside [-1, 1]")
    present = None
    if present_mask is not None:
        present = [bool(flag) for flag in present_mask]
        if len(present) != COND_WIDTH:
            raise ValueError("present_mask must match the cond62 width")
        for value, flag in zip(cond, present):
            if not flag and value != 0.0:
                raise ValueError(
                    "absent cond62 slots must be exact zeros, mask False")
    return cond, present


def spectral_norm_estimate(w_state: Sequence[Sequence[float]],
                           iterations: int = 200) -> float:
    """Largest singular value estimate by power iteration on W^T W.

    Deterministic starts keep it reproducible. Labelled an estimate in
    every receipt. sigma_max <= 1 implies rho(W) <= 1.
    """
    dim = len(w_state)
    if dim == 0:
        return 0.0
    starts = [[1.0] * dim,
              [1.0 if i % 2 == 0 else -1.0 for i in range(dim)]]
    seed = 0x5EED1234
    for _ in range(6):
        vector = []
        for _ in range(dim):
            seed = (1103515245 * seed + 12345) % (2 ** 31)
            vector.append(seed / float(2 ** 31) - 0.5)
        starts.append(vector)
    best = 0.0
    for start in starts:
        vector = list(start)
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0.0:
            continue
        vector = [v / norm for v in vector]
        for _ in range(iterations):
            wv = [sum(row[j] * vector[j] for j in range(dim))
                  for row in w_state]
            y = [sum(w_state[i][j] * wv[i] for i in range(dim))
                 for j in range(dim)]
            norm = math.sqrt(sum(v * v for v in y))
            if norm == 0.0:
                vector = [0.0] * dim
                break
            vector = [v / norm for v in y]
        wv = [sum(row[j] * vector[j] for j in range(dim)) for row in w_state]
        sigma = math.sqrt(sum(v * v for v in wv))
        if sigma > best:
            best = sigma
    return best


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


def _rms_norm(values: Sequence[float], eps: float = 1e-8) -> list:
    mean_square = sum(v * v for v in values) / len(values)
    scale = 1.0 / math.sqrt(mean_square + eps)
    return [v * scale for v in values]


def _matvec(matrix: Sequence[Sequence[float]],
            vector: Sequence[float]) -> list:
    return [sum(row[j] * vector[j] for j in range(len(vector)))
            for row in matrix]


def _cond_sha256(cond: Sequence[float]) -> str:
    packed = b"".join(struct.pack("<f", float(v)) for v in cond)
    return hashlib.sha256(packed).hexdigest()


class _Block:
    """Validated weights plus one shared pass of L."""

    def __init__(self, weights: DynamicLoopWeights, dim: int,
                 k_cap: int):
        self.dim = dim
        self.a_input = _finite_matrix("a_input", weights.a_input, dim, dim)
        embeddings = [_finite_vector("pass_embeddings row", row)
                      for row in weights.pass_embeddings]
        if len(embeddings) < k_cap or any(
                len(row) != dim for row in embeddings):
            raise ValueError(
                "pass_embeddings must hold at least k_max rows of "
                "state width")
        self.pass_embeddings = embeddings
        self.w_hh = _finite_matrix("w_hh", weights.w_hh, dim, dim)
        self.w_hs = _finite_matrix("w_hs", weights.w_hs, dim, TRINITY_DIM)
        self.bias_h = _finite_vector("bias_h", weights.bias_h)
        if len(self.bias_h) != dim:
            raise ValueError("bias_h must match the state width")
        self.w_sh = _finite_matrix("w_sh", weights.w_sh, TRINITY_DIM, dim)
        self.w_ss = _finite_matrix("w_ss", weights.w_ss,
                                   TRINITY_DIM, TRINITY_DIM)
        self.bias_s = _finite_vector("bias_s", weights.bias_s)
        if len(self.bias_s) != TRINITY_DIM:
            raise ValueError("bias_s must match the Trinity width 54")
        self.bias_o = _finite_vector("bias_o", weights.bias_o)
        self.omega_dim = len(self.bias_o)
        if self.omega_dim < 1:
            raise ValueError("Omega width must be at least 1")
        self.w_oh = _finite_matrix("w_oh", weights.w_oh,
                                   self.omega_dim, dim)
        self.w_os = _finite_matrix("w_os", weights.w_os,
                                   self.omega_dim, TRINITY_DIM)
        self.halt_w = _finite_vector("halt_w", weights.halt_w)
        expected = dim + TRINITY_DIM + self.omega_dim + COND_WIDTH
        if len(self.halt_w) != expected:
            raise ValueError(
                "halt_w must span [norm(h); s; Omega; cond62], "
                f"length {expected}")
        if not math.isfinite(float(weights.halt_b)):
            raise ValueError("halt_b must be finite")
        self.halt_b = float(weights.halt_b)
        self.w_out = _finite_matrix("w_out", weights.w_out, dim, dim)
        self.w_out_zero = all(v == 0.0 for row in self.w_out for v in row)

    def step(self, h_prev, s_prev, h0, pass_index):
        """One pass: h_k, s_k, Omega_k = L(h_{k-1} + A h_0 + e_k, s_{k-1})."""
        a_h0 = _matvec(self.a_input, h0)
        e_k = self.pass_embeddings[pass_index]
        loop_input = [h_prev[i] + a_h0[i] + e_k[i]
                      for i in range(self.dim)]
        h_drive = _matvec(self.w_hh, loop_input)
        s_drive_h = _matvec(self.w_hs, s_prev)
        h_k = [math.tanh(loop_input[i] + h_drive[i] + s_drive_h[i]
                         + self.bias_h[i]) for i in range(self.dim)]
        s_drive = _matvec(self.w_sh, h_k)
        s_carry = _matvec(self.w_ss, s_prev)
        s_k = [math.tanh(s_carry[i] + s_drive[i] + self.bias_s[i])
               for i in range(TRINITY_DIM)]
        o_drive = _matvec(self.w_oh, h_k)
        o_carry = _matvec(self.w_os, s_k)
        omega_k = [math.tanh(o_drive[i] + o_carry[i] + self.bias_o[i])
                   for i in range(self.omega_dim)]
        return h_k, s_k, omega_k

    def halting_lambda(self, h_k, s_k, omega_k, cond, prior):
        if prior is not None:
            return float(prior)
        features = _rms_norm(h_k) + list(s_k) + list(omega_k) + list(cond)
        logit = sum(w * x for w, x in zip(self.halt_w, features)) \
            + self.halt_b
        return _sigmoid(logit)


def run_dynamic_loop_shadow(
        state: Sequence[float],
        trinity: Sequence[float],
        cond62: Sequence[float],
        weights: DynamicLoopWeights,
        config: Optional[DynamicLoopConfig] = None,
        mode: str = "adaptive",
        phase: str = "inference",
        present_mask: Optional[Sequence[bool]] = None,
        clock: Callable[[], float] = time.perf_counter,
) -> DynamicLoopResult:
    """Run the shadow loop beside the house. State plus receipt.

    Modes: adaptive (halting decides K), fixed (exactly fixed_k
    passes, same compute control), current (W_o forced zero, the
    current checkpoint control), ordinary_layer (same weights applied
    once, parameter-matched control). Phase training uses the soft
    stopping mixture over all passes; inference hard-stops at the
    cumulative halt threshold and selects that pass.
    """
    config = config or DynamicLoopConfig()
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if phase not in ("training", "inference"):
        raise ValueError("phase must be training or inference")
    _validate_config(config)
    h0 = _finite_vector("state", state)
    if not h0:
        raise ValueError("state must hold at least one value")
    for value in h0:
        if abs(value) > 1.0:
            raise ValueError("state values must sit inside [-1, 1]")
    s0 = _finite_vector("trinity", trinity)
    if len(s0) != TRINITY_DIM:
        raise ValueError("trinity state s must be exactly 54D")
    for value in s0:
        if abs(value) > 1.0:
            raise ValueError("trinity values must sit inside [-1, 1]")
    cond, present = _validate_cond62(cond62, present_mask)
    dim = len(h0)
    k_cap = config.effective_k_max()
    if mode == "fixed":
        k_cap = min(config.fixed_k, k_cap)
    if mode == "ordinary_layer":
        k_cap = 1
    block = _Block(weights, dim, k_cap)

    sigma = spectral_norm_estimate(block.w_hh)
    if sigma > config.spectral_limit + 1e-9:
        raise ValueError(
            "spectral guard rejected the block: sigma_max estimate "
            f"{sigma:.6f} exceeds limit {config.spectral_limit:.6f} "
            "(rho(W) <= sigma_max(W), guard keeps rho <= limit)")

    w_out_zero = block.w_out_zero or mode == "current"
    started = clock()
    h, s = list(h0), list(s0)
    passes = []
    lambdas = []
    distribution = []
    survival = 1.0
    cumulative = 0.0
    stop_reason = "k_max"
    latency_budget_exceeded = False
    for k in range(1, k_cap + 1):
        h, s, omega = block.step(h, s, h0, k - 1)
        passes.append((list(h), list(s), list(omega)))
        lambda_k = block.halting_lambda(
            h, s, omega, cond, config.halting_prior_lambda)
        lambdas.append(lambda_k)
        if mode in ("fixed", "ordinary_layer"):
            mass = 1.0 if k == k_cap else 0.0
        else:
            mass = survival * lambda_k
        distribution.append(mass)
        cumulative += mass
        survival *= (1.0 - lambda_k)
        if phase == "inference" and mode == "adaptive" \
                and k >= min(config.k_min, k_cap) \
                and cumulative >= config.halt_threshold:
            stop_reason = "halt_threshold"
            break
        if phase == "inference" and config.latency_budget_ms is not None \
                and k < k_cap:
            if (clock() - started) * 1000.0 > config.latency_budget_ms:
                latency_budget_exceeded = True
                stop_reason = "latency_budget"
                break
    k_executed = len(passes)
    if mode == "fixed":
        stop_reason = "fixed_k"
        distribution = [0.0] * (k_executed - 1) + [1.0]
    elif mode == "ordinary_layer":
        stop_reason = "ordinary_layer_single_pass"
        distribution = [1.0]
    else:
        distribution[-1] += 1.0 - sum(distribution)
        if phase == "training":
            stop_reason = "soft_mixture_all_passes"

    if phase == "training" and mode == "adaptive":
        # Soft stopping mixture. s_out and Omega_out weighted the same.
        delta = [sum(distribution[k] * (passes[k][0][i] - h0[i])
                     for k in range(k_executed)) for i in range(dim)]
        s_out = [sum(distribution[k] * passes[k][1][i]
                     for k in range(k_executed))
                 for i in range(TRINITY_DIM)]
        omega_out = [sum(distribution[k] * passes[k][2][i]
                         for k in range(k_executed))
                     for i in range(block.omega_dim)]
        selected_pass = None
    else:
        selected_pass = k_executed
        h_sel, s_out, omega_out = passes[-1]
        delta = [h_sel[i] - h0[i] for i in range(dim)]

    if w_out_zero:
        # Exact current checkpoint by construction: never rewritten.
        h_out = list(h0)
    else:
        projected = _matvec(block.w_out, delta)
        h_out = [h0[i] + projected[i] for i in range(dim)]

    expected_k = sum((i + 1) * mass for i, mass in enumerate(distribution))
    entropy = -sum(mass * math.log(mass) for mass in distribution
                   if mass > 0.0)
    latency_ms = max(0.0, (clock() - started) * 1000.0)
    if config.latency_budget_ms is not None \
            and latency_ms > config.latency_budget_ms:
        latency_budget_exceeded = True
    cache_entries = k_executed
    cache_bytes = cache_entries * (dim + TRINITY_DIM
                                   + block.omega_dim) * 8

    receipt = {
        "schema": SCHEMA,
        "label": "SHADOW",
        "live_routing": False,
        "pin_changed": False,
        "training_dispatched": False,
        "placement": {
            "after_layer": PLACEMENT_AFTER_LAYER,
            "before": "hebbian_memory",
            "hebbian_applications_per_token": 1,
            "hebbian_timing": "after_loop_once_per_token",
            "outer_her54_identity_written": False,
        },
        "mode": mode,
        "phase": phase,
        "state_dim": dim,
        "trinity_dim": TRINITY_DIM,
        "omega_dim": block.omega_dim,
        "parameter_count": parameter_count(weights),
        "w_out_zero": w_out_zero,
        "w_out_zero_identity_exact": (list(h_out) == list(h0))
        if w_out_zero else None,
        "k_executed": k_executed,
        "k_max": config.k_max,
        "effective_k_max": config.effective_k_max(),
        "k_min": config.k_min,
        "fixed_k": config.fixed_k,
        "device_k_budget": config.device_k_budget,
        "stop_reason": stop_reason,
        "selected_pass": selected_pass,
        "halting_lambdas": lambdas,
        "halting_prior_lambda": config.halting_prior_lambda,
        "k_distribution": distribution,
        "k_distribution_sum": sum(distribution),
        "expected_passes": expected_k,
        "halt_entropy_nats": entropy,
        "halt_threshold": config.halt_threshold,
        "beta": config.beta,
        "ponder_loss": ponder_loss(config.beta, expected_k),
        "state_delta_l2": math.sqrt(sum((h_out[i] - h0[i]) ** 2
                                        for i in range(dim))),
        "state_delta_max_abs": max(abs(h_out[i] - h0[i])
                                   for i in range(dim)),
        "loop_delta_l2": math.sqrt(sum(v * v for v in delta)),
        "output_max_abs": max(abs(v) for v in h_out),
        "spectral": {
            "sigma_max_estimate": sigma,
            "limit": config.spectral_limit,
            "passed": True,
            "note": "rho(W) <= sigma_max(W); estimate by power "
                    "iteration on W^T W, deterministic starts",
        },
        "cond62": {
            "width": COND_WIDTH,
            "present_count": (sum(present) if present is not None
                              else None),
            "sha256_float32": _cond_sha256(cond),
            "feeds_halting": True,
        },
        "cache": {
            "per_pass_entries": cache_entries,
            "carried_entries": 0,
            "estimated_bytes_float64": cache_bytes,
        },
        "latency_ms": latency_ms,
        "latency_budget_ms": config.latency_budget_ms,
        "latency_budget_exceeded": latency_budget_exceeded,
    }
    return DynamicLoopResult(state=tuple(h_out), trinity=tuple(s_out),
                             omega=tuple(omega_out), receipt=receipt)


def compare_soft_hard(state, trinity, cond62, weights,
                      config: Optional[DynamicLoopConfig] = None,
                      present_mask=None,
                      clock: Callable[[], float] = time.perf_counter
                      ) -> dict:
    """Measure the soft-train versus hard-inference mismatch.

    Same weights, same inputs. Reports output delta and both K
    summaries so the mismatch is a number, not an assumption.
    """
    soft = run_dynamic_loop_shadow(
        state, trinity, cond62, weights, config=config, mode="adaptive",
        phase="training", present_mask=present_mask, clock=clock)
    hard = run_dynamic_loop_shadow(
        state, trinity, cond62, weights, config=config, mode="adaptive",
        phase="inference", present_mask=present_mask, clock=clock)
    delta = [soft.state[i] - hard.state[i] for i in range(len(soft.state))]
    return {
        "schema": SCHEMA + "/soft-hard",
        "label": "SHADOW",
        "soft_expected_passes": soft.receipt["expected_passes"],
        "hard_k_executed": hard.receipt["k_executed"],
        "output_delta_l2": math.sqrt(sum(v * v for v in delta)),
        "output_delta_max_abs": max(abs(v) for v in delta),
        "trinity_delta_l2": math.sqrt(
            sum((soft.trinity[i] - hard.trinity[i]) ** 2
                for i in range(TRINITY_DIM))),
        "soft_receipt": soft.receipt,
        "hard_receipt": hard.receipt,
    }


def run_token_batch_shadow(tokens, cond62, weights,
                           config: Optional[DynamicLoopConfig] = None,
                           present_mask=None,
                           clock: Callable[[], float] = time.perf_counter
                           ) -> dict:
    """Per-pass cache across tokens with different hard-stop depths.

    Each token is a mapping with state and trinity. Every pass caches
    each token's keys (its h_k) and Trinity state. A token that stops
    early carries its last keys and state forward into later pass
    snapshots; carried entries are counted, not recomputed.
    """
    config = config or DynamicLoopConfig()
    results = []
    for token in tokens:
        results.append(run_dynamic_loop_shadow(
            token["state"], token["trinity"], cond62, weights,
            config=config, mode="adaptive", phase="inference",
            present_mask=present_mask, clock=clock))
    k_max_seen = max((r.receipt["k_executed"] for r in results), default=0)
    snapshots = []
    carried_total = 0
    for k in range(1, k_max_seen + 1):
        active = sum(1 for r in results
                     if r.receipt["k_executed"] >= k)
        carried = len(results) - active
        carried_total += carried
        snapshots.append({"pass": k, "active_tokens": active,
                          "carried_tokens": carried,
                          "cache_entries": len(results)})
    dim = len(results[0].state) if results else 0
    omega_dim = len(results[0].omega) if results else 0
    entry_bytes = (dim + TRINITY_DIM + omega_dim) * 8
    total_entries = sum(snap["cache_entries"] for snap in snapshots)
    return {
        "schema": SCHEMA + "/token-batch",
        "label": "SHADOW",
        "token_count": len(results),
        "k_distribution_by_token": [r.receipt["k_executed"]
                                    for r in results],
        "expected_passes_mean": (
            sum(r.receipt["expected_passes"] for r in results)
            / len(results)) if results else 0.0,
        "per_pass_cache": snapshots,
        "cache_entries_total": total_entries,
        "carried_entries_total": carried_total,
        "cache_estimated_bytes_float64": total_entries * entry_bytes,
        "hebbian_applications_per_token": 1,
        "results": [{"state": list(r.state),
                     "trinity": list(r.trinity),
                     "omega": list(r.omega),
                     "receipt": r.receipt} for r in results],
    }


def shuffled_cond62(cond62: Sequence[float], shift: int = 31) -> list:
    """Deterministic cond62 shuffle control: rotate by a fixed shift.

    Keeps the exact value multiset, breaks slot meaning. DERIVED.
    """
    cond = _finite_vector("cond62", cond62)
    if len(cond) != COND_WIDTH:
        raise ValueError(f"cond62 must hold exactly {COND_WIDTH} values")
    offset = shift % COND_WIDTH
    if offset == 0:
        raise ValueError("shuffle shift must move slots")
    return cond[offset:] + cond[:offset]


def run_ab_arms(state, trinity, cond62, weights,
                config: Optional[DynamicLoopConfig] = None,
                present_mask=None,
                scorer: Optional[Callable[[tuple, str, str],
                                           Mapping[str, Any]]] = None,
                clock: Callable[[], float] = time.perf_counter) -> dict:
    """A/B receipt harness: 4 modes by 3 cond62 variants, 12 arms.

    Modes: current (W_o zero), fixed K same compute, adaptive K, and
    the parameter-matched ordinary-layer control. Cond62 variants:
    correct, shuffled (DERIVED rotation), zero; the shuffled and zero
    arms double as the cond62 halting ablation, since cond62 feeds
    the halting head. Copy, recollection, door and nll are recorded
    only from a caller scorer; otherwise NOT_MEASURED. When nll is
    measured, nll per expected pass is derived for the heldout loss
    per compute comparison. This harness claims no live effect.
    """
    config = config or DynamicLoopConfig()
    cond, present = _validate_cond62(cond62, present_mask)
    variants = {
        "correct": (cond, present),
        "shuffled": (shuffled_cond62(cond), None),
        "zero": ([0.0] * COND_WIDTH, [False] * COND_WIDTH),
    }
    arms = []
    for mode in ("current", "fixed", "adaptive", "ordinary_layer"):
        for variant in COND_VARIANTS:
            variant_cond, variant_mask = variants[variant]
            result = run_dynamic_loop_shadow(
                state, trinity, variant_cond, weights, config=config,
                mode=mode, phase="inference",
                present_mask=variant_mask, clock=clock)
            if scorer is None:
                metrics = {key: None for key in METRIC_KEYS}
                metric_status = "NOT_MEASURED"
            else:
                scored = dict(scorer(result.state, mode, variant))
                metrics = {key: scored.get(key) for key in METRIC_KEYS}
                metric_status = "MEASURED_BY_CALLER_SCORER"
            expected = result.receipt["expected_passes"]
            arms.append({
                "mode": mode,
                "cond62_variant": variant,
                "cond62_label": ("DERIVED" if variant == "shuffled"
                                 else "as supplied"),
                "state": list(result.state),
                "receipt": result.receipt,
                "metrics": metrics,
                "metric_status": metric_status,
                "nll_per_expected_pass": (
                    metrics["nll"] / expected
                    if metrics["nll"] is not None and expected > 0
                    else None),
            })
    current_correct = next(
        arm for arm in arms
        if arm["mode"] == "current" and arm["cond62_variant"] == "correct")
    return {
        "schema": AB_SCHEMA,
        "label": "SHADOW",
        "live_routing": False,
        "pin_changed": False,
        "training_dispatched": False,
        "live_effect_claimed": False,
        "placement": {"after_layer": PLACEMENT_AFTER_LAYER,
                      "before": "hebbian_memory"},
        "arms": arms,
        "arm_count": len(arms),
        "current_identity_exact":
            current_correct["state"] == [float(v) for v in state],
        "metric_keys": list(METRIC_KEYS),
        "proof_protocol": (
            "current vs fixed K at same compute vs adaptive, heldout "
            "loss per compute; fixed K set to the adaptive expected "
            "passes rounded on validation, never on heldout"),
    }

"""Dynamic-loop additive shadow layer for Zeref. Shadow only.

One shared block is repeated a variable number of times K inside the
outer life loop. Nothing here routes live traffic, changes a pin, or
dispatches training. Callers tap a copy of the house state, run this
layer beside the house, and keep the receipt. The house output stays
the house output until a separate, measured decision says otherwise.

Math (full derivation in docs/DYNAMIC_LOOP_SHADOW_2026-12-27.md):

    f_theta(h, c)   = W h + U c + b          c is cond62, width 62
    candidate_k     = tanh(h_k + f_theta(h_k, c))
    h_{k+1}         = (1 - alpha) h_k + alpha candidate_k
    p_k             = sigmoid(g(h_k)),  g(h) = w_g . h + b_g
    q_k             = p_k * prod_{j<k} (1 - p_j)   halt mass at step k
    E[K]            = sum_k k q_k
    H(q)            = -sum_k q_k log q_k            nats

alpha is zero-initialised. At alpha = 0 the update is the exact
identity h_{k+1} = h_k, bit for bit, so the shadow starts as a pure
observer of the current house. Note the literal form
tanh(h_k + alpha f) is not an identity at alpha = 0 (it gives
tanh(h_k)); the gated residual form above keeps the same tanh
candidate and makes the zero-init claim true. See the design doc.

Boundedness: h_0 in [-1, 1]^d and candidate_k in (-1, 1)^d, so the
convex combination h_{k+1} stays in [-1, 1]^d for alpha in [0, 1].

Spectral guard: the largest singular value sigma_max(W) is estimated
by deterministic power iteration on W^T W. sigma_max <= 1 implies the
spectral radius rho(W) <= 1. A guard failure raises before any step
runs, so a rejected block produces no state and no receipt dressed as
success.

Halting: dynamic mode stops at the first k >= k_min whose cumulative
halt mass reaches halt_threshold, or at the effective Kmax, whichever
comes first. Remaining halt mass is assigned to the stopping step, so
the halt distribution always sums to 1. Fixed mode runs exactly
fixed_k steps and puts all halt mass there. Alpha-zero mode forces
alpha = 0 whatever the config says; it is the A/B control arm.
"""
from __future__ import annotations

import hashlib
import math
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

SCHEMA = "beastbox-dynamic-loop-shadow/v1"
AB_SCHEMA = "beastbox-dynamic-loop-shadow-ab/v1"
COND_WIDTH = 62
MODES = ("dynamic", "fixed", "alpha_zero")
COND_VARIANTS = ("correct", "shuffled", "zero")
METRIC_KEYS = ("copy", "recollection", "door", "nll")


@dataclass(frozen=True)
class DynamicLoopConfig:
    """Shadow layer knobs. Defaults are the safe observer setting."""

    alpha: float = 0.0
    k_max: int = 8
    k_min: int = 1
    fixed_k: int = 4
    halt_threshold: float = 0.99
    spectral_limit: float = 1.0
    device_k_budget: Optional[int] = None
    latency_budget_ms: Optional[float] = None

    def effective_k_max(self) -> int:
        if self.device_k_budget is None:
            return self.k_max
        return min(self.k_max, self.device_k_budget)


@dataclass(frozen=True)
class DynamicLoopWeights:
    """Shared block weights, reused unchanged at every step k."""

    w_state: Sequence[Sequence[float]]
    w_cond: Sequence[Sequence[float]]
    bias: Sequence[float]
    halt_w: Sequence[float]
    halt_b: float = 0.0


@dataclass(frozen=True)
class DynamicLoopResult:
    state: tuple
    receipt: dict = field(default_factory=dict)


def _finite_vector(name: str, values: Sequence[float]) -> list:
    out = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} holds a non-finite value")
        out.append(number)
    return out


def _validate_config(config: DynamicLoopConfig) -> None:
    if not math.isfinite(config.alpha) or not 0.0 <= config.alpha <= 1.0:
        raise ValueError("alpha must be finite and inside [0, 1]")
    if config.k_max < 1:
        raise ValueError("k_max must be at least 1")
    if not 1 <= config.k_min <= config.k_max:
        raise ValueError("k_min must sit inside [1, k_max]")
    if config.fixed_k < 1:
        raise ValueError("fixed_k must be at least 1")
    if not 0.0 < config.halt_threshold <= 1.0:
        raise ValueError("halt_threshold must sit inside (0, 1]")
    if not math.isfinite(config.spectral_limit) or config.spectral_limit <= 0:
        raise ValueError("spectral_limit must be positive and finite")
    if config.device_k_budget is not None and config.device_k_budget < 1:
        raise ValueError("device_k_budget must be at least 1 when set")
    if config.latency_budget_ms is not None and (
            not math.isfinite(config.latency_budget_ms)
            or config.latency_budget_ms <= 0):
        raise ValueError("latency_budget_ms must be positive when set")


def _validate_weights(weights: DynamicLoopWeights, dim: int) -> tuple:
    w_state = [_finite_vector("w_state row", row) for row in weights.w_state]
    w_cond = [_finite_vector("w_cond row", row) for row in weights.w_cond]
    bias = _finite_vector("bias", weights.bias)
    halt_w = _finite_vector("halt_w", weights.halt_w)
    if len(w_state) != dim or any(len(row) != dim for row in w_state):
        raise ValueError("w_state must be dim by dim")
    if len(w_cond) != dim or any(len(row) != COND_WIDTH for row in w_cond):
        raise ValueError(f"w_cond must be dim by {COND_WIDTH}")
    if len(bias) != dim or len(halt_w) != dim:
        raise ValueError("bias and halt_w must match the state width")
    if not math.isfinite(float(weights.halt_b)):
        raise ValueError("halt_b must be finite")
    return w_state, w_cond, bias, halt_w, float(weights.halt_b)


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

    Deterministic starts (ones, alternating, fixed-seed LCG vectors)
    keep the estimate reproducible. It is a lower bound style estimate
    of sigma_max, labelled as an estimate in every receipt.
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
            # y = W^T (W vector)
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


def _cond_sha256(cond: Sequence[float]) -> str:
    packed = b"".join(struct.pack("<f", float(v)) for v in cond)
    return hashlib.sha256(packed).hexdigest()


def run_dynamic_loop_shadow(
        state: Sequence[float],
        cond62: Sequence[float],
        weights: DynamicLoopWeights,
        config: Optional[DynamicLoopConfig] = None,
        mode: str = "dynamic",
        present_mask: Optional[Sequence[bool]] = None,
        clock: Callable[[], float] = time.perf_counter,
) -> DynamicLoopResult:
    """Run the shadow layer beside the house. Returns state + receipt.

    The returned state is a shadow state. It is not routed anywhere by
    this module. At alpha = 0 (the default, and always in alpha_zero
    mode) the returned state equals the input state exactly.
    """
    config = config or DynamicLoopConfig()
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    _validate_config(config)
    h0 = _finite_vector("state", state)
    if not h0:
        raise ValueError("state must hold at least one value")
    for value in h0:
        if abs(value) > 1.0:
            raise ValueError("state values must sit inside [-1, 1]")
    cond, present = _validate_cond62(cond62, present_mask)
    dim = len(h0)
    w_state, w_cond, bias, halt_w, halt_b = _validate_weights(weights, dim)

    sigma = spectral_norm_estimate(w_state)
    if sigma > config.spectral_limit + 1e-9:
        raise ValueError(
            "spectral guard rejected the block: sigma_max estimate "
            f"{sigma:.6f} exceeds limit {config.spectral_limit:.6f} "
            "(rho(W) <= sigma_max(W), guard keeps rho <= limit)")

    alpha = 0.0 if mode == "alpha_zero" else float(config.alpha)
    k_cap = config.effective_k_max()
    if mode == "fixed":
        k_cap = min(config.fixed_k, k_cap)
    k_floor = min(config.k_min, k_cap)

    cond_drive = [sum(row[j] * cond[j] for j in range(COND_WIDTH))
                  for row in w_cond]

    started = clock()
    h = list(h0)
    halt_probabilities = []
    halt_distribution = []
    survival = 1.0
    cumulative = 0.0
    k_executed = 0
    stop_reason = "k_max"
    latency_budget_exceeded = False
    for k in range(1, k_cap + 1):
        if alpha == 0.0:
            # Exact identity by construction: h is never rewritten.
            pass
        else:
            candidate = []
            for i in range(dim):
                drive = sum(w_state[i][j] * h[j] for j in range(dim))
                drive += cond_drive[i] + bias[i]
                candidate.append(math.tanh(h[i] + drive))
            h = [(1.0 - alpha) * h[i] + alpha * candidate[i]
                 for i in range(dim)]
        k_executed = k

        logit = sum(halt_w[i] * h[i] for i in range(dim)) + halt_b
        p_k = _sigmoid(logit)
        halt_probabilities.append(p_k)
        if mode == "fixed":
            mass = 1.0 if k == k_cap else 0.0
        else:
            mass = survival * p_k
        halt_distribution.append(mass)
        cumulative += mass
        survival *= (1.0 - p_k)

        if mode != "fixed" and k >= k_floor \
                and cumulative >= config.halt_threshold:
            stop_reason = "halt_threshold"
            break
        if config.latency_budget_ms is not None and k < k_cap:
            elapsed_ms = (clock() - started) * 1000.0
            if elapsed_ms > config.latency_budget_ms:
                latency_budget_exceeded = True
                stop_reason = "latency_budget"
                break
    else:
        stop_reason = "fixed_k" if mode == "fixed" else "k_max"

    if mode == "fixed":
        stop_reason = "fixed_k"
        halt_distribution = [0.0] * (k_executed - 1) + [1.0]
    else:
        # Assign all remaining halt mass to the stopping step so the
        # distribution sums to exactly the survival bookkeeping total.
        remainder = 1.0 - sum(halt_distribution)
        halt_distribution[-1] += remainder

    expected_k = sum((index + 1) * mass
                     for index, mass in enumerate(halt_distribution))
    entropy = -sum(mass * math.log(mass)
                   for mass in halt_distribution if mass > 0.0)
    delta = [h[i] - h0[i] for i in range(dim)]
    latency_ms = max(0.0, (clock() - started) * 1000.0)
    if config.latency_budget_ms is not None \
            and latency_ms > config.latency_budget_ms:
        latency_budget_exceeded = True

    receipt = {
        "schema": SCHEMA,
        "label": "SHADOW",
        "live_routing": False,
        "pin_changed": False,
        "training_dispatched": False,
        "mode": mode,
        "alpha": alpha,
        "alpha_zero": alpha == 0.0,
        "alpha_zero_identity_exact": (list(h) == list(h0))
        if alpha == 0.0 else None,
        "state_dim": dim,
        "k_executed": k_executed,
        "k_max": config.k_max,
        "effective_k_max": config.effective_k_max(),
        "k_min": config.k_min,
        "fixed_k": config.fixed_k,
        "device_k_budget": config.device_k_budget,
        "stop_reason": stop_reason,
        "halt_probabilities": halt_probabilities,
        "halt_distribution": halt_distribution,
        "halt_distribution_sum": sum(halt_distribution),
        "expected_k": expected_k,
        "halt_entropy_nats": entropy,
        "halt_threshold": config.halt_threshold,
        "state_delta_l2": math.sqrt(sum(v * v for v in delta)),
        "state_delta_max_abs": max(abs(v) for v in delta),
        "input_max_abs": max(abs(v) for v in h0),
        "output_max_abs": max(abs(v) for v in h),
        "bounded": max(abs(v) for v in h) <= 1.0,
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
        },
        "latency_ms": latency_ms,
        "latency_budget_ms": config.latency_budget_ms,
        "latency_budget_exceeded": latency_budget_exceeded,
    }
    return DynamicLoopResult(state=tuple(h), receipt=receipt)


def shuffled_cond62(cond62: Sequence[float], shift: int = 31) -> list:
    """Deterministic cond62 shuffle control: rotate by a fixed shift.

    A rotation keeps the exact value multiset and breaks slot meaning,
    which is what the shuffled control is for. Labelled derived.
    """
    cond = _finite_vector("cond62", cond62)
    if len(cond) != COND_WIDTH:
        raise ValueError(f"cond62 must hold exactly {COND_WIDTH} values")
    offset = shift % COND_WIDTH
    if offset == 0:
        raise ValueError("shuffle shift must move slots")
    return cond[offset:] + cond[:offset]


def run_ab_arms(
        state: Sequence[float],
        cond62: Sequence[float],
        weights: DynamicLoopWeights,
        config: Optional[DynamicLoopConfig] = None,
        present_mask: Optional[Sequence[bool]] = None,
        scorer: Optional[Callable[[tuple, str, str], Mapping[str, Any]]] = None,
        clock: Callable[[], float] = time.perf_counter,
) -> dict:
    """A/B receipt harness: 3 modes by 3 cond62 variants, 9 arms.

    Modes: fixed K, dynamic K, alpha zero. Cond62 variants: correct,
    shuffled (deterministic rotation, DERIVED), zero. The optional
    scorer maps a shadow state to measured metrics; copy, recollection,
    door and nll keys are recorded when present. Without a scorer every
    metric is NOT_MEASURED. This harness measures nothing by itself and
    claims no live effect.
    """
    config = config or DynamicLoopConfig()
    cond, present = _validate_cond62(cond62, present_mask)
    variants = {
        "correct": (cond, present),
        "shuffled": (shuffled_cond62(cond), None),
        "zero": ([0.0] * COND_WIDTH, [False] * COND_WIDTH),
    }
    arms = []
    for mode in ("fixed", "dynamic", "alpha_zero"):
        for variant in COND_VARIANTS:
            variant_cond, variant_mask = variants[variant]
            result = run_dynamic_loop_shadow(
                state, variant_cond, weights, config=config, mode=mode,
                present_mask=variant_mask, clock=clock)
            if scorer is None:
                metrics = {key: None for key in METRIC_KEYS}
                metric_status = "NOT_MEASURED"
            else:
                scored = dict(scorer(result.state, mode, variant))
                metrics = {key: scored.get(key) for key in METRIC_KEYS}
                metric_status = "MEASURED_BY_CALLER_SCORER"
            arms.append({
                "mode": mode,
                "cond62_variant": variant,
                "cond62_label": ("DERIVED" if variant == "shuffled"
                                 else "as supplied"),
                "state": list(result.state),
                "receipt": result.receipt,
                "metrics": metrics,
                "metric_status": metric_status,
            })
    alpha_zero_correct = next(
        arm for arm in arms
        if arm["mode"] == "alpha_zero"
        and arm["cond62_variant"] == "correct")
    return {
        "schema": AB_SCHEMA,
        "label": "SHADOW",
        "live_routing": False,
        "pin_changed": False,
        "training_dispatched": False,
        "live_effect_claimed": False,
        "arms": arms,
        "arm_count": len(arms),
        "alpha_zero_identity_exact":
            alpha_zero_correct["state"] == [float(v) for v in state],
        "metric_keys": list(METRIC_KEYS),
    }

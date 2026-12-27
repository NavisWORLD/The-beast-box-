"""Unified math backend for Zeref: the proven fundamentals, nothing else.

One self-contained foundation module that the Spark sensor, the live
bridge, the injector, the appetite loop, and the onyxx layer rest on.
Every function here re-implements a result proved in
``her54-math-finalized-2026-12-03.md`` (cited by section number in each
docstring) or a behavior verified first-hand in
``zeref-continuity-proofs-2026-12-03.md``. Hypotheses stay out of this
module: there is no goal function, no truncation claim, no "life"
identification, and no claim about consciousness, quantum advantage,
Riemann, or Navier-Stokes.

Proven results implemented here:

  - Canonical Spark recurrence ``N = sin(pN)`` (math doc section 2),
    bounded in [-1, 1] for every finite gain (section 10.1), with the
    p = 1 stability threshold: global contraction below 1, slow cubic
    crawl at 1, bifurcation above 1 (section 10.3).
  - Vector form ``N_{t+1} = sin(P N_t + b_t)`` (section 10.5) and the
    infinite-dimensional form ``F(N) = sin(PN + b)`` (section 11):
    bounded for any bounded coupling, a global contraction when
    ``||P||_op < 1``, local exponential stability at zero for zero
    bias when ``rho(P) < 1``. Unit radius needs a nonlinear test. See
    docs/HER54_MOTION.md for the symmetric case and section 11 for the
    bifurcation at ``rho(P) = 1`` with the branch law of section 11.4.
  - The coupling-operator construction of the section 11 sweep
    (leading eigenvector proportional to ``2^-i``, rest spectrum
    uniform in [-0.5, 0.5]).
  - The lived Hebbian rule ``lived-hebb-v1`` (continuity proofs
    section 1.5): ``W <- clip(W + dt*(0.5*pre*post - 0.5*W), 0, 1)``
    with ``dt`` clipped to [0, 0.05]; equilibrium ``W = pre*post``.
  - The Spark rate factor (``spark_hebb.py``, PR #1090 branch):
    ``f = 1 + clamp(|amplitude|, 0, 1)``, in [1, 2]; no live feed
    means exactly 1.
  - The SHA-256 hash chain (continuity proofs section 1.4; appetite
    loop construction): identity is recomputation, tampering is
    detected by re-walking the chain.
  - The sine-product diagnostic (math doc section 1.3): observational
    only, a measurement, never a core claim.

This module imports nothing from ``world.*``, ``beastbox.lived_hebb``,
``beastbox.spark_hebb``, or any ``scripts`` module. Scalar, Hebbian,
chain, and diagnostic functions use stdlib only; numpy is used for the
vector and operator forms only.

Zero em dashes in this file.
"""
from __future__ import annotations

import hashlib
import json
import math
import numbers

import numpy as np

__all__ = [
    "SPARK_MIX",
    "SPARK_DRIVE_WEIGHT",
    "DT_MAX",
    "BOUND_TOL",
    "SPARK_RATE_MIN",
    "SPARK_RATE_MAX",
    "DIM_12",
    "DIM_54",
    "OPERATOR_SEED",
    "canonical_json",
    "sha256_text",
    "sha256_obj",
    "clip_dt",
    "spark_step_scalar",
    "spark_step_vector",
    "spark_step",
    "build_coupling_operator",
    "leading_direction",
    "rho_estimate",
    "stability_regime",
    "clamp_amplitude",
    "spark_rate_factor",
    "clamp_factor",
    "hebbian_update",
    "chain_append",
    "verify_chain",
    "chain_head",
    "blend_condition54",
    "sine_product_diagnostic",
    "MathBackend",
]

# ---------------------------------------------------------------- constants

# Blend weight: the Spark output moves a condition by at most 0.25 per
# coordinate per tick (math doc section 13; world/spark_sensor.py).
SPARK_MIX = 0.25
# Bias weight: a condition drives the Spark map at one quarter strength
# (math doc section 10.5; world/spark_sensor.py).
SPARK_DRIVE_WEIGHT = 0.25
# Hebbian step cap (continuity proofs section 1.5; beastbox/lived_hebb.py).
DT_MAX = 0.05
# Bound tolerance: a Spark coordinate may exceed 1 by at most this much
# before the fail-closed guard raises (bridge validation, math doc 12.1).
BOUND_TOL = 1e-9
# Spark rate factor bounds (beastbox/spark_hebb.py, PR #1090 branch).
SPARK_RATE_MIN = 1.0
SPARK_RATE_MAX = 2.0

DIM_12 = 12
DIM_54 = 54
# Fixed seed for the operator construction: the same operator for the
# same gain on every run (world/spark_sensor.py).
OPERATOR_SEED = 7


# ---------------------------------------------------------------- hashing

def canonical_json(value) -> str:
    """Canonical JSON: sorted keys, compact separators, unicode as-is.

    Exactly the ``beastbox/hashutil.py`` form, which the appetite loop,
    the injector, and the onyxx layer all use for chain hashes.
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def sha256_text(text: str) -> str:
    """SHA-256 hex digest of UTF-8 text (``beastbox/hashutil.py`` form)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_obj(value) -> str:
    """SHA-256 hex digest of the canonical JSON of ``value``."""
    return sha256_text(canonical_json(value))


# ---------------------------------------------------------------- validation

def _finite_float(x, name: str) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be a finite number, got {x!r}")
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite, got {x!r}")
    return v


def _is_number(x) -> bool:
    return isinstance(x, numbers.Real) and not isinstance(x, bool)


def _finite_float_list(xs, name: str) -> list[float]:
    if isinstance(xs, (str, bytes)) or not hasattr(xs, "__iter__"):
        raise ValueError(f"{name} must be a sequence of finite numbers")
    out = []
    for x in xs:
        out.append(_finite_float(x, name))
    return out


def clip_dt(dt: float) -> float:
    """Clip a Hebbian step to [0, DT_MAX] (continuity proofs section 1.5).

    Exactly ``beastbox/lived_hebb.py`` clip_dt: negative steps are 0,
    steps above DT_MAX are DT_MAX.
    """
    value = _finite_float(dt, "dt")
    if value < 0.0:
        return 0.0
    if value > DT_MAX:
        return DT_MAX
    return value


# ---------------------------------------------------------------- Spark map

def spark_step_scalar(n: float, p: float) -> float:
    """One step of the canonical recurrence: ``N' = sin(p * N)``.

    Math doc section 2 (canonical recurrence) and section 10.1
    (boundedness): ``|sin(z)| <= 1`` for every real ``z``, so one step
    lands in [-1, 1] for every finite gain. Finite inputs or ValueError;
    a result outside [-1 - BOUND_TOL, 1 + BOUND_TOL] raises ValueError
    (fail-closed guard, never a silent clamp).
    """
    n = _finite_float(n, "n")
    p = _finite_float(p, "p")
    result = math.sin(p * n)
    if abs(result) > 1.0 + BOUND_TOL:
        raise ValueError(f"spark scalar step violates the bound: {result!r}")
    return result


def spark_step_vector(N, P, b=None) -> np.ndarray:
    """One step of the vector map: ``N' = sin(P @ N + b)``, sine elementwise.

    Math doc section 10.5 (vector extension) and section 11.2
    (boundedness for any bounded coupling): every coordinate lands in
    [-1, 1] for any ``P`` and ``b``. ``N`` and ``b`` are 1D, ``P`` is a
    square 2D operator with matching shapes; all finite, else ValueError.
    ``b`` None means a zero bias. A coordinate outside
    [-1 - BOUND_TOL, 1 + BOUND_TOL] raises ValueError (fail-closed).
    """
    N = np.asarray(N, dtype=np.float64)
    P = np.asarray(P, dtype=np.float64)
    if b is None:
        b = np.zeros_like(N)
    b = np.asarray(b, dtype=np.float64)
    if N.ndim != 1 or b.ndim != 1 or P.ndim != 2:
        raise ValueError("spark_step_vector needs 1D N, b and 2D P")
    if P.shape[0] != P.shape[1] or P.shape[0] != N.shape[0] \
            or b.shape[0] != N.shape[0]:
        raise ValueError(
            f"spark_step_vector shape mismatch: N {N.shape}, "
            f"P {P.shape}, b {b.shape}"
        )
    if not (np.isfinite(N).all() and np.isfinite(P).all()
            and np.isfinite(b).all()):
        raise ValueError("spark_step_vector inputs must be finite")
    result = np.sin(P @ N + b)
    if float(np.max(np.abs(result))) > 1.0 + BOUND_TOL:
        raise ValueError("spark vector step violates the bound")
    return result


def spark_step(N, P, b=None):
    """One Spark step, dispatched on the shapes of the inputs.

    Math doc section 2 (scalar) and section 10.5 (vector). Scalar
    numbers (``P`` a number, ``b`` None or a number) use the scalar
    form ``sin(P*N + b)`` with ``b`` default 0.0. Sequences use the
    vector form ``sin(P @ N + b)``. Anything else raises ValueError.
    """
    if _is_number(N) and _is_number(P) and (b is None or _is_number(b)):
        bias = 0.0 if b is None else _finite_float(b, "b")
        if bias == 0.0:
            return spark_step_scalar(N, P)
        return _spark_scalar_with_bias(N, P, bias)
    if isinstance(N, (list, tuple, np.ndarray)) \
            and isinstance(P, (list, tuple, np.ndarray)):
        if b is None or isinstance(b, (list, tuple, np.ndarray)):
            return spark_step_vector(N, P, b)
    raise ValueError(
        "spark_step needs scalar (N, P, b) numbers or (N, P, b) sequences"
    )


def _spark_scalar_with_bias(n: float, p: float, b: float) -> float:
    """Scalar step with an explicit bias: ``sin(p*n + b)``.

    The vector form with a 1D bias, reduced to one coordinate; same
    bound guard as ``spark_step_scalar`` (math doc section 10.5: the
    bias form stays in [-1, 1] for any bias).
    """
    n = _finite_float(n, "n")
    p = _finite_float(p, "p")
    b = _finite_float(b, "b")
    result = math.sin(p * n + b)
    if abs(result) > 1.0 + BOUND_TOL:
        raise ValueError(f"spark scalar step violates the bound: {result!r}")
    return result


def build_coupling_operator(d: int, rho: float, seed: int = OPERATOR_SEED):
    """Symmetric coupling operator with spectral radius exactly ``rho``.

    Math doc section 11.1 (sweep construction) and section 11.5: the
    leading eigenvector is ``v_i`` proportional to ``2^-i`` (normalized,
    genuinely in l^2), with eigenvalue ``rho``; the remaining eigenvalues
    are uniform in [-0.5, 0.5] from a fixed-seed generator, so the
    construction is deterministic. Returns ``(P, v)`` as numpy arrays.
    Requires ``d >= 2`` and ``rho >= 0.5`` (the rest spectrum lives in
    [-0.5, 0.5], so a smaller rho would not be the spectral radius).
    The measured spectral radius must equal ``rho`` within 1e-6 or the
    construction raises. Same algorithm as ``world/spark_sensor.py``,
    so the same inputs give the same matrix.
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


def leading_direction(d: int = DIM_54) -> list[float]:
    """The leading decay direction: ``v_i`` proportional to ``2^-i``.

    Math doc section 11.1 (kind ``decay``): unit norm, genuinely in
    l^2, with ``||v||_4^4 = 0.6``. Same construction as the live bridge
    (``scripts/zeref_spark_live_bridge.py`` leading_direction). Returned
    as a plain list of floats.
    """
    d = int(d)
    if d < 1:
        raise ValueError(f"leading direction needs d >= 1, got {d}")
    raw = [2.0 ** (-i) for i in range(d)]
    nrm = math.sqrt(sum(x * x for x in raw))
    return [x / nrm for x in raw]


def rho_estimate(amplitude: float) -> float:
    """Gain whose fixed point equals a branch amplitude: ``asin(a) / a``.

    Math doc section 12.1 (bridge derivation): the branch value is the
    signed amplitude along the leading decay direction, and the rho
    estimate is the gain whose fixed point equals that amplitude,
    ``asin(clamp(a, -1, 1)) / a``, 1.0 when ``a`` is 0. At the rho = 1
    boundary crawl this sits just above 1 and tends to 1 as the
    amplitude decays. One snapshot reading, not a measurement of an
    operator.
    """
    a = _finite_float(amplitude, "amplitude")
    if a == 0.0:
        return 1.0
    clamped = min(1.0, max(-1.0, a))
    return math.asin(clamped) / a


def stability_regime(gain: float, v4_norm: float | None = None) -> dict:
    """Proven stability regime of the Spark map at a gain.

    Math doc section 10.3 (scalar proof) and section 11.4 (operator
    branch law). Returns ``{"gain", "regime", "branch_estimate",
    "note"}``. Regimes: ``abs(gain) < 1`` is ``"contraction"`` (global
    contraction to 0, unique fixed point 0); ``gain == 1.0`` is
    ``"boundary"`` (only zero fixed point, ``F'(0) = 1``, slow cubic
    crawl); ``gain > 1`` is ``"bifurcation"`` (nonzero branches, near
    threshold ``+/-sqrt(6(gain-1)/gain^3)``). If ``v4_norm`` is given
    (``||v||_4^4``, 0.6 for the decay leading vector), the branch
    amplitude uses the section 11.4 law ``a*^2 = 6(rho-1) /
    (rho^3 * ||v||_4^4)`` instead. Non-finite gain and ``gain <= -1``
    raise ValueError: that domain is unproven, and this module states
    only what is proven. No claim beyond the proven regimes.
    """
    g = _finite_float(gain, "gain")
    if g <= -1.0:
        raise ValueError(
            f"stability regime unproven for gain <= -1, got {gain!r}"
        )
    v4 = None
    if v4_norm is not None:
        v4 = _finite_float(v4_norm, "v4_norm")
        if v4 <= 0.0:
            raise ValueError(f"v4_norm must be positive, got {v4_norm!r}")
    if abs(g) < 1.0:
        return {
            "gain": g,
            "regime": "contraction",
            "branch_estimate": 0.0,
            "note": "Global contraction to 0: |F'| <= |gain| < 1, unique "
                    "fixed point 0 (math doc section 10.3).",
        }
    if g == 1.0:
        return {
            "gain": g,
            "regime": "boundary",
            "branch_estimate": 0.0,
            "note": "Only zero fixed point; F'(0) = 1, slow cubic crawl "
                    "(math doc section 10.3).",
        }
    # g > 1: bifurcation.
    if v4 is None:
        branch = math.sqrt(6.0 * (g - 1.0) / g ** 3)
        law = "near-threshold law +/-sqrt(6(gain-1)/gain^3) (math doc " \
              "section 10.3)"
    else:
        branch = math.sqrt(6.0 * (g - 1.0) / (g ** 3 * v4))
        law = "section 11.4 law a*^2 = 6(rho-1)/(rho^3 * ||v||_4^4)"
    if 1.0 < g < 2.0:
        stability = "locally attracting while 1 < gain < 2 (derivative " \
                    "3-2*gain inside (-1, 1))"
    else:
        stability = "at gain >= 2 the near-threshold derivative 3-2*gain " \
                    "leaves (-1, 1), so local attraction is not " \
                    "established by that test"
    return {
        "gain": g,
        "regime": "bifurcation",
        "branch_estimate": branch,
        "note": "Nonzero branches, " + law + ", a near-threshold "
                "approximation, tight just above 1, degrading further "
                "out; " + stability + ".",
    }


# ---------------------------------------------------------------- Spark rate

def clamp_amplitude(amplitude) -> float:
    """Clamp a branch amplitude to [0, 1]. Non-numbers are 0.

    Exactly ``beastbox/spark_hebb.py`` clamp_amplitude (PR #1090
    branch): the absolute value, clamped to [0, 1]; non-finite or
    non-number inputs are 0.
    """
    try:
        value = abs(float(amplitude))
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(value):
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def spark_rate_factor(amplitude=None) -> float:
    """The Hebbian rate factor for a live Spark branch amplitude.

    Exactly ``beastbox/spark_hebb.py`` spark_rate_factor (PR #1090
    branch): ``f = 1 + clamp(|amplitude|, 0, 1)``, so ``f`` is in
    [1, 2]. No live feed (None) means ``f`` is exactly 1: the plain
    lived-hebb-v1 rule. A non-number amplitude also means 1, never
    invented learning.
    """
    if amplitude is None:
        return SPARK_RATE_MIN
    return SPARK_RATE_MIN + clamp_amplitude(amplitude)


def clamp_factor(factor) -> float:
    """Clamp a caller-supplied rate factor to [1, 2]. Non-numbers are 1.

    Exactly ``beastbox/spark_hebb.py`` clamp_factor (PR #1090 branch).
    """
    try:
        value = float(factor)
    except (TypeError, ValueError, OverflowError):
        return SPARK_RATE_MIN
    if not math.isfinite(value):
        return SPARK_RATE_MIN
    if value < SPARK_RATE_MIN:
        return SPARK_RATE_MIN
    if value > SPARK_RATE_MAX:
        return SPARK_RATE_MAX
    return value


# ---------------------------------------------------------------- Hebbian

def hebbian_update(W, pre, post, dt: float, spark_factor: float = 1.0):
    """One lived-hebb-v1 weight step, with an optional Spark rate factor.

    Continuity proofs section 1.5 (rule ``lived-hebb-v1``) and
    ``beastbox/spark_hebb.py`` (rate modulation, PR #1090 branch)::

        W <- clip(W + dt_eff * (0.5*pre*post - 0.5*W), 0, 1)
        dt_eff = clip_dt(dt) * f

    The ``0.5*pre*post`` term is Hebb's rule (units that fire together
    strengthen); ``-0.5*W`` is forgetting; the clip keeps every weight
    in [0, 1]. At equilibrium under constant pre and post activity,
    ``W = pre*post``: the rate factor changes how fast learning moves,
    never what it converges to. General rectangular ``W`` (list of
    lists); ``pre`` length is the row count, ``post`` length the column
    count; ``dt`` clipped to [0, DT_MAX]; ``spark_factor`` clamped to
    [1, 2]. Shapes and finiteness are validated, else ValueError.
    Returns a NEW matrix, never mutating the input.
    """
    if isinstance(W, (str, bytes)) or not hasattr(W, "__iter__"):
        raise ValueError("W must be a list of lists")
    rows = []
    for row in W:
        if isinstance(row, (str, bytes)) or not hasattr(row, "__iter__"):
            raise ValueError("W must be a list of lists")
        rows.append(_finite_float_list(row, "W"))
    if not rows:
        raise ValueError("W must have at least one row")
    ncols = len(rows[0])
    if ncols == 0:
        raise ValueError("W rows must have at least one column")
    for row in rows:
        if len(row) != ncols:
            raise ValueError("W must be rectangular")
    pre = _finite_float_list(pre, "pre")
    post = _finite_float_list(post, "post")
    if len(pre) != len(rows):
        raise ValueError(
            f"pre length {len(pre)} must equal W row count {len(rows)}"
        )
    if len(post) != ncols:
        raise ValueError(
            f"post length {len(post)} must equal W column count {ncols}"
        )
    dt_eff = clip_dt(dt) * clamp_factor(spark_factor)
    out = []
    for i, row in enumerate(rows):
        new_row = []
        for j, current in enumerate(row):
            nxt = current + dt_eff * (
                0.5 * pre[i] * post[j] - 0.5 * current
            )
            if nxt < 0.0:
                nxt = 0.0
            elif nxt > 1.0:
                nxt = 1.0
            new_row.append(nxt)
        out.append(new_row)
    return out


# ---------------------------------------------------------------- hash chain

def chain_append(ledger: list, payload: dict) -> dict:
    """Append one hash-chained entry. Returns the entry (ledger mutated).

    Exactly the appetite-loop construction (continuity proofs section
    1.4; ``scripts/zeref_appetite_loop.py`` chain_append, identical in
    the injector and the onyxx layer): ``seq`` is the ledger length at
    append, ``prev`` is the previous entry hash or ``"genesis"``, and
    ``hash`` is ``sha256(canonical_json({"seq", "prev", "payload"}))``.
    """
    if not isinstance(ledger, list):
        raise ValueError("ledger must be a list")
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    seq = len(ledger)
    prev = ledger[-1]["hash"] if ledger else "genesis"
    entry = {"seq": seq, "prev": prev, "payload": payload}
    entry["hash"] = sha256_obj({"seq": seq, "prev": prev, "payload": payload})
    ledger.append(entry)
    return entry


def verify_chain(ledger: list) -> tuple[bool, int | None]:
    """Recompute every entry hash and prev link. Returns (ok, bad_index).

    Exactly the appetite-loop construction: ``seq`` must equal the
    running index, ``prev`` must equal the running head, and each
    ``hash`` must recompute from ``{"seq", "prev", "payload"}``. A
    malformed entry fails at its index. The head is a deterministic
    function of the full ordered payload list (continuity proofs
    section 1.4): change any payload, order, or link, and verification
    fails.
    """
    prev = "genesis"
    for i, entry in enumerate(ledger):
        if not isinstance(entry, dict):
            return False, i
        if entry.get("seq") != i or entry.get("prev") != prev:
            return False, i
        want = sha256_obj({"seq": entry["seq"], "prev": entry["prev"],
                           "payload": entry["payload"]})
        if entry.get("hash") != want:
            return False, i
        prev = entry["hash"]
    return True, None


def chain_head(ledger: list) -> str | None:
    """The last entry hash, or None for an empty ledger."""
    if not ledger:
        return None
    return ledger[-1]["hash"]


# ---------------------------------------------------------------- blending

def blend_condition54(condition54, n_next, mix: float = SPARK_MIX) -> list:
    """Blend one Spark step into condition54 at ``mix``, re-clamped.

    Exactly ``scripts/zeref_spark_injector.py`` blend_condition54:
    ``blended[i] = clamp(condition54[i] + mix * n_next[i])``. Both
    inputs must be 54 finite numbers; ``n_next`` must already satisfy
    the bound ``|n| <= 1 + BOUND_TOL`` or ValueError. The bridge values
    stay dominant; the Spark contribution is bounded by ``mix``.
    """
    c54 = _finite_float_list(condition54, "condition54")
    nxt = _finite_float_list(n_next, "n_next")
    mix = _finite_float(mix, "mix")
    if len(c54) != DIM_54 or len(nxt) != DIM_54:
        raise ValueError("blend needs 54-entry condition54 and n_next")
    if max(abs(x) for x in nxt) > 1.0 + BOUND_TOL:
        raise ValueError("Spark step violates the bound")
    return [min(1.0, max(-1.0, c + mix * n)) for c, n in zip(c54, nxt)]


# ---------------------------------------------------------------- diagnostic

def sine_product_diagnostic(phi: float, n: float, p: float,
                            tolerance: float = 1e-10) -> dict:
    """OBSERVATIONAL diagnostic: ``R = sin(phi) - n*p``.

    Math doc section 1.3. This is a measurement, never a core claim:
    it observes a phase-derived quantity and compares it with ``n*p``;
    it does not implement, iterate, or validate the recurrence. ``R``
    is the residual; ``status`` is ABOVE if ``R > tolerance``, BELOW if
    ``R < -tolerance``, else BOUNDARY; ``condition_met`` is the exact
    strict comparison ``R > 0`` (the tolerance classifies proximity to
    the boundary, it never redefines the inequality). Finite inputs or
    ValueError.
    """
    phi = _finite_float(phi, "phi")
    n = _finite_float(n, "n")
    p = _finite_float(p, "p")
    tolerance = _finite_float(tolerance, "tolerance")
    if tolerance < 0.0:
        raise ValueError("tolerance must be nonnegative")
    residual = math.sin(phi) - n * p
    if residual > tolerance:
        status = "ABOVE"
    elif residual < -tolerance:
        status = "BELOW"
    else:
        status = "BOUNDARY"
    return {
        "residual": residual,
        "status": status,
        "condition_met": residual > 0.0,
    }


# ---------------------------------------------------------------- backend

class MathBackend:
    """One backend holding the Spark state, the weights, and the ledger.

    The Spark vector ``N`` (zeros at rest), the scalar ``scalar`` (0.0),
    the step count, a per-gain operator cache, the 12x12 lived weights
    (zeros unless given), and the hash-chained ledger. Every step runs
    through the proven functions above; nothing here adds a hypothesis.
    """

    def __init__(self, dim: int = DIM_54, weights=None, ledger=None):
        dim = int(dim)
        if dim < 2:
            raise ValueError(f"MathBackend needs dim >= 2, got {dim}")
        self.dim = dim
        self.N = np.zeros(dim, dtype=np.float64)
        self.scalar = 0.0
        self.steps = 0
        self._op_cache: dict = {}
        if weights is None:
            self.weights = [[0.0] * DIM_12 for _ in range(DIM_12)]
        else:
            rows = []
            for row in weights:
                rows.append(_finite_float_list(row, "weights"))
            if len(rows) != DIM_12 or any(len(r) != DIM_12 for r in rows):
                raise ValueError("weights must be 12x12")
            self.weights = rows
        if ledger is None:
            self.ledger: list = []
        else:
            if not isinstance(ledger, list):
                raise ValueError("ledger must be a list")
            self.ledger = list(ledger)

    def _operator(self, gain: float):
        """Coupling operator and leading vector for a gain (cached)."""
        key = round(float(gain), 9)
        if key not in self._op_cache:
            self._op_cache[key] = build_coupling_operator(self.dim, gain)
        return self._op_cache[key]

    def step_spark(self, condition54, gain: float = 1.0):
        """Advance the Spark map one step from a condition54.

        Math doc section 10.5 and section 11: the operator ``P`` for
        the gain (cached per gain), the bias is ``SPARK_DRIVE_WEIGHT *
        condition54`` (0.25), and ``N_next = sin(P @ N + bias)``. The
        scalar advances as ``sin(gain * scalar)`` (section 2). The
        invariant check inside ``spark_step_vector`` is the bound
        guard. Returns ``(N_next list, info)`` where info carries the
        gain, the branch value ``N_next . v``, the rho estimate, and
        ``spark_max_abs``.
        """
        c54 = _finite_float_list(condition54, "condition54")
        if len(c54) != self.dim:
            raise ValueError(
                f"condition54 must have {self.dim} entries, got {len(c54)}"
            )
        gain = _finite_float(gain, "gain")
        P, v = self._operator(gain)
        bias = SPARK_DRIVE_WEIGHT * np.asarray(c54, dtype=np.float64)
        n_next = spark_step_vector(self.N, P, bias)
        self.scalar = spark_step_scalar(self.scalar, gain)
        self.N = n_next
        self.steps += 1
        branch_value = float(np.dot(n_next, v))
        info = {
            "gain": gain,
            "branch_value": branch_value,
            "rho_estimate": rho_estimate(branch_value),
            "spark_max_abs": float(np.max(np.abs(n_next))),
        }
        return [float(x) for x in n_next], info

    def cycle(self, condition54, gain: float, pre, post, dt: float = 0.05,
              payload: dict | None = None) -> dict:
        """One unified cycle: Spark step, Hebbian step, chain append.

        In order: one Spark step via ``step_spark``; one
        ``hebbian_update`` with ``spark_factor =
        spark_rate_factor(branch_value)``; one ``chain_append`` of a
        payload carrying ``step``, ``gain``, ``branch_value``,
        ``rho_estimate``, ``spark_factor``, ``dt_eff``, and
        ``weight_delta_norm``, merged with the caller ``payload`` when
        given (the computed fields win over caller keys). The chain is
        verified after the append and the cycle raises if it fails.
        ``pre``/``post`` are the required 12-length activations; the
        caller owns them. Returns a receipt dict with ``seq``, ``step``,
        ``gain``, ``branch_value``, ``rho_estimate``, ``spark_factor``,
        ``dt_eff``, ``weight_delta_norm``, ``chain_head``, ``chain_seq``,
        and ``chain_verified`` True. No timestamps anywhere in receipts.
        """
        pre = _finite_float_list(pre, "pre")
        post = _finite_float_list(post, "post")
        if len(pre) != DIM_12 or len(post) != DIM_12:
            raise ValueError("cycle needs 12-length pre and post")
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("payload must be a dict")
        _n_next, info = self.step_spark(condition54, gain)
        spark_factor = spark_rate_factor(info["branch_value"])
        dt_eff = clip_dt(dt) * spark_factor
        old_weights = self.weights
        new_weights = hebbian_update(old_weights, pre, post, dt,
                                     spark_factor=spark_factor)
        delta_norm = math.sqrt(sum(
            (a - b) * (a - b)
            for row_a, row_b in zip(new_weights, old_weights)
            for a, b in zip(row_a, row_b)
        ))
        self.weights = new_weights
        step_no = self.steps
        entry_payload = {
            "step": step_no,
            "gain": info["gain"],
            "branch_value": info["branch_value"],
            "rho_estimate": info["rho_estimate"],
            "spark_factor": spark_factor,
            "dt_eff": dt_eff,
            "weight_delta_norm": delta_norm,
        }
        if payload:
            entry_payload = {**payload, **entry_payload}
        entry = chain_append(self.ledger, entry_payload)
        ok, bad = verify_chain(self.ledger)
        if not ok:
            raise ValueError(f"chain failed to verify at entry {bad}")
        return {
            "seq": entry["seq"],
            "step": step_no,
            "gain": info["gain"],
            "branch_value": info["branch_value"],
            "rho_estimate": info["rho_estimate"],
            "spark_factor": spark_factor,
            "dt_eff": dt_eff,
            "weight_delta_norm": delta_norm,
            "chain_head": entry["hash"],
            "chain_seq": entry["seq"],
            "chain_verified": True,
        }

    def verify(self):
        """Verify this backend's ledger. Returns (ok, bad_index)."""
        return verify_chain(self.ledger)

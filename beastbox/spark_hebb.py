"""Spark rate modulation for the lived Hebbian weights.

The live Spark already reaches Zeref's mouth through condition54 (the
bridge and the injector blend it in at mix 0.25). It did not touch her
weights. This module is the connection: the live Spark branch amplitude
scales the Hebbian learning rate, so when the Spark runs strong she
learns faster and when it is quiet she learns slower.

The modulation is a positive scalar applied to the WHOLE update term
only, never to part of it:

    W <- clip(W + dt_eff * (0.5 * pre * post - 0.5 * W), 0, 1)
    dt_eff = clip_dt(dt) * f(amplitude)

The equilibrium is unchanged: the fixed point solves
0.5 * pre * post - 0.5 * W = 0, so W = pre * post, whatever positive
f is. The Spark changes how fast she learns, never what she learns,
and the [0, 1] clip stays, so the weights can never run away.

The bound on f: f is in [1, 2]. The amplitude is clamped to [0, 1]
first (the bridge amplitude is a dot product of a bounded state with a
unit direction, but it is clamped here anyway so no feed can push f
past the bound). f is never below 1, so the Spark can only speed
learning, never stall it below the base rule; f is at most 2, so the
effective step is at most 2 * DT_MAX = 0.1, still small against the
decay term and the clip. With no live feed the amplitude is None and
f is exactly 1, which is the plain lived-hebb-v1 rule, byte for byte.

This module touches only the lived weights. The pinned weights move
only at gated promotions; nothing here reads or writes them, the pin,
or the promotion gate. The oscillator physics is untouched: this
module only reads the amplitude the bridge already computed.
"""
from __future__ import annotations

import math

# The Spark rate factor f lives in [SPARK_RATE_MIN, SPARK_RATE_MAX].
SPARK_RATE_MIN = 1.0
SPARK_RATE_MAX = 2.0

# The branch amplitude is clamped to [0, 1] before it maps to f.
AMPLITUDE_CLAMP = 1.0


def clamp_amplitude(amplitude) -> float:
    """Clamp a branch amplitude to [0, 1]. Non-numbers are 0."""
    try:
        value = abs(float(amplitude))
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(value):
        return 0.0
    if value > AMPLITUDE_CLAMP:
        return AMPLITUDE_CLAMP
    return value


def spark_rate_factor(amplitude=None) -> float:
    """The Hebbian rate factor for a live Spark branch amplitude.

    f = 1 + clamp(|amplitude|, 0, 1), so f is in [1, 2]. No live feed
    (None) means f is exactly 1: the plain lived-hebb-v1 rule. A
    non-number amplitude also means 1, never invented learning.
    """
    if amplitude is None:
        return SPARK_RATE_MIN
    return SPARK_RATE_MIN + clamp_amplitude(amplitude)


def clamp_factor(factor) -> float:
    """Clamp a caller-supplied rate factor to [1, 2]. Non-numbers are 1."""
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

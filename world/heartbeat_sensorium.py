"""Deterministic five-channel sensorium driven by Zeref's heartbeat clock.

These are simulated environmental signals, not readings from a user's
camera, microphone, or physical sensors. A 24-tick phase clock drives five
bounded harmonic channels. Explicit node baselines are preserved.
"""
from __future__ import annotations

import math

SCHEMA = "zeref-heartbeat-sensorium/v1"
PERIOD_TICKS = 24
CHANNELS = (
    "light_flux",
    "acoustic_energy",
    "flow_rate",
    "thermal_gradient",
    "magnetic_drift",
)
AMPLITUDES = {
    "light_flux": 0.10,
    "acoustic_energy": 0.08,
    "flow_rate": 0.06,
    "thermal_gradient": 0.04,
    "magnetic_drift": 0.03,
}


def heartbeat_fields(tick: int, baseline: dict | None = None) -> dict[str, float]:
    """Return five deterministic [0, 1] fields from the heartbeat phase.

    Light and acoustic retain their established zero-baseline clock waves.
    The three additional channels use a neutral 0.5 baseline so flow,
    thermal, and magnetic differentials remain observable without a device.
    """
    if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
        raise ValueError("heartbeat tick must be a nonnegative integer")
    base = baseline or {}
    phase = 2.0 * math.pi * tick / PERIOD_TICKS
    waves = {
        "light_flux": math.sin(phase),
        "acoustic_energy": math.cos(phase),
        "flow_rate": math.sin(2.0 * phase + math.pi / 4.0),
        "thermal_gradient": math.sin(0.5 * phase - math.pi / 3.0),
        "magnetic_drift": math.cos(3.0 * phase + math.pi / 6.0),
    }
    out = {}
    for channel in CHANNELS:
        default = 0.0 if channel in ("light_flux", "acoustic_energy") else 0.5
        center = float(base.get(channel, default))
        if not math.isfinite(center):
            raise ValueError("sensor baseline values must be finite")
        value = center + AMPLITUDES[channel] * waves[channel]
        out[channel] = min(1.0, max(0.0, value))
    return out


def heartbeat_receipt(tick: int, simulated_channels=None) -> dict:
    """Describe the deterministic simulation without claiming device input."""
    channels = list(CHANNELS if simulated_channels is None else simulated_channels)
    if any(channel not in CHANNELS for channel in channels):
        raise ValueError("unknown heartbeat sensor channel")
    values = heartbeat_fields(tick)
    return {
        "schema": SCHEMA,
        "mode": "simulated-heartbeat",
        "source": "zeref-heart-seed-v15",
        "tick": tick,
        "period_ticks": PERIOD_TICKS,
        "channels": channels,
        "values": {channel: values[channel] for channel in channels},
        "device_measurements": False,
        "formula": "bounded deterministic harmonic oscillators from heartbeat phase",
    }

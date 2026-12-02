"""HER54 v6.78 coupled oscillator for Zeref.

This is a computational state engine, not a biological or consciousness claim.
The coupled dynamics are integrated with RK4. External drives are tanh bounded.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

G_HER = 6.78
PHI = (1.0 + math.sqrt(5.0)) / 2.0
N = 8
DT = 0.01
STEP_SCALE = 1.0
NOISE_SIGMA = 0.003
KERNEL_SIGMA = 0.5


def _weights(dim: int) -> np.ndarray:
    weights = PHI ** (-np.arange(dim, dtype=np.float64) / 8.0)
    return weights / weights.sum()


def _frequencies(dim: int, offset: float = 0.0) -> np.ndarray:
    return 1.0 + np.log(PHI ** np.arange(dim, dtype=np.float64)) + offset


def _omega(x: np.ndarray, weights: np.ndarray) -> np.ndarray:
    delta = x[:, None, :] - x[None, :, :]
    dist_sq = np.sum(weights[None, None, :] * delta * delta, axis=-1)
    affinity = np.exp(-dist_sq / (2.0 * KERNEL_SIGMA**2))
    np.fill_diagonal(affinity, 0.0)
    return affinity


@dataclass(frozen=True)
class HER54Snapshot:
    time: float
    x12: np.ndarray
    x42: np.ndarray
    condition54: np.ndarray
    polarity: np.ndarray
    energy_measured: float
    energy_deterministic: float
    breathing: float
    entropy54: float
    polarity_entropy8: float


class HER54Engine:
    """Eight entities coupled across 12D core and 42D expansion states."""

    def __init__(
        self,
        seed: int = 7,
        dt: float = DT,
        step_scale: float = STEP_SCALE,
        noise_sigma: float = NOISE_SIGMA,
    ):
        if dt <= 0.0 or step_scale <= 0.0 or noise_sigma < 0.0:
            raise ValueError("dt and step_scale must be positive; noise_sigma nonnegative")
        self.dt = float(dt)
        self.step_scale = float(step_scale)
        self.noise_sigma = float(noise_sigma)
        self.rng = np.random.default_rng(seed)
        self.w12 = _weights(12)
        self.w42 = _weights(42)
        self.f12 = _frequencies(12)
        self.f42 = _frequencies(42, 2.0)
        self.entity_frequencies = np.array([0.7, 0.9, 1.1, 1.3, 1.5, 1.7, 1.9, 2.1], dtype=np.float64)
        self.entity_phases = np.linspace(0.0, 2.0 * math.pi, N, endpoint=False)
        self.drive_amp = 1.2
        self.k_energy = 0.05
        self.e_target = None
        self.x12 = self.rng.normal(0.0, 0.25, (N, 12)).astype(np.float64)
        self.x42 = self.rng.normal(0.0, 0.25, (N, 42)).astype(np.float64)
        self.time = 0.0
        self.steps = 0
        self._polarity_history = []
        self._sense_baseline = np.zeros(5, dtype=np.float64)
        self._active_feed_flags = {name: False for name in ("sight", "hearing", "flow", "thermal", "magnetic")}

    @staticmethod
    def _bounded_drive(drive, shape):
        if drive is None:
            return None
        drive = np.asarray(drive, dtype=np.float64)
        if drive.shape != shape:
            raise ValueError(f"external drive shape must be {shape}, got {drive.shape}")
        if not np.isfinite(drive).all():
            raise ValueError("external drive must contain only finite values")
        return np.tanh(drive)

    def _derivatives(self, x12, x42, t, ext12, ext42):
        affinity12 = _omega(x12, self.w12)
        affinity42 = _omega(x42, self.w42)
        drive = (
            self.drive_amp
            * np.sin(self.entity_frequencies * t + self.entity_phases)
        )[:, None]
        coupled12 = 0.35 * (
            affinity12
            @ np.sin(2.0 * math.pi * self.f12[None, :] * t + x12 + drive)
        )
        coupled42 = 0.35 * (
            affinity42
            @ np.sin(2.0 * math.pi * self.f42[None, :] * t + x42 + drive)
        )
        entity_sign = np.array(
            [1.0, 1.0, 1.0, 1.0, -1.0, -1.0, -1.0, -1.0],
            dtype=np.float64,
        )[:, None]
        directive12 = entity_sign * 0.4 * np.sin(
            G_HER * np.sin(float(np.mean(x42)))
        )
        directive42 = entity_sign * 0.5 * np.sin(
            G_HER * np.sin(float(np.mean(x12)))
        )
        direct_drive = (
            0.26 * np.sin(self.entity_frequencies * t + self.entity_phases)
        )[:, None]
        phase12 = 2.0 * math.pi * 0.5 * t + self.f12[None, :]
        phase42 = 2.0 * math.pi * 0.8 * t + self.f42[None, :]
        dx12 = (
            -0.08 * x12
            + coupled12
            + directive12
            + direct_drive
            + 0.3 * np.sin(phase12)
        )
        dx42 = (
            -0.10 * x42
            + coupled42
            + directive42
            + direct_drive
            + 0.3 * np.sin(phase42)
        )
        if ext12 is not None:
            dx12 += ext12
        if ext42 is not None:
            dx42 += ext42
        e_current = float(np.mean(x12 ** 2) + np.mean(x42 ** 2))
        excess = (
            max(0.0, e_current - self.e_target)
            if self.e_target is not None
            else 0.0
        )
        dx12 = dx12 - self.k_energy * excess * x12
        dx42 = dx42 - self.k_energy * excess * x42
        return dx12, dx42

    def burn_in(self, steps: int = 2000, target_lock_step: int = 100):
        self._sense_baseline.fill(0.0)
        if steps < target_lock_step or target_lock_step < 1:
            raise ValueError("burn-in steps must include a positive target lock step")
        snapshots = []
        for idx in range(1, steps + 1):
            snapshot = self.step()
            snapshots.append(snapshot)
            if idx == target_lock_step:
                self.e_target = self._energy_metric(self.x12, self.x42)
        return snapshots

    def step(self, ext_drive12=None, ext_drive42=None, sensor_input=None) -> HER54Snapshot:
        """Advance one RK4 step with optional bounded named sensory feeds.

        sensor_input is a channel-to-payload mapping from the sensorium bridge.
        Existing ext_drive12 and ext_drive42 callers remain supported.
        """
        if sensor_input is not None:
            if ext_drive12 is not None or ext_drive42 is not None:
                raise ValueError("provide sensor_input or explicit external drives, not both")
            from world.sensorium_bridge import sensor_payloads_to_her54_drives, HER54_CHANNEL_TO_ENTITY
            ext_drive12, ext_drive42, active_flags = sensor_payloads_to_her54_drives(sensor_input)
            channel_order = ("sight", "hearing", "flow", "thermal", "magnetic")
            if ext_drive12 is not None:
                for channel_index, channel in enumerate(channel_order):
                    payload = sensor_input.get(channel)
                    if not active_flags[channel] or payload is None:
                        self._sense_baseline[channel_index] *= 0.95
                        continue
                    values = payload.get("values") or {}
                    raw_values = np.asarray(list(values.values()), dtype=np.float64).reshape(-1)
                    if raw_values.size == 0:
                        self._sense_baseline[channel_index] *= 0.95
                        continue
                    raw = float(raw_values[0])
                    baseline = self._sense_baseline[channel_index]
                    phasic = raw - baseline
                    self._sense_baseline[channel_index] += 0.05 * phasic
                    transduced = 0.18 * np.tanh(phasic) + 0.04 * np.tanh(raw)
                    entity = HER54_CHANNEL_TO_ENTITY[channel]
                    ext_drive12[entity] = np.resize(transduced, 12)
                    ext_drive42[entity] = np.resize(transduced, 42)
            else:
                self._sense_baseline *= 0.95
            self._active_feed_flags = active_flags
        else:
            self._sense_baseline *= 0.95
            self._active_feed_flags = {name: False for name in self._active_feed_flags}
        drive12 = self._bounded_drive(ext_drive12, (N, 12))
        drive42 = self._bounded_drive(ext_drive42, (N, 42))
        h = self.dt * self.step_scale
        t = self.time
        k1_12, k1_42 = self._derivatives(self.x12, self.x42, t, drive12, drive42)
        k2_12, k2_42 = self._derivatives(
            self.x12 + 0.5 * h * k1_12, self.x42 + 0.5 * h * k1_42,
            t + 0.5 * h, drive12, drive42
        )
        k3_12, k3_42 = self._derivatives(
            self.x12 + 0.5 * h * k2_12, self.x42 + 0.5 * h * k2_42,
            t + 0.5 * h, drive12, drive42
        )
        k4_12, k4_42 = self._derivatives(
            self.x12 + h * k3_12, self.x42 + h * k3_42,
            t + h, drive12, drive42
        )
        self.x12 += (h / 6.0) * (k1_12 + 2.0 * k2_12 + 2.0 * k3_12 + k4_12)
        self.x42 += (h / 6.0) * (k1_42 + 2.0 * k2_42 + 2.0 * k3_42 + k4_42)
        energy_deterministic = self._energy_metric(self.x12, self.x42)
        if self.noise_sigma:
            self.x12 += self.rng.normal(0.0, self.noise_sigma, self.x12.shape)
            self.x42 += self.rng.normal(0.0, self.noise_sigma, self.x42.shape)
        self.time += h
        self.steps += 1
        result = self.snapshot(energy_deterministic=energy_deterministic)
        self._polarity_history.append(result.polarity.copy())
        if len(self._polarity_history) > 500:
            del self._polarity_history[:-500]
        return result

    def get_polarity(self) -> np.ndarray:
        """Return per-entity polarity centered on each trailing 500-step mean."""
        current = self.snapshot().polarity
        if not self._polarity_history:
            return np.zeros((N,), dtype=np.float64)
        history = np.asarray(self._polarity_history[-500:], dtype=np.float64)
        return current - history.mean(axis=0)

    def phase_observable(self, omega0: float) -> float:
        """Return the observational HER54 phase using deterministic dynamics.

        omega0 is a fixed, experiment-declared reference angular frequency.
        This method does not advance the oscillator or consume RNG state.
        """
        from world.her54_phase_inequality import her54_phase

        dx12, dx42 = self._derivatives(
            self.x12, self.x42, self.time, None, None
        )
        return her54_phase(
            self.x12, self.x42, dx12, dx42,
            self.w12, self.w42, omega0=omega0,
        )

    def sine_product_diagnostic(
        self, n: float, p: float, omega0: float
    ) -> dict:
        """Evaluate sin(phi_HER54) > n*p without changing engine state."""
        from world.her54_phase_inequality import evaluate_sine_product

        phase = self.phase_observable(omega0=omega0)
        result = evaluate_sine_product(phase, n, p)
        result.update({"time": self.time, "steps": self.steps})
        return result

    def get_state(self) -> dict:
        """Return oscillator state and existing telemetry names."""
        snap = self.snapshot()
        return {
            "condition54": snap.condition54.copy(),
            "x12": snap.x12.copy(),
            "x42": snap.x42.copy(),
            "entity_polarity": snap.polarity.copy(),
            "centered_polarity": self.get_polarity(),
            "energy": snap.energy_measured,
            "energy_deterministic": snap.energy_deterministic,
            "condition": float(np.max(np.abs(snap.condition54))),
            "breathing": snap.breathing,
            "entropy": snap.entropy54,
            "polarity_entropy8": snap.polarity_entropy8,
            "time": snap.time,
            "steps": self.steps,
            "active_feeds": dict(self._active_feed_flags),
        }

    @staticmethod
    def _energy_metric(x12, x42):
        return float(0.5 * (np.mean(x12**2) + np.mean(x42**2)))

    def snapshot(self, energy_deterministic=None) -> HER54Snapshot:
        projection12 = np.sum(self.x12 * self.w12[None, :], axis=-1)
        projection42 = np.sum(self.x42 * self.w42[None, :], axis=-1)
        polarity = 0.4 * projection12 + 0.6 * projection42
        condition54 = np.concatenate((self.x12.mean(axis=0), self.x42.mean(axis=0)))
        energy_measured = self._energy_metric(self.x12, self.x42)
        if energy_deterministic is None:
            energy_deterministic = energy_measured
        breathing = float(
            np.mean(np.abs(self.x12.mean(axis=0)))
            + np.mean(np.abs(self.x42.mean(axis=0)))
        )
        state_mass = np.abs(condition54)
        state_mass /= state_mass.sum() + 1e-12
        entropy54 = float(-np.sum(state_mass * np.log(state_mass + 1e-12)))
        pole_mass = np.abs(polarity)
        pole_mass /= pole_mass.sum() + 1e-12
        polarity_entropy8 = float(-np.sum(pole_mass * np.log(pole_mass + 1e-12)))
        return HER54Snapshot(
            time=self.time,
            x12=self.x12.copy(),
            x42=self.x42.copy(),
            condition54=condition54,
            polarity=polarity,
            energy_measured=energy_measured,
            energy_deterministic=float(energy_deterministic),
            breathing=breathing,
            entropy54=entropy54,
            polarity_entropy8=polarity_entropy8,
        )

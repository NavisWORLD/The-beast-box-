"""HER54 v6.78 coupled oscillator for Zeref.

This is a computational state engine, not a biological or consciousness claim.
The coupled dynamics are integrated with RK4. External drives are tanh bounded,
and the state itself is tanh bounded after every step, so every x12, x42 and
condition54 coordinate stays in (-1, 1) by construction. Receipts keep their
shape and fields; only the previously unbounded tail (observed max abs 1.438)
is folded back inside the unit bound.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

G_HER = 6.78
PHI = (1.0 + math.sqrt(5.0)) / 2.0
N = 8
DT = 0.01
STEP_SCALE = 1.0
NOISE_SIGMA = 0.003
KERNEL_SIGMA = 0.5
MEASUREMENT_SCHEMA = "beastbox-her54-measurement/v2"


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



def condition_measurements(condition54, previous_condition54=None, elapsed_s=None):
    """Describe concentration and amplitude separately, with no drive feedback.

    The Shannon entropy of normalized absolute coordinates is invariant to
    positive rescaling and is not temporal novelty. An all-zero condition
    has no distribution; do not report it as a measured low entropy.
    The optional window contains precisely the two consecutive conditions.
    """
    values = np.asarray(condition54, dtype=np.float64)
    if values.shape != (54,) or not np.isfinite(values).all():
        raise ValueError("condition54 must contain 54 finite coordinates")
    amplitude = np.abs(values)
    peak = float(amplitude.max())
    scaled = amplitude / peak if peak else amplitude
    probabilities = scaled / scaled.sum() if peak else scaled
    nonzero = probabilities[probabilities > 0.0]
    entropy = float(-np.sum(nonzero * np.log(nonzero))) if peak else None
    result = {
        "entropy54_nats": entropy,
        "entropy54_status": "defined" if peak else "zero_mass",
        "entropy54_basis": "instantaneous normalized absolute condition54 coordinates",
        "entropy54_max_nats": math.log(54),
        "amplitude_mean_abs": float(amplitude.mean()),
        "amplitude_rms": float(np.sqrt(np.mean(scaled ** 2)) * peak),
        "amplitude_peak_abs": peak,
        "window": {"samples": 1, "elapsed_s": None, "condition_rms_delta": None},
    }
    if previous_condition54 is not None:
        prior = np.asarray(previous_condition54, dtype=np.float64)
        if prior.shape != (54,) or not np.isfinite(prior).all():
            raise ValueError("previous condition54 must contain 54 finite coordinates")
        if elapsed_s is None or not math.isfinite(elapsed_s) or elapsed_s <= 0:
            raise ValueError("a two-sample window requires positive finite elapsed time")
        delta = values - prior
        result["window"] = {
            "samples": 2,
            "elapsed_s": float(elapsed_s),
            "condition_rms_delta": float(np.sqrt(np.mean(delta ** 2))),
        }
    return result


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
    measurement_v2: dict = field(default_factory=dict)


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
        if steps < target_lock_step or target_lock_step < 1:
            raise ValueError("burn-in steps must include a positive target lock step")
        snapshots = []
        for idx in range(1, steps + 1):
            snapshot = self.step(apply_noise=False)
            snapshots.append(snapshot)
            if idx == target_lock_step:
                self.e_target = self._energy_metric(self.x12, self.x42)
        return snapshots

    def step(self, ext_drive12=None, ext_drive42=None, *, apply_noise: bool = True) -> HER54Snapshot:
        drive12 = self._bounded_drive(ext_drive12, (N, 12))
        drive42 = self._bounded_drive(ext_drive42, (N, 42))
        h = self.dt * self.step_scale
        t = self.time
        prior_condition54 = np.concatenate((self.x12.mean(axis=0), self.x42.mean(axis=0)))
        prior_energy = self._energy_metric(self.x12, self.x42)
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
        if apply_noise and self.noise_sigma:
            self.x12 += self.rng.normal(0.0, self.noise_sigma, self.x12.shape)
            self.x42 += self.rng.normal(0.0, self.noise_sigma, self.x42.shape)
        energy_before_fold = self._energy_metric(self.x12, self.x42)
        # Hard bound: tanh folds the state into (-1, 1) every step. Smooth,
        # sign preserving, near identity for small values, so receipts and
        # downstream [-1, 1] contracts hold without a clipping kink.
        self.x12 = np.tanh(self.x12)
        self.x42 = np.tanh(self.x42)
        self.time += h
        self.steps += 1
        return self.snapshot(
            energy_deterministic=energy_deterministic,
            prior_condition54=prior_condition54,
            elapsed_s=h,
            prior_energy=prior_energy,
            energy_before_fold=energy_before_fold,
            noise_applied=bool(apply_noise and self.noise_sigma),
        )

    @staticmethod
    def _energy_metric(x12, x42):
        return float(0.5 * (np.mean(x12**2) + np.mean(x42**2)))

    def snapshot(self, energy_deterministic=None, *, prior_condition54=None,
                 elapsed_s=None, prior_energy=None, energy_before_fold=None,
                 noise_applied=None) -> HER54Snapshot:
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
        # These stages use one readout basis. The legacy feedback controller
        # still compares twice that basis against its target. Report that
        # distinction; do not change the oscillator or the target lock.
        measurement_v2 = {
            "schema": MEASUREMENT_SCHEMA,
            "label": "DERIVED",
            "state_label": "SIMULATED",
            "condition": condition_measurements(
                condition54, prior_condition54, elapsed_s),
            "energy": {
                "basis": "0.5 * (mean(x12**2) + mean(x42**2))",
                "prior_post_fold": prior_energy,
                "rk4_pre_noise": (float(energy_deterministic)
                                   if prior_energy is not None else None),
                "post_noise_pre_fold": energy_before_fold,
                "post_fold": energy_measured,
                "noise_applied": noise_applied,
                "legacy_feedback_basis": "mean(x12**2) + mean(x42**2)",
                "legacy_feedback_target": self.e_target,
                "legacy_target_lock_basis": "readout energy",
            },
        }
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
            measurement_v2=measurement_v2,
        )

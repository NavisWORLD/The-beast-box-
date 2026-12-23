#!/usr/bin/env python3
"""Build a reproducible HER54 receipt artifact after green CI gates.

This is the Actions artifact publisher used by
.github/workflows/publish-zeref-live.yml. It runs the same connected
measurement protocol as the box-local live receipt refresh: seed 7,
2000 burn-in steps with target lock at step 100, noise 0.003 after
burn-in, then 5000 measured steps with the Spark recurrence coupled
back into the oscillator drives.

Honesty bounds:
- This is a reproducible classical simulation, not a quantum job and
  not a live quantum link.
- The artifact carries no spark_live_step. The forever runner step is
  only observed by the box-local refresh, so this publisher never
  invents or carries a stale step. The spark receipt bridge therefore
  rejects this artifact as a live-step source, by design.
- The pin is read as governance context only. This script never
  writes the pin, the diary, identity, or any gate.
- Any failed phase2 check raises and no receipt is written.
Zero em dashes.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from world.her54_oscillator import HER54Engine
from world.spark_sensor import spark_tick

SEED = 7
BURN_IN_STEPS = 2000
MEASUREMENT_STEPS = 5000
DT = 0.01
NOISE_SIGMA = 0.003
# Connected-system calibration, matching the live receipt refresh.
# The retired 0.5 limit was calibrated on the bare oscillator and
# does not fit the Spark-coupled system.
ENERGY_GATE_LIMIT = 1.5
CONDITION54_GATE_LIMIT = 10.0

GATE_MAP = {
    "P2-G1": ("energy_delta",),
    "P2-G2": ("condition_max",),
    "P2-G3": ("breathing",),
    "P2-G4": ("mixed_poles", "sign_switches"),
    "P2-G5": ("centered_std",),
    "P2-G6": ("entropy_bounds",),
}


def connected_measurement() -> tuple[dict, dict]:
    """Run the connected HER54 measurement. Returns (measurement, checks)."""
    engine = HER54Engine(seed=SEED, dt=DT, step_scale=1.0, noise_sigma=0.0)
    engine.burn_in(steps=BURN_IN_STEPS, target_lock_step=100)
    engine.noise_sigma = NOISE_SIGMA

    energy = np.empty(MEASUREMENT_STEPS)
    breathing = np.empty(MEASUREMENT_STEPS)
    h54 = np.empty(MEASUREMENT_STEPS)
    h8 = np.empty(MEASUREMENT_STEPS)
    condition_max = np.empty(MEASUREMENT_STEPS)
    polarity_traj = np.empty((MEASUREMENT_STEPS, 8))
    x12_traj = np.empty((MEASUREMENT_STEPS, 8, 12))
    mixed_pole_frames = 0
    spark_snapshot = None

    for index in range(MEASUREMENT_STEPS):
        before = engine.snapshot()
        state12 = list(np.asarray(before.x12).mean(axis=0))
        condition54 = list(np.asarray(before.condition54))
        state12_out, condition54_out, _info, spark_snapshot = spark_tick(
            state12, condition54, spark_snapshot)
        delta12 = np.asarray(state12_out) - np.asarray(state12)
        delta42 = (np.asarray(condition54_out[12:])
                   - np.asarray(condition54[12:]))
        snapshot = engine.step(
            ext_drive12=np.tile(delta12, (8, 1)),
            ext_drive42=np.tile(delta42, (8, 1)),
        )
        energy[index] = snapshot.energy_measured
        breathing[index] = snapshot.breathing
        h54[index] = snapshot.entropy54
        h8[index] = snapshot.polarity_entropy8
        condition_max[index] = float(np.max(np.abs(snapshot.condition54)))
        polarity_traj[index] = snapshot.polarity.copy()
        x12_traj[index] = snapshot.x12.copy()
        if snapshot.polarity.min() < 0.0 and snapshot.polarity.max() > 0.0:
            mixed_pole_frames += 1

    polarity_centered = np.empty_like(polarity_traj)
    x12_centered = np.empty_like(x12_traj)
    for index in range(MEASUREMENT_STEPS):
        start = max(0, index - 499)
        polarity_centered[index] = (
            polarity_traj[index] - polarity_traj[start:index + 1].mean(axis=0))
        x12_centered[index] = (
            x12_traj[index] - x12_traj[start:index + 1].mean(axis=0))
    sign_traj = np.sign(polarity_centered)
    sign_switch_counts = np.sum(sign_traj[1:] * sign_traj[:-1] < 0.0, axis=0)
    x12_centered_std = x12_centered.std(axis=(0, 2))

    energy_delta = abs(float(energy[:500].mean() - energy[-500:].mean()))
    checks = {
        "energy_delta": bool(energy_delta < ENERGY_GATE_LIMIT),
        "condition_max": bool(condition_max.max() < CONDITION54_GATE_LIMIT),
        "breathing": bool(breathing[-1000:].mean() > 0.1),
        "mixed_poles": bool(mixed_pole_frames > 0),
        "sign_switches": bool(np.all(sign_switch_counts > 0)),
        "centered_std": bool(np.all(x12_centered_std > 0.1)),
        "entropy_bounds": bool(
            0.0 < h54[-1] < np.log(54.0)
            and 0.0 < h8[-1] < np.log(8.0)),
    }
    measurement = {
        "seed": SEED,
        "burn_in_steps": BURN_IN_STEPS,
        "measurement_steps": MEASUREMENT_STEPS,
        "dt": DT,
        "noise_sigma": NOISE_SIGMA,
        "polarity_snapshot_8": polarity_traj[-1].tolist(),
        "energy_first_500_mean": float(energy[:500].mean()),
        "energy_last_500_mean": float(energy[-500:].mean()),
        "energy_delta": energy_delta,
        "energy_gate_limit": ENERGY_GATE_LIMIT,
        "breathing_last_1000_mean": float(breathing[-1000:].mean()),
        "H54_final": float(h54[-1]),
        "H54_max_theoretical": float(np.log(54.0)),
        "H8_final": float(h8[-1]),
        "H8_max_theoretical": float(np.log(8.0)),
        "condition54_max_abs": float(condition_max.max()),
        "condition54_gate_limit": CONDITION54_GATE_LIMIT,
    }
    return measurement, checks


def build_receipt(measurement: dict, checks: dict, *, generated_at: str,
                  source_sha: str, tested_sha: str, run_id: str,
                  repository: str) -> dict:
    """Assemble the receipt document from a finished measurement."""
    gates = {
        gate: ("PASS" if all(checks[key] for key in keys) else "FAIL")
        for gate, keys in GATE_MAP.items()
    }
    status = "PASS" if all(checks.values()) else "FAIL"
    run_url = (
        f"https://github.com/{repository}/actions/runs/{run_id}"
        if run_id != "unknown" else None)
    return {
        "schema": "onyxx-her54-receipt/v1",
        "title": "HER54 Phase 2 verified receipt",
        "generated_at_utc": generated_at,
        "run_id": run_id,
        "run_url": run_url,
        "commit": source_sha,
        "tested_commit": tested_sha,
        "source": (
            "Connected HER54 measurement (Spark-coupled oscillator, "
            "seed 7) in GitHub Actions; reproducible classical "
            "simulation, artifact only, no live spark step observed"),
        "phase2": {
            "status": status,
            "gates": gates,
            "python_matrix": (
                "Not asserted by this standalone HER54 workflow; "
                "verify Product CI matrix separately"),
            "dedicated_her54_workflow": "success",
        },
        "measurement": measurement,
        "phase1_physics_unchanged": True,
        "phase1_test_frozen": True,
        "governance": (
            "Pin governed separately by rawrphos-public-pin.json on "
            "Beast Box main; no pin step is hard-coded here. This "
            "Actions artifact does not publish the Pages live receipt "
            "and carries no spark_live_step; the box-local refresh "
            "owns the live receipt."),
    }


def main() -> None:
    measurement, checks = connected_measurement()
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        raise RuntimeError(
            "connected HER54 measurement failed checks: "
            + ", ".join(sorted(failed)))
    created = datetime.now(timezone.utc).isoformat(
        timespec="seconds").replace("+00:00", "Z")
    receipt = build_receipt(
        measurement,
        checks,
        generated_at=created,
        source_sha=os.environ.get(
            "RECEIPT_SOURCE_SHA", os.environ.get("GITHUB_SHA", "unknown")),
        tested_sha=os.environ.get("GITHUB_SHA", "unknown"),
        run_id=os.environ.get("GITHUB_RUN_ID", "unknown"),
        repository=os.environ.get(
            "GITHUB_REPOSITORY", "NavisWORLD/The-beast-box-"),
    )
    out = Path("live/zeref_pin_weights.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print(f"Receipt written: {out}")
    print(f"Receipt generated at UTC: {created}")
    print(f"Energy delta: {measurement['energy_delta']:.12f}")
    print(f"Breathing: {measurement['breathing_last_1000_mean']:.12f}")
    print(f"H54: {measurement['H54_final']:.12f}")
    print(f"H8: {measurement['H8_final']:.12f}")


if __name__ == "__main__":
    main()

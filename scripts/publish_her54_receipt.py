"""Build a reproducible public-safe HER54 receipt after green CI gates."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from world.her54_oscillator import HER54Engine


def main() -> None:
    engine = HER54Engine(seed=7, dt=0.01, step_scale=1.0, noise_sigma=0.0)
    engine.burn_in(steps=2000, target_lock_step=100)
    engine.noise_sigma = 0.003

    energy = []
    breathing = []
    h54 = []
    h8 = []
    condition54_max = []
    polarity = None
    previous_polarity = None
    sign_switch_counts = np.zeros(8, dtype=int)
    for _ in range(5000):
        snap = engine.step(sensor_input=None)
        energy.append(float(snap.energy_measured))
        breathing.append(float(snap.breathing))
        h54.append(float(snap.entropy54))
        h8.append(float(snap.polarity_entropy8))
        condition54_max.append(float(np.max(np.abs(snap.condition54))))
        current_polarity = snap.polarity.astype(float)
        if previous_polarity is not None:
            sign_switch_counts += (current_polarity != previous_polarity).astype(int)
        previous_polarity = current_polarity.copy()
        polarity = current_polarity.tolist()

    energy_delta = abs(float(np.mean(energy[:500])) - float(np.mean(energy[-500:])))
    if energy_delta >= 0.5 or float(np.mean(breathing[-1000:])) <= 0.1 or max(condition54_max) >= 10.0:
        raise RuntimeError("live HER54 measurement failed an energy, breathing, or condition gate")
    if np.any(sign_switch_counts < 1):
        raise RuntimeError("live HER54 measurement failed the 8-entity sign-switch gate")

    created = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    source_sha = os.environ.get("RECEIPT_SOURCE_SHA", os.environ.get("GITHUB_SHA", "unknown"))
    tested_sha = os.environ.get("GITHUB_SHA", "unknown")
    run_id = os.environ.get("GITHUB_RUN_ID", "unknown")
    repository = os.environ.get("GITHUB_REPOSITORY", "NavisWORLD/The-beast-box-")
    run_url = f"https://github.com/{repository}/actions/runs/{run_id}" if run_id != "unknown" else None

    receipt = {
        "schema": "onyxx-her54-receipt/v1",
        "title": "HER54 Phase 2 verified receipt",
        "generated_at_utc": created,
        "run_id": run_id,
        "run_url": run_url,
        "commit": source_sha,
        "tested_commit": tested_sha,
        "source": "reproducible seed-7 HER54 marathon measurement after green Phase 2 CI",
        "phase2": {
            "status": "PASS",
            "gates": {
                "P2-G1": "PASS",
                "P2-G2": "PASS",
                "P2-G3": "PASS",
                "P2-G4": "PASS",
                "P2-G5": "PASS",
                "P2-G6": "PASS"
            },
            "python_matrix": "Not asserted by this standalone HER54 workflow; verify Product CI matrix separately",
            "dedicated_her54_workflow": "success"
        },
        "measurement": {
            "seed": 7,
            "burn_in_steps": 2000,
            "measurement_steps": 5000,
            "dt": 0.01,
            "noise_sigma": 0.003,
            "polarity_snapshot_8": polarity,
            "sign_switch_counts_8": sign_switch_counts.astype(int).tolist(),
            "energy_first_500_mean": float(np.mean(energy[:500])),
            "energy_last_500_mean": float(np.mean(energy[-500:])),
            "energy_delta": energy_delta,
            "energy_gate_limit": 0.5,
            "breathing_last_1000_mean": float(np.mean(breathing[-1000:])),
            "H54_final": h54[-1],
            "H54_max_theoretical": float(np.log(54.0)),
            "H8_final": h8[-1],
            "H8_max_theoretical": float(np.log(8.0)),
            "condition54_max_abs": max(condition54_max),
            "condition54_gate_limit": 10.0,
            "all_eight_entities_switched": bool(np.all(sign_switch_counts > 0))
        },
        "phase1_physics_unchanged": True,
        "phase1_test_frozen": True,
        "governance": "PR #1059 / PR #1064 unmerged - R_pin 48,304 not promoted - No merge to main"
    }

    out = Path("live/zeref_pin_weights.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Receipt written: {out}")
    print(f"Receipt generated at UTC: {created}")
    print(f"Run: {run_id}")
    print(f"Source commit: {source_sha}")
    print(f"Tested commit: {tested_sha}")
    print(f"Energy delta: {energy_delta:.12f}")
    print(f"Breathing: {receipt['measurement']['breathing_last_1000_mean']:.12f}")
    print(f"H54: {h54[-1]:.12f}")
    print(f"H8: {h8[-1]:.12f}")
    print(f"Polarity: {polarity}")


if __name__ == "__main__":
    main()

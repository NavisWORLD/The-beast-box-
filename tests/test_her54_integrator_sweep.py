"""Diagnostic-only deterministic RK4 effective-step sweep for HER54.

This does not alter equations, gates, checkpoints, or pin state. It records
energy trajectories for h=0.01, 0.05, and 0.10 using the same seed and
initialization distribution as the marathon.
"""
from world.her54_oscillator import HER54Engine


def test_report_effective_step_sweep():
    receipt = {}
    for h in (0.01, 0.05, 0.10):
        engine = HER54Engine(
            seed=7,
            dt=h,
            step_scale=1.0,
            noise_sigma=0.0,
        )
        trajectory = []
        for step in range(1, 2001):
            snapshot = engine.step()
            if step % 100 == 0:
                trajectory.append({
                    "step": step,
                    "energy_deterministic": snapshot.energy_deterministic,
                })
        receipt[f"h_{h:.2f}"] = {
            "effective_h": h,
            "burn_in_steps": 2000,
            "E_burnin_end": engine.snapshot().energy_measured,
            "energy_100step_trajectory": trajectory,
        }
    print("HER54_INTEGRATOR_SWEEP", receipt)

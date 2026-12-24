"""Diagnostic-only deterministic RK4 effective-step sweep for HER54.

Each step size uses the marathon's 2,000-step burn-in and target lock at step
100. This keeps the energy controller setup comparable while changing only
the effective RK4 step. It does not alter equations, gates, checkpoints, or pin.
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
        snapshots = engine.burn_in(steps=2000, target_lock_step=100)
        trajectory = [
            {"step": step, "energy_deterministic": snapshot.energy_deterministic}
            for step, snapshot in enumerate(snapshots, start=1)
            if step % 100 == 0
        ]
        receipt[f"h_{h:.2f}"] = {
            "effective_h": h,
            "burn_in_steps": 2000,
            "target_lock_step": 100,
            "E_burnin_end": engine.snapshot().energy_measured,
            "energy_100step_trajectory": trajectory,
        }
    print("HER54_INTEGRATOR_SWEEP", receipt)

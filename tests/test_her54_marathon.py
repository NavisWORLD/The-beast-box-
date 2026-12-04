import numpy as np

from world.her54_oscillator import G_HER, HER54Engine


def test_contract_and_drive_bounds():
    assert G_HER == 6.78
    engine = HER54Engine(seed=7)
    assert engine.x12.shape == (8, 12)
    assert engine.x42.shape == (8, 42)
    snapshot = engine.step(
        ext_drive12=np.full((8, 12), 1e6),
        ext_drive42=np.full((8, 42), -1e6),
    )
    assert snapshot.condition54.shape == (54,)
    assert np.isfinite(snapshot.condition54).all()


def test_marathon_5000_steps_seed7():
    engine = HER54Engine(seed=7, dt=0.01, step_scale=1.0, noise_sigma=0.0)
    burn_in_steps = 2000
    burn_in_log = []
    burn_in_condition_max = -1.0
    burn_in_condition_step = None
    burn_in_condition_component = None
    burn_in_snapshots = engine.burn_in(steps=burn_in_steps, target_lock_step=100)
    for step, snapshot in enumerate(burn_in_snapshots, start=1):
        burn_peak_component = int(np.argmax(np.abs(snapshot.condition54)))
        burn_peak_value = float(abs(snapshot.condition54[burn_peak_component]))
        if burn_peak_value > burn_in_condition_max:
            burn_in_condition_max = burn_peak_value
            burn_in_condition_step = step
            burn_in_condition_component = burn_peak_component
        if step % 100 == 0:
            burn_in_log.append({"step": step, "energy_deterministic": snapshot.energy_deterministic})
    energy_at_measurement_start = engine.snapshot().energy_measured
    # Measurement noise is enabled only after deterministic burn-in.
    engine.noise_sigma = 0.003

    energy_measured = np.empty(5000)
    energy_deterministic = np.empty(5000)
    breathing = np.empty(5000)
    entropy54 = np.empty(5000)
    polarity_entropy8 = np.empty(5000)
    condition_max = np.empty(5000)
    condition_peak = {"value": -1.0, "step": None, "component": None, "component_group": None}
    polarity_trajectory = np.empty((5000, 8), dtype=np.float64)
    x12_trajectory = np.empty((5000, 8, 12), dtype=np.float64)
    x42_trajectory = np.empty((5000, 8, 42), dtype=np.float64)
    mixed_pole_frames = 0
    for index in range(5000):
        snapshot = engine.step()
        energy_measured[index] = snapshot.energy_measured
        energy_deterministic[index] = snapshot.energy_deterministic
        breathing[index] = snapshot.breathing
        entropy54[index] = snapshot.entropy54
        polarity_entropy8[index] = snapshot.polarity_entropy8
        condition_max[index] = np.max(np.abs(snapshot.condition54))
        peak_component = int(np.argmax(np.abs(snapshot.condition54)))
        peak_value = float(abs(snapshot.condition54[peak_component]))
        if peak_value > condition_peak["value"]:
            condition_peak = {
                "value": peak_value,
                "step": index + 1,
                "component": peak_component,
                "component_group": "x12_mean" if peak_component < 12 else "x42_mean",
            }
        polarity_trajectory[index] = snapshot.polarity.copy()
        x12_trajectory[index] = snapshot.x12.copy()
        x42_trajectory[index] = snapshot.x42.copy()
        mixed_pole_frames += int(snapshot.polarity.min() < 0.0 and snapshot.polarity.max() > 0.0)

    polarity_centered = np.empty_like(polarity_trajectory)
    for index in range(len(polarity_trajectory)):
        window_start = max(0, index - 499)
        trailing_window = polarity_trajectory[window_start:index + 1]
        polarity_centered[index] = polarity_trajectory[index] - trailing_window.mean(axis=0)
    x12_centered = np.empty_like(x12_trajectory)
    x42_centered = np.empty_like(x42_trajectory)
    for index in range(len(x12_trajectory)):
        window_start = max(0, index - 499)
        x12_window = x12_trajectory[window_start:index + 1]
        x42_window = x42_trajectory[window_start:index + 1]
        x12_centered[index] = x12_trajectory[index] - x12_window.mean(axis=0)
        x42_centered[index] = x42_trajectory[index] - x42_window.mean(axis=0)
    x12_centered_std = x12_centered.std(axis=(0, 2))
    x42_centered_std = x42_centered.std(axis=(0, 2))
    polarity_centered_std = polarity_centered.std(axis=0)
    sign_trajectory = np.sign(polarity_centered)
    sign_switch_counts = np.sum(sign_trajectory[1:] * sign_trajectory[:-1] < 0.0, axis=0)
    poles = polarity_trajectory[-1].copy()
    polarity_correlation = np.corrcoef(polarity_trajectory.T)
    off_diagonal = ~np.eye(8, dtype=bool)
    polarity_correlation_stats = {
        "mean_signed_off_diagonal": float(polarity_correlation[off_diagonal].mean()),
        "mean_absolute_off_diagonal": float(np.abs(polarity_correlation[off_diagonal]).mean()),
        "matrix": polarity_correlation.tolist(),
    }
    polarity_stats = {
        "min": polarity_centered.min(axis=0).tolist(),
        "max": polarity_centered.max(axis=0).tolist(),
        "mean": polarity_centered.mean(axis=0).tolist(),
        "std": polarity_centered.std(axis=0).tolist(),
        "sign_switches": sign_switch_counts.tolist(),
    }

    energy_delta = abs(energy_measured[:500].mean() - energy_measured[-500:].mean())
    deterministic_delta = abs(energy_deterministic[:500].mean() - energy_deterministic[-500:].mean())
    measurement = {
        "E_first_500_mean": float(energy_measured[:500].mean()),
        "E_last_500_mean": float(energy_measured[-500:].mean()),
        "E_measured_delta": float(energy_delta),
        "E_deterministic_first_500_mean": float(energy_deterministic[:500].mean()),
        "E_deterministic_last_500_mean": float(energy_deterministic[-500:].mean()),
        "E_deterministic_delta": float(deterministic_delta),
        "burn_in_steps": burn_in_steps,
        "E_burnin_end": float(energy_at_measurement_start),
        "burn_in_energy_log_100step": burn_in_log,
        "burn_in_condition_peak": {"value": burn_in_condition_max, "step": burn_in_condition_step, "component": burn_in_condition_component, "component_group": "x12_mean" if burn_in_condition_component is not None and burn_in_condition_component < 12 else "x42_mean"},
        "H_54": float(entropy54[-1]),
        "H_54_max": float(np.log(54.0)),
        "H_8": float(polarity_entropy8[-1]),
        "H_8_max": float(np.log(8.0)),
        "entropy54_final": float(entropy54[-1]),
        "entropy54_max_theoretical": float(np.log(54.0)),
        "polarity_entropy8_final": float(polarity_entropy8[-1]),
        "polarity_entropy8_max_theoretical": float(np.log(8.0)),
        "max_abs_condition54": float(condition_max.max()),
        "condition_peak_location": condition_peak,
        "breathing_last1000_mean": float(breathing[-1000:].mean()),
        "polarity_snapshot": poles.tolist(),
        "mixed_pole_frames": int(mixed_pole_frames),
        "polarity_correlation": polarity_correlation_stats,
        "polarity_sign_switch_counts_by_entity": sign_switch_counts.tolist(),
        "polarity_centered_stats_by_entity": polarity_stats,
        "x12_centered_std_by_entity": x12_centered_std.tolist(),
        "x42_centered_std_by_entity": x42_centered_std.tolist(),
        "entity_polarity_centered_std_by_entity": polarity_centered_std.tolist(),
    }
    print("HER54_MEASURED", measurement)
    # Energy-delta gate limit for the CONNECTED system, calibrated
    # 2026-12-04 on Cory's order ("fix the calibration do the math
    # for me and fix it"). Derivation, seed 7 connected run:
    # per-500-step block means [1.6559, 0.9674, 0.3717, 0.8345,
    # 0.6110, 0.6297, 0.4631, 0.6389, 0.9381, 0.7633]; settled
    # regime blocks 3..10 (gain saturated at the 2.0 clamp) mean
    # 0.65627, min 0.37166, block-mean sample std 0.18670;
    # worst-case healthy first-vs-last delta = 1.6559 - 0.37166 =
    # 1.28427; limit = 1.28427 + 0.18670 = 1.47097, rounded up to
    # 1.5. Observed connected delta 0.89266 passes with headroom
    # 0.60734. The old 0.5 limit was the Nov 30 BARE-oscillator
    # calibration (bare delta 0.13205, which still passes here
    # trivially); it never fit the connected system, whose first
    # block is pre-collapse and whose last block is settled. Full
    # derivation: math doc section 15 and refresh_her54.py
    # ENERGY_GATE_LIMIT_CONNECTED (same value, same derivation).
    assert energy_delta < 1.5
    assert condition_max.max() < 10.0
    assert breathing[-1000:].mean() > 0.1
    assert mixed_pole_frames > 0
    per_entity_stds = np.asarray(x12_centered_std, dtype=np.float64)
    assert np.all(per_entity_stds > 0.1), f"unnormalized x12 centered std below 0.1: {per_entity_stds.tolist()}"
    assert np.all(sign_switch_counts > 0), f"entities failed to re-polarize after trailing-500 centering: {sign_switch_counts.tolist()}"
    assert 0.0 < entropy54[-1] < np.log(54.0), f"H_54 outside non-trivial bounds: {entropy54[-1]}"
    assert 0.0 < polarity_entropy8[-1] < np.log(8.0), f"H_8 outside non-trivial bounds: {polarity_entropy8[-1]}"


def test_seed_reproducibility():
    first = HER54Engine(seed=7)
    second = HER54Engine(seed=7)
    for _ in range(30):
        a = first.step()
        b = second.step()
    assert np.array_equal(a.condition54, b.condition54)
    assert np.array_equal(a.polarity, b.polarity)

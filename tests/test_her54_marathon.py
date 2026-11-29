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
    engine = HER54Engine(seed=7, dt=0.01, step_scale=10.0, noise_sigma=0.003)
    # Deterministic seeded burn-in puts the measurement window on the attractor.
    burn_in_steps = 500
    for _ in range(burn_in_steps):
        engine.step()
    energy_at_measurement_start = engine.snapshot().energy

    energy = np.empty(5000)
    breathing = np.empty(5000)
    entropy54 = np.empty(5000)
    polarity_entropy8 = np.empty(5000)
    condition_max = np.empty(5000)
    poles = None
    for index in range(5000):
        snapshot = engine.step()
        energy[index] = snapshot.energy
        breathing[index] = snapshot.breathing
        entropy54[index] = snapshot.entropy54
        polarity_entropy8[index] = snapshot.polarity_entropy8
        condition_max[index] = np.max(np.abs(snapshot.condition54))
        poles = snapshot.polarity.copy()

    energy_delta = abs(energy[:500].mean() - energy[-500:].mean())
    assert energy_delta < 0.5
    assert condition_max.max() < 10.0
    assert breathing[-1000:].mean() > 0.1
    assert poles.min() < 0.0 and poles.max() > 0.0
    print(
        "HER54_MEASURED",
        {
            "energy_first500_mean": float(energy[:500].mean()),
            "energy_last500_mean": float(energy[-500:].mean()),
            "energy_mean_delta": float(energy_delta),
            "burn_in_steps": burn_in_steps,
            "energy_at_measurement_start": float(energy_at_measurement_start),
            "entropy54_final": float(entropy54[-1]),
            "entropy54_max_theoretical": float(np.log(54.0)),
            "polarity_entropy8_final": float(polarity_entropy8[-1]),
            "polarity_entropy8_max_theoretical": float(np.log(8.0)),
            "max_abs_condition54": float(condition_max.max()),
            "breathing_last1000_mean": float(breathing[-1000:].mean()),
            "polarity_snapshot": poles.tolist(),
        },
    )


def test_seed_reproducibility():
    first = HER54Engine(seed=7)
    second = HER54Engine(seed=7)
    for _ in range(30):
        a = first.step()
        b = second.step()
    assert np.array_equal(a.condition54, b.condition54)
    assert np.array_equal(a.polarity, b.polarity)

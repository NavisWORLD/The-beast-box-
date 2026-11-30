"""Phase 2 HER54 sensorium integration gates.

The Phase 1 energy scale mismatch is intentionally preserved: _derivatives()
uses mean(x12**2) + mean(x42**2), while _energy_metric() reports half that
quantity. Do not normalize or otherwise alter that historical behavior here.
"""
import numpy as np

from world.her54_oscillator import HER54Engine
from world.sensorium_bridge import build_active_sense_payload


def _prepared_engine(seed=7):
    engine = HER54Engine(seed=seed, dt=0.01, step_scale=1.0, noise_sigma=0.0)
    engine.burn_in(steps=2000, target_lock_step=100)
    engine.noise_sigma = 0.003
    return engine


def _payload(channel, value):
    return build_active_sense_payload(channel, "MEASURED", {"differential": value})


def _random_payloads(rng):
    return {
        name: _payload(name, float(rng.uniform(-1.0, 1.0)))
        for name in ("sight", "hearing", "flow", "thermal", "magnetic")
    }


def test_p2_g1_null_input_reproduces_run29_gates():
    engine = _prepared_engine()
    energy = np.empty(5000)
    breathing = np.empty(5000)
    condition_max = np.empty(5000)
    polarity = np.empty((5000, 8))
    x12 = np.empty((5000, 8, 12))
    mixed_frames = 0

    for index in range(5000):
        snap = engine.step(sensor_input=None)
        state = engine.get_state()
        energy[index] = snap.energy_measured
        breathing[index] = snap.breathing
        condition_max[index] = np.max(np.abs(snap.condition54))
        polarity[index] = state["centered_polarity"]
        x12[index] = snap.x12
        mixed_frames += int(snap.polarity.min() < 0.0 and snap.polarity.max() > 0.0)

    x12_centered = np.empty_like(x12)
    for index in range(5000):
        start = max(0, index - 499)
        x12_centered[index] = x12[index] - x12[start:index + 1].mean(axis=0)

    centered_x12_std = x12_centered.std(axis=(0, 2))
    centered_polarity_std = polarity.std(axis=0)
    signs = np.sign(polarity)
    switches = np.sum(signs[1:] * signs[:-1] < 0.0, axis=0)
    energy_delta = abs(energy[:500].mean() - energy[-500:].mean())

    assert energy_delta < 0.5
    assert condition_max.max() < 10.0
    assert breathing[-1000:].mean() > 0.1
    assert np.all(switches > 0), switches.tolist()
    assert mixed_frames > 4000
    assert np.all(centered_x12_std > 0.1), centered_x12_std.tolist()
    assert np.all(centered_polarity_std > 0.1), centered_polarity_std.tolist()


def test_p2_g2_bounded_random_input_stability():
    engine = _prepared_engine()
    rng = np.random.default_rng(2026)
    energy = np.empty(5000)
    breathing = np.empty(5000)
    max_condition = 0.0

    for index in range(5000):
        snap = engine.step(sensor_input=_random_payloads(rng))
        energy[index] = snap.energy_measured
        breathing[index] = snap.breathing
        max_condition = max(max_condition, float(np.max(np.abs(snap.condition54))))

    delta = abs(energy[:500].mean() - energy[-500:].mean())
    assert delta < 0.5, delta
    assert max_condition < 10.0, max_condition
    assert breathing[-1000:].mean() > 0.1


def test_p2_g3_channel_to_entity_sensitivity():
    baseline = _prepared_engine()
    perturbed = _prepared_engine()
    for _ in range(400):
        baseline.step(sensor_input=None)
        perturbed.step(sensor_input={"sight": _payload("sight", 0.0)})
    for _ in range(100):
        baseline.step(sensor_input=None)
        perturbed.step(sensor_input={"sight": _payload("sight", 1.0)})

    delta = np.abs(perturbed.snapshot().polarity - baseline.snapshot().polarity)
    assert delta[0] > 1e-8
    assert delta[0] > float(np.max(delta[1:])), delta.tolist()


def _max_centered_streak(engine, values):
    max_streak = np.zeros(8, dtype=np.int64)
    current_streak = np.zeros(8, dtype=np.int64)
    last_sign = np.zeros(8)
    sign_switches = np.zeros(8, dtype=np.int64)
    for value in values:
        engine.step(sensor_input=None if value is None else {"sight": _payload("sight", value)})
        signs = np.sign(engine.get_polarity())
        sign_switches += ((signs * last_sign) < 0.0).astype(np.int64)
        same = (signs == last_sign) & (signs != 0.0)
        current_streak = np.where(same, current_streak + 1, 1)
        max_streak = np.maximum(max_streak, current_streak)
        last_sign = signs
    return max_streak, sign_switches


def test_p2_g4_sustained_max_input_does_not_lock_polarity(capsys):
    window = [1.0] * 500 + [-1.0] * 500
    baseline_streak, baseline_switches = _max_centered_streak(_prepared_engine(seed=7), [None] * 1000)
    reversal_streak, reversal_switches = _max_centered_streak(_prepared_engine(seed=7), window)
    print(f"P2-G4 baseline null max streaks: {baseline_streak.tolist()}")
    print(f"P2-G4 sight +1 to -1 max streaks: {reversal_streak.tolist()}")
    print(f"P2-G4 baseline null sign switches: {baseline_switches.tolist()}")
    print(f"P2-G4 sight reversal sign switches: {reversal_switches.tolist()}")

    assert np.all(reversal_switches >= 1), reversal_switches.tolist()
    assert np.all(reversal_streak < 750), reversal_streak.tolist()

    # The bounded streak condition plus the established null-input G1 switch
    # gate guards against indefinite polarity latching without imposing a
    # sub-period cap on the natural oscillator.
    assert np.all(baseline_streak < 750), baseline_streak.tolist()

    positive = _prepared_engine(seed=7)
    negative = _prepared_engine(seed=7)
    positive_values = []
    negative_values = []
    for _ in range(1000):
        positive.step(sensor_input={"sight": _payload("sight", 1.0)})
        negative.step(sensor_input={"sight": _payload("sight", -1.0)})
        positive_values.append(float(positive.snapshot().polarity[0]))
        negative_values.append(float(negative.snapshot().polarity[0]))
    mean_polarity_pos = float(np.mean(positive_values[-200:]))
    mean_polarity_neg = float(np.mean(negative_values[-200:]))
    print(f"P2-G4 Entity 0 mean polarity +1: {mean_polarity_pos:.12f}")
    print(f"P2-G4 Entity 0 mean polarity -1: {mean_polarity_neg:.12f}")
    assert mean_polarity_neg < mean_polarity_pos, (
        mean_polarity_pos, mean_polarity_neg
    )


def test_p2_g5_sensory_input_is_reversible():
    baseline = _prepared_engine()
    stimulated = _prepared_engine()

    for _ in range(300):
        baseline.step(sensor_input=None)
        stimulated.step(sensor_input=None)
    for _ in range(100):
        baseline.step(sensor_input=None)
        stimulated.step(sensor_input={"sight": _payload("sight", 1.0)})
    for _ in range(500):
        baseline.step(sensor_input=None)
        stimulated.step(sensor_input=None)

    difference = np.linalg.norm(
        stimulated.get_polarity() - baseline.get_polarity()
    )
    assert difference < 0.25, float(difference)


def test_p2_g6_bit_for_bit_determinism():
    first = _prepared_engine(seed=7)
    second = _prepared_engine(seed=7)
    rng = np.random.default_rng(91)
    condition_first = []
    condition_second = []
    polarity_first = []
    polarity_second = []

    for _ in range(600):
        payloads = _random_payloads(rng)
        condition_first.append(first.step(sensor_input=payloads).condition54.copy())
        polarity_first.append(first.get_polarity().copy())

    rng = np.random.default_rng(91)
    for _ in range(600):
        payloads = _random_payloads(rng)
        condition_second.append(second.step(sensor_input=payloads).condition54.copy())
        polarity_second.append(second.get_polarity().copy())

    condition_diff = np.max(np.abs(np.asarray(condition_first) - np.asarray(condition_second)))
    polarity_diff = np.max(np.abs(np.asarray(polarity_first) - np.asarray(polarity_second)))
    assert condition_diff == 0.0
    assert polarity_diff == 0.0

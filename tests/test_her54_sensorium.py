"""Phase 2 HER54 sensorium integration gates.

The Phase 1 energy scale mismatch is intentionally preserved: _derivatives()
uses mean(x12**2) + mean(x42**2), while _energy_metric() reports half that
quantity. Do not normalize or otherwise alter that historical behavior here.
"""
import json
import os
from pathlib import Path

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

def _gain_summary(samples):
    values = np.asarray(samples, dtype=np.float64)
    columns = {
        "mean_x12": 0,
        "mean_x42": 1,
        "directive12": 2,
        "directive42": 3,
        "gain12_signed": 4,
        "gain42_signed": 5,
        "gain12_abs": 6,
        "gain42_abs": 7,
    }
    result = {}
    for key, index in columns.items():
        column = values[:, index]
        result[key] = {
            "min": float(column.min()),
            "median": float(np.median(column)),
            "p95": float(np.quantile(column, 0.95)),
            "max": float(column.max()),
        }
        if key.endswith("_signed"):
            result[key]["fraction_positive"] = float(np.mean(column > 0.0))
            result[key]["fraction_negative"] = float(np.mean(column < 0.0))
            result[key]["fraction_abs_gt_1"] = float(np.mean(np.abs(column) > 1.0))
        elif key.endswith("_abs"):
            result[key]["fraction_gt_1"] = float(np.mean(column > 1.0))
    return result


def _write_gain_receipt(name, samples, summary):
    values = np.asarray(samples, dtype=np.float64)
    keys = (
        "mean_x12", "mean_x42", "directive12", "directive42",
        "gain12_signed", "gain42_signed", "gain12_abs", "gain42_abs",
    )
    bounds = {
        "gain12_signed": 2.712,
        "gain42_signed": 3.39,
        "gain12_abs": 2.712,
        "gain42_abs": 3.39,
    }
    histograms = {}
    for key, bound in bounds.items():
        signed = key.endswith("_signed")
        edges = np.linspace(-bound if signed else 0.0, bound, 21)
        counts, edges = np.histogram(values[:, keys.index(key)], bins=edges)
        histograms[key] = {
            "bin_edges": edges.tolist(),
            "counts": counts.astype(int).tolist(),
        }
    payload = {
        "schema": "her54-effective-gain-telemetry/v1",
        "run": name,
        "steps": int(values.shape[0]),
        "columns": list(keys),
        "summary": summary,
        "histograms": histograms,
        "samples": [
            {"step": index + 1, **{key: float(value) for key, value in zip(keys, row)}}
            for index, row in enumerate(values)
        ],
        "interpretation": (
            "Signed and absolute local scalar feedback slopes, conditioned on "
            "the opposite state's global mean. These are not the full 54D "
            "Jacobian and are not a learned model gain."
        ),
    }
    output_dir = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "her54-effective-gain"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{name}.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return str(output_path)



def test_effective_gain_matches_finite_difference():
    engine = _prepared_engine()
    engine.x12 = np.linspace(-0.2, 0.3, 12, dtype=np.float64)
    engine.x42 = np.linspace(0.15, 0.55, 42, dtype=np.float64)
    telemetry = engine.effective_gain_telemetry()
    epsilon = 1e-6

    original = engine.x42.copy()
    engine.x42 = original + epsilon
    plus12 = engine.effective_gain_telemetry()["directive12"]
    engine.x42 = original - epsilon
    minus12 = engine.effective_gain_telemetry()["directive12"]
    engine.x42 = original
    finite12 = (plus12 - minus12) / (2.0 * epsilon)

    original = engine.x12.copy()
    engine.x12 = original + epsilon
    plus42 = engine.effective_gain_telemetry()["directive42"]
    engine.x12 = original - epsilon
    minus42 = engine.effective_gain_telemetry()["directive42"]
    engine.x12 = original
    finite42 = (plus42 - minus42) / (2.0 * epsilon)

    assert np.isclose(finite12, telemetry["gain12_signed"], rtol=1e-7, atol=1e-9)
    assert np.isclose(finite42, telemetry["gain42_signed"], rtol=1e-7, atol=1e-9)


def test_p2_g1_null_input_reproduces_run29_gates():
    engine = _prepared_engine()
    energy = np.empty(5000)
    breathing = np.empty(5000)
    condition_max = np.empty(5000)
    polarity = np.empty((5000, 8))
    x12 = np.empty((5000, 8, 12))
    mixed_frames = 0
    gain_samples = []

    for index in range(5000):
        snap = engine.step(sensor_input=None)
        gain = engine.effective_gain_telemetry()
        gain_samples.append((
            gain["mean_x12"], gain["mean_x42"],
            gain["directive12"], gain["directive42"],
            gain["gain12_signed"], gain["gain42_signed"],
            gain["gain12_abs"], gain["gain42_abs"],
        ))
        state = engine.get_state()
        energy[index] = snap.energy_measured
        breathing[index] = snap.breathing
        condition_max[index] = np.max(np.abs(snap.condition54))
        polarity[index] = state["centered_polarity"]
        x12[index] = snap.x12
        mixed_frames += int(snap.polarity.min() < 0.0 and snap.polarity.max() > 0.0)

    gain_report = _gain_summary(gain_samples)
    receipt_path = _write_gain_receipt("null-run29", gain_samples, gain_report)
    print("HER54_EFFECTIVE_GAIN_NULL_RUN29", gain_report)
    print("HER54_EFFECTIVE_GAIN_RECEIPT", receipt_path)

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
    assert np.isfinite(np.asarray(gain_samples)).all()
    assert gain_report["gain12_abs"]["max"] <= 0.4 * 6.78 + 1e-12
    assert gain_report["gain42_abs"]["max"] <= 0.5 * 6.78 + 1e-12


def test_p2_g2_bounded_random_input_stability():
    engine = _prepared_engine()
    rng = np.random.default_rng(2026)
    energy = np.empty(5000)
    breathing = np.empty(5000)
    max_condition = 0.0
    gain_samples = []

    for index in range(5000):
        snap = engine.step(sensor_input=_random_payloads(rng))
        gain = engine.effective_gain_telemetry()
        gain_samples.append((
            gain["mean_x12"], gain["mean_x42"],
            gain["directive12"], gain["directive42"],
            gain["gain12_signed"], gain["gain42_signed"],
            gain["gain12_abs"], gain["gain42_abs"],
        ))
        energy[index] = snap.energy_measured
        breathing[index] = snap.breathing
        max_condition = max(max_condition, float(np.max(np.abs(snap.condition54))))

    gain_report = _gain_summary(gain_samples)
    receipt_path = _write_gain_receipt("random-sensor-run", gain_samples, gain_report)
    print("HER54_EFFECTIVE_GAIN_RANDOM_SENSOR_RUN", gain_report)
    print("HER54_EFFECTIVE_GAIN_RECEIPT", receipt_path)

    delta = abs(energy[:500].mean() - energy[-500:].mean())
    assert delta < 0.5, delta
    assert max_condition < 10.0, max_condition
    assert breathing[-1000:].mean() > 0.1
    assert np.isfinite(np.asarray(gain_samples)).all()
    assert gain_report["gain12_abs"]["max"] <= 0.4 * 6.78 + 1e-12
    assert gain_report["gain42_abs"]["max"] <= 0.5 * 6.78 + 1e-12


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


def test_p2_g7_effective_gain_matches_finite_difference():
    engine = HER54Engine(seed=7, dt=0.01, step_scale=1.0, noise_sigma=0.0)
    telemetry = engine.effective_gain_telemetry()
    eps = 1e-6

    mean42 = float(np.mean(engine.x42))
    mean12 = float(np.mean(engine.x12))
    directive12 = lambda value: 0.4 * np.sin(6.78 * np.sin(value))
    directive42 = lambda value: 0.5 * np.sin(6.78 * np.sin(value))

    numeric12 = (directive12(mean42 + eps) - directive12(mean42 - eps)) / (2.0 * eps)
    numeric42 = (directive42(mean12 + eps) - directive42(mean12 - eps)) / (2.0 * eps)

    assert np.isclose(telemetry["gain12_signed"], numeric12, rtol=1e-7, atol=1e-9)
    assert np.isclose(telemetry["gain42_signed"], numeric42, rtol=1e-7, atol=1e-9)
    assert telemetry["gain12_abs"] <= 0.4 * 6.78 + 1e-12
    assert telemetry["gain42_abs"] <= 0.5 * 6.78 + 1e-12

"""Heartbeat-derived simulated sensorium contract."""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from world.heartbeat_sensorium import (  # noqa: E402
    CHANNELS, PERIOD_TICKS, heartbeat_fields, heartbeat_receipt,
)


def test_five_channels_are_deterministic_and_bounded():
    first = heartbeat_fields(7)
    second = heartbeat_fields(7)
    assert first == second
    assert tuple(first) == CHANNELS
    assert all(math.isfinite(value) and 0.0 <= value <= 1.0
               for value in first.values())


def test_each_sensor_channel_has_a_temporal_signal():
    samples = [heartbeat_fields(tick) for tick in range(PERIOD_TICKS)]
    for channel in CHANNELS:
        assert max(row[channel] for row in samples) > min(
            row[channel] for row in samples)


def test_baselines_are_preserved_as_centers():
    baseline = {channel: 0.5 for channel in CHANNELS}
    values = heartbeat_fields(0, baseline)
    assert values["light_flux"] == 0.5
    assert values["acoustic_energy"] == 0.58
    assert all(0.0 <= value <= 1.0 for value in values.values())


def test_receipt_labels_simulation_not_device_measurement():
    receipt = heartbeat_receipt(12, ["flow_rate", "thermal_gradient"])
    assert receipt["mode"] == "simulated-heartbeat"
    assert receipt["device_measurements"] is False
    assert receipt["channels"] == ["flow_rate", "thermal_gradient"]
    assert set(receipt["values"]) == set(receipt["channels"])


def test_nonfinite_baseline_is_rejected():
    import pytest

    with pytest.raises(ValueError, match="baseline values must be finite"):
        heartbeat_fields(1, {"flow_rate": float("nan")})


def test_negative_history_tick_wraps_to_same_heartbeat_phase():
    assert heartbeat_fields(-1) == heartbeat_fields(PERIOD_TICKS - 1)

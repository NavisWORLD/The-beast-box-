"""Sensor wires, 2026-12-21 night: B5/B6 receipts, D2=D3, temperature law."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from beastbox.sensor_registry import (  # noqa: E402
    D2_D3_DUPLICATE, REGISTRY_BY_NAME, condition54_bands_receipt,
    her54_entropy_normalized, temperature_law,
)

FIELDS = {"light_flux": 0.6, "acoustic_energy": 0.2, "flow_rate": 0.1,
          "thermal_gradient": 0.0, "magnetic_drift": -0.1}


def test_b5_b6_receipt_fresh_derived_bounded():
    bands = condition54_bands_receipt(
        FIELDS, {**FIELDS, "light_flux": 0.9},
        {"moves": 3, "inspections": 1, "mutations": 0, "novelty": 0.25})
    assert bands["label"] == "DERIVED"
    for band in ("B5", "B6"):
        assert bands[band]["label"] == "DERIVED"
        assert bands[band]["bounds"] == [-1.0, 1.0]
        assert bands[band]["stale"] is False
        assert all(-1.0 <= v <= 1.0 for v in bands[band]["values"])
    assert bands["B6"]["values"][0] > 0


def test_b5_absent_and_stale_never_zero_placeholder():
    absent = condition54_bands_receipt(FIELDS, FIELDS, None)
    assert absent["B5"]["label"] == "ABSENT"
    assert absent["B5"]["values"] is None
    assert absent["B6"]["values"] == [0.0] * 5  # genuine zero differential
    stale = condition54_bands_receipt(
        FIELDS, FIELDS, {"moves": 5}, game_age_s=31.0, field_age_s=31.0)
    assert stale["label"] == "ABSENT"
    assert stale["B5"]["stale"] is True and stale["B5"]["values"] is None
    assert stale["B6"]["stale"] is True and stale["B6"]["values"] is None
    with pytest.raises(ValueError):
        condition54_bands_receipt(FIELDS, FIELDS, {}, game_age_s=-1)


def test_temperature_law_formula_and_clamp():
    hot = temperature_law(0.7, entropy=1.0, introspection=0.0)
    assert hot["q"] == 1.0 and hot["calm"] == pytest.approx(0.05)
    assert hot["temperature"] == pytest.approx(0.93)
    clamped = temperature_law(0.95, entropy=5.0, introspection=0.0)
    assert clamped["q"] == 1.0 and clamped["temperature"] == 0.95
    low = temperature_law(0.1, entropy=0.0, introspection=1.0)
    assert low["temperature"] == 0.30


def test_temperature_genuine_zero_not_mapped_to_half():
    zero = temperature_law(0.7, entropy=0.0)
    assert zero["q"] == 0.0
    assert zero["temperature"] == pytest.approx(0.52)
    assert zero["introspection_status"] == "UNAVAILABLE"
    assert zero["calm"] == 0.0
    calm_zero = temperature_law(0.7, entropy=0.0, introspection=0.0)
    assert calm_zero["calm"] == pytest.approx(0.05)
    assert calm_zero["temperature"] != zero["temperature"]


def test_temperature_stale_and_missing_excluded():
    stale = temperature_law(0.7, entropy=0.5, introspection=0.5, age_s=6.0)
    assert stale["status"] == "UNAVAILABLE"
    assert stale["temperature"] is None
    assert stale["entropy_status"] == "STALE_EXCLUDED"
    missing = temperature_law(0.7, entropy=None)
    assert missing["status"] == "UNAVAILABLE"
    assert missing["temperature"] is None


def test_her54_entropy_origin_normalized():
    assert her54_entropy_normalized(0.0) == 0.0
    assert her54_entropy_normalized(math.log(54)) == pytest.approx(1.0)
    assert her54_entropy_normalized(99.0) == 1.0
    with pytest.raises(ValueError):
        her54_entropy_normalized(-0.1)
    row = REGISTRY_BY_NAME["temperature.entropy"]
    assert "entropy54" in row["producer"]
    assert REGISTRY_BY_NAME["temperature.introspection"]["label"] == "ABSENT"


def test_d2_d3_duplicate_exact_pointer_no_behavior_change():
    from beastbox.signal_fusion import (
        LEGACY_D2_D3_DUPLICATE, PHI, C, source_from_legacy_physics12,
    )
    assert D2_D3_DUPLICATE["relation"] == "D2 = D3 * 1e17/c^2"
    assert LEGACY_D2_D3_DUPLICATE["resolution"].endswith("no behavior change")
    energy = 0.4
    d2 = PHI * energy / (C * C) * 1e17
    d3 = PHI * energy
    values = [energy, d2, d3, 0.5, 0.1, 0.1, 0.1, 0.5, 0.5, 0.5, 0.5, 0.0]
    source = source_from_legacy_physics12(
        values, modality="visual", source_id="d2d3-test",
        source_commit="test", source_path="test")
    # Normalized D2 and D3 are identical: one formula carried twice.
    assert source.vector[1] == pytest.approx(source.vector[2])
    assert source.mask[1] is True and source.mask[2] is True
    assert source.provenance["duplicate_channels"]["channels"] == ["D2", "D3"]
    assert "duplicate" in source.channel_contract


def test_appetite_cycle_receipt_carries_bands():
    import zeref_appetite_loop as loop
    record, _ = loop.run_cycle(loop.initial_state())
    bands = record["condition54_bands"]
    assert bands["B6"]["label"] == "DERIVED"
    assert bands["B5"]["label"] == "ABSENT"
    assert bands["B5"]["values"] is None
    record2, _ = loop.run_cycle(
        loop.initial_state(),
        game_events={"moves": 2, "inspections": 1, "mutations": 0,
                     "novelty": 0.5})
    assert record2["condition54_bands"]["B5"]["label"] == "DERIVED"


def test_onyxx_cycle_temperature_and_bands_consumer():
    import zeref_onyxx_layer as layer
    record, _ = layer.run_onyxx_cycle(
        layer.initial_state(),
        game_events={"moves": 1, "inspections": 0, "mutations": 0,
                     "novelty": 1.0})
    assert record["condition54_bands"]["B5"]["label"] == "DERIVED"
    assert record["condition54_bands"]["B6"]["label"] == "DERIVED"
    temp = record["sampling_temperature"]
    assert temp["status"] == "DERIVED"
    assert 0.30 <= temp["temperature"] <= 0.95
    assert temp["introspection_status"] == "UNAVAILABLE"
    assert "entropy54" in temp["entropy_origin"]
    assert record["experiment"]["physics"]["sampling_temperature"] == (
        temp["temperature"])


def test_world_tick_receipt_carries_bands(tmp_path):
    from scripts.prove_zeref_autonomous_loop import make_probe_mouth
    from scripts.zeref_world_tick import run_ticks
    from world.recorded_dice import TABLE_BITS, build_test_table
    import json
    seed_path = ROOT / "world" / "seed_world_001.json"
    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    mouth = make_probe_mouth(seed)
    mouth.is_probe = True
    receipts = run_ticks(
        tmp_path / "world", ticks=2, max_tokens=64, seed_path=seed_path,
        mouth=mouth, dice_table=build_test_table(n_bits=TABLE_BITS),
        dice_is_real=True, pin_step=50864)
    for receipt in receipts:
        bands = receipt["condition54_bands"]
        assert bands["B5"]["label"] == "DERIVED"
        assert bands["B6"]["label"] == "DERIVED"
        assert len(bands["B5"]["values"]) == 4
        assert len(bands["B6"]["values"]) == 5

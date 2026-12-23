"""Lane 1 sensor/state root fixes, 2026-12-21."""
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from beastbox.config import RuntimeConfig  # noqa: E402
from beastbox.lived_events import confused_score  # noqa: E402
from beastbox.sensor_registry import (  # noqa: E402
    LABELS, REGISTRY, game_band, widen_condition54, world_band,
)
from world.her54_oscillator import HER54Engine  # noqa: E402
from world.recorded_dice import require_recorded_table  # noqa: E402
from world.spark_sensor import SparkState  # noqa: E402


def test_registry_rows_complete_and_bounded():
    assert len(REGISTRY) >= 25
    names = [row["name"] for row in REGISTRY]
    assert len(names) == len(set(names))
    for row in REGISTRY:
        assert row["label"] in LABELS
        lo, hi = row["bounds"]
        assert lo < hi
        for key in ("formula", "producer", "consumer", "stale"):
            assert row[key]


def test_her54_state_bounded():
    engine = HER54Engine(seed=7)
    engine.burn_in(steps=300, target_lock_step=50)
    for _ in range(300):
        snap = engine.step()
    assert np.max(np.abs(snap.x12)) < 1.0
    assert np.max(np.abs(snap.x42)) < 1.0
    assert np.max(np.abs(snap.condition54)) < 1.0
    assert np.isfinite(snap.condition54).all()


def test_spark_scalar_revives_from_zero():
    state = SparkState()
    assert state.n_scalar == 0.0
    _, _, info = state.step([0.1] * 12, [0.5] * 54)
    assert info["spark_scalar"] != 0.0
    assert -1.0 <= info["spark_scalar"] <= 1.0
    legacy = SparkState.restore(state.snapshot())
    _, _, info2 = legacy.step([0.1] * 12, [0.5] * 54)
    assert info2["spark_scalar"] != 0.0


def test_inbox_ranges_reject_out_of_producer_values():
    import zeref_onyxx_layer as layer

    good = {"schema": "beastbox-onyxx-sensors-v1",
            "sight": {"brightness": 0.5, "hue": 200, "motion": 0.1,
                      "gazeX": 0.0, "gazeY": 0.0, "label": "MEASURED"},
            "sound": {"loudness": 0.2, "pitchHz": 440, "label": "MEASURED"},
            "world": {"brightness": 0.5, "sun_elev": 0.5,
                      "day_weight": 0.8, "label": "DERIVED"},
            "optin": {"sight": True, "sound": True}}
    assert layer.validate_onyxx_sensors(good) is not None
    for block, key, bad in (("sight", "brightness", 1.5),
                            ("sight", "hue", 720),
                            ("sight", "gazeX", -2),
                            ("sound", "pitchHz", 20000),
                            ("world", "sun_elev", 45)):
        broken = json.loads(json.dumps(good))
        broken[block][key] = bad
        assert layer.validate_onyxx_sensors(broken) is None, (block, key)


def test_b5_b6_producers_bounded_derived():
    game = game_band({"moves": 3, "inspections": 1, "mutations": 0,
                      "novelty": 0.25})
    assert game["band"] == "B5" and game["label"] == "DERIVED"
    assert all(-1.0 <= v <= 1.0 for v in game["values"])
    with pytest.raises(ValueError):
        game_band({"novelty": 2})
    fields = {"light_flux": 0.6, "acoustic_energy": 0.2, "flow_rate": 0.1,
              "thermal_gradient": 0.0, "magnetic_drift": -0.1}
    world = world_band(None, fields)
    assert world["values"] == [0.0] * 5
    moved = world_band(fields, {**fields, "light_flux": 0.9})
    assert moved["band"] == "B6" and moved["label"] == "DERIVED"
    assert 0.0 < moved["values"][0] <= 1.0


def test_widen_condition54_growable_serving():
    cond = [0.1] * 54
    same = widen_condition54(cond, 54)
    assert same["condition"] == cond and same["padded_slots"] == 0
    grown = widen_condition54(cond, 62)
    assert grown["label"] == "DERIVED"
    assert grown["condition"][:54] == cond
    assert grown["condition"][54:] == [0.0] * 8
    with pytest.raises(ValueError):
        widen_condition54(cond, 42)
    with pytest.raises(ValueError):
        widen_condition54([2.0] * 54, 62)


def test_confused_score_opt_in_math():
    assert confused_score("hello", target="apple", drill="miss") is None
    both = confused_score("hello", target="apple", drill="miss", opt_in=True)
    assert both["active"] is True and both["score"] == 100
    assert both["label"] == "DERIVED"
    calm = confused_score("an apple here", target="apple", opt_in=True)
    assert calm["active"] is False and calm["score"] == 0


def test_dice_label_strictness():
    with pytest.raises(ValueError):
        require_recorded_table(b"\x00" * 100)
    with pytest.raises(ValueError):
        require_recorded_table(b"\x00" * 1419264)


def test_rawrphos_alias_pin():
    pins = json.loads((ROOT / "models/qc67/pins.json").read_text())
    assert pins["hf_repository"] == "phera-ra/QC67_cosmo"
    assert pins["hf_alias_repository"] == "phera-ra/Rawrphos"
    assert pins["hf_revision"] == "b414724c627300c41b099dcc6853766d08fd27a4"


def test_config_example_matches_defaults():
    example = json.loads((ROOT / "config.example.json").read_text())
    assert example == asdict(RuntimeConfig())

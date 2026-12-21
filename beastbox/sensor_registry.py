"""Sensor registry: every channel, its formula, bounds, label, producer,
consumer, and stale rule, in one auditable place (2026-12-21 lane 1).

Conventions this registry encodes:
- Labels are MEASURED (fresh real device numbers), DERIVED (computed from
  engine state or other channels), SIMULATED, RECORDED (recorded archive
  outcomes, never live), ESTIMATE (face proxies), ABSENT (feed off).
- A feed that is off sends nothing, never a 0 placeholder. A real measured
  0 is data and stays 0.
- Every channel is bounded. A value outside its producer range cannot have
  come from the producer and is rejected whole at the inbox validator
  (scripts/zeref_onyxx_layer.py CHANNEL_RANGES mirrors the sight, sound,
  and world rows below).
- Stale means absent: past its fresh window a channel may not be claimed
  as current perception.

This module also carries the B5 game band and B6 world band producers
(bounded, DERIVED) and the growable-body serving widening: producers emit
54 slots; a grown body with state_width above 54 receives the same 54
values plus zero padded new slots, which is function preserving because
grown cond_gain and cond_in columns start at zero.
"""
from __future__ import annotations

import math
from typing import Any, Mapping

SCHEMA = "beastbox-sensor-registry-v1"
LABELS = ("MEASURED", "DERIVED", "SIMULATED", "RECORDED", "ESTIMATE", "ABSENT")


def _row(name, formula, bounds, label, producer, consumer, stale):
    return {
        "name": name, "formula": formula, "bounds": bounds, "label": label,
        "producer": producer, "consumer": consumer, "stale": stale,
    }


REGISTRY = (
    # Browser sight and sound (onyxx summaries, opt-in, numbers only).
    _row("sight.brightness", "mean luma (0.299R+0.587G+0.114B)/255 over frame",
         (0.0, 1.0), "MEASURED", "field-perception.mjs analyzeFrame",
         "onyxx layer light_flux, condition54", "inbox wrapper older than 900s is absent"),
    _row("sight.hue", "dominant hue of mean RGB, degrees", (0.0, 360.0),
         "MEASURED", "field-perception.mjs analyzeFrame",
         "JS notice layer only, no condition54 slot", "same 900s inbox rule"),
    _row("sight.motion", "fraction of pixels with luma change above 0.12",
         (0.0, 1.0), "MEASURED", "field-perception.mjs analyzeFrame",
         "spark live sense flow_rate", "same 900s inbox rule"),
    _row("sight.gazeX", "motion centroid x mapped to -1..1", (-1.0, 1.0),
         "MEASURED", "field-perception.mjs analyzeFrame",
         "JS notice layer only", "same 900s inbox rule"),
    _row("sight.gazeY", "motion centroid y mapped to -1..1", (-1.0, 1.0),
         "MEASURED", "field-perception.mjs analyzeFrame",
         "JS notice layer only", "same 900s inbox rule"),
    _row("sound.loudness", "min(1, 4 * RMS of time-domain samples)",
         (0.0, 1.0), "MEASURED", "field-perception.mjs analyzeAudio",
         "onyxx layer acoustic_energy, condition54", "same 900s inbox rule"),
    _row("sound.pitchHz", "sampleRate / autocorrelation lag, 0 means none found",
         (0.0, 1000.0), "MEASURED", "field-perception.mjs analyzeAudio",
         "JS notice layer only", "same 900s inbox rule"),
    # Engine sky state.
    _row("world.brightness", "horizon colour luma, clamped 0..1", (0.0, 1.0),
         "DERIVED", "cosmos/sight.mjs worldLightFrom",
         "onyxx layer light_flux", "recomputed per tick, never carried as measured"),
    _row("world.sun_elev", "sun direction y component", (-1.0, 1.0),
         "DERIVED", "cosmos/sight.mjs worldLightFrom",
         "sight descriptor text", "recomputed per tick"),
    _row("world.day_weight", "sky day weight", (0.0, 1.0), "DERIVED",
         "cosmos/sight.mjs worldLightFrom", "sight descriptor text",
         "recomputed per tick"),
    # SensorSampleV1 scalar channels (lived backbone).
    _row("sample.brightness", "camera brightness summary", (0.0, 1.0),
         "MEASURED", "sensorium/sample.mjs measuredChannel",
         "lived_events project_drive", "sample older than 30s rejected"),
    _row("sample.hue", "camera hue, wrapped to 0..360", (0.0, 360.0),
         "MEASURED", "sensorium/sample.mjs measuredChannel",
         "lived_events project_drive cos/sin", "sample older than 30s rejected"),
    _row("sample.frame_motion", "frame motion summary", (0.0, 1.0),
         "MEASURED", "sensorium/sample.mjs", "lived_events project_drive",
         "sample older than 30s rejected"),
    _row("sample.device_motion", "device motion summary", (0.0, 1.0),
         "MEASURED", "sensorium/sample.mjs", "lived_events project_drive",
         "sample older than 30s rejected"),
    _row("sample.sound", "microphone level, real silence is 0", (0.0, 1.0),
         "MEASURED", "sensorium/sample.mjs soundChannel",
         "lived_events project_drive", "sample older than 30s rejected"),
    _row("sample.pulse_bpm", "fingertip or wearable PPG rate", (30.0, 220.0),
         "MEASURED", "sensorium/sample.mjs pulseChannel",
         "lived_events project_drive", "sample older than 30s rejected"),
    _row("face.scale", "skin-region proxy scale", (0.0, 1.0), "ESTIMATE",
         "bio/face-estimates.mjs", "feelingsFromFace", "camera off means null"),
    _row("face.x", "face proxy x", (-1.0, 1.0), "ESTIMATE",
         "bio/face-estimates.mjs", "feelingsFromFace", "camera off means null"),
    _row("face.y", "face proxy y", (-1.0, 1.0), "ESTIMATE",
         "bio/face-estimates.mjs", "feelingsFromFace", "camera off means null"),
    _row("face.blink", "blink proxy", (0.0, 1.0), "ESTIMATE",
         "bio/face-estimates.mjs", "feelingsFromFace", "camera off means null"),
    _row("feelings.joy/curiosity/fear/calm/mischief",
         "bounded proxy formulas in emotion.mjs feelingsFromFace, 0..100",
         (0.0, 100.0), "DERIVED", "emotion.mjs / lived_events.feelings_from_face",
         "lived drive projection", "null when camera off"),
    _row("feelings.confused",
         "opt-in reply rule: drill miss or target word absent from reply; "
         "score 50 per trigger, capped 100 (lived_events.confused_score)",
         (0.0, 100.0), "DERIVED", "emotion.mjs confusedState",
         "study arc, not the face feelings block",
         "null unless caller opts in; camera never turns it on"),
    # State vectors.
    _row("state12", "dyn12 tanh(0.86x + 0.14u + forcing), or bridge slots 0..11",
         (-1.0, 1.0), "DERIVED", "beastbox/dyn12.py, world/sensorium_bridge.py",
         "mouth conditioning, spark activity", "carried state, tick stamped"),
    _row("condition54", "state12 plus 42D complement products and differentials, clamped",
         (-1.0, 1.0), "DERIVED", "world/sensorium_bridge.py compute_condition54",
         "model cond_in, HER54, spark bias", "per tick receipt"),
    _row("her54.x12/x42", "RK4 coupled oscillator, tanh bounded after every step",
         (-1.0, 1.0), "DERIVED", "world/her54_oscillator.py HER54Engine",
         "condition54 projection, CNS roles", "per step snapshot"),
    _row("spark.scalar", "N' = sin(p*N + mean bias drive)", (-1.0, 1.0),
         "DERIVED", "world/spark_sensor.py SparkState.step",
         "spark receipt info", "persisted snapshot, revives from legacy 0"),
    _row("spark.vector54", "N' = sin(P N + b), blended at 0.25 and clamped",
         (-1.0, 1.0), "DERIVED", "world/spark_sensor.py spark_vector",
         "state12 and condition54 blend", "persisted snapshot"),
    _row("dice.draw52", "52 parity bits from the pinned recorded archive table",
         (0.0, float(2 ** 52 - 1)), "RECORDED", "world/recorded_dice.py draw_52",
         "world tick receipts", "archive is recorded, never live; "
         "require_recorded_table guards the label"),
    _row("band.B5.game", "tanh bounded game event counts, see game_band",
         (-1.0, 1.0), "DERIVED", "beastbox/sensor_registry.py game_band",
         "condition54 candidate band, not yet wired into receipts",
         "per event batch"),
    _row("band.B6.world", "tanh(4 * field differential) per world field, see world_band",
         (-1.0, 1.0), "DERIVED", "beastbox/sensor_registry.py world_band",
         "condition54 candidate band, not yet wired into receipts",
         "needs previous fields; first tick is zeros by definition"),
)

REGISTRY_BY_NAME = {row["name"]: row for row in REGISTRY}

GAME_BAND_KEYS = ("moves", "inspections", "mutations", "novelty")
WORLD_BAND_FIELDS = ("light_flux", "acoustic_energy", "flow_rate",
                     "thermal_gradient", "magnetic_drift")


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite")
    return out


def game_band(events: Mapping[str, Any]) -> dict[str, Any]:
    """B5 game band producer: bounded DERIVED vector from game event counts.

    moves, inspections, mutations are nonnegative counts mapped by
    tanh(count / 4); novelty is already a 0..1 fraction mapped to -1..1.
    Missing keys count as 0 events in this batch, which is a real batch
    fact, not a placeholder for an off feed.
    """
    values = []
    for key in GAME_BAND_KEYS:
        raw = _finite(events.get(key, 0), f"game event {key}")
        if key == "novelty":
            if not 0.0 <= raw <= 1.0:
                raise ValueError("game novelty must be in [0, 1]")
            values.append(2.0 * raw - 1.0)
        else:
            if raw < 0:
                raise ValueError(f"game event {key} must be nonnegative")
            values.append(math.tanh(raw / 4.0))
    return {"band": "B5", "label": "DERIVED", "keys": list(GAME_BAND_KEYS),
            "values": values}


def world_band(prev_fields: Mapping[str, Any] | None,
               curr_fields: Mapping[str, Any]) -> dict[str, Any]:
    """B6 world band producer: tanh(4 * delta) per world field, DERIVED.

    Same differential law as world/sensorium_bridge.py state12 slots 0..4.
    With no previous fields the differential is defined as 0 for tick 1.
    """
    values = []
    for field in WORLD_BAND_FIELDS:
        curr = _finite(curr_fields[field], f"world field {field}")
        prev = curr if prev_fields is None else _finite(
            prev_fields[field], f"world field {field}")
        values.append(math.tanh(4.0 * (curr - prev)))
    return {"band": "B6", "label": "DERIVED",
            "keys": list(WORLD_BAND_FIELDS), "values": values}


def widen_condition54(condition54, state_width: int) -> dict[str, Any]:
    """Serve a 54-slot producer vector to a grown body of state_width slots.

    New slots are zero padded and labelled DERIVED. Zero is exact here, not
    a placeholder: grown cond_gain and cond_in columns start at zero, so
    the widened vector is function preserving until training wakes them.
    A state_width below 54 is rejected; producers never truncate.
    """
    if isinstance(state_width, bool) or not isinstance(state_width, int):
        raise ValueError("state_width must be an integer")
    if state_width < 54:
        raise ValueError("state_width below 54 would truncate producer slots")
    values = [_finite(v, "condition54 value") for v in condition54]
    if len(values) != 54:
        raise ValueError(f"condition54 must have 54 slots, got {len(values)}")
    if any(v < -1.0 or v > 1.0 for v in values):
        raise ValueError("condition54 values must be in [-1, 1]")
    padded = state_width - 54
    return {
        "condition": values + [0.0] * padded,
        "label": "DERIVED",
        "source_width": 54,
        "state_width": state_width,
        "padded_slots": padded,
    }

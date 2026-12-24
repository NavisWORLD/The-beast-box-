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
         "condition54 receipt block condition54_bands.B5 (appetite cycle, "
         "onyxx cycle, world tick chain receipt)",
         "event batch older than 30s is stale and records ABSENT, values null"),
    _row("band.B6.world", "tanh(4 * field differential) per world field, see world_band",
         (-1.0, 1.0), "DERIVED", "beastbox/sensor_registry.py world_band",
         "condition54 receipt block condition54_bands.B6 (appetite cycle, "
         "onyxx cycle, world tick chain receipt)",
         "fields older than 30s are stale and record ABSENT, values null; "
         "first tick differential is zeros by definition"),
    _row("temperature.entropy",
         "HER54 entropy54 in nats divided by ln(54), q = clamp(entropy, 0, 1)",
         (0.0, 1.0), "DERIVED",
         "world/her54_oscillator.py HER54Engine.snapshot entropy54, "
         "normalized by beastbox/sensor_registry.py her54_entropy_normalized",
         "temperature_law sampling temperature on the onyxx cycle receipt",
         "older than 5s is stale and excluded; genuine 0.0 stays 0.0"),
    _row("temperature.introspection",
         "UNAVAILABLE: no GitHub origin defines this scalar; the kit "
         "introspection_level is unlabelled with no producer math in GitHub",
         (0.0, 1.0), "ABSENT", "none in GitHub (kit serving scalar only)",
         "temperature_law calm term only when a caller supplies a labelled "
         "fresh value; unavailable means calm term 0, never a fake 0.5",
         "older than 5s is stale and excluded"),
    _row("legacy_physics12.D2_D3",
         "D2 = phi*E/c^2*1e17 and D3 = phi*E duplicate one formula: "
         "D2 = D3 * 1e17/c^2, and after declared-max normalization the two "
         "normalized values are identical for E in [0, 1]",
         (-1.0, 1.0), "DERIVED",
         "beastbox/signal_fusion.py source_from_legacy_physics12 "
         "(LEGACY_D2_MAX, LEGACY_POSITIVE_MAX, channel_contract)",
         "legacy physics12 fusion source; resolution is documentation plus "
         "provenance flag, values and mask unchanged, no behavior change",
         "historical compatibility replay only, never current perception"),
)

REGISTRY_BY_NAME = {row["name"]: row for row in REGISTRY}

BAND_FRESH_S = 30.0
TEMPERATURE_FRESH_S = 5.0
TEMPERATURE_BOUNDS = (0.30, 0.95)

# Exact pointer for the D2 equals D3 duplicate (2026-12-21 census item).
# Raw D2 and D3 are one formula at two scales, and the declared maxima in
# beastbox/signal_fusion.py scale by the same factor, so the normalized
# channels carry identical information. Resolution: named here and in the
# fusion provenance; values and mask are unchanged because removing or
# masking a channel would change fusion projections and needs its own
# receipted behavior change with owner review.
D2_D3_DUPLICATE = {
    "channels": ["D2", "D3"],
    "raw_formulas": {"D2": "phi*E/c^2*1e17", "D3": "phi*E"},
    "relation": "D2 = D3 * 1e17/c^2",
    "normalized": "identical after declared-max normalization for E in [0, 1]",
    "pointer": "beastbox/signal_fusion.py source_from_legacy_physics12",
    "resolution": "documented duplicate, provenance flagged, "
                  "no behavior change",
    "label": "DERIVED",
}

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


def _age_s(value: Any, name: str) -> float | None:
    if value is None:
        return None
    age = _finite(value, name)
    if age < 0:
        raise ValueError(f"{name} must be nonnegative")
    return age


def _absent_band(band: str, keys, *, stale: bool, age_s) -> dict[str, Any]:
    return {"band": band, "label": "ABSENT", "keys": list(keys),
            "values": None, "bounds": [-1.0, 1.0],
            "stale": stale, "age_s": age_s}


def condition54_bands_receipt(prev_fields, curr_fields, game_events=None,
                              *, game_age_s=None,
                              field_age_s: float = 0.0) -> dict[str, Any]:
    """B5 game and B6 world DERIVED bands for a condition54 receipt.

    A band with no input, or input older than BAND_FRESH_S, records ABSENT
    with values null. Stale or missing input never becomes a zero vector:
    a genuine zero differential or zero event batch is data and stays zero
    only when the producer actually ran on fresh input.
    """
    game_age = _age_s(game_age_s, "game_age_s")
    field_age = _age_s(field_age_s, "field_age_s")
    if game_events is None or (game_age is not None
                               and game_age > BAND_FRESH_S):
        b5 = _absent_band("B5", GAME_BAND_KEYS,
                          stale=game_events is not None, age_s=game_age)
    else:
        b5 = {**game_band(game_events), "bounds": [-1.0, 1.0],
              "stale": False, "age_s": game_age}
    if curr_fields is None or (field_age is not None
                               and field_age > BAND_FRESH_S):
        b6 = _absent_band("B6", WORLD_BAND_FIELDS,
                          stale=curr_fields is not None, age_s=field_age)
    else:
        b6 = {**world_band(prev_fields, curr_fields),
              "bounds": [-1.0, 1.0], "stale": False, "age_s": field_age}
    present = [b for b in (b5, b6) if b["label"] == "DERIVED"]
    return {
        "schema": "beastbox-condition54-bands-v1",
        "label": "DERIVED" if present else "ABSENT",
        "fresh_window_s": BAND_FRESH_S,
        "B5": b5,
        "B6": b6,
    }


def her54_entropy_normalized(entropy54_nats: Any) -> float:
    """Normalize HER54 entropy54 (nats, max ln(54)) into [0, 1].

    Origin: world/her54_oscillator.py snapshot, Shannon entropy of the
    absolute condition54 state mass. DERIVED, never a perception claim.
    """
    value = _finite(entropy54_nats, "entropy54")
    if value < 0:
        raise ValueError("entropy54 must be nonnegative")
    return min(1.0, max(0.0, value / math.log(54.0)))


def temperature_law(base_temperature: Any, entropy: Any = None,
                    introspection: Any = None, *, age_s: float = 0.0,
                    entropy_origin: str = "caller supplied, labelled DERIVED",
                    introspection_origin: str | None = None) -> dict[str, Any]:
    """Kit temperature law (RK-G13) with honest scalar origins.

    q = clamp(entropy, 0, 1)
    calm = -0.10 * (clamp(introspection, 0, 1) - 0.5), in [-0.05, 0.05]
    T = clamp(base + (q - 0.5) * 0.36 + calm, 0.30, 0.95)

    Entropy origin in GitHub is HER54 entropy54 normalized by ln(54).
    Introspection has no GitHub origin and is UNAVAILABLE unless a caller
    supplies a labelled fresh value; unavailable contributes calm term 0
    and is never replaced by 0.5. A genuine 0.0 entropy stays q = 0.0 and
    a genuine 0.0 introspection gives calm = +0.05. Input older than
    TEMPERATURE_FRESH_S is stale, excluded, and returns UNAVAILABLE with
    temperature null instead of a stale or base temperature. The result
    feeds sampling temperature only, never the model forward pass, and
    claims no perception.
    """
    base = _finite(base_temperature, "base_temperature")
    age = _age_s(age_s, "age_s")
    block: dict[str, Any] = {
        "schema": "beastbox-temperature-law-v1",
        "label": "DERIVED",
        "formula": "q=clamp(entropy,0,1); "
                   "calm=-0.10*(clamp(introspection,0,1)-0.5); "
                   "T=clamp(base+(q-0.5)*0.36+calm,0.30,0.95)",
        "bounds": list(TEMPERATURE_BOUNDS),
        "base_temperature": base,
        "fresh_window_s": TEMPERATURE_FRESH_S,
        "age_s": age,
        "entropy_origin": entropy_origin,
        "introspection_origin": introspection_origin,
        "consumer": "sampling temperature only, never model forward pass",
    }
    if entropy is None or (age is not None and age > TEMPERATURE_FRESH_S):
        return {**block, "status": "UNAVAILABLE", "temperature": None,
                "q": None, "calm": None,
                "entropy_status": ("UNAVAILABLE" if entropy is None
                                   else "STALE_EXCLUDED"),
                "introspection_status": "UNAVAILABLE"
                if introspection is None else "STALE_EXCLUDED"}
    q = min(1.0, max(0.0, _finite(entropy, "entropy")))
    if introspection is None:
        calm = 0.0
        introspection_status = "UNAVAILABLE"
    else:
        clamped = min(1.0, max(0.0, _finite(introspection, "introspection")))
        calm = -0.10 * (clamped - 0.5)
        introspection_status = "DERIVED"
    lo, hi = TEMPERATURE_BOUNDS
    temperature = min(hi, max(lo, base + (q - 0.5) * 0.36 + calm))
    return {**block, "status": "DERIVED", "temperature": temperature,
            "q": q, "calm": calm, "entropy_status": "DERIVED",
            "introspection_status": introspection_status}

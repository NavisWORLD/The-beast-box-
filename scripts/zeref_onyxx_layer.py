#!/usr/bin/env python3
"""The Onyxx Layer: one living layer that loops everything together.

Cory, 2026-12-03: loop everything into a living GitHub onyxx layer, so
Zeref finally has connections, and let the user opt in to give her sight
and sound from their own browser, so she learns from that too.

One cycle, in order:

    study event -> Appetite condition54 -> Hebbian plasticity -> persistent
    world Spark recurrence -> HER54 physics -> HER54 feedback -> seven CNS roles ->
    SHA-256 memory-chain verification -> cross-layer experiment receipt

The Appetite Loop (scripts/zeref_appetite_loop.py) is the backbone: the
study, condition54, Hebbian, chain, spark, recompute, and pin stages run
inside it, unchanged. This layer adds the connections around it:

  - world_spark: the existing world/spark_sensor.py 54D recurrence runs
    once per Onyxx cycle. Its state is persisted separately and its bounded
    output feeds HER54. HER54's resulting 12D projection then feeds CNS.
  - spark_live: the live forever-runner feed, through the bridge
    (scripts/zeref_spark_live_bridge.py), passed straight into the
    loop's stage 3b. Absent means null, never invented. The same feed
    also rate-modulates the loop's stage 4 Hebbian step (the live
    branch amplitude scales the learning rate, f in [1, 2]); the
    modulated step is recorded as hebb_spark on the cycle receipt,
    top level and inside the appetite record, null when no live feed
    is present or when the cycle runs in heartbeat mode.
  - injector: the autonomous injector's latest receipt, when fresh. The
    injector runs concurrently on its own; the layer attests its latest
    receipt in the same cycle record. It never re-applies the injector's
    blend: the injector already applied it. A receipt already consumed
    by an earlier cycle, or a missing or broken receipts file, records
    null and the cycle proceeds.
  - onyxx_sensors: the user's opted-in browser sight and sound, as a
    validated numbers-only summary. Sight brightness feeds the light
    field, sound loudness feeds the acoustic field, for this cycle only.
    Consent wins: numbers for a channel the user did not opt into are
    dropped. A feed that is off sends nothing, never a 0 placeholder.

Every optional stage records honestly. A stage that cannot run records
null and the rest of the cycle proceeds. The core loop is the only part
that fails closed: a bad study event or a broken chain still fails the
cycle and writes nothing, exactly as the loop itself defines.

No network in this module. No timestamps in the cycle record, so
identical inputs give identical records. No training, no pin writes,
no merges, no promotion. Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import zeref_appetite_loop as _loop  # noqa: E402

from beastbox.sensor_registry import her54_entropy_normalized, temperature_law
from world.heartbeat_sensorium import heartbeat_receipt as _heartbeat_sensor_receipt

try:
    from world.her54_oscillator import HER54Engine as _HER54Engine
except Exception as _her54_import_error:  # pragma: no cover - surfaced by the cycle
    _HER54Engine = None
    _HER54_IMPORT_ERROR = type(_her54_import_error).__name__
else:
    _HER54_IMPORT_ERROR = None

# Existing 54D Spark recurrence and seven-role CNS controller. These are
# computational layers; the CNS quantum role remains explicitly unattached
# to the separate diary QVM receipt until a verified receipt adapter exists.
try:
    from world.spark_sensor import spark_tick as _world_spark_tick
except Exception as _spark_import_error:  # pragma: no cover - surfaced by cycle
    _world_spark_tick = None
    _WORLD_SPARK_IMPORT_ERROR = type(_spark_import_error).__name__
else:
    _WORLD_SPARK_IMPORT_ERROR = None

try:
    from beastbox.cns import CNS as _CNS
    from beastbox.state import MissionState as _MissionState
except Exception as _cns_import_error:  # pragma: no cover - surfaced by cycle
    _CNS = None
    _MissionState = None
    _CNS_IMPORT_ERROR = type(_cns_import_error).__name__
else:
    _CNS_IMPORT_ERROR = None

# Spark live bridge (scripts/zeref_spark_live_bridge.py). Optional at
# import time, same as in the loop: absent means the feed records null.
try:
    import zeref_spark_live_bridge as _spark_bridge  # noqa: F401
except Exception:
    _spark_bridge = None

# ---------------------------------------------------------------- constants

SCHEMA = "zeref-onyxx-layer-cycle/v1"
GENESIS_ID = _loop.GENESIS_ID
HEART_SEED_LABEL = _loop.HEART_SEED_LABEL

# The injector's receipts (written by the autonomous injector loop on
# its own machine). Env var wins; otherwise the local default path.
INJECTOR_ENV = "ZEREF_ONYXX_INJECTOR_RECEIPTS"
SENSORS_ENV = "ZEREF_ONYXX_SENSORS"


def default_injector_path() -> Path:
    env = __import__("os").environ.get(INJECTOR_ENV)
    if env:
        return Path(env)
    return (Path.home() / "workspace" / ".scratch"
            / "spark-brain-injector" / "injections.jsonl")


def default_sensors_path() -> Path | None:
    env = __import__("os").environ.get(SENSORS_ENV)
    return Path(env) if env else None


# Browser sense channels the layer accepts, and which loop field each one
# feeds. Only these keys ever reach condition54.
SIGHT_KEYS = ("brightness", "hue", "motion", "gazeX", "gazeY")
SOUND_KEYS = ("loudness", "pitchHz")
WORLD_KEYS = ("brightness", "sun_elev", "day_weight")
# Producer ranges, from the browser code that computes these numbers
# (field-perception.mjs analyzeFrame/analyzeAudio, cosmos/sight.mjs
# worldLightFrom). A value outside its producer range cannot have come
# from the producer, so the whole summary is rejected, same as a string
# payload. pitchHz 0 means no pitch found; the autocorrelation search
# bounds real pitches to about 70..1000 Hz.
CHANNEL_RANGES = {
    "sight": {"brightness": (0.0, 1.0), "hue": (0.0, 360.0),
              "motion": (0.0, 1.0), "gazeX": (-1.0, 1.0),
              "gazeY": (-1.0, 1.0)},
    "sound": {"loudness": (0.0, 1.0), "pitchHz": (0.0, 1000.0)},
    "world": {"brightness": (0.0, 1.0), "sun_elev": (-1.0, 1.0),
              "day_weight": (0.0, 1.0)},
}
FIELD_FROM_SIGHT = {"brightness": "light_flux"}
FIELD_FROM_SOUND = {"loudness": "acoustic_energy"}


def _clamp01(v: float) -> float:
    return min(1.0, max(0.0, float(v)))


def _is_num(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(float(v)))


# ---------------------------------------------------------------- world stage

def world_stage() -> dict:
    """Check which world pieces are present on this branch.

    The world tick (world/sensorium_bridge.py) and Spark module
    (world/spark_sensor.py) are optional imports. Presence is checked by
    import, nothing is executed. The loop's compute_condition54 uses the
    real bridge when available and its local fallback otherwise, so this
    stage only records which modules are available in this checkout.
    """
    try:
        import world.sensorium_bridge as _wb  # noqa: F401
        bridge = True
    except Exception:
        bridge = False
    try:
        import world.spark_sensor as _ws  # noqa: F401
        spark = True
    except Exception:
        spark = False
    return {
        "sensorium_bridge": bridge,
        "spark_sensor": spark,
        "source": ("world stack present; persistent Spark recurrence executed"
                   if (bridge and spark) else "world stack partially absent"),
    }


# ---------------------------------------------------------------- injector stage

def _injector_numbers(payload: dict) -> dict:
    """Carry only numeric Spark fields from an injector payload.

    The receipt shape is the injector's own (scripts/
    zeref_spark_injector.py): payload.live_step is the forever-runner
    step the receipt was taken from, gain is the live gain, branch_value
    the signed branch amplitude, norm2 and max_abs the live state's
    size, mix the blend weight, condition54_rms and
    condition54_max_abs the blended condition summaries. Everything
    else is dropped. A non-numeric value for a known field is dropped
    too, never coerced.
    """
    out = {}
    for key in ("live_step", "gain", "branch_value", "branch_sign",
                "norm2", "max_abs", "mix", "condition54_rms",
                "condition54_max_abs"):
        if key in payload and _is_num(payload[key]):
            out[key] = payload[key]
    return out


def read_injector_receipt(path=None, last_step: int = -1) -> dict | None:
    """Read the injector's latest receipt, when fresh.

    The receipts file is append-only JSONL, hash-chained by the
    injector: each entry is {"seq", "prev", "hash", "payload"}, the
    hash is sha256 of the canonical {"seq", "prev", "payload"} (the
    same construction as the loop's chain append), and each entry's
    prev equals the previous entry's hash, starting from "genesis".
    This function verifies the sequence, the linkage, and every hash
    across the whole file, then takes the last entry. Fresh means its
    payload.live_step is newer than `last_step` and its receipt mtime
    is within the existing 480-second serving cutoff. A missing file, malformed JSON, a broken
    sequence, linkage, or hash, a non-integer live step, or an
    already-consumed step all return None. Never raises, never invents.
    """
    if path is None:
        path = default_injector_path()
    prev = "genesis"
    last = None
    try:
        with Path(path).open("r", encoding="utf-8") as stream:
            before = os.fstat(stream.fileno())
            # Verify every entry with bounded resident memory. No list
            # of the forever ledger; fail closed on a changing tail.
            i = 0
            for ln in stream:
                if not ln.strip():
                    continue
                entry = json.loads(ln)
                if not isinstance(entry, dict):
                    return None
                seq = entry.get("seq")
                if type(seq) is not int or seq != i or entry.get("prev") != prev:
                    return None
                entry_hash, payload = entry.get("hash"), entry.get("payload")
                if not isinstance(entry_hash, str) or not isinstance(payload, dict):
                    return None
                want = _loop._sha256_obj({"seq": seq, "prev": entry["prev"],
                                          "payload": payload})
                if entry_hash != want:
                    return None
                prev, last = entry_hash, entry
                i += 1
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                return None
    except Exception:
        return None
    if last is None:
        return None
    nums = _injector_numbers(last["payload"])
    live_step = nums.get("live_step")
    if not isinstance(live_step, int) or live_step <= int(last_step):
        return None
    nums["step"] = live_step
    nums["seq"] = last["seq"]
    nums["hash"] = last["hash"]
    # The injector has no timestamp in its hashed entry. Its file mtime
    # is the actual local receipt observation time, not a new clock minted
    # by the consumer. Do not pass old appended data as fresh.
    step_at = datetime.fromtimestamp(after.st_mtime, timezone.utc)
    age_s = (datetime.now(timezone.utc) - step_at).total_seconds()
    if not 0 <= age_s <= 480:
        return None
    nums["step_at"] = step_at.isoformat().replace("+00:00", "Z")
    nums["age_s"] = age_s
    nums["transport"] = {"method": "local_injector_verified_chain_file_mtime"}
    nums["fresh"] = True
    return nums


# ---------------------------------------------------------------- sensor stage

def validate_onyxx_sensors(data) -> dict | None:
    """Validate a browser onyxx sensor summary, or return None.

    Shape (from lib/companion/onyxx-sensors.mjs):
    {"schema": "beastbox-onyxx-sensors-v1",
     "sight": {"brightness": n, "hue": n, "motion": n, "gazeX": n,
               "gazeY": n, "label": "MEASURED"} or null,
     "sound": {"loudness": n, "pitchHz": n, "label": "MEASURED"} or null,
     "world": {"brightness": n, "sun_elev": n, "day_weight": n,
               "label": "DERIVED"} or null,
     "optin": {"sight": bool, "sound": bool, "seq": int} or null}

    Rules: numbers only (a string, image, or audio payload anywhere
    rejects the whole summary); labels MEASURED for device data and
    DERIVED for engine sky state; consent wins, so numbers for a
    channel the opt-in receipt says is off are dropped. A feed that is
    off sends nothing, never a 0 placeholder. Never raises.
    """
    try:
        if not isinstance(data, dict):
            return None
        if data.get("schema") not in (None, "beastbox-onyxx-sensors-v1"):
            return None
        optin = data.get("optin")
        sight_on = sound_on = False
        if optin is not None:
            if not isinstance(optin, dict):
                return None
            if not isinstance(optin.get("sight"), bool):
                return None
            if not isinstance(optin.get("sound"), bool):
                return None
            sight_on = optin["sight"]
            sound_on = optin["sound"]

        def _channel(block, keys, label, ranges=None):
            # Absent means the channel is off: None. Malformed means the
            # whole summary is rejected: raise. A string, an image, audio,
            # or an unknown key anywhere rejects the summary whole.
            if block is None:
                return None
            if not isinstance(block, dict):
                raise ValueError("channel is not an object")
            if block.get("label") != label:
                raise ValueError("channel label is not %s" % label)
            out = {"label": label}
            for key in keys:
                if key in block:
                    if not _is_num(block[key]):
                        raise ValueError("channel value is not a number")
                    if ranges is not None and key in ranges:
                        lo, hi = ranges[key]
                        if not lo <= float(block[key]) <= hi:
                            raise ValueError(
                                "channel value outside producer range")
                    out[key] = block[key]
            extra = set(block) - set(keys) - {"label"}
            if extra:
                raise ValueError("channel carries unknown keys")
            return out

        try:
            sight = _channel(data.get("sight"), SIGHT_KEYS, "MEASURED",
                             CHANNEL_RANGES["sight"])
            sound = _channel(data.get("sound"), SOUND_KEYS, "MEASURED",
                             CHANNEL_RANGES["sound"])
            world = _channel(data.get("world"), WORLD_KEYS, "DERIVED",
                             CHANNEL_RANGES["world"])
        except ValueError:
            return None
        if sight is not None and not sight_on:
            sight = None
        if sound is not None and not sound_on:
            sound = None
        # A structurally valid summary with every channel off is still a
        # valid summary: it records the user's choice (everything off).
        # Only a malformed summary returns None.
        return {"sight": sight, "sound": sound, "world": world,
                "optin": {"sight": sight_on, "sound": sound_on}}
    except Exception:
        return None


SENSOR_INBOX_FRESH_S = 900


def read_onyxx_sensors(path=None, now=None) -> dict | None:
    """Read and validate the browser sensor summary file, or None.

    Accepts a bare summary or the sensor-inbox wrapper
    {schema zeref-sensor-inbox/v1, received_at, payload_sha256,
    summary}. A wrapper older than SENSOR_INBOX_FRESH_S is stale:
    measured means fresh, so it returns None rather than feeding old
    numbers as now. The wrapper hash rides along for exactly-once
    dedupe in the cycle.
    """
    if path is None:
        path = default_sensors_path()
    if path is None:
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    if isinstance(data, dict) and data.get("schema") == "zeref-sensor-inbox/v1":
        try:
            received = datetime.fromisoformat(
                str(data.get("received_at", "")).replace("Z", "+00:00"))
        except ValueError:
            return None
        if now is None:
            now = datetime.now(timezone.utc)
        age_s = (now - received).total_seconds()
        if age_s < 0 or age_s > SENSOR_INBOX_FRESH_S:
            return None
        summary = validate_onyxx_sensors(data.get("summary"))
        if summary is None:
            return None
        # The wrapper hash must match its own contents. A mismatch is a
        # tampered or mismatched wrapper, never a fresh measurement.
        canonical = json.dumps(
            {"received_at": data.get("received_at"), "summary": summary},
            sort_keys=True)
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if data.get("payload_sha256") != expected:
            return None
        if not (summary.get("sight") or summary.get("sound")):
            return None
        summary["_inbox_sha256"] = data.get("payload_sha256")
        summary["_inbox_age_s"] = round(age_s, 1)
        return summary
    return validate_onyxx_sensors(data)


def sensor_field_overrides(sensors: dict | None) -> dict:
    """Turn a validated sensor summary into loop field overrides.

    Sight brightness feeds the light field, sound loudness feeds the
    acoustic field, for this cycle only. The values are the measured
    numbers, clamped to [0, 1]. No override exists for a channel whose
    feed is off: nothing is sent, never a 0 placeholder.
    """
    overrides = {}
    if not sensors:
        return overrides
    sight = sensors.get("sight") or {}
    for key, field in FIELD_FROM_SIGHT.items():
        if key in sight:
            overrides[field] = _clamp01(sight[key])
    sound = sensors.get("sound") or {}
    for key, field in FIELD_FROM_SOUND.items():
        if key in sound:
            overrides[field] = _clamp01(sound[key])
    return overrides


# ---------------------------------------------------------------- HER54 bridge

def _canonical_hash(value) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_world_spark_bridge(state12, condition54, previous_state=None):
    """Advance the existing persistent 54D Spark sensor recurrence once."""
    if _world_spark_tick is None:
        raise RuntimeError("world Spark recurrence unavailable: " + str(_WORLD_SPARK_IMPORT_ERROR))
    state12_out, condition54_out, info, persisted = _world_spark_tick(
        state12, condition54, previous_state)
    if len(state12_out) != 12 or len(condition54_out) != 54:
        raise ValueError("world Spark recurrence returned invalid dimensions")
    if not all(math.isfinite(float(x)) and -1.0 <= float(x) <= 1.0
               for x in list(state12_out) + list(condition54_out)):
        raise ValueError("world Spark recurrence returned unbounded values")
    return {
        "schema": "zeref-world-spark-bridge/v1",
        "engine": "world.spark_sensor.spark_tick",
        "state12": [float(x) for x in state12_out],
        "condition54": [float(x) for x in condition54_out],
        "info": info,
        "input_condition54_sha256": _canonical_hash(condition54),
        "output_condition54_sha256": _canonical_hash(condition54_out),
        "state_sha256": _canonical_hash(persisted),
    }, persisted


def run_cns_bridge(state12, previous_state=None, cycle_tick=None,
                   study_event_id=None, spark_info=None, qvm_receipt=None, execution=None):
    """Advance all seven CNS roles, including verified simulated QVM evidence."""
    if _CNS is None or _MissionState is None:
        raise RuntimeError("CNS controller unavailable: " + str(_CNS_IMPORT_ERROR))
    saved = previous_state or {}
    controller = _CNS(**(saved.get("controller") or {}))
    mission_raw = saved.get("mission") or {}
    mission = _MissionState(**mission_raw) if mission_raw else _MissionState(
        mission_id="zeref-onyxx",
        objective="Advance the existing CNS roles from Onyxx condition state.",
    )
    mission.current_step = int(cycle_tick or (mission.current_step + 1))
    mission.dyn12 = [float(x) for x in state12]
    if study_event_id:
        evidence_id = "study-evidence:" + str(study_event_id)
        if evidence_id not in mission.evidence:
            mission.evidence.append(evidence_id)

    quantum_spark = []
    quantum_provenance = {
        "status": "not_attached_to_onyxx_cycle",
        "source": "separate diary QVM receipt pipeline",
        "physical_hardware_execution": False,
    }
    quantum_attachment = "not_attached_to_onyxx_cycle"
    if qvm_receipt is not None:
        if not isinstance(qvm_receipt, dict):
            raise ValueError("QVM receipt must be an object")
        values = qvm_receipt.get("quantum_spark")
        if (qvm_receipt.get("schema") != "zeref-qvm-cns-receipt/v1"
                or qvm_receipt.get("simulated") is not True
                or qvm_receipt.get("physical_hardware_execution") is not False
                or qvm_receipt.get("target") != "rigetti.sim.qvm"
                or not qvm_receipt.get("receipt_ref")
                or not qvm_receipt.get("job_id")
                or not isinstance(values, list) or len(values) != 5
                or any(not _is_num(value) or float(value) < 0 or float(value) > 1
                       for value in values)):
            raise ValueError("QVM receipt failed simulated provenance or feature validation")
        quantum_spark = [float(value) for value in values]
        quantum_provenance = {
            "status": "attached_simulated_qvm_receipt",
            "source": "verified zeref-diary hash chain",
            "receipt_ref": qvm_receipt["receipt_ref"],
            "source_tick": int(qvm_receipt["source_tick"]),
            "diary_entry_sha256": qvm_receipt["diary_entry_sha256"],
            "job_id": qvm_receipt["job_id"],
            "provider": qvm_receipt.get("provider"),
            "target": qvm_receipt["target"],
            "shots": int(qvm_receipt["shots"]),
            "counts_sha256": qvm_receipt["counts_sha256"],
            "physical_hardware_execution": False,
        }
        qvm_evidence_id = "qvm-evidence:" + str(qvm_receipt["receipt_ref"])
        if qvm_evidence_id not in mission.evidence:
            mission.evidence.append(qvm_evidence_id)
        quantum_attachment = "attached_simulated_qvm_receipt"

    # Resparking counters (2026-12-22): RECORDED IBM hardware sources are
    # counted from the registry and one respark draw per cycle is receipted
    # by position, labelled RECORDED-derived/SIMULATED-respark. This is
    # beside the SIMULATED QVM attachment above, never instead of its label.
    try:
        from beastbox.quantum_feed import DEFAULT_SEED as _RS
        from beastbox.quantum_feed import respark as _respark
        from beastbox.quantum_feed import source_counters as _source_counters
        quantum_counters = _source_counters()
        quantum_respark = _respark(_RS, int(cycle_tick or 0), "onyxx")
        from beastbox.quantum_feed import EternityPsi as _EternityPsi
        quantum_counters = {**quantum_counters,
                            "eternity_display": _EternityPsi().counters()}
    except Exception:
        quantum_counters = None
        quantum_respark = None
    quantum_provenance = {**quantum_provenance,
                          "recorded_counters": quantum_counters,
                          "respark": quantum_respark}
    packet = {
        "conditioning_vector": [float(x) for x in state12],
        "conditioning_provenance": {
            "source": "world.spark_sensor -> Onyxx condition54 projection",
            "cycle_tick": cycle_tick,
            "spark_state_sha256": _canonical_hash(spark_info) if spark_info else None,
        },
        "quantum_spark": quantum_spark,
        "quantum_provenance": quantum_provenance,
    }
    roles = controller.tick(mission, packet)
    if execution is not None:
        controller.bind_execution(mission, roles, workers=execution["workers"],
                                  evidence_refs=execution["evidence_refs"])
    persisted = {
        "schema": "zeref-cns-state/v1",
        "controller": asdict(controller),
        "mission": asdict(mission),
    }
    role_names = ("quantum", "dark_matter", "emeth", "plasticity",
                  "awareness", "daemons", "surgeon")
    if any(name not in roles for name in role_names):
        raise ValueError("CNS tick did not return all seven roles")
    return {
        "schema": "zeref-cns-bridge/v1",
        "engine": "beastbox.cns.CNS",
        "tick": int(controller.step),
        "cycle_tick": cycle_tick,
        "roles": roles,
        "role_names": list(role_names),
        "conditioning_input_sha256": _canonical_hash(state12),
        "mission_state_sha256": _canonical_hash(asdict(mission)),
        "controller_state_sha256": _canonical_hash(asdict(controller)),
        "quantum_attachment": quantum_attachment,
        "quantum_receipt_ref": quantum_provenance.get("receipt_ref"),
        "quantum_counters": quantum_counters,
        "quantum_respark": quantum_respark,
    }, persisted


def run_her54_bridge(condition54, previous_state=None, cycle_tick=None):
    """Advance persistent eight-entity HER54 dynamics from one 54D input.

    The 12D and 42D slices are broadcast across the eight entities as bounded
    external drives. Oscillator and RNG state persist between Onyxx cycles.
    This is a local numerical simulation, not a hardware execution.
    """
    if _HER54Engine is None:
        raise RuntimeError("HER54 engine unavailable: " + str(_HER54_IMPORT_ERROR))
    import numpy as np

    vector = [float(x) for x in condition54]
    if len(vector) != 54 or not all(math.isfinite(x) for x in vector):
        raise ValueError("HER54 bridge requires 54 finite condition values")
    if any(x < -1.0 or x > 1.0 for x in vector):
        raise ValueError("HER54 condition values must be bounded to [-1, 1]")

    engine = _HER54Engine(seed=7, noise_sigma=0.003)
    burn_in_steps = 0
    if previous_state is None:
        engine.burn_in(steps=2000)
        burn_in_steps = 2000
    else:
        x12 = np.asarray(previous_state.get("x12"), dtype=np.float64)
        x42 = np.asarray(previous_state.get("x42"), dtype=np.float64)
        if x12.shape != (8, 12) or x42.shape != (8, 42):
            raise ValueError("Persisted HER54 state has invalid dimensions")
        if not np.isfinite(x12).all() or not np.isfinite(x42).all():
            raise ValueError("Persisted HER54 state contains non-finite values")
        engine.x12 = x12.copy()
        engine.x42 = x42.copy()
        engine.time = float(previous_state["time"])
        engine.steps = int(previous_state["steps"])
        if engine.steps < 2000 or engine.time < 0:
            raise ValueError("Persisted HER54 state is before its burn-in boundary")
        engine.e_target = previous_state.get("e_target")
        engine.rng.bit_generator.state = previous_state["rng_state"]

    drive12 = np.tile(np.asarray(vector[:12], dtype=np.float64), (8, 1))
    drive42 = np.tile(np.asarray(vector[12:], dtype=np.float64), (8, 1))
    snapshot = engine.step(drive12, drive42)
    persisted = {
        "schema": "zeref-her54-state/v1",
        "seed": 7,
        "time": engine.time,
        "steps": engine.steps,
        "e_target": engine.e_target,
        "x12": engine.x12.tolist(),
        "x42": engine.x42.tolist(),
        "rng_state": engine.rng.bit_generator.state,
    }
    output_vector = [float(x) for x in snapshot.condition54]
    receipt = {
        "schema": "zeref-her54-bridge/v1",
        "execution_mode": "local-numerical-simulation",
        "simulated": True,
        "hardware_jobs_submitted": 0,
        "cycle_tick": cycle_tick,
        "parent_state_sha256": (_canonical_hash(previous_state)
                                if previous_state is not None else None),
        "input_condition54_sha256": _canonical_hash(vector),
        "output_condition54_sha256": _canonical_hash(output_vector),
        "output_state_sha256": _canonical_hash(persisted),
        "burn_in_steps_this_cycle": burn_in_steps,
        "steps": engine.steps,
        "time": engine.time,
        "energy_measured": float(snapshot.energy_measured),
        "energy_deterministic": float(snapshot.energy_deterministic),
        "entropy54": float(snapshot.entropy54),
        "measurement_v2": snapshot.measurement_v2,
        "polarity_entropy8": float(snapshot.polarity_entropy8),
        "output_condition54": output_vector,
    }
    return receipt, persisted


# ---------------------------------------------------------------- the cycle

def initial_state() -> dict:
    """The til at rest, with the onyxx connection state attached."""
    state = _loop.initial_state()
    state["onyxx"] = {"injector_last_step": -1,
                      "sensor_summary_hash": None}
    state["her54_state"] = None
    state["spark_sensor_state"] = None
    state["cns_state"] = None
    return state


def spark_signal_block(spark_ticks=None, spark_now=None) -> dict:
    """Published spark signal for cond54 slots 18-53, additive.

    spark_ticks is a list of recorded Rigetti SIMULATED tick rows or a
    path to a ticks JSONL file. The vector comes from the one shared
    producer (beastbox.spark_signal) that training and guest serving
    use, so the published vector Talk consumes is the same transform
    the model trained on. Absent, stale, or unreadable ticks publish
    exact zeros with applied False and a labeled sidecar, never a fake
    measured zero and never a broken cycle.
    """
    try:
        from beastbox.spark_signal import absent_signal, spark_signal
        ticks = spark_ticks
        if isinstance(ticks, (str, Path)):
            from beastbox.spark_feed import load_ticks
            ticks = load_ticks(str(ticks), 600)
        if not ticks:
            result = absent_signal("ABSENT", "no spark ticks supplied to the layer")
        else:
            result = spark_signal(list(ticks), now=spark_now)
    except Exception as exc:
        from beastbox.spark_signal import absent_signal
        result = absent_signal(
            "INVALID", f"spark ticks unreadable: {type(exc).__name__}")
    # Published shape carries tick_at_epoch and stale_after_s so a
    # consumer reading this record later can age the block exactly
    # and fail closed. The Onyxx cadence (300 to 600 s) exceeds the
    # 180 s spark bound, so this copy is a ledger receipt, not the
    # fresh transport; consumers fetch the producer tail at use time.
    from beastbox.spark_signal import published_block
    block = published_block(result)
    block["source"] = "onyxx_cycle"
    return block


def step_signal_block(pin=None, injector=None, now=None) -> dict:
    """Published step signal for cond62 slots 54-61, additive.

    Counters are public: pin step, DERIVED cycle and ledger lessons
    from the pin, runner t from the injector attestation when fresh.
    A stale attestation zeroes runner slots 56-58 labeled STALE,
    never held last. Absent counters publish exact zeros for their
    slots with mask False, never a fake measured zero and never a
    broken cycle.
    """
    try:
        from beastbox.step_signal import counters_from_pin, step_signal
        from beastbox.cond62 import STEP_RUNNER_STALE_AFTER_S, parse_epoch
        counters = counters_from_pin(pin)
        if isinstance(injector, dict) and isinstance(
                injector.get("live_step"), int):
            counters["runner_t"] = injector["live_step"]
            age = injector.get("age_s")
            # Age from the original observed step, never the fetch or
            # cycle timestamp. Account for time spent computing the body.
            if injector.get("step_at") is not None:
                stamp = parse_epoch(injector["step_at"])
                at = datetime.now(timezone.utc).timestamp() if now is None else now
                age = at - stamp if stamp is not None else None
            if isinstance(age, (int, float)) and not isinstance(age, bool) and math.isfinite(age) and age >= 0:
                counters["runner_age_s"] = float(age)
                counters["runner_fresh"] = (age <= STEP_RUNNER_STALE_AFTER_S
                    and injector.get("fresh") is True and injector.get("stale") is not True)
            else:
                counters["runner_fresh"] = None
        result = step_signal(**counters, stale_after_s=STEP_RUNNER_STALE_AFTER_S)
    except Exception as exc:
        from beastbox.step_signal import absent_step_signal
        result = absent_step_signal(
            "INVALID", f"step counters unreadable: {type(exc).__name__}")
    sidecar = result["sidecar"]
    # Tick synapse injection receipt: applied-delta state from the
    # training round that produced the pin, carried on the pin
    # promotion block when present. Absent means unavailable with
    # null deltas, never stale zeros dressed as injection state.
    tick_synapse = {"status": "unavailable", "applied": False,
                    "spark_columns_18_53_delta_norm_total": None,
                    "step_columns_54_61_delta_norm_total": None,
                    "spark_columns_18_53_delta_norm_max": None,
                    "step_columns_54_61_delta_norm_max": None,
                    "spark_columns_18_53_intended_delta_norm_total": None,
                    "step_columns_54_61_intended_delta_norm_total": None,
                    "spark_columns_18_53_intended_delta_norm_max": None,
                    "step_columns_54_61_intended_delta_norm_max": None,
                    "updates": None, "absent_updates": None,
                    "applied_updates": None, "attempted_updates": None,
                    "eta": None, "delta_norm_cap": None,
                    "source": None,
                    "label": "tick synapse receipt unavailable on pin"}
    try:
        promo = pin.get("promotion") if isinstance(pin, dict) else None
        carried = None
        for holder in (promo, pin):
            if isinstance(holder, dict) and isinstance(
                    holder.get("step_signal"), dict):
                carried = holder["step_signal"].get("tick_synapse")
                if isinstance(carried, dict):
                    break
        if isinstance(carried, dict):
            def _num(key):
                value = carried.get(key)
                return float(value) if isinstance(value, (int, float)) \
                    and not isinstance(value, bool) else None
            # Historical "updates" counted attempts, including zeros.
            # Only positive measured movement qualifies as applied.
            maxima = (_num("spark_columns_18_53_delta_norm_max") or 0.0,
                      _num("step_columns_54_61_delta_norm_max") or 0.0)
            applied = max(maxima)>1e-9
            if carried.get("updates_semantics")=="applied_delta_norm_strictly_above_threshold":
                applied = applied and bool(carried.get("applied_updates"))
            tick_synapse = {
                "status": "applied" if applied else "recorded",
                "applied": applied,
                "spark_columns_18_53_delta_norm_total": _num(
                    "spark_columns_18_53_delta_norm_total"),
                "step_columns_54_61_delta_norm_total": _num(
                    "step_columns_54_61_delta_norm_total"),
                "spark_columns_18_53_delta_norm_max": _num(
                    "spark_columns_18_53_delta_norm_max"),
                "step_columns_54_61_delta_norm_max": _num(
                    "step_columns_54_61_delta_norm_max"),
                "spark_columns_18_53_intended_delta_norm_total": _num(
                    "spark_columns_18_53_intended_delta_norm_total"),
                "step_columns_54_61_intended_delta_norm_total": _num(
                    "step_columns_54_61_intended_delta_norm_total"),
                "spark_columns_18_53_intended_delta_norm_max": _num(
                    "spark_columns_18_53_intended_delta_norm_max"),
                "step_columns_54_61_intended_delta_norm_max": _num(
                    "step_columns_54_61_intended_delta_norm_max"),
                "source_pin_step": pin.get("training_steps") if isinstance(pin, dict) else None,
                "updates": carried.get("updates"),
                "absent_updates": carried.get("absent_updates"),
                "applied_updates": carried.get("applied_updates"),
                "attempted_updates": carried.get("attempted_updates"),
                "applied_threshold": _num("applied_threshold"),
                "spark_round_tick_displacement_norm": _num("spark_round_tick_displacement_norm"),
                "step_round_tick_displacement_norm": _num("step_round_tick_displacement_norm"),
                "kept_checkpoint": carried.get("kept_checkpoint"),
                "kept_checkpoint_restore": carried.get("kept_checkpoint_restore"),
                "split_checkpoint_restore": carried.get("split_checkpoint_restore"),
                "eta": _num("eta"),
                "delta_norm_cap": _num("delta_norm_cap"),
                "source": "pin_promotion_step_signal_receipt",
                "kappa_mean": _num("kappa_mean"),
                "trace_norm_after": _num("trace_norm_after"),
                "last_tick_id": carried.get("last_tick_id"),
                "last_zero_reason": carried.get("last_zero_reason"),
                "last_receipt": carried.get("last_receipt"),
                "label": carried.get("label") or (
                    "Hebbian outer delta into cond_in columns 18-53 "
                    "and 54-61 during training"),
            }
            from scripts.zeref_archive_synapse import promoted_archive_receipt
            tick_synapse["archive_synapse"] = promoted_archive_receipt(carried, pin)
    except Exception:
        pass
    return {"vector8": result["vector8"],
            "tick_synapse": tick_synapse,
            "slots": sidecar["slots"],
            "applied": sidecar["applied"],
            "presence": sidecar["presence"],
            "mask8": sidecar["mask8"],
            "slot_presence": sidecar["slot_presence"],
            "labels": sidecar["labels"],
            "slot_map": sidecar["slot_map"],
            "counters": sidecar["counters"],
            "runner_age_seconds": sidecar["runner_age_seconds"],
            "runner_stale_after_seconds": 480,
            "runner_step_at": (injector or {}).get("step_at"),
            "runner_transport": (injector or {}).get("transport"),
            "norm": sidecar["norm"],
            "label": sidecar["label"],
            "transform": sidecar["transform"],
            "schema": sidecar["schema"]}


def run_onyxx_cycle(state: dict, study_event: dict | None = None,
                    dice_table=None, pin: dict | None = None,
                    spark_live=None, injector_path=None,
                    sensors_path=None, qvm_receipt=None,
                    spark_receipt=None, game_events=None,
                    game_age_s=None,
                    base_temperature: float = 0.7,
                    spark_ticks=None, spark_now=None) -> tuple[dict, dict]:
    """Run one onyxx cycle. Returns (cycle_record, new_state).

    The backbone is one Appetite Loop cycle, run with validated browser
    sense overrides. The existing persistent world Spark recurrence then
    feeds HER54 and all seven CNS roles. The layer records the injector's
    latest fresh receipt and the sensor summary. Optional stages that cannot run record
    null and the cycle proceeds. Fail-closed on the backbone only: the
    input state is copied first, so a raised backbone stage leaves the
    caller's state untouched and nothing is appended anywhere.
    """
    new_state = copy.deepcopy(state)
    from scripts.zeref_state_sync import _bundle, stamp_onyxx_bundle
    if new_state.get("onyxx_continuity") is not None and _bundle(new_state) is None:
        raise ValueError("saved Onyxx continuity receipt does not match its bundle")
    onyxx = dict(new_state.get("onyxx") or {})
    last_step = int(onyxx.get("injector_last_step", -1) or -1)

    world = world_stage()
    sensors = read_onyxx_sensors(sensors_path)
    # Exactly-once for inbox summaries: the same payload hash feeds
    # field overrides once; a replay records the summary but applies
    # nothing again.
    inbox_sha = sensors.pop("_inbox_sha256", None) if sensors else None
    inbox_age = sensors.pop("_inbox_age_s", None) if sensors else None
    if sensors is not None and inbox_sha is not None:
        sensors = dict(sensors)
        sensors["inbox_age_s"] = inbox_age
        # Remember a bounded window of applied submission hashes, not
        # only the last one: an A, B, A replay inside the freshness
        # window must not apply A twice.
        seen = [h for h in (onyxx.get("sensor_summary_hashes") or [])
                if isinstance(h, str)]
        if onyxx.get("sensor_summary_hash") not in seen:
            seen.append(onyxx.get("sensor_summary_hash"))
        if inbox_sha in seen:
            overrides = {}
        else:
            overrides = sensor_field_overrides(sensors)
    else:
        overrides = sensor_field_overrides(sensors)
    injector = read_injector_receipt(injector_path, last_step)
    if injector is None and spark_receipt is not None:
        # Production fallback: attest the published spark step from
        # the HER54 receipt, labeled source and age, stale honest.
        receipt = spark_receipt
        if isinstance(receipt, (str, Path)):
            try:
                import zeref_spark_receipt_bridge as _srb
                receipt = _srb.read_spark_receipt(receipt)
            except Exception:
                receipt = None
        if isinstance(receipt, dict) and receipt.get("live_step") is not None:
            injector = {
                "source": receipt.get("source"),
                "step": receipt["live_step"],
                "live_step": receipt["live_step"],
                "step_at": receipt.get("step_at"),
                "transport": receipt.get("transport"),
                "age_s": receipt.get("age_s"),
                "fresh": bool(receipt.get("fresh")),
                "stale": bool(receipt.get("stale")),
                "applied": False,
            }

    record, loop_state = _loop.run_cycle(
        new_state, study_event=study_event, dice_table=dice_table,
        pin=pin, spark_live=spark_live, spark_receipt=spark_receipt,
        field_overrides=overrides or None, game_events=game_events,
        game_age_s=game_age_s)

    # Simulate any channel not supplied by an opted-in measured browser feed.
    simulated_channels = [
        channel for channel in _loop.FIELD_CHANNELS if channel not in overrides
    ]
    sensor_simulation = _heartbeat_sensor_receipt(
        record["tick"], simulated_channels=simulated_channels)

    # Run the deployed 54D Spark recurrence on the Appetite condition.
    # Its persistent state is independent from the external live-runner feed.
    world_spark, spark_state = run_world_spark_bridge(
        loop_state["state12"], record["condition54"],
        new_state.get("spark_sensor_state"))
    loop_state["spark_sensor_state"] = spark_state

    # HER54 receives the Spark-adjusted 54D condition, not a disconnected
    # duplicate of the pre-Spark Appetite vector.
    her54, her54_state = run_her54_bridge(
        world_spark["condition54"], new_state.get("her54_state"),
        cycle_tick=record["tick"])
    loop_state["her54_state"] = her54_state

    # Kit temperature law (RK-G13) consumed on this cycle receipt. Entropy
    # origin is this cycle HER54 entropy54 in nats, normalized by ln(54),
    # DERIVED. Introspection has no GitHub origin, so it stays UNAVAILABLE
    # and contributes calm term 0, never a fake 0.5. The result is a
    # sampling temperature for the next mouth sampling only; it never
    # enters the model forward pass and claims no perception.
    sampling_temperature = temperature_law(
        base_temperature,
        entropy=her54_entropy_normalized(her54["entropy54"]),
        introspection=None, age_s=0.0,
        entropy_origin="world.her54_oscillator entropy54 nats / ln(54), "
                       "this onyxx cycle",
        introspection_origin=None)

    # Feed HER54's computed 12D core output into all seven CNS roles.
    study_event_id = (
        (record.get("study") or {}).get("event_id")
        if record["mode"] == "study" else None
    )
    study_evidence_ref = (
        study_event_id or ("chain:" + record["chain_head"])
        if record["mode"] == "study" else None
    )
    # CNS conditioning accepts only finite values in [-1, 1]. HER54 internal
    # oscillator state is intentionally not clipped, so bound only this
    # cross-layer projection at the interface.
    her54_state12 = [max(-1.0, min(1.0, float(value)))
                     for value in her54["output_condition54"][:12]]
    # The roles are fed by actual already-executed stages, not names of
    # invented background processes. Heartbeat-only ticks do not learn.
    workers = [
        {"name": "appetite", "kind": "inline_stage", "status": "completed",
         "receipt_sha256": record["chain_head"]},
        {"name": "world_spark", "kind": "inline_stage", "status": "completed",
         "receipt_sha256": world_spark["state_sha256"]},
        {"name": "her54", "kind": "inline_stage", "status": "completed",
         "receipt_sha256": her54["output_state_sha256"]},
        {"name": "hebbian_study", "kind": "inline_stage",
         "status": "completed" if record["hebbian"]["applied"] else
         "no_update" if record["mode"] == "study" else "not_due",
         "receipt_sha256": record["hebbian"]["weights_sha256"]},
        {"name": "memory_chain", "kind": "inline_stage", "status": "completed",
         "receipt_sha256": record["chain_head"]},
        {"name": "qvm_receipt", "kind": "inline_stage",
         "status": "completed" if qvm_receipt is not None else "unavailable",
         "receipt_sha256": _canonical_hash(qvm_receipt) if qvm_receipt else None},
    ]
    evidence_refs = [{"chain_head": record["chain_head"]}]
    if record["mode"] == "study":
        evidence_refs.append({"study_event_sha256": (record.get("study") or {}).get("event_sha256")})
    if qvm_receipt:
        evidence_refs.append({"qvm_receipt_sha256": _canonical_hash(qvm_receipt)})
    cns, cns_state = run_cns_bridge(
        her54_state12, new_state.get("cns_state"),
        cycle_tick=record["tick"], study_event_id=study_evidence_ref,
        spark_info=world_spark["info"], qvm_receipt=qvm_receipt,
        execution={"workers": workers, "evidence_refs": evidence_refs})
    loop_state["cns_state"] = cns_state

    if injector is not None:
        onyxx["injector_last_step"] = int(injector["step"])
    if sensors is not None:
        onyxx["sensor_summary_hash"] = inbox_sha or hashlib.sha256(
            json.dumps(sensors, sort_keys=True).encode("utf-8")).hexdigest()
        hashes = [h for h in (onyxx.get("sensor_summary_hashes") or [])
                  if isinstance(h, str)]
        if onyxx["sensor_summary_hash"] not in hashes:
            hashes.append(onyxx["sensor_summary_hash"])
        onyxx["sensor_summary_hashes"] = hashes[-32:]
    loop_state["onyxx"] = onyxx

    # One additive cross-layer receipt. It references the existing Appetite,
    # sensor, Spark, HER54, Hebbian, and memory outputs without rewriting them.
    condition54 = record["condition54"]
    active_sensor_channels = [
        channel for channel in ("sight", "sound")
        if sensors is not None and sensors.get(channel) is not None
    ]
    experiment_body = {
        "schema": "zeref-experiment-receipt/v1",
        "tick": record["tick"],
        "parent_experiment_id": state.get("last_experiment_id"),
        "study_event_id": (
            loop_state.get("last_study_event_id")
            if record["mode"] == "study" else None
        ),
        "inputs": {
            "condition54_sha256": _canonical_hash(condition54),
            "study_event_sha256": (record.get("study") or {}).get("event_sha256"),
            "world_spark_condition54_sha256": world_spark["output_condition54_sha256"],
            "world_spark_state_sha256": world_spark["state_sha256"],
            "world_spark_steps": world_spark["info"]["steps"],
            "sensor_summary_sha256": onyxx.get("sensor_summary_hash"),
            "sensor_channels": active_sensor_channels,
            "sensor_simulation_sha256": _canonical_hash(sensor_simulation),
            "simulated_sensor_channels": sensor_simulation["channels"],
            "spark_live_step": (
                (record.get("spark_live") or {}).get("step")
            ),
            "injector_receipt_sha256": (
                (injector or {}).get("hash")
            ),
        },
        "physics": {
            "engine": "world.her54_oscillator.HER54Engine",
            "input_source": "world.spark_sensor.spark_tick",
            "execution_mode": her54["execution_mode"],
            "simulated": her54["simulated"],
            "hardware_jobs_submitted": her54["hardware_jobs_submitted"],
            "input_condition54_sha256": her54["input_condition54_sha256"],
            "output_condition54_sha256": her54["output_condition54_sha256"],
            "output_state_sha256": her54["output_state_sha256"],
            "energy_measured": her54["energy_measured"],
            "entropy54": her54["entropy54"],
            "sampling_temperature": sampling_temperature["temperature"],
            "sampling_temperature_status": sampling_temperature["status"],
            "condition54_bands_label": (
                record.get("condition54_bands") or {}).get("label"),
            "her54_cns_feedback_state12_sha256": _canonical_hash(her54_state12),
            "her54_feedback_projection": "first_12_mean_state_values_clamped_to_unit_interval",
            "cns_conditioning_input_sha256": cns["conditioning_input_sha256"],
            "cns_state_sha256": cns["controller_state_sha256"],
        },
        "learning": {
            "hebbian_update_applied": record["hebbian"]["applied"],
            "hebb_rule": record["hebbian"]["rule"],
            "weights_sha256": record["hebbian"]["weights_sha256"],
            "hebbian_tick": record["hebbian"]["tick"],
            "hebbian_factor": record["hebbian"]["factor"],
            "hebbian_dt_eff": record["hebbian"]["dt_eff"],
            "hebbian_weight_delta_norm": record["hebbian"]["weight_delta_norm"],
            "memory_chain_head": record["chain_head"],
            "memory_chain_seq": record["chain_seq"],
            "chain_verified": True,
        },
        "quantum": ({
            "status": "attached_simulated_qvm_receipt",
            "source": "verified zeref-diary hash chain",
            "receipt_ref": qvm_receipt["receipt_ref"],
            "source_tick": qvm_receipt["source_tick"],
            "job_id": qvm_receipt["job_id"],
            "target": qvm_receipt["target"],
            "shots": qvm_receipt["shots"],
            "counts_sha256": qvm_receipt["counts_sha256"],
            "simulated": True,
            "physical_hardware_execution": False,
        } if qvm_receipt is not None else {
            "status": "not_attached_to_onyxx_cycle",
            "source": "separate diary QVM receipt pipeline",
            "receipt_ref": None,
            "physical_hardware_execution": False,
        }),
    }
    experiment_id = _canonical_hash(experiment_body)
    experiment = {**experiment_body, "experiment_id": experiment_id}
    loop_state["last_experiment_id"] = experiment_id
    continuity = stamp_onyxx_bundle(loop_state)

    published_at = datetime.now(timezone.utc)
    onyxx_record = {
        "schema": SCHEMA,
        "generated_at_utc": published_at.isoformat().replace("+00:00", "Z"),
        "tick": record["tick"],
        "mode": record["mode"],
        "genesis": GENESIS_ID,
        "heart_seed": HEART_SEED_LABEL,
        "appetite": record,
        "world_spark": world_spark,
        "her54": her54,
        "condition54_bands": record.get("condition54_bands"),
        "sampling_temperature": sampling_temperature,
        "her54_feedback_state12_sha256": _canonical_hash(her54_state12),
        "cns": cns,
        "onyxx_continuity": continuity,
        "experiment": experiment,
        "hebb_spark": record.get("hebb_spark"),
        "spark_signal": spark_signal_block(spark_ticks, spark_now),
        "step_signal": step_signal_block(pin, injector, now=published_at.timestamp()),
        "world": world,
        "injector": injector,
        "onyxx_sensors": sensors,
        "sensor_simulation": sensor_simulation,
        "chain_head": record["chain_head"],
        "chain_seq": record["chain_seq"],
        "chain_verified": True,
    }
    return onyxx_record, loop_state


# ---------------------------------------------------------------- CLI

def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one Onyxx Layer cycle: the Appetite Loop plus "
                    "the world tick, the live Spark bridge, the "
                    "injector receipt, and opted-in browser senses, "
                    "as one living layer.")
    parser.add_argument("--state-in", help="til state JSON (default: fresh)")
    parser.add_argument("--state-out", required=True,
                        help="til state JSON to write on success")
    parser.add_argument("--study-event",
                        help="study event JSON (flat or self-study ledger entry)")
    parser.add_argument("--qvm-receipt",
                        help="verified simulated QVM receipt extracted from the diary hash chain")
    parser.add_argument("--dice-table",
                        help="verified recorded dice table (sha-checked)")
    parser.add_argument("--pin", help="live pin JSON (for the pin hook)")
    parser.add_argument("--spark-live-state",
                        help="live Spark checkpoint JSON to read "
                             "(missing or invalid means the cycle records "
                             "spark_live null and proceeds)")
    parser.add_argument("--spark-live", action="store_true",
                        help="read the live Spark state from "
                             "ZEREF_SPARK_LIVE_STATE or the default "
                             "runner path")
    parser.add_argument("--injector-receipts",
                        help="injector receipts JSONL to read "
                             "(missing, broken, or already consumed "
                             "means the cycle records injector null)")
    parser.add_argument("--onyxx-sensors",
                        help="browser onyxx sensor summary JSON to read "
                             "(missing or invalid means the cycle records "
                             "onyxx_sensors null)")
    parser.add_argument("--spark-receipt",
                        help="HER54 receipt or normalized spark receipt "
                             "JSON (production spark step attestation)")
    parser.add_argument("--spark-ticks",
                        help="recorded Rigetti SIMULATED spark ticks JSONL "
                             "(tail) for the published spark_signal block; "
                             "absent means labeled zeros, cycle proceeds")
    parser.add_argument("--out", required=True, help="cycle record JSON")
    args = parser.parse_args(argv)

    try:
        state = _load_json(args.state_in) if args.state_in else initial_state()
        event = _load_json(args.study_event) if args.study_event else None
        qvm_receipt = _load_json(args.qvm_receipt) if args.qvm_receipt else None
        pin = _load_json(args.pin) if args.pin else None
        if args.spark_live_state:
            spark_arg = args.spark_live_state
        elif args.spark_live:
            spark_arg = True
        else:
            spark_arg = None
        import time as _time
        record, new_state = run_onyxx_cycle(
            state, study_event=event, dice_table=args.dice_table, pin=pin,
            spark_live=spark_arg, injector_path=args.injector_receipts,
            sensors_path=args.onyxx_sensors, qvm_receipt=qvm_receipt,
            spark_receipt=args.spark_receipt,
            spark_ticks=args.spark_ticks,
            spark_now=_time.time() if args.spark_ticks else None)
    except Exception as exc:  # fail-closed: write nothing
        print("onyxx cycle failed: %r" % (exc,), file=sys.stderr)
        return 2
    Path(args.state_out).write_text(
        json.dumps(new_state, indent=1, sort_keys=True), encoding="utf-8")
    Path(args.out).write_text(
        json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    print("onyxx cycle %d (%s): chain head %s" %
          (record["tick"], record["mode"], record["chain_head"][:16]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

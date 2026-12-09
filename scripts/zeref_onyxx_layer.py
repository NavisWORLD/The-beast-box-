#!/usr/bin/env python3
"""The Onyxx Layer: one living layer that loops everything together.

Cory, 2026-12-03: loop everything into a living GitHub onyxx layer, so
Zeref finally has connections, and let the user opt in to give her sight
and sound from their own browser, so she learns from that too.

One cycle, in order:

    study event -> world tick (when present) -> differential loops
    (condition54, fed by the live Spark bridge and by opted-in browser
    senses) -> Hebbian plasticity -> SHA-256 chain append -> recorded
    spark draw -> god-core recompute -> pin check hook -> onyxx receipt

The Appetite Loop (scripts/zeref_appetite_loop.py) is the backbone: the
study, condition54, Hebbian, chain, spark, recompute, and pin stages run
inside it, unchanged. This layer adds the connections around it:

  - world: the world tick and the Spark module, when their branches are
    present. They are not on this branch, so the layer checks for them
    and records the stage as null when absent. The loop's local
    condition54 fallback does the computation until then.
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

No provider job submission. The optional --spark-live path performs one
read-only fetch of the public Spark latest receipt; otherwise no network.
No timestamps in the cycle record, so identical inputs give identical
records. No training, no pin writes, no merges, no promotion. Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import zeref_appetite_loop as _loop  # noqa: E402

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
        "source": ("world stack present" if (bridge or spark)
                   else "absent, local condition54 fallback"),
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
    payload.live_step is newer than `last_step`, the live step the
    layer already consumed. A missing file, malformed JSON, a broken
    sequence, linkage, or hash, a non-integer live step, or an
    already-consumed step all return None. Never raises, never invents.
    """
    if path is None:
        path = default_injector_path()
    try:
        lines = [ln for ln in Path(path).read_text(encoding="utf-8")
                 .splitlines() if ln.strip()]
    except Exception:
        return None
    if not lines:
        return None
    prev = "genesis"
    last = None
    try:
        for i, ln in enumerate(lines):
            entry = json.loads(ln)
            if not isinstance(entry, dict):
                return None
            seq = entry.get("seq")
            if isinstance(seq, bool) or not isinstance(seq, int):
                return None
            if seq != i:
                return None
            if entry.get("prev") != prev:
                return None
            entry_hash = entry.get("hash")
            if not isinstance(entry_hash, str) or not entry_hash:
                return None
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                return None
            want = _loop._sha256_obj({"seq": seq, "prev": entry["prev"],
                                      "payload": payload})
            if entry_hash != want:
                return None
            prev = entry_hash
            last = entry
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

        def _channel(block, keys, label):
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
                    out[key] = block[key]
            extra = set(block) - set(keys) - {"label"}
            if extra:
                raise ValueError("channel carries unknown keys")
            return out

        try:
            sight = _channel(data.get("sight"), SIGHT_KEYS, "MEASURED")
            sound = _channel(data.get("sound"), SOUND_KEYS, "MEASURED")
            world = _channel(data.get("world"),
                             ("brightness", "sun_elev", "day_weight"),
                             "DERIVED")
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


def read_onyxx_sensors(path=None) -> dict | None:
    """Read and validate the browser sensor summary file, or None."""
    if path is None:
        path = default_sensors_path()
    if path is None:
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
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


# ---------------------------------------------------------------- study event selection

def select_latest_study_event(path, last_id=None) -> dict | None:
    """Select the newest valid, not-yet-consumed self-study ledger event.

    Failed searches and narration failures are skipped. If the newest valid
    event was already consumed, return None rather than replaying an older row.
    No text is synthesized and the source ledger is never modified.
    """
    try:
        lines = [line for line in Path(path).read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    except Exception:
        return None
    for line in reversed(lines):
        try:
            event = json.loads(line)
        except Exception:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("status") != "studied" or not isinstance(event.get("taught_row"), dict):
            continue
        try:
            validated = _loop.validate_study_event(event)
        except Exception:
            continue
        if validated is None:
            continue
        event_id = event.get("id")
        if not isinstance(event_id, str) or not event_id:
            continue
        if event_id == last_id:
            return None
        return event
    return None


# ---------------------------------------------------------------- routed Spark feed

def _fetch_spark_latest():
    """Fetch the public latest pointer from the data-only zeref-spark branch."""
    from beastbox.spark_feed import fetch_latest
    return fetch_latest()


def resolve_rigetti_spark_live(now=None, max_age_seconds: float = 90.0):
    """Resolve a fresh successful Azure Rigetti QVM tick into a routed 54D vector.

    The source remains SIMULATED, never a QPU. Failed, stale, or local-sim
    ticks are not promoted into this feed. The route's historical tick time
    is used only after the explicit wall-clock freshness gate passes.
    """
    from beastbox.spark_feed import tick_condition54, age_seconds

    now = time.time() if now is None else float(now)
    latest = _fetch_spark_latest()
    if not isinstance(latest, dict):
        return None, {"state": "missing", "reason": "no public Spark latest receipt"}
    if latest.get("beast_id") != GENESIS_ID or latest.get("simulated") is not True:
        return None, {"state": "invalid", "reason": "Spark identity or simulation label mismatch"}
    if latest.get("target") != "rigetti.sim.qvm":
        return None, {"state": "invalid", "reason": "unexpected Spark target"}
    age = age_seconds(latest, now=now)
    if latest.get("status") != "ok":
        return None, {
            "state": "failed",
            "tick": latest.get("tick"),
            "age_seconds": age,
            "consecutive_failures": latest.get("consecutive_failures"),
            "label": latest.get("label"),
        }
    if age is None or age < 0 or age > float(max_age_seconds):
        return None, {"state": "stale", "tick": latest.get("tick"),
                      "age_seconds": age, "max_age_seconds": float(max_age_seconds)}
    good = latest.get("last_ok")
    if not isinstance(good, dict) or good.get("tick") != latest.get("tick"):
        return None, {"state": "invalid", "reason": "latest tick has no matching successful result"}
    for key in ("at_epoch", "job_id", "shots", "counts", "counts_sha256"):
        if good.get(key) != latest.get(key):
            return None, {"state": "invalid", "reason": "latest and last_ok provenance mismatch: " + key}
    counts = good.get("counts")
    if (not isinstance(counts, dict)
            or not isinstance(good.get("counts_sha256"), str)
            or hashlib.sha256(json.dumps(counts, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
            != good.get("counts_sha256")):
        return None, {"state": "invalid", "reason": "successful count hash mismatch"}
    if (isinstance(good.get("shots"), bool) or not isinstance(good.get("shots"), int)
            or sum(value for value in counts.values() if isinstance(value, int) and not isinstance(value, bool))
            != good.get("shots")
            or any(isinstance(value, bool) or not isinstance(value, int) or value < 0
                   for value in counts.values())):
        return None, {"state": "invalid", "reason": "successful counts do not match shot count"}
    row = {
        "tick": latest["tick"],
        "at_epoch": good.get("at_epoch"),
        "growth_source": {
            "target": latest["target"],
            "job_id": good.get("job_id"),
            "shots": good.get("shots"),
            "counts": good.get("counts"),
        },
    }
    try:
        routed = tick_condition54(row)
        vector = [float(value) for value in routed["cond54"]]
    except Exception as exc:
        return None, {"state": "invalid", "reason": type(exc).__name__}
    if len(vector) != 54 or any(not _is_num(value) or not -1.0 <= float(value) <= 1.0
                                for value in vector):
        return None, {"state": "invalid", "reason": "routed condition54 is not 54 bounded values"}
    provenance = {
        "schema": "zeref-onyxx-rigetti-spark-feed/v1",
        "state": "fresh",
        "source_class": "simulator",
        "simulated": True,
        "label": latest.get("label"),
        "target": latest.get("target"),
        "tick": int(latest["tick"]),
        "job_id": good.get("job_id"),
        "shots": good.get("shots"),
        "counts_sha256": good.get("counts_sha256"),
        "age_seconds": age,
        "routing_receipt_sha256": routed.get("receipt_sha256"),
        "routing_tally": routed.get("tally"),
        "dimensions": 54,
    }
    return {"t": int(latest["tick"]), "N": vector}, provenance


# ---------------------------------------------------------------- the cycle

def initial_state() -> dict:
    """The til at rest, with the onyxx connection state attached."""
    state = _loop.initial_state()
    state["onyxx"] = {"injector_last_step": -1,
                      "sensor_summary_hash": None,
                      "study_event_last_id": None}
    return state


def run_onyxx_cycle(state: dict, study_event: dict | None = None,
                    dice_table=None, pin: dict | None = None,
                    spark_live=None, injector_path=None,
                    sensors_path=None) -> tuple[dict, dict]:
    """Run one onyxx cycle. Returns (cycle_record, new_state).

    The backbone is one Appetite Loop cycle, run with the validated
    browser sense overrides applied to its fields. Around it, the layer
    records the world stage, the injector's latest fresh receipt, and
    the sensor summary itself. Optional stages that cannot run record
    null and the cycle proceeds. Fail-closed on the backbone only: the
    input state is copied first, so a raised backbone stage leaves the
    caller's state untouched and nothing is appended anywhere.
    """
    new_state = copy.deepcopy(state)
    onyxx = dict(new_state.get("onyxx") or {})
    last_step = int(onyxx.get("injector_last_step", -1) or -1)

    world = world_stage()
    sensors = read_onyxx_sensors(sensors_path)
    overrides = sensor_field_overrides(sensors)
    injector = read_injector_receipt(injector_path, last_step)
    spark_live_provenance = None
    if spark_live is True:
        spark_live, spark_live_provenance = resolve_rigetti_spark_live()
    elif spark_live is not None and spark_live is not False:
        spark_live_provenance = {"state": "provided", "source_class": "caller"}
    study_event_id = (study_event.get("id") if isinstance(study_event, dict)
                      and isinstance(study_event.get("id"), str) else None)
    if study_event_id and study_event_id == onyxx.get("study_event_last_id"):
        study_event = None
        study_event_id = None

    record, loop_state = _loop.run_cycle(
        new_state, study_event=study_event, dice_table=dice_table,
        pin=pin, spark_live=spark_live, field_overrides=overrides or None)

    if record.get("mode") == "study" and study_event_id:
        onyxx["study_event_last_id"] = study_event_id
    if injector is not None:
        onyxx["injector_last_step"] = int(injector["step"])
    if sensors is not None:
        onyxx["sensor_summary_hash"] = hashlib.sha256(
            json.dumps(sensors, sort_keys=True).encode("utf-8")).hexdigest()
    loop_state["onyxx"] = onyxx

    onyxx_record = {
        "schema": SCHEMA,
        "tick": record["tick"],
        "mode": record["mode"],
        "genesis": GENESIS_ID,
        "heart_seed": HEART_SEED_LABEL,
        "appetite": record,
        "study_event_id": study_event_id if record.get("mode") == "study" else None,
        "spark_live_provenance": spark_live_provenance,
        "hebb_spark": record.get("hebb_spark"),
        "world": world,
        "injector": injector,
        "onyxx_sensors": sensors,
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
    parser.add_argument("--out", required=True, help="cycle record JSON")
    args = parser.parse_args(argv)

    try:
        state = _load_json(args.state_in) if args.state_in else initial_state()
        event = _load_json(args.study_event) if args.study_event else None
        pin = _load_json(args.pin) if args.pin else None
        if args.spark_live_state:
            spark_arg = args.spark_live_state
        elif args.spark_live:
            spark_arg = True
        else:
            spark_arg = None
        record, new_state = run_onyxx_cycle(
            state, study_event=event, dice_table=args.dice_table, pin=pin,
            spark_live=spark_arg, injector_path=args.injector_receipts,
            sensors_path=args.onyxx_sensors)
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

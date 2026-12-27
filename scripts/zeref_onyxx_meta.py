#!/usr/bin/env python3
"""Publish a timestamped pointer to the latest append-only Onyxx cycle."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path


def _counter(counters, key):
    if not isinstance(counters, dict):
        return None
    value = counters.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _sha256(value, label):
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{label} must be a SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{label} must be hexadecimal") from exc
    return value


EXPECTED_INTERVAL_S = 300
STALE_AFTER_S = 900


def build_meta(record: dict, run_id: str, repository: str, source_commit: str,
               ledger_record_hash: str, ledger_prev_hash: str,
               generated_at: str | None = None,
               ledger_counters: dict | None = None) -> dict:
    if not isinstance(record, dict) or record.get("schema") != "zeref-onyxx-layer-cycle/v1":
        raise ValueError("record is not a Zeref Onyxx cycle")
    if record.get("chain_verified") is not True:
        raise ValueError("cycle hash chain is not verified")
    ledger_record_hash = _sha256(ledger_record_hash, "ledger record hash")
    if ledger_prev_hash != "genesis":
        ledger_prev_hash = _sha256(ledger_prev_hash, "ledger previous hash")
    her54 = record.get("her54") or {}
    world_spark = record.get("world_spark") or {}
    spark_info = world_spark.get("info") or {}
    condition = her54.get("output_condition54") or []
    if not isinstance(condition, list) or len(condition) != 54 or not all(_finite(v) for v in condition):
        raise ValueError("HER54 output condition must contain 54 finite values")
    if not isinstance(world_spark.get("condition54"), list) or len(world_spark["condition54"]) != 54:
        raise ValueError("world Spark output must contain 54 coordinates")
    if not isinstance(world_spark.get("state12"), list) or len(world_spark["state12"]) != 12:
        raise ValueError("world Spark output must contain 12 state coordinates")
    steps = spark_info.get("steps")
    gain = spark_info.get("p")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0 or not _finite(gain):
        raise ValueError("world Spark step count or gain is invalid")
    if not _finite(her54.get("energy_measured")) or not _finite(her54.get("entropy54")):
        raise ValueError("HER54 live measurements are missing")
    if generated_at is None:
        generated_at = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    sensors = record.get("onyxx_sensors")
    sensor_simulation = record.get("sensor_simulation")
    external_spark = (record.get("appetite") or {}).get("spark_live")
    injector = record.get("injector")
    simulated_channels = (
        sensor_simulation.get("channels", [])
        if isinstance(sensor_simulation, dict) else []
    )
    measured_channels = (
        bool((sensors or {}).get("sight") or (sensors or {}).get("sound"))
        if isinstance(sensors, dict) else False
    )
    if simulated_channels and measured_channels:
        sensor_status = "hybrid"
    elif simulated_channels:
        sensor_status = "simulated_heartbeat"
    elif measured_channels:
        sensor_status = "measured"
    else:
        sensor_status = "off"
    # Spark signal block, additive: the published vector36 for cond54
    # slots 18-53 that Talk consumes, copied from the cycle record.
    # Older records without the block report unavailable, never zeros
    # dressed as a live signal.
    spark_signal = record.get("spark_signal")
    if spark_signal is not None:
        if not isinstance(spark_signal, dict):
            raise ValueError("spark_signal block must be an object")
        vector36 = spark_signal.get("vector36")
        if (not isinstance(vector36, list) or len(vector36) != 36
                or not all(_finite(v) and -1.0 <= float(v) <= 1.0
                           for v in vector36)):
            raise ValueError("spark_signal vector36 must hold 36 finite values in [-1, 1]")
        if spark_signal.get("applied") is True and not any(
                float(v) != 0.0 for v in vector36):
            raise ValueError("spark_signal applied true with an all-zero vector36")
        # Age fields ride along so page consumers age the block at
        # read time. The meta cadence exceeds the 180 s spark bound;
        # spark_signal_status is the status at generation, and the
        # block itself says when its tick happened.
        spark_signal = dict(spark_signal)
        for key in ("tick_at_epoch", "tick_age_seconds", "stale_after_s"):
            value = spark_signal.get(key)
            if value is not None and not _finite(value):
                raise ValueError(f"spark_signal {key} must be finite or null")
        spark_signal["generated_at_utc"] = generated_at
    # Step signal block, additive beside spark_signal: vector8 for
    # cond62 slots 54-61 copied from the cycle record, with generated
    # age so consumers can age the runner attestation honestly.
    # Older records without the block report unavailable, never zeros
    # dressed as a live signal.
    step_signal = record.get("step_signal")
    if step_signal is not None:
        if not isinstance(step_signal, dict):
            raise ValueError("step_signal block must be an object")
        vector8 = step_signal.get("vector8")
        if (not isinstance(vector8, list) or len(vector8) != 8
                or not all(_finite(v) and -1.0 <= float(v) <= 1.0
                           for v in vector8)):
            raise ValueError("step_signal vector8 must hold 8 finite values in [-1, 1]")
        step_signal = dict(step_signal)
        tick_synapse = step_signal.get("tick_synapse")
        if tick_synapse is not None and not isinstance(tick_synapse, dict):
            raise ValueError("step_signal tick_synapse must be an object")
        if isinstance(tick_synapse, dict):
            for key in ("spark_columns_18_53_delta_norm_total",
                        "step_columns_54_61_delta_norm_total",
                        "spark_columns_18_53_delta_norm_max",
                        "step_columns_54_61_delta_norm_max"):
                value = tick_synapse.get(key)
                if value is not None and not (_finite(value) and float(value) >= 0):
                    raise ValueError(f"tick_synapse {key} must be a non-negative number or null")
        step_signal["generated_at_utc"] = generated_at
        try:
            born = dt.datetime.fromisoformat(
                generated_at.replace("Z", "+00:00"))
            step_signal["generated_age_seconds"] = max(
                0.0, (dt.datetime.now(dt.timezone.utc) - born).total_seconds())
        except (ValueError, AttributeError):
            step_signal["generated_age_seconds"] = None

    # Hebbian cycle block, additive: the study-cycle plasticity receipt
    # the record already carries (applied, rule, weights hash, tick,
    # factor, dt_eff, delta norm). Heartbeat cycles carry no hebbian
    # block; meta then says unavailable, never a zero delta dressed as
    # learning. This is the Onyxx cycle Hebbian, not Talk fast weights.
    hebbian_raw = record.get("hebbian")
    hebbian = None
    if hebbian_raw is not None:
        if not isinstance(hebbian_raw, dict):
            raise ValueError("hebbian block must be an object or null")
        hebbian = {"applied": hebbian_raw.get("applied") is True}
        for key in ("rule", "weights_sha256"):
            value = hebbian_raw.get(key)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"hebbian {key} must be a string or null")
            hebbian[key] = value
        tick_value = hebbian_raw.get("tick")
        if tick_value is not None and (isinstance(tick_value, bool)
                                       or not isinstance(tick_value, int)
                                       or tick_value < 0):
            raise ValueError("hebbian tick must be a nonnegative integer or null")
        hebbian["tick"] = tick_value
        for key in ("factor", "dt_eff", "weight_delta_norm"):
            value = hebbian_raw.get(key)
            if value is not None and not (_finite(value) and float(value) >= 0):
                raise ValueError(f"hebbian {key} must be a non-negative number or null")
            hebbian[key] = value
        hebbian["label"] = ("Onyxx cycle Hebbian plasticity receipt; "
                            "heartbeat is never learning")

    # Cond62 receipt, additive: the shared builder run over this
    # record at publish time, so Onyxx and live-math consumers read
    # present mask, per-block ages, and labels from one contract.
    # Vector values are the public cycle values already published in
    # the record; the receipt carries mask, ages, and sha256.
    cond62_block = None
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
        from beastbox.cond62 import from_onyxx_record, parse_epoch
        _now = parse_epoch(generated_at)
        if _now is not None:
            _built = from_onyxx_record(record, now=_now, scope="onyxx")
            cond62_block = {**_built["receipt"],
                            "vector62": _built["vector62"],
                            "generated_at_utc": generated_at}
    except Exception as exc:
        cond62_block = {"schema": "beastbox-cond62/v1",
                        "scope": "onyxx",
                        "slots_12_17_semantics": "her54_body_derived",
                        "slots_12_17_semantics_contract":
                            "beastbox-cond62-slots12-17/v1",
                        "present_mask": [False] * 62,
                        "vector_sha256": None,
                        "presence": "INVALID",
                        "reason": f"cond62 builder failed: {type(exc).__name__}"}

    return {
        "schema": "zeref-onyxx-live-meta/v1",
        "generated_at_utc": generated_at,
        "workflow_run_id": str(run_id),
        "workflow_run_url": f"https://github.com/{repository}/actions/runs/{run_id}",
        "source_commit": source_commit,
        "tick": record.get("tick"),
        "mode": record.get("mode"),
        "chain_seq": record.get("chain_seq"),
        "chain_head": record.get("chain_head"),
        "ledger": {
            "format": "zeref-onyxx-ledger-link/v1",
            "record_hash": ledger_record_hash,
            "prev_hash": ledger_prev_hash,
            "verified": True,
            "manifest_file": "onyxx-ledger-manifest.json",
            "total_records": _counter(ledger_counters, "total_records"),
            "total_bytes": _counter(ledger_counters, "total_bytes"),
            "segment_count": _counter(ledger_counters, "segment_count"),
            "active_bytes": _counter(ledger_counters, "active_bytes"),
            "lifetime_ceiling": None,
        },
        "cadence": {
            "expected_interval_s": EXPECTED_INTERVAL_S,
            "stale_after_s": STALE_AFTER_S,
            "heartbeat_never_learning": True,
            "note": "Schedule plus appetite and diary workflow triggers. "
                    "GitHub may throttle scheduled runs; a cycle older "
                    "than stale_after_s must be labeled STALE with its age.",
        },
        "world_spark": {
            "status": "active",
            "steps": steps,
            "gain_p": float(gain),
            "activity": spark_info.get("activity"),
            "max_abs": spark_info.get("spark_max_abs"),
            "state_sha256": world_spark.get("state_sha256"),
        },
        "her54": {
            "energy_measured": float(her54["energy_measured"]),
            "energy_deterministic": her54.get("energy_deterministic"),
            "entropy54": float(her54["entropy54"]),
            "measurement_v2": her54.get("measurement_v2"),
            "polarity_entropy8": her54.get("polarity_entropy8"),
            "condition54_max_abs": max(abs(float(value)) for value in condition),
            "simulated": her54.get("simulated") is True,
        },
        "sensor_status": sensor_status,
        "sensor_simulation": ({
            "schema": sensor_simulation.get("schema"),
            "mode": sensor_simulation.get("mode"),
            "tick": sensor_simulation.get("tick"),
            "channels": sensor_simulation.get("channels"),
            "device_measurements": False,
        } if isinstance(sensor_simulation, dict) else None),
        # Spark attestation honesty: the HER54 receipt attests a step,
        # it applies no vector. Status must say so, with age and
        # staleness, never a bare "recorded" that reads as applied.
        "external_spark_status": (
            "unavailable" if not isinstance(external_spark, dict)
            else "attested_applied" if external_spark.get("applied") is True
            else "attested_not_applied"),
        "external_spark": ({
            "applied": external_spark.get("applied") is True,
            "fresh": external_spark.get("fresh") is True,
            "stale": external_spark.get("stale") is True,
            "age_s": external_spark.get("age_s"),
            "live_step": external_spark.get("live_step"),
            "source": external_spark.get("source"),
            "label": "RECORDED",
        } if isinstance(external_spark, dict) else None),
        # The injector applied its own blend on the box; the layer
        # only attests its fresh receipt and never re-applies it.
        "injector_status": (
            "unavailable" if not isinstance(injector, dict)
            else "attested"),
        "spark_signal_status": (
            "unavailable" if not isinstance(spark_signal, dict)
            else "applied" if spark_signal.get("applied") is True
            else str(spark_signal.get("presence") or "absent").lower()),
        "recorded_scan": record.get("recorded_scan"),
        "spark_signal": spark_signal,
        "step_signal_status": (
            "unavailable" if not isinstance(step_signal, dict)
            else str(step_signal.get("presence") or "absent").lower()),
        "step_signal": step_signal,
        "tick_synapse_status": (
            "unavailable" if not isinstance(step_signal, dict)
            or not isinstance(step_signal.get("tick_synapse"), dict)
            else str(step_signal["tick_synapse"].get("status") or "unavailable")),
        "tick_synapse": (step_signal.get("tick_synapse")
                         if isinstance(step_signal, dict) else None),
        "hebbian_status": ("unavailable" if hebbian is None
                           else "applied" if hebbian["applied"]
                           else "not_applied"),
        "hebbian": hebbian,
        "cond62": cond62_block,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--artifact-out")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--ledger-record-hash", required=True)
    parser.add_argument("--ledger-prev-hash", required=True)
    parser.add_argument("--ledger-total-records", type=int)
    parser.add_argument("--ledger-total-bytes", type=int)
    parser.add_argument("--ledger-segment-count", type=int)
    parser.add_argument("--ledger-active-bytes", type=int)
    args = parser.parse_args(argv)
    record = json.loads(Path(args.record).read_text(encoding="utf-8"))
    counters = {
        "total_records": args.ledger_total_records,
        "total_bytes": args.ledger_total_bytes,
        "segment_count": args.ledger_segment_count,
        "active_bytes": args.ledger_active_bytes,
    }
    meta = build_meta(record, args.run_id, args.repository, args.source_commit,
                      args.ledger_record_hash, args.ledger_prev_hash,
                      ledger_counters=counters)
    payload = json.dumps(meta, sort_keys=True, indent=2) + "\n"
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(payload, encoding="utf-8")
    if args.artifact_out:
        Path(args.artifact_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.artifact_out).write_text(payload, encoding="utf-8")
    print(json.dumps(meta, sort_keys=True))


if __name__ == "__main__":
    main()

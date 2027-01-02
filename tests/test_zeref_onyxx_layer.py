"""The Onyxx Layer: one living layer that loops everything together.

Stdlib only, no network, no model. Fixtures stand in for the pieces
that live elsewhere: the injector receipts file, the browser sensor
summary, and the live Spark checkpoint. The world stack is present in
this checkout, so its stage records it, exactly as the layer must.
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_appetite_loop as A  # noqa: E402
import zeref_onyxx_layer as O  # noqa: E402

EVENT = {
    "question": "What is the fort?",
    "narration": "A fort is a strong place that keeps people safe.",
    "source": "https://en.wikipedia.org/wiki/Fortification",
    "license": "CC-BY-SA-4.0",
    "topic": "fort",
    "confusion": 0.35,
}

GOOD_N = [0.5 * (0.5 ** i) for i in range(54)]
LIVE = {"t": 100, "N": GOOD_N}


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _injector_file(tmp_path, steps=(5, 6)):
    """A hash-chained receipts file, in the injector's real shape.

    Each entry is {"seq", "prev", "hash", "payload"}, the hash is
    sha256 of the canonical {"seq", "prev", "payload"}, and each
    entry's prev is the previous entry's hash, starting from genesis.
    """
    lines = []
    prev = "genesis"
    for seq, live_step in enumerate(steps):
        payload = {"live_step": live_step, "gain": 1.0,
                   "branch_value": 0.01 * live_step,
                   "branch_sign": 1, "norm2": 0.02 * live_step,
                   "max_abs": 0.01 * live_step, "mix": 0.25,
                   "condition54_rms": 0.001 * live_step,
                   "condition54_max_abs": 0.002 * live_step,
                   "schema": "zeref-spark-brain-injector/v1"}
        entry = {"seq": seq, "prev": prev, "payload": payload}
        entry["hash"] = _sha(json.dumps(entry, sort_keys=True,
                                        separators=(",", ":")))
        lines.append(json.dumps(entry, sort_keys=True))
        prev = entry["hash"]
    path = tmp_path / "injections.jsonl"
    path.write_text("\n".join(lines) + "\n")
    return path


def _sensors_file(tmp_path, sight_on=True, sound_on=True):
    summary = {
        "schema": "beastbox-onyxx-sensors-v1",
        "sight": {"brightness": 0.9, "hue": 120, "motion": 0.05,
                  "gazeX": 0.1, "gazeY": -0.2, "label": "MEASURED"},
        "sound": {"loudness": 0.8, "pitchHz": 220, "label": "MEASURED"},
        "world": None,
        "optin": {"sight": sight_on, "sound": sound_on, "seq": 3},
    }
    path = tmp_path / "onyxx-sensors.json"
    path.write_text(json.dumps(summary))
    return path


# ---------------------------------------------------------------- world stage

def test_world_stage_records_present_when_stack_present():
    world = O.world_stage()
    assert world["sensorium_bridge"] is True
    assert world["spark_sensor"] is True
    assert world["source"] == "world stack present; persistent Spark recurrence executed"


# ---------------------------------------------------------------- injector stage

def test_injector_receipt_fresh_and_chained(tmp_path):
    path = _injector_file(tmp_path)
    got = O.read_injector_receipt(path, last_step=-1)
    assert got is not None
    assert got["step"] == 6
    assert got["fresh"] is True
    assert got["branch_value"] == pytest.approx(0.06)
    assert got["hash"]


def test_injector_receipt_repeat_is_not_fresh(tmp_path):
    path = _injector_file(tmp_path)
    assert O.read_injector_receipt(path, last_step=6) is None
    assert O.read_injector_receipt(path, last_step=99) is None


def test_injector_receipt_broken_linkage_is_null(tmp_path):
    path = tmp_path / "injections.jsonl"
    p1 = {"live_step": 1, "gain": 1.0}
    e1 = {"seq": 0, "prev": "genesis", "payload": p1}
    e1["hash"] = _sha(json.dumps(e1, sort_keys=True, separators=(",", ":")))
    p2 = {"live_step": 2, "gain": 1.0}
    e2 = {"seq": 1, "prev": "not-the-hash", "payload": p2}
    e2["hash"] = _sha(json.dumps(e2, sort_keys=True, separators=(",", ":")))
    path.write_text(json.dumps(e1, sort_keys=True) + "\n"
                    + json.dumps(e2, sort_keys=True) + "\n")
    assert O.read_injector_receipt(path) is None


def test_injector_receipt_broken_hash_is_null(tmp_path):
    path = _injector_file(tmp_path)
    lines = path.read_text().splitlines()
    entry = json.loads(lines[-1])
    entry["payload"]["gain"] = 2.0  # tamper: hash no longer matches
    lines[-1] = json.dumps(entry, sort_keys=True)
    path.write_text("\n".join(lines) + "\n")
    assert O.read_injector_receipt(path) is None


def test_injector_receipt_missing_or_malformed_is_null(tmp_path):
    assert O.read_injector_receipt(tmp_path / "gone.jsonl") is None
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json\n")
    assert O.read_injector_receipt(bad) is None


def test_injector_receipt_drops_non_numeric_fields(tmp_path):
    path = tmp_path / "injections.jsonl"
    payload = {"live_step": 3, "gain": "loud", "branch_value": 0.03}
    entry = {"seq": 0, "prev": "genesis", "payload": payload}
    entry["hash"] = _sha(json.dumps(entry, sort_keys=True,
                                    separators=(",", ":")))
    path.write_text(json.dumps(entry, sort_keys=True) + "\n")
    got = O.read_injector_receipt(path)
    assert got is not None
    assert "gain" not in got
    assert got["branch_value"] == pytest.approx(0.03)


def test_injector_receipt_reads_the_real_live_file():
    # The autonomous injector is running on this box. Its receipts
    # must read through the same code the tests use.
    path = Path.home() / "workspace" / ".scratch" \
        / "spark-brain-injector" / "injections.jsonl"
    if not path.exists():
        pytest.skip("injector has not written receipts yet")
    got = O.read_injector_receipt(path, last_step=-1)
    assert got is not None
    assert got["step"] > 0
    assert got["fresh"] is True
    assert O.read_injector_receipt(path, last_step=got["step"]) is None


# ---------------------------------------------------------------- sensor stage

def test_sensors_valid_summary_and_overrides(tmp_path):
    path = _sensors_file(tmp_path)
    got = O.read_onyxx_sensors(path)
    assert got is not None
    assert got["sight"]["label"] == "MEASURED"
    assert got["sound"]["label"] == "MEASURED"
    assert got["optin"] == {"sight": True, "sound": True}
    overrides = O.sensor_field_overrides(got)
    assert overrides == {"light_flux": 0.9, "acoustic_energy": 0.8}


def test_sensors_consent_wins(tmp_path):
    path = _sensors_file(tmp_path, sight_on=False, sound_on=True)
    got = O.read_onyxx_sensors(path)
    assert got is not None
    assert got["sight"] is None
    assert got["sound"] is not None
    assert O.sensor_field_overrides(got) == {"acoustic_energy": 0.8}


def test_sensors_off_sends_nothing(tmp_path):
    path = _sensors_file(tmp_path, sight_on=False, sound_on=False)
    got = O.read_onyxx_sensors(path)
    assert got is not None
    assert got["sight"] is None and got["sound"] is None
    assert O.sensor_field_overrides(got) == {}


def test_sensors_non_numeric_rejects_the_summary(tmp_path):
    summary = {
        "schema": "beastbox-onyxx-sensors-v1",
        "sight": {"brightness": "bright", "label": "MEASURED"},
        "sound": {"loudness": 0.5, "pitchHz": 200, "label": "MEASURED"},
        "optin": {"sight": True, "sound": True},
    }
    path = tmp_path / "s.json"
    path.write_text(json.dumps(summary))
    assert O.read_onyxx_sensors(path) is None


def test_sensors_image_payload_rejects_the_summary(tmp_path):
    summary = {
        "schema": "beastbox-onyxx-sensors-v1",
        "sight": {"brightness": 0.5, "image": "data:image/png;base64,xx",
                  "label": "MEASURED"},
        "sound": None,
        "optin": {"sight": True, "sound": False},
    }
    path = tmp_path / "s.json"
    path.write_text(json.dumps(summary))
    assert O.read_onyxx_sensors(path) is None


def test_sensors_missing_or_malformed_is_null(tmp_path):
    assert O.read_onyxx_sensors(tmp_path / "gone.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("nope")
    assert O.read_onyxx_sensors(bad) is None


# ---------------------------------------------------------------- the cycle

def test_full_cycle_with_all_stages_present(tmp_path):
    injector = _injector_file(tmp_path)
    sensors = _sensors_file(tmp_path)
    state = O.initial_state()
    record, new_state = O.run_onyxx_cycle(
        state, study_event=EVENT, spark_live=LIVE,
        injector_path=injector, sensors_path=sensors)
    assert record["schema"] == O.SCHEMA
    assert record["mode"] == "study"
    assert record["chain_verified"] is True
    assert record["appetite"]["spark_live"] is not None
    assert record["appetite"]["spark_live"]["step"] == 100
    assert record["world"]["sensorium_bridge"] is True
    assert record["world"]["spark_sensor"] is True
    assert record["injector"] is not None
    assert record["injector"]["step"] == 6
    assert record["onyxx_sensors"] is not None
    assert record["onyxx_sensors"]["sight"]["label"] == "MEASURED"
    assert record["chain_head"] == record["appetite"]["chain_head"]
    assert record["world_spark"]["schema"] == "zeref-world-spark-bridge/v1"
    assert record["world_spark"]["info"]["steps"] == 1
    assert len(record["world_spark"]["state12"]) == 12
    assert len(record["world_spark"]["condition54"]) == 54
    assert record["her54"]["input_condition54_sha256"] == record["world_spark"]["output_condition54_sha256"]
    her54_feedback = [max(-1.0, min(1.0, float(value)))
                      for value in record["her54"]["output_condition54"][:12]]
    assert all(-1.0 <= value <= 1.0 for value in her54_feedback)
    assert record["her54_feedback_state12_sha256"] == O._canonical_hash(her54_feedback)
    assert record["cns"]["conditioning_input_sha256"] == O._canonical_hash(her54_feedback)
    assert record["experiment"]["physics"]["her54_cns_feedback_state12_sha256"] == (
        record["cns"]["conditioning_input_sha256"])
    assert record["cns"]["schema"] == "zeref-cns-bridge/v1"
    assert set(record["cns"]["role_names"]) == {"quantum", "dark_matter", "emeth", "plasticity", "awareness", "daemons", "surgeon"}
    assert set(record["cns"]["roles"]) >= set(record["cns"]["role_names"])
    assert record["cns"]["tick"] == 1
    assert record["cns"]["roles"]["awareness"]["conditioning"]["sha256"] == record["cns"]["conditioning_input_sha256"]
    assert record["cns"]["roles"]["emeth"]["evidence_count"] == 1
    assert record["appetite"]["study"]["event_sha256"]
    assert record["experiment"]["inputs"]["study_event_sha256"] == record["appetite"]["study"]["event_sha256"]
    assert new_state["spark_sensor_state"]["steps"] == 1
    assert new_state["cns_state"]["controller"]["step"] == 1
    assert record["appetite"]["hebbian"]["applied"] is True
    assert record["appetite"]["hebbian"]["tick"] == record["tick"]
    assert record["appetite"]["hebbian"]["weight_delta_norm"] > 0
    assert record["experiment"]["learning"]["weights_sha256"] == record["appetite"]["hebbian"]["weights_sha256"]
    assert record["her54"]["schema"] == "zeref-her54-bridge/v1"
    assert record["her54"]["execution_mode"] == "local-numerical-simulation"
    assert record["her54"]["simulated"] is True
    assert record["her54"]["hardware_jobs_submitted"] == 0
    experiment = record["experiment"]
    assert experiment["schema"] == "zeref-experiment-receipt/v1"
    assert experiment["physics"]["input_condition54_sha256"] == record["her54"]["input_condition54_sha256"]
    assert experiment["learning"]["memory_chain_head"] == record["chain_head"]
    assert experiment["learning"]["hebbian_update_applied"] is True
    assert experiment["quantum"]["status"] == "not_attached_to_onyxx_cycle"
    assert experiment["quantum"]["receipt_ref"] is None
    assert new_state["last_experiment_id"] == experiment["experiment_id"]
    assert record["her54"]["steps"] == 2001
    assert len(record["appetite"]["condition54"]) == 54
    assert record["her54"]["input_condition54_sha256"]
    assert new_state["her54_state"]["schema"] == "zeref-her54-state/v1"
    assert new_state["onyxx"]["injector_last_step"] == 6
    assert new_state["onyxx"]["sensor_summary_hash"]
    ok, bad = A.verify_chain(new_state["ledger"])
    assert ok and bad is None


def test_cycle_with_every_optional_stage_absent(tmp_path):
    # Explicit missing paths: on this box the default injector path
    # exists (the live injector is running), so absence must be forced.
    # The world stage is not path-driven: it records the stack by
    # import, and the stack is present, so it stays present here.
    state = O.initial_state()
    record, new_state = O.run_onyxx_cycle(
        state, injector_path=tmp_path / "gone.jsonl",
        sensors_path=tmp_path / "gone.json")
    assert record["mode"] == "heartbeat"
    assert record["chain_verified"] is True
    assert record["appetite"]["spark_live"] is None
    assert record["injector"] is None
    assert record["onyxx_sensors"] is None
    assert record["world"]["sensorium_bridge"] is True
    assert record["world"]["spark_sensor"] is True
    ok, bad = A.verify_chain(new_state["ledger"])
    assert ok and bad is None


def test_cycle_second_run_consumes_injector_once(tmp_path):
    injector = _injector_file(tmp_path)
    state = O.initial_state()
    record1, state = O.run_onyxx_cycle(state, injector_path=injector)
    assert record1["injector"] is not None
    record2, _ = O.run_onyxx_cycle(state, injector_path=injector)
    assert record2["injector"] is None
    assert record2["chain_verified"] is True


def test_sensor_overrides_change_the_condition(tmp_path):
    sensors = _sensors_file(tmp_path)
    plain, _ = O.run_onyxx_cycle(O.initial_state())
    fed, _ = O.run_onyxx_cycle(O.initial_state(), sensors_path=sensors)
    assert fed["appetite"]["rms_12d"] != plain["appetite"]["rms_12d"]
    assert fed["onyxx_sensors"]["sight"]["brightness"] == pytest.approx(0.9)


def test_cycle_fails_closed_and_leaves_state_untouched(tmp_path):
    state = O.initial_state()
    before = json.dumps(state, sort_keys=True)
    with pytest.raises(ValueError):
        O.run_onyxx_cycle(state, study_event=dict(EVENT, license="nope"))
    assert json.dumps(state, sort_keys=True) == before


def test_cycle_state_round_trips_through_json(tmp_path):
    state = O.initial_state()
    _, state = O.run_onyxx_cycle(state, study_event=EVENT)
    blob = json.dumps(state, sort_keys=True)
    loaded = json.loads(blob)
    record, _ = O.run_onyxx_cycle(loaded, study_event=EVENT)
    assert record["tick"] == 2
    assert record["chain_verified"] is True


# ---------------------------------------------------------------- CLI

def test_cli_round_trip(tmp_path):
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(EVENT))
    state_out = tmp_path / "state.json"
    out = tmp_path / "record.json"
    rc = O.main(["--study-event", str(event_path),
                 "--state-out", str(state_out), "--out", str(out)])
    assert rc == 0
    record = json.loads(out.read_text())
    assert record["schema"] == O.SCHEMA
    assert record["mode"] == "study"
    assert json.loads(state_out.read_text())["tick"] == 1


def test_cli_bad_study_event_writes_nothing(tmp_path):
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps(dict(EVENT, license="nope")))
    state_out = tmp_path / "state.json"
    out = tmp_path / "record.json"
    rc = O.main(["--study-event", str(bad_path),
                 "--state-out", str(state_out), "--out", str(out)])
    assert rc == 2
    assert not state_out.exists()
    assert not out.exists()


def test_loop_field_overrides_default_is_byte_identical(monkeypatch):
    # Compare the two paths at an identical instant, not across a real
    # wall-clock second boundary. Production timestamps stay untouched.
    from datetime import datetime, timezone

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 2, 0, 0, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(A, "datetime", FixedDatetime)
    r1, _ = A.run_cycle(A.initial_state(), study_event=EVENT)
    r2, _ = A.run_cycle(A.initial_state(), study_event=EVENT,
                        field_overrides=None)
    assert r1 == r2


def test_her54_burn_in_is_deterministic_before_noise_is_enabled():
    noisy_config = O._HER54Engine(seed=7, noise_sigma=0.003)
    deterministic = O._HER54Engine(seed=7, noise_sigma=0.0)
    noisy_config.burn_in(steps=2000)
    deterministic.burn_in(steps=2000)
    assert noisy_config.x12.tolist() == deterministic.x12.tolist()
    assert noisy_config.x42.tolist() == deterministic.x42.tolist()
    assert noisy_config.steps == deterministic.steps == 2000
    assert noisy_config.rng.bit_generator.state == deterministic.rng.bit_generator.state


def test_her54_state_continues_across_onyxx_cycles():
    record1, state = O.run_onyxx_cycle(O.initial_state(), study_event=EVENT)
    record2, state2 = O.run_onyxx_cycle(state, study_event=EVENT)
    assert record1["her54"]["steps"] == 2001
    assert record1["her54"]["burn_in_steps_this_cycle"] == 2000
    assert record2["her54"]["steps"] == 2002
    assert record2["her54"]["burn_in_steps_this_cycle"] == 0
    assert state2["her54_state"]["steps"] == 2002
    assert record1["her54"]["output_state_sha256"] != record2["her54"]["output_state_sha256"]
    assert record2["her54"]["parent_state_sha256"] == record1["her54"]["output_state_sha256"]
    assert record2["her54"]["cycle_tick"] == 2
    assert record2["her54"]["output_state_sha256"] == O._canonical_hash(state2["her54_state"])


def test_verified_simulated_qvm_receipt_attaches_to_cns_quantum_role():
    qvm = {
        "schema": "zeref-qvm-cns-receipt/v1",
        "receipt_ref": "zeref-diary:1954:" + "a" * 64,
        "source_tick": 1954,
        "diary_entry_sha256": "a" * 64,
        "job_id": "qvm-test-job",
        "target": "rigetti.sim.qvm",
        "provider": "azure-quantum/rigetti",
        "simulated": True,
        "physical_hardware_execution": False,
        "shots": 256,
        "counts_sha256": "b" * 64,
        "quantum_spark": [0.5, 0.5, 0.5, 0.25, 0.8],
    }
    record, state = O.run_onyxx_cycle(O.initial_state(), study_event=EVENT,
                                      qvm_receipt=qvm)
    quantum = record["cns"]["roles"]["quantum"]
    assert quantum["spark_present"] is True
    assert quantum["spark_dim"] == 5
    assert quantum["provenance"]["status"] == "attached_simulated_qvm_receipt"
    assert quantum["provenance"]["receipt_ref"] == qvm["receipt_ref"]
    assert record["cns"]["roles"]["emeth"]["evidence_count"] == 2
    assert record["cns"]["quantum_attachment"] == "attached_simulated_qvm_receipt"
    assert record["experiment"]["quantum"]["status"] == "attached_simulated_qvm_receipt"
    assert record["experiment"]["quantum"]["receipt_ref"] == qvm["receipt_ref"]
    assert record["experiment"]["quantum"]["source_tick"] == 1954
    assert record["experiment"]["quantum"]["simulated"] is True
    assert record["experiment"]["quantum"]["physical_hardware_execution"] is False
    assert state["cns_state"]["controller"]["quantum"]["spark_present"] is True


def test_cns_rejects_unverified_or_non_simulated_qvm_receipt():
    qvm = {
        "schema": "zeref-qvm-cns-receipt/v1",
        "receipt_ref": "zeref-diary:1:" + "a" * 64,
        "source_tick": 1,
        "diary_entry_sha256": "a" * 64,
        "job_id": "qvm-test-job",
        "target": "rigetti.sim.qvm",
        "provider": "azure-quantum/rigetti",
        "simulated": False,
        "physical_hardware_execution": False,
        "shots": 256,
        "counts_sha256": "b" * 64,
        "quantum_spark": [0.5, 0.5, 0.5, 0.25, 0.8],
    }
    with pytest.raises(ValueError, match="QVM receipt failed"):
        O.run_onyxx_cycle(O.initial_state(), study_event=EVENT,
                          qvm_receipt=qvm)


def test_spark_and_cns_state_continue_across_onyxx_ticks():
    first, state = O.run_onyxx_cycle(O.initial_state(), study_event=EVENT)
    second, state2 = O.run_onyxx_cycle(state, study_event=EVENT)
    assert first["world_spark"]["info"]["steps"] == 1
    assert second["world_spark"]["info"]["steps"] == 2
    assert second["cns"]["tick"] == 2
    assert state2["spark_sensor_state"]["steps"] == 2
    assert state2["cns_state"]["controller"]["step"] == 2
    assert second["her54"]["steps"] == first["her54"]["steps"] + 1
    assert second["experiment"]["parent_experiment_id"] == first["experiment"]["experiment_id"]
    assert second["appetite"]["mode"] == "heartbeat"
    assert second["experiment"]["learning"]["hebbian_tick"] is None
    assert second["experiment"]["learning"]["hebbian_weight_delta_norm"] is None
    assert state2["weights"] == state["weights"]


def test_heartbeat_ticks_cns_and_physics_without_fabricating_hebbian_learning():
    record, state = O.run_onyxx_cycle(O.initial_state())
    assert record["mode"] == "heartbeat"
    assert record["world_spark"]["info"]["steps"] == 1
    assert record["her54"]["steps"] == 2001
    assert record["cns"]["tick"] == 1
    assert record["appetite"]["hebbian"]["applied"] is False
    assert record["appetite"]["hebbian"]["weight_delta_norm"] is None
    assert state["cns_state"]["controller"]["step"] == 1


def test_her54_bridge_rejects_wrong_dimension_and_nonfinite_input():
    with pytest.raises(ValueError, match="54 finite"):
        O.run_her54_bridge([0.0] * 53)
    values = [0.0] * 54
    values[10] = float("nan")
    with pytest.raises(ValueError, match="54 finite"):
        O.run_her54_bridge(values)


def test_heartbeat_sensorium_runs_without_user_device_access(tmp_path):
    record, _ = O.run_onyxx_cycle(
        O.initial_state(),
        injector_path=tmp_path / "missing-injector.jsonl",
        sensors_path=tmp_path / "missing-sensors.json",
    )
    simulation = record["sensor_simulation"]
    assert simulation["mode"] == "simulated-heartbeat"
    assert simulation["device_measurements"] is False
    assert simulation["channels"] == list(A.FIELD_CHANNELS)
    assert set(simulation["values"]) == set(A.FIELD_CHANNELS)
    assert record["onyxx_sensors"] is None
    assert record["appetite"]["rms_12d"] > 0


def test_measured_browser_channels_override_only_their_own_simulated_fields(tmp_path):
    sensors = _sensors_file(tmp_path)
    record, _ = O.run_onyxx_cycle(
        O.initial_state(),
        sensors_path=sensors,
        injector_path=tmp_path / "missing-injector.jsonl",
    )
    simulation = record["sensor_simulation"]
    assert "light_flux" not in simulation["channels"]
    assert "acoustic_energy" not in simulation["channels"]
    assert set(simulation["channels"]) == {
        "flow_rate", "thermal_gradient", "magnetic_drift"
    }


# Lane D: sensor inbox exactly-once is per submission, consent required.
def test_sensor_inbox_identity_and_consent(tmp_path):
    import zeref_sensor_inbox as I
    from datetime import datetime, timezone, timedelta
    body = "```json\n" + json.dumps({
        "schema": "beastbox-onyxx-sensors-v1",
        "sight": {"brightness": 0.5, "hue": 10, "motion": 0.1,
                  "gazeX": 0, "gazeY": 0, "label": "MEASURED"},
        "sound": None, "world": None,
        "optin": {"sight": True, "sound": False}}) + "\n```"
    now = datetime.now(timezone.utc)
    first = I.build_inbox(body, now=now)
    again = I.build_inbox(body, now=now + timedelta(seconds=60))
    assert first and again
    # Same numbers, new submission: new identity, so it can apply again.
    assert first["payload_sha256"] != again["payload_sha256"]
    path = tmp_path / "sensor-inbox.json"
    path.write_text(json.dumps(first))
    got = O.read_onyxx_sensors(path)
    assert got["sight"]["label"] == "MEASURED"
    assert got["_inbox_sha256"] == first["payload_sha256"]
    # Tampered wrapper hash never reads as a fresh measurement.
    bad = dict(first, payload_sha256="0" * 64)
    path.write_text(json.dumps(bad))
    assert O.read_onyxx_sensors(path) is None
    # World-only DERIVED payload is not a consent submission.
    world_only = "```json\n" + json.dumps({
        "schema": "beastbox-onyxx-sensors-v1", "sight": None,
        "sound": None,
        "world": {"brightness": 0.5, "sun_elev": 0.1,
                  "day_weight": 0.5, "label": "DERIVED"},
        "optin": {"sight": False, "sound": False}}) + "\n```"
    assert I.build_inbox(world_only, now=now) is None
    # Numbers for a channel the opt-in says is off are not consent.
    off = body.replace('"sight": true', '"sight": false')
    assert I.build_inbox(off, now=now) is None


def test_old_local_injector_receipt_never_refreshes_by_read(tmp_path):
    import os
    import time
    path = _injector_file(tmp_path)
    old = time.time() - 481
    os.utime(path, (old, old))
    assert O.read_injector_receipt(path, last_step=-1) is None


def test_connected_role_receipts_bind_real_workers_and_do_not_invent_learning():
    record, state = O.run_onyxx_cycle(O.initial_state())
    roles = record["cns"]["roles"]
    execution = roles["awareness"]["execution"]
    workers = {w["name"]: w for w in execution["workers"]}
    assert set(roles["daemons"]) == set(workers)
    assert execution["independent_processes_claimed"] is False
    assert workers["appetite"]["receipt_sha256"] == record["chain_head"]
    assert workers["world_spark"]["receipt_sha256"] == record["world_spark"]["state_sha256"]
    assert workers["her54"]["receipt_sha256"] == record["her54"]["output_state_sha256"]
    assert workers["hebbian_study"]["status"] == "not_due"
    assert workers["qvm_receipt"]["status"] == "unavailable"
    assert roles["emeth"]["current_reference_count"] == 1
    assert state["cns_state"]["controller"]["daemons"] == roles["daemons"]
    assert record["cns"]["controller_state_sha256"] == O._canonical_hash(state["cns_state"]["controller"])
    second, state2 = O.run_onyxx_cycle(state, study_event=EVENT)
    assert second["cns"]["roles"]["awareness"]["execution"]["step"] == 2
    assert second["cns"]["roles"]["emeth"]["current_reference_count"] == 2
    assert next(w for w in second["cns"]["roles"]["awareness"]["execution"]["workers"]
                if w["name"] == "hebbian_study")["status"] == "completed"


def test_longer_appetite_chain_does_not_rewind_onyxx_bundle():
    from scripts.zeref_state_sync import merge_states
    _, first = O.run_onyxx_cycle(O.initial_state())
    _, second = O.run_onyxx_cycle(first)
    # Appetite consumes the same first/second ledger but carries an older
    # copy of the body organs, then advances its own clock.
    import copy
    stale = copy.deepcopy(second)
    for key in ("onyxx", "her54_state", "spark_sensor_state", "cns_state",
                "last_experiment_id", "onyxx_continuity"):
        stale[key] = copy.deepcopy(first[key])
    _, longer = A.run_cycle(stale)
    assert longer["tick"] == 3
    assert longer["cns_state"]["controller"]["step"] == 1
    merged = merge_states(longer, second)
    assert merged["tick"] == 3 and merged["ledger"] == longer["ledger"]
    assert merged["weights"] == longer["weights"]
    assert merged["cns_state"] == second["cns_state"]
    assert merged["her54_state"] == second["her54_state"]
    assert merged["spark_sensor_state"] == second["spark_sensor_state"]
    assert merged["onyxx_continuity"] == second["onyxx_continuity"]
    assert merged["onyxx_sync"]["cycle_tick"] == 2
    record4, state4 = O.run_onyxx_cycle(merged)
    assert record4["tick"] == 4 and record4["cns"]["tick"] == 3
    assert state4["onyxx_continuity"]["cycle_tick"] == 4
    tampered = copy.deepcopy(second)
    tampered["cns_state"]["controller"]["step"] = 999
    with pytest.raises(ValueError, match="continuity"):
        O.run_onyxx_cycle(tampered)

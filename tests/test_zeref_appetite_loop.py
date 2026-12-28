"""The Appetite Loop: one unified cycle, tested end to end.

Stdlib only, no network, no model. The recorded dice table is injected as
a synthetic file with patched constants in the one test that needs a draw.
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

EVENT = {
    "question": "What is the fort?",
    "narration": "A fort is a strong place that keeps people safe.",
    "source": "https://en.wikipedia.org/wiki/Fortification",
    "license": "CC-BY-SA-4.0",
    "topic": "fort",
    "confusion": 0.35,
}

LEDGER_EVENT = {
    "schema": "zeref-self-study-ledger/v1",
    "question": "What is the fort?",
    "search_query": "fort",
    "topic": "fort",
    "source_url": "https://en.wikipedia.org/wiki/Fortification",
    "source": "DuckDuckGo instant answer (Wikipedia abstract)",
    "license": "CC-BY-SA-4.0",
    "taught_row": {"user": "What is the fort?",
                   "assistant": "The fort is a strong place that keeps people safe.",
                   "label": "TAUGHT", "mode": "chat",
                   "source": "zeref-self-study-taught",
                   "origin": "https://en.wikipedia.org/wiki/Fortification",
                   "license": "CC-BY-SA-4.0"},
    "confusion_before": 0.35,
    "status": "studied",
    "prev": "genesis",
    "hash": "a" * 64,
}


def _fields(tick):
    return A.ambient_fields(tick)


def test_ambient_fields_move_with_the_clock():
    f0 = _fields(0)
    f6 = _fields(6)
    assert all(0.0 <= v <= 1.0 for v in f0.values())
    assert any(f0[ch] != f6[ch] for ch in A.FIELD_CHANNELS)
    assert _fields(0) == _fields(0)
    assert _fields(24) == _fields(0)


def test_condition54_shape_range_finite_deterministic():
    prev, curr = _fields(0), _fields(1)
    out1 = A.compute_condition54(prev, curr, None, None, {})
    out2 = A.compute_condition54(prev, curr, None, None, {})
    c54, s12, rms12, rms42, m42 = out1
    assert len(c54) == 54
    assert len(s12) == 12
    assert all(math.isfinite(x) and -1.0 <= x <= 1.0 for x in c54)
    assert all(math.isfinite(x) for x in s12)
    assert m42 == 1
    assert out1 == out2


def test_condition54_second_order_zero_without_t_minus_2():
    prev, curr = _fields(0), _fields(1)
    c54, _, _, _, _ = A.compute_condition54(prev, curr, None, None, {})
    # comp slots 10..14 are the second-order differentials; in condition54
    # they sit at 12+10 .. 12+14.
    assert c54[22:27] == [0.0] * 5
    prev2 = _fields(-1)
    c54b, _, _, _, _ = A.compute_condition54(prev, curr, prev2, None, {})
    assert c54b[22:27] != [0.0] * 5


def test_condition54_study_action_leaves_feedback_slots_zero():
    prev, curr = _fields(0), _fields(1)
    action = {"kind": "STUDY", "mutated": False, "inspected_count": None}
    _, s12, _, _, _ = A.compute_condition54(prev, curr, None, action, {})
    assert s12[5] == 0.0 and s12[6] == 0.0 and s12[7] == 0.0


def test_validate_study_event_flat_and_ledger_shapes():
    assert A.validate_study_event(EVENT)["license"] == "CC-BY-SA-4.0"
    got = A.validate_study_event(LEDGER_EVENT)
    assert got["question"] == "What is the fort?"
    assert got["narration"] == "The fort is a strong place that keeps people safe."
    assert got["source"] == "https://en.wikipedia.org/wiki/Fortification"


def test_validate_study_event_rejects_bad_license_and_missing_parts():
    bad_license = dict(EVENT, license="all-rights-reserved")
    with pytest.raises(ValueError):
        A.validate_study_event(bad_license)
    with pytest.raises(ValueError):
        A.validate_study_event(dict(EVENT, narration=""))
    with pytest.raises(ValueError):
        A.validate_study_event(dict(EVENT, source=""))
    with pytest.raises(ValueError):
        A.validate_study_event("not an object")


def test_self_study_ledger_event_rejects_bare_dimension_topic():
    bad = dict(LEDGER_EVENT, topic="42d", question="What is the 42d?",
               taught_row={"user": "What is the 42d?",
                           "assistant": "The 42d is 42nd is the ordinal form.",
                           "label": "TAUGHT", "mode": "chat",
                           "source": "zeref-self-study-taught",
                           "origin": "https://en.wikipedia.org/wiki/42nd",
                           "license": "CC-BY-SA-4.0"},
               source_url="https://en.wikipedia.org/wiki/42nd")
    with pytest.raises(ValueError, match="quality admission"):
        A.validate_study_event(bad)


def test_hebbian_step_matches_the_repo_rule():
    from beastbox.lived_hebb import initial_weights, recorded_transition
    state = [0.0] * 12
    weights = initial_weights()
    stepped = A.hebbian_step(state, weights, EVENT["narration"], 0.05, 1)
    assert stepped["rule"] == "lived-hebb-v1"
    assert len(stepped["state12"]) == 12
    assert all(math.isfinite(x) for x in stepped["state12"])
    assert all(0.0 <= w <= 1.0 for row in stepped["weights"] for w in row)
    direct = recorded_transition(state, weights, EVENT["narration"], 0.05, 1,
                                 rule="lived-hebb-v1")
    assert stepped["weights"] == direct["weights"]
    assert stepped["state12"] == direct["state12"]


def test_chain_append_and_verify_and_tamper():
    ledger = []
    for i in range(3):
        e = A.chain_append(ledger, {"tick": i + 1})
        assert e["seq"] == i
        assert e["prev"] == (ledger[i - 1]["hash"] if i else "genesis")
    ok, bad = A.verify_chain(ledger)
    assert ok and bad is None
    ledger[1]["payload"] = {"tick": 999}
    ok, bad = A.verify_chain(ledger)
    assert not ok and bad == 1


def test_spark_missing_without_a_table():
    got = A.draw_spark(None, 0)
    assert got["drawn"] is False
    assert got["label"] == "RECORDED"
    assert got["total_shots"] == 11354112


def test_spark_rejects_an_unverified_table(tmp_path):
    table = tmp_path / "dice.bin"
    table.write_bytes(b"\xaa\x55" * 8)
    with pytest.raises(ValueError):
        A.draw_spark(table, 0)


def test_spark_draws_from_a_verified_table(tmp_path, monkeypatch):
    data = bytes(range(16))
    table = tmp_path / "dice.bin"
    table.write_bytes(data)
    monkeypatch.setattr(A, "TABLE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(A, "TOTAL_SHOTS", 128)
    first = A.draw_spark(table, 3)
    assert first["drawn"] is True and first["bit"] in (0, 1)
    assert A.draw_spark(table, 3) == first
    assert A.draw_spark(table, 4)["position"] == 4


def test_spark_bit_order_matches_msb_first_packing(tmp_path, monkeypatch):
    # The table is packed MSB-first: byte 0b10000000 reads 1 at position 0.
    data = bytes([0b10000000]) + bytes(15)
    table = tmp_path / "dice.bin"
    table.write_bytes(data)
    monkeypatch.setattr(A, "TABLE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(A, "TOTAL_SHOTS", 128)
    assert A.draw_spark(table, 0)["bit"] == 1
    assert A.draw_spark(table, 7)["bit"] == 0


def test_shuffled_position_stays_in_range_and_spreads():
    seen = {A.shuffled_position(n) for n in range(1000)}
    assert len(seen) == 1000
    assert all(0 <= p < A.TOTAL_SHOTS for p in seen)


def test_pin_hook_only_unlocks_on_growth():
    pin = {"training_steps": 50544}
    assert A.pin_check_hook(pin, 0)["pin_advance_unlocked"] is False
    got = A.pin_check_hook(pin, 1)
    assert got["pin_advance_unlocked"] is True
    assert got["pin_step"] == 50544
    assert A.pin_check_hook(None, 1)["pin_step"] is None


def test_full_cycle_study_mode(monkeypatch):
    # The runtime records the observed UTC wall clock. Freeze that input for
    # deterministic replay rather than comparing two unrelated seconds.
    class FixedDateTime(A.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 3, 12, 0, 0, tzinfo=tz)

    monkeypatch.setattr(A, "datetime", FixedDateTime)
    state = A.initial_state()
    record, new_state = A.run_cycle(state, study_event=EVENT,
                                    pin={"training_steps": 50544})
    assert record["schema"] == A.SCHEMA
    assert len(record["condition54"]) == 54
    assert all(math.isfinite(x) and -1.0 <= x <= 1.0 for x in record["condition54"])
    assert record["mode"] == "study"
    assert record["genesis"] == "bb-deada969"
    assert record["heart_seed"] == "zeref-heart-seed-v15"
    assert record["chain_verified"] is True
    assert record["hebb_rule"] == "lived-hebb-v1"
    hebb = record["hebbian"]
    assert hebb["weight_norm_before"] >= 0.0
    assert hebb["weight_norm_after"] >= 0.0
    assert hebb["weight_delta_norm"] > 0.0
    assert hebb["applied"] is True
    assert hebb["intended_delta_norm"] >= hebb["applied_delta_norm"] > 0.0
    assert hebb["applied_delta_norm"] == hebb["weight_delta_norm"]
    assert hebb["zero_reason"] is None
    assert 0.0 <= hebb["clip_fraction"] <= 1.0
    assert abs(hebb["weight_norm_after"] - hebb["weight_norm_before"]) <= hebb["weight_delta_norm"] + 1e-9
    assert record["chain_seq"] == 0
    assert record["spark"]["drawn"] is False
    assert record["spark"]["label"] == "RECORDED"
    assert record["novelty_slot7"]["slot"] == 7
    assert record["pin"]["pin_advance_unlocked"] is True
    assert new_state["tick"] == 1
    assert len(new_state["ledger"]) == 1
    assert new_state["ledger"][0]["hash"] == record["chain_head"]
    assert new_state["weights"] != A.initial_state()["weights"]
    # Deterministic: the same inputs, including observation time, give the same record.
    assert record["ts"] == "2026-12-03T12:00:00Z"
    record2, _ = A.run_cycle(state, study_event=EVENT,
                             pin={"training_steps": 50544})
    assert record2 == record


def test_full_cycle_heartbeat_mode_invents_no_text():
    state = A.initial_state()
    record, new_state = A.run_cycle(state, pin={"training_steps": 50544})
    assert record["mode"] == "heartbeat"
    assert record["study"] is None
    assert record["hebb_rule"] is None
    assert record["chain_verified"] is True
    assert new_state["weights"] == A.initial_state()["weights"]
    assert len(new_state["ledger"]) == 1


def test_cycle_continues_from_carried_state():
    state = A.initial_state()
    _, state = A.run_cycle(state, study_event=EVENT)
    record, state = A.run_cycle(state, study_event=EVENT)
    assert record["tick"] == 2
    assert record["chain_seq"] == 1
    assert len(state["ledger"]) == 2
    ok, _ = A.verify_chain(state["ledger"])
    assert ok


def test_cycle_fails_closed_and_leaves_state_untouched():
    state = A.initial_state()
    before = json.dumps(state, sort_keys=True)
    with pytest.raises(ValueError):
        A.run_cycle(state, study_event=dict(EVENT, license="nope"))
    assert json.dumps(state, sort_keys=True) == before
    assert len(state["ledger"]) == 0


def test_cli_round_trip_and_failure_writes_nothing(tmp_path):
    state_out = tmp_path / "state.json"
    out = tmp_path / "record.json"
    event_path = tmp_path / "event.json"
    event_path.write_text(json.dumps(EVENT))
    rc = A.main(["--state-out", str(state_out), "--out", str(out),
                 "--study-event", str(event_path),
                 "--pin", str(_pin_file(tmp_path))])
    assert rc == 0
    record = json.loads(out.read_text())
    assert record["mode"] == "study" and record["chain_verified"] is True
    saved = json.loads(state_out.read_text())
    assert saved["tick"] == 1 and len(saved["ledger"]) == 1
    bad_path = tmp_path / "bad.json"
    bad_path.write_text(json.dumps(dict(EVENT, license="nope")))
    state_out2 = tmp_path / "state2.json"
    out2 = tmp_path / "record2.json"
    rc = A.main(["--state-out", str(state_out2), "--out", str(out2),
                 "--study-event", str(bad_path)])
    assert rc == 2
    assert not state_out2.exists() and not out2.exists()


def _pin_file(tmp_path):
    path = tmp_path / "pin.json"
    path.write_text(json.dumps({"training_steps": 50544}))
    return path


def test_ledger_event_must_be_a_completed_study():
    failed = dict(LEDGER_EVENT, status="narration_failed", taught_row=None)
    with pytest.raises(ValueError, match="not a completed study"):
        A.validate_study_event(failed)


def test_consumed_study_event_is_not_replayed():
    event = dict(EVENT, event_id="b" * 64)
    first, state1 = A.run_cycle(A.initial_state(), study_event=event)
    assert first["mode"] == "study"
    assert state1["last_study_event_id"] == "b" * 64
    weights_after_study = json.loads(json.dumps(state1["weights"]))

    second, state2 = A.run_cycle(state1, study_event=event)
    assert second["mode"] == "heartbeat"
    assert second["study"] is None
    assert state2["weights"] == weights_after_study


def test_consumed_event_stays_consumed_after_another_lesson():
    first_event = dict(EVENT, event_id="b" * 64)
    second_event = dict(EVENT, question="What is the sun?", topic="sun",
                        narration="The sun is a star that gives Earth light.",
                        event_id="c" * 64)
    _, state1 = A.run_cycle(A.initial_state(), study_event=first_event)
    second, state2 = A.run_cycle(state1, study_event=second_event)
    assert second["mode"] == "study"
    weights_after_second = json.loads(json.dumps(state2["weights"]))

    third, state3 = A.run_cycle(state2, study_event=first_event)
    assert third["mode"] == "heartbeat"
    assert third["study"] is None
    assert state3["weights"] == weights_after_second
    assert first_event["event_id"] in state3["consumed_study_event_ids"]
    assert second_event["event_id"] in state3["consumed_study_event_ids"]


def test_legacy_state_migrates_consumed_hashes_from_cycle_ledger():
    first_event = dict(EVENT, event_id="b" * 64)
    second_event = dict(EVENT, question="What is the sun?", topic="sun",
                        narration="The sun is a star that gives Earth light.",
                        event_id="c" * 64)
    _, state1 = A.run_cycle(A.initial_state(), study_event=first_event)
    state1.pop("consumed_study_event_ids", None)
    state1.pop("consumed_study_event_hashes", None)
    _, state2 = A.run_cycle(state1, study_event=second_event)
    replay, _ = A.run_cycle(state2, study_event=first_event)
    assert replay["mode"] == "heartbeat"
    assert replay["study"] is None


def test_study_novelty_reaches_her54_slot_and_cycle_receipt():
    event = dict(EVENT, event_id="c" * 64, novelty={"novelty": 0.25})
    record, state = A.run_cycle(A.initial_state(), study_event=event)
    assert record["mode"] == "study"
    assert record["study"]["novelty"] == 0.25
    assert abs(record["condition54"][7] - 0.25) < 1e-9
    assert record["hebbian"]["applied"] is True
    assert record["hebbian"]["weight_delta_norm"] > 0.0
    replay, _ = A.run_cycle(state, study_event=event)
    assert replay["mode"] == "heartbeat"
    assert replay["hebbian"]["applied"] is False


def test_heartbeat_decays_confusion_residual_without_learning():
    state = A.initial_state()
    state["memory"]["confusion_residual"] = 0.8
    record, new_state = A.run_cycle(state)
    assert record["mode"] == "heartbeat"
    assert record["condition54"][11] == 0.4
    assert new_state["memory"]["confusion_residual"] == 0.4
    assert record["hebbian"]["applied"] is False
    assert record["hebbian"]["weight_delta_norm"] is None
    assert record["hebbian"]["intended_delta_norm"] == 0.0
    assert record["hebbian"]["applied_delta_norm"] == 0.0
    assert record["hebbian"]["zero_reason"] == "heartbeat_no_study_event"


def test_teacher_recovery_event_needs_label_and_pass():
    event = {
        "event_id": "recovery1",
        "question": "What does caterpillar mean?",
        "narration": "The caterpillar is the larva of a butterfly or moth.",
        "source": "https://en.wiktionary.org/wiki/caterpillar",
        "source_label": "Wiktionary",
        "license": "CC-BY-SA-4.0",
        "topic": "caterpillar",
        "confusion": 0.7,
        "narrator": "teacher-recovery",
        "speaker_label": "TEACHER_NOT_BEAST_VOICE",
        "teacher_review_passed": True,
        "teacher_review": "PASS",
        "teacher_model_review_passed": True,
        "source_excerpt": "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
    }
    assert A.validate_study_event(event)["topic"] == "caterpillar"
    with pytest.raises(ValueError, match="TEACHER_NOT_BEAST_VOICE"):
        A.validate_study_event(dict(event, speaker_label=None))
    with pytest.raises(ValueError, match="teacher PASS"):
        A.validate_study_event(dict(event, teacher_review_passed=False))
    with pytest.raises(ValueError, match="teacher PASS"):
        A.validate_study_event(dict(event, teacher_review="FAIL"))
    with pytest.raises(ValueError, match="teacher PASS"):
        A.validate_study_event(dict(event, teacher_model_review_passed=False))

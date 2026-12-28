import hashlib
import struct
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_recorded_talk_condition import (
    capture, attach, preservable_exact_question, valid_row)


def fixture():
    vector = [0.0] * 62
    vector[18] = 0.25
    mask = [False] * 62
    mask[0] = mask[18] = True  # legitimate present zero
    digest = hashlib.sha256(struct.pack("<62f", *vector)).hexdigest()
    decision = {"vector": vector, "present": True, "width_sent": 62}
    receipt = {"cond62": {"schema": "beastbox-cond62/v1", "scope": "owner",
                          "width": 62, "present_mask": mask, "vector_sha256": digest,
                          "slots_12_17_semantics": "her54_body_derived",
                          "slots_12_17_semantics_contract":
                              "beastbox-cond62-slots12-17/v1",
                          "blocks": {
                              "dyn12": {"source": "owner:onyxx_cns_dyn12"},
                              "her54_body": {
                                  "source":
                                      "owner:onyxx_her54_output_condition54_12_17",
                                  "semantics": "her54_body_derived"}}}}
    senses = {"labels": ["SIMULATED", "DERIVED"], "tick": 123}
    question, checkpoint = "What does a leaf do?", "a" * 64
    result = {"cory": question, "checkpoint_sha256": checkpoint,
              "condition54": receipt, "release_asset_verified": True}
    row = {"user": question, "label": "TAUGHT",
           "provenance": {"checkpoint_sha256": checkpoint,
                          "label": "TEACHER_NOT_BEAST_VOICE"}}
    return decision, receipt, senses, result, row


def test_producer_transport_consumer_exact_and_zero_mask():
    d, r, s, result, row = fixture()
    result["recorded_condition"] = capture(d, r, s, result["cory"],
                                           result["checkpoint_sha256"], "chat")
    state = attach(result, row)
    assert state["present"] and state["width"] == 62 and state["mask_count"] == 2
    assert row["recorded_cond62"] == d["vector"]
    assert row["recorded_cond62_mask"][0] is True
    assert row["recorded_cond62"][0] == 0
    assert row["label"] == "TAUGHT" and row["provenance"]["label"] == "TEACHER_NOT_BEAST_VOICE"
    assert valid_row(row)
    bad = deepcopy(row)
    bad["recorded_cond62_mask"][0] = False
    assert not valid_row(bad)
    bad = deepcopy(row)
    bad["recorded_cond62"][18] = 0.5
    assert not valid_row(bad)


def test_privacy_guest_stale_and_full_width():
    d, r, s, result, row = fixture()
    def check(d=d, r=r, s=s, profile="chat"):
        return capture(d, r, s, result["cory"], result["checkpoint_sha256"], profile)["present"]
    assert not check(s={**s, "labels": ["MEASURED"]})
    assert not check(s={**s, "labels": ["CARRIED"]})
    assert not check(s={**s, "measured_values": {"sound": 1}})
    assert not check(profile="study")
    assert not check(d={**d, "width_sent": 54})
    assert not check(r={"cond62": {**r["cond62"], "scope": "guest"}})
    assert not check(r={"cond62": {**r["cond62"], "blocks": {"dyn12": {"source": "owner:carried_state12"}}}})
    assert not check(d={**d, "vector": [1.0]*62})


def test_rewritten_questions_not_paired_and_legacy_valid():
    d, r, s, result, row = fixture()
    result["recorded_condition"] = capture(d, r, s, result["cory"],
                                            result["checkpoint_sha256"], "chat")
    row["user"] = "Define leaf."
    assert not attach(result, row)["present"]
    assert "recorded_cond62" not in row
    assert valid_row(row)
    row["recorded_cond62"] = [0] * 62
    assert not valid_row(row)

def test_shared_builder_receipt_produces_recorded_condition():
    from beastbox.cond62 import build_cond62
    d, r, s, result, row = fixture()
    built = build_cond62(
        scope="owner", now=1000,
        dyn12={"values": [0.1]*12, "mask": [True]*12, "age_s": 1,
               "source": "owner:onyxx_cns_dyn12", "label": "DERIVED"},
        her54_body={"values": [0.0]*6, "mask": [True]*6, "age_s": 1,
                    "source": "owner:onyxx_her54_output_condition54_12_17",
                    "label": "DERIVED", "semantics": "her54_body_derived"})
    d["vector"] = built["vector62"]
    r["cond62"] = built["receipt"]
    result["recorded_condition"] = capture(d, r, s, result["cory"],
                                          result["checkpoint_sha256"], "chat")
    assert result["recorded_condition"]["present"]
    assert attach(result, row)["present"]
    assert row["recorded_cond62_mask"] == built["present_mask"]
    assert row["recorded_cond62"] == built["vector62"]
    assert sum(row["recorded_cond62_mask"]) == 18


def test_capture_rejects_wrong_semantics_and_preservable_exact():
    d, r, s, result, row = fixture()
    for sem in ("quantum_band_simulated", "routed_band_derived",
                "mystery", None):
        bad = deepcopy(r)
        bad["cond62"]["slots_12_17_semantics"] = sem
        assert not capture(d, bad, s, result["cory"],
                           result["checkpoint_sha256"], "chat")["present"]
    result["recorded_condition"] = capture(
        d, r, s, result["cory"], result["checkpoint_sha256"], "chat")
    assert result["recorded_condition"]["slots_12_17_semantics"] == \
        "her54_body_derived"
    assert preservable_exact_question(result) == result["cory"]
    forged = deepcopy(result)
    forged["recorded_condition"]["slots_12_17_semantics"] = \
        "quantum_band_simulated"
    assert preservable_exact_question(forged) is None

def test_new_public_capture_matches_original_body_and_rejects_stripped_device_or_missing_record():
    from beastbox.cond62 import from_onyxx_record
    from zeref_recorded_talk_condition import capture_public_turn, PUBLIC_SCHEMA
    d, carrier, senses, result, row = fixture()
    record = {
        "schema": "zeref-onyxx-layer-cycle/v1", "tick": senses["tick"],
        "generated_at_utc": "2026-12-27T00:00:00Z",
        "chain_verified": True, "chain_head": "c"*64,
        "sensor_simulation": {"device_measurements": False},
        "experiment": {"inputs": {"sensor_channels": []}},
        "onyxx_sensors": None,
        "cns": {"roles": {"dyn12": [0.1]*12}},
        "her54": {"output_condition54": [0.0]*54},
    }
    now = 1798329601.0
    from beastbox.cond62 import parse_epoch
    now = parse_epoch(record["generated_at_utc"]) + 1
    built = from_onyxx_record(record, now=now, scope="owner")
    d["vector"] = built["vector62"]
    carrier["cond62"] = built["receipt"]
    result["condition54"] = carrier
    def do(record=record, applied=True):
        return capture_public_turn(d, carrier, senses, result["cory"],
            result["checkpoint_sha256"], "chat", source_record=record,
            selected_condition_applied=applied)
    proof = do()
    assert proof["present"] and proof["schema"] == PUBLIC_SCHEMA
    assert proof["body_summary_contract"] == "beastbox-her54-body-summary/v1"
    assert proof["public_source_proof"]["private_device_inputs"] is False
    assert proof["present_mask"][:18] == [True]*18
    assert not do(None)["present"]
    assert not do(applied=False)["present"]
    private = deepcopy(record)
    private["onyxx_sensors"] = {"sound": {"label": "MEASURED", "loudness": 0.3}}
    assert not do(private)["present"]
    changed = deepcopy(record)
    changed["her54"]["output_condition54"][12] = 0.3
    assert not do(changed)["present"]
    result["recorded_condition"] = proof
    assert preservable_exact_question(result) == result["cory"]
    assert attach(result, row)["present"]
    assert valid_row(row)
    bad = deepcopy(row)
    bad["provenance"]["recorded_cond_proof"]["public_source_proof"]["private_device_inputs"] = True
    assert not valid_row(bad)
    # Current canonical carrier cannot be downgraded to a legacy proof.
    result["recorded_condition"] = {**proof, "schema": "zeref-recorded-talk-condition/v1"}
    assert preservable_exact_question(result) is None

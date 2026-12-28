"""Shared cond62 builder contract: golden vectors, present mask,
freshness, guest isolation, and five-route parity.

Routes: training, browser Talk (JS mirror golden), server Talk,
guest, Onyxx. Same inputs give a bit-identical float32 vector.
Deterministic now is injected everywhere; no wall clock in tests.
"""
import importlib.util
import struct
from pathlib import Path

import pytest

from beastbox.cond62 import (build_cond62, float32, from_onyxx_record, guest_block,
                             from_routed, from_training_row, vector_sha256)

ROOT = Path(__file__).resolve().parents[1]
NOW = 1_000_000.0
DYN12 = [0.1, -0.2, 0.0, 0.3, -0.4, 0.5, -0.6, 0.7, -0.8, 0.9, -1.0, 0.25]
BODY = [0.0, 0.11, -0.22, 0.33, -0.44, 0.55]
SPARK = [((i % 7) - 3) / 10 for i in range(36)]
STEP = [0.1, 0.2, 0.3, 0.0, -0.5, 0.0, 0.5, -0.1]
GOLDEN_SHA256 = "22eee635130e9c804f0a5600290b85bf0db1fed659097bd263fca5989da78627"


def golden_inputs(scope="owner"):
    prefix = "guest:" if scope == "guest" else "owner:"
    return dict(
        scope=scope, now=NOW,
        dyn12={"values": DYN12, "age_s": 10.0, "source": prefix + "test",
               "label": "DERIVED"},
        her54_body={"values": BODY, "age_s": 10.0,
                    "source": "owner:onyxx_her54_output_condition54_12_17",
                    "label": "DERIVED", "semantics": "her54_body_derived"},
        spark={"vector36": SPARK, "mask36": [True] * 36, "applied": True,
               "presence": "PRESENT", "tick": 42,
               "tick_at_epoch": NOW - 10.0, "source": "test"},
        step={"vector8": STEP, "mask8": [True] * 8,
              "slot_presence": ["PRESENT"] * 8,
              "runner_age_seconds": 100.0, "age_seconds": 10.0,
              "source": "test"})


def test_golden_vector_float32_parity():
    built = build_cond62(**golden_inputs())
    assert len(built["vector62"]) == 62
    assert built["present_mask"] == [True] * 62
    assert built["vector62"][:18] == [float32(v) for v in DYN12 + BODY]
    assert built["vector62"][18:54] == [float32(v) for v in SPARK]
    assert built["vector62"][54:62] == [float32(v) for v in STEP]
    assert vector_sha256(built["vector62"]) == GOLDEN_SHA256
    assert built["receipt"]["vector_sha256"] == GOLDEN_SHA256
    # Present zeros stay present: dyn12 slot 2, body slot 12, step 57/59.
    for slot in (2, 12, 57, 59):
        assert built["vector62"][slot] == 0.0
        assert built["present_mask"][slot] is True
        assert built["slot_presence"][slot] == "PRESENT"


def test_absent_and_stale_zero_mask_false_labelled():
    inputs = golden_inputs()
    inputs["her54_body"] = {
        "values": BODY, "age_s": 901.0,
        "source": "owner:onyxx_her54_output_condition54_12_17",
        "label": "DERIVED", "semantics": "her54_body_derived"}
    inputs["spark"] = {**inputs["spark"], "tick_at_epoch": NOW - 481.0}
    built = build_cond62(**inputs)
    assert built["vector62"][12:18] == [0.0] * 6
    assert built["present_mask"][12:18] == [False] * 6
    assert built["slot_presence"][12:18] == ["STALE"] * 6
    assert built["receipt"]["blocks"]["her54_body"]["presence"] == "STALE"
    assert built["receipt"]["blocks"]["her54_body"]["age_seconds"] == 901.0
    assert built["vector62"][18:54] == [0.0] * 36
    assert built["present_mask"][18:54] == [False] * 36
    assert built["receipt"]["blocks"]["spark_state"]["presence"] == "STALE"
    assert built["receipt"]["blocks"]["respark"]["label"] == "RECORDED-derived"
    absent = build_cond62(scope="owner", now=NOW)
    assert absent["vector62"] == [0.0] * 62
    assert absent["present_mask"] == [False] * 62
    assert absent["receipt"]["present"] is False


def test_age_unprovable_fails_closed():
    inputs = golden_inputs()
    inputs["dyn12"] = {"values": DYN12, "source": "owner:test"}
    built = build_cond62(**inputs)
    assert built["vector62"][:12] == [0.0] * 12
    assert built["present_mask"][:12] == [False] * 12
    assert "unprovable" in built["receipt"]["blocks"]["dyn12"]["reason"]


def test_step_slot_ages_and_bounds():
    inputs = golden_inputs()
    inputs["step"] = {**inputs["step"], "runner_age_seconds": 471.0,
                      "age_seconds": 10.0}
    built = build_cond62(**inputs)
    # Runner age 471 + block age 10 = 481 past the 480 bound: stale.
    assert built["vector62"][56:59] == [0.0] * 3
    assert built["slot_presence"][56:59] == ["STALE"] * 3
    step = built["receipt"]["blocks"]["step"]
    assert step["slot_ages_seconds"][2] == 481.0
    assert step["runner_age_seconds"] == 481.0
    assert step["slot_labels"][2] == "RECORDED-derived"
    # Round slots age from block age; slow counters stay present.
    inputs["step"] = {**inputs["step"], "runner_age_seconds": 0.0,
                      "age_seconds": 481.0}
    built = build_cond62(**inputs)
    assert built["slot_presence"][59:61] == ["STALE", "STALE"]
    assert built["present_mask"][54] is True
    assert built["present_mask"][61] is True


def test_guest_isolation_rejects_owner_sources():
    # A guest-looking source name does not authorize guest data.
    with pytest.raises(ValueError, match="provenance"):
        build_cond62(**golden_inputs(scope="guest") | {
            "dyn12": {"values": DYN12, "age_s": 0.0,
                      "source": "guest:routed_public_d12"}})
    with pytest.raises(ValueError, match="provenance"):
        build_cond62(**golden_inputs(scope="guest") | {
            "dyn12": {"values": DYN12, "age_s": 0.0,
                      "source": "owner:onyxx_cns_dyn12"}})
    with pytest.raises(ValueError, match="allowlist"):
        guest_block(values=DYN12, age_s=0.0, producer="owner_her54")
    inputs = golden_inputs(scope="guest")
    inputs["dyn12"] = guest_block(values=DYN12, age_s=10.0,
                                  producer="guest_routed_d12",
                                  label="DERIVED")
    inputs["her54_body"] = guest_block(
        values=BODY, age_s=10.0, producer="routed_quantum_band",
        semantics="quantum_band_simulated", label="SIMULATED")
    guest = build_cond62(**inputs)
    owner = build_cond62(**golden_inputs(scope="owner"))
    assert guest["vector62"] == owner["vector62"]
    assert guest["present_mask"] == owner["present_mask"]
    assert guest["receipt"]["slots_12_17_semantics"] == \
        "quantum_band_simulated"
    assert owner["receipt"]["slots_12_17_semantics"] == "her54_body_derived"
    # Routed owner state with private receipts cannot become guest.
    routed = {"d12": DYN12, "d42": BODY + [0.0] * 36,
              "mask12": [True] * 12, "mask42": [True] * 42,
              "receipts": [{"source": "heart", "masked": False}]}
    with pytest.raises(ValueError, match="private"):
        from_routed(routed, scope="guest", now=NOW)


def _record(age_s=10.0):
    import datetime as dt
    ts = dt.datetime.fromtimestamp(NOW - age_s, dt.timezone.utc)
    return {
        "generated_at_utc": ts.isoformat().replace("+00:00", "Z"),
        "cns": {"roles": {"dyn12": DYN12}},
        "her54": {"output_condition54": [0.0] * 12 + BODY + [0.0] * 36},
        "spark_signal": {"vector36": SPARK, "mask36": [True] * 36,
                         "applied": True, "presence": "PRESENT", "tick": 42,
                         "tick_at_epoch": NOW - 10.0},
        "step_signal": {"vector8": STEP, "mask8": [True] * 8,
                        "slot_presence": ["PRESENT"] * 8,
                        "runner_age_seconds": 90.0},
    }


def test_five_route_parity_same_inputs():
    # Onyxx route and server Talk route share the record adapter.
    onyxx = from_onyxx_record(_record(), now=NOW, scope="onyxx")
    # Step runner age: record adapter adds record age 10 to 90 = 100,
    # matching the golden step input. Block age 10 matches golden.
    golden = build_cond62(**golden_inputs())
    assert onyxx["vector62"] == golden["vector62"]
    assert onyxx["present_mask"] == golden["present_mask"]

    spec = importlib.util.spec_from_file_location(
        "zeref_talk_github_cond62", ROOT / "scripts" / "zeref_talk_github.py")
    talk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(talk)
    vector, receipt = talk.condition62_from_dyn12(
        DYN12, record=_record(), pin=None, now=NOW)
    assert vector == golden["vector62"]
    assert receipt["cond62"]["present_mask"] == [True] * 62
    assert receipt["her54_dyn12"]["slots_12_17"] == "present HER54 body"
    assert vector[12:18] == [float32(v) for v in BODY]
    assert any(v != 0.0 for v in vector[12:18])

    # Guest route through routed public state.
    routed = {"d12": DYN12, "d42": BODY + [0.0] * 36,
              "mask12": [True] * 12, "mask42": [True] * 6 + [False] * 36}
    guest = from_routed(
        routed, scope="guest", now=NOW, age_s=10.0,
        spark_result={"vector36": SPARK, "mask36": [True] * 36,
                      "applied": True, "presence": "PRESENT", "tick": 42,
                      "tick_at_epoch": NOW - 10.0, "source": "public:test"},
        step_result={"vector8": STEP, "mask8": [True] * 8,
                     "slot_presence": ["PRESENT"] * 8,
                     "runner_age_seconds": 90.0, "age_seconds": 10.0,
                     "source": "public:test"})
    assert guest["vector62"] == golden["vector62"]
    assert guest["receipt"]["blocks"]["dyn12"]["source"] == "guest:guest_routed_d12"
    assert guest["receipt"]["blocks"]["her54_body"]["source"] == "guest:routed_quantum_band"

    # Training route: bank row shape, slot 7 present in dyn12.
    row = [0.0] * 54
    row[7] = DYN12[7]
    row[12:18] = BODY
    row[18:54] = SPARK
    training = from_training_row(row, step_vector8=STEP)
    assert training["vector62"][7] == float32(DYN12[7])
    assert training["vector62"][12:62] == golden["vector62"][12:62]
    assert training["present_mask"][:12] == [False] * 7 + [True] + [False] * 4
    assert training["slot_presence"][0] == "ABSENT"


def test_server_talk_body_absent_labelled_exact_zero():
    spec = importlib.util.spec_from_file_location(
        "zeref_talk_github_cond62_absent",
        ROOT / "scripts" / "zeref_talk_github.py")
    talk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(talk)
    vector, receipt = talk.condition62_from_dyn12(
        DYN12, record={}, pin=None, now=NOW)
    assert vector[12:18] == [0.0] * 6
    assert receipt["cond62"]["present_mask"][12:18] == [False] * 6
    assert receipt["her54_dyn12"]["slots_12_17"] == \
        "exact zeros labelled ABSENT"


def test_onyxx_meta_publishes_cond62_receipt():
    spec = importlib.util.spec_from_file_location(
        "zeref_onyxx_meta_cond62", ROOT / "scripts" / "zeref_onyxx_meta.py")
    meta_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(meta_mod)
    record = _record()
    record.update({
        "schema": "zeref-onyxx-layer-cycle/v1", "chain_verified": True,
        "tick": 7, "mode": "heartbeat", "chain_seq": 7,
        "chain_head": "a" * 64,
        "world_spark": {"condition54": [0.0] * 54, "state12": [0.0] * 12,
                        "info": {"steps": 10, "p": 0.5}},
    })
    record["her54"].update({"energy_measured": 1.0, "entropy54": 2.0,
                            "simulated": True})
    import datetime as dt
    generated = dt.datetime.fromtimestamp(
        NOW, dt.timezone.utc).isoformat().replace("+00:00", "Z")
    meta = meta_mod.build_meta(record, "1", "NavisWORLD/The-beast-box-",
                               "b" * 40, "c" * 64, "d" * 64,
                               generated_at=generated)
    cond62 = meta["cond62"]
    assert cond62["schema"] == "beastbox-cond62/v1"
    assert cond62["present_mask"] == [True] * 62
    assert cond62["vector62"][12:18] == [float32(v) for v in BODY]
    assert cond62["blocks"]["her54_body"]["age_seconds"] == 10.0
    assert cond62["blocks"]["step"]["slot_ages_seconds"][2] == 100.0


def _runner_attestation(t, now, age=15):
    from datetime import datetime, timezone
    stamp = lambda x: datetime.fromtimestamp(x, timezone.utc).isoformat()
    return {"schema": "onyxx-her54-receipt/v1", "phase2": {"status": "PASS"},
            "spark_live_step": t, "spark_live_step_at": stamp(now-age),
            "generated_at_utc": stamp(now-age)}


def test_direct_runner_transport_repairs_only_expired_runner_slots():
    from beastbox.step_signal import runner_t_value, runner_phase_values
    record = _record()
    record["step_signal"]["runner_age_seconds"] = 500
    record["step_signal"]["counters"] = {"runner_t": 1166000000}
    spec = importlib.util.spec_from_file_location(
        "talk_runner_transport", ROOT / "scripts" / "zeref_talk_github.py")
    talk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(talk)
    before, old = talk.condition62_from_dyn12(DYN12, record, now=NOW)
    receipt = _runner_attestation(1169050000, NOW)
    after, new = talk.condition62_from_dyn12(DYN12, record, now=NOW,
                                           runner_receipt=receipt)
    assert old["cond62"]["present_mask"][56:59] == [False]*3
    assert before[56:59] == [0.0]*3
    assert new["cond62"]["present_mask"][54:62] == [True]*8
    assert before[:56] == after[:56] and before[59:] == after[59:]
    assert after[56:59] == [float32(v) for v in (
        runner_t_value(1169050000), *runner_phase_values(1169050000))]
    block = new["cond62"]["blocks"]["step"]
    assert block["runner_transport"]["step_at"] == receipt["spark_live_step_at"]
    assert block["slot_ages_seconds"][2:5] == [15]*3
    assert block["labels"][2:5] == ["RECORDED-derived"]*3
    assert new["cond62"]["vector_sha256"] != old["cond62"]["vector_sha256"]


def test_direct_runner_transport_does_not_refresh_round_or_accept_bad_receipts():
    inputs = golden_inputs()
    inputs["step"] = {**inputs["step"], "age_seconds": 500,
                      "counters": {"runner_t": 1000}}
    old = build_cond62(**inputs)
    assert old["present_mask"][56:61] == [False]*5
    good = _runner_attestation(2000, NOW)
    fixed = build_cond62(**inputs, runner_receipt=good)
    assert fixed["present_mask"][56:61] == [True]*3 + [False]*2
    assert fixed["vector62"][59:61] == [0, 0]
    for bad in [
        _runner_attestation(2000, NOW, 481),
        _runner_attestation(2000, NOW, -1),
        _runner_attestation(999, NOW),
        {**good, "phase2": {"status": "FAIL"}},
        {**good, "spark_live_step": True},
        {**good, "spark_live_step_at": None},
        {**good, "schema": "wrong"},
    ]:
        assert build_cond62(**inputs, runner_receipt=bad) == old
    # Fresh carrier wins, and an owner attestation cannot enter guest
    # or training paths through this adapter.
    assert build_cond62(**golden_inputs(), runner_receipt=good) == build_cond62(**golden_inputs())
    for scope in ("guest", "training"):
        args = {"scope": scope, "now": NOW, "step": inputs["step"]}
        assert build_cond62(**args, runner_receipt=good) == build_cond62(**args)


def test_talk_workflow_fetches_runner_attestation_at_generation():
    workflow = (ROOT / ".github/workflows/talk-to-zeref.yml").read_text()
    serve = workflow.split("- name: Zeref replies (pinned checkpoint, verbatim)", 1)[1]
    assert "scripts/zeref_spark_receipt_bridge.py" in serve
    assert "--fetch-public --raw" in serve
    assert "args+=(--runner-receipt build/zeref-talk/runner-receipt.json)" in serve
    assert serve.index("--runner-receipt") < serve.index("python scripts/zeref_talk_github.py")


def test_slots_12_17_semantics_contract_fail_closed():
    built = build_cond62(**golden_inputs())
    receipt = built["receipt"]
    assert receipt["slots_12_17_semantics"] == "her54_body_derived"
    assert receipt["slots_12_17_semantics_contract"] == \
        "beastbox-cond62-slots12-17/v1"
    assert receipt["blocks"]["her54_body"]["semantics"] == \
        receipt["slots_12_17_semantics"]
    for mutate, reason in (
            (lambda b: b.pop("semantics"),
             "slots_12_17_semantics_unknown"),
            (lambda b: b.update(semantics="mystery"),
             "slots_12_17_semantics_unknown"),
            (lambda b: b.update(semantics="quantum_band_simulated"),
             "slots_12_17_semantics_mismatch"),
            (lambda b: b.update(label="SIMULATED"),
             "slots_12_17_semantics_mismatch")):
        inputs = golden_inputs()
        mutate(inputs["her54_body"])
        bad = build_cond62(**inputs)
        assert bad["vector62"][12:18] == [0.0] * 6
        assert bad["present_mask"][12:18] == [False] * 6
        block = bad["receipt"]["blocks"]["her54_body"]
        assert block["presence"] == "INVALID"
        assert block["reason"] == reason
        assert bad["vector62"][:12] == built["vector62"][:12]
    absent = build_cond62(scope="owner", now=NOW)
    assert absent["receipt"]["slots_12_17_semantics"] == "absent"
    assert absent["present_mask"][12:18] == [False] * 6
    # Declared valid semantics with absent values keeps the name,
    # never a present mask.
    inputs = golden_inputs()
    inputs["her54_body"] = {**inputs["her54_body"], "values": None}
    declared = build_cond62(**inputs)
    assert declared["receipt"]["slots_12_17_semantics"] == \
        "her54_body_derived"
    assert declared["present_mask"][12:18] == [False] * 6
    # Guest producer pairing: quantum producer with HER54 semantics
    # fails closed, provenance still authorizes the block shape.
    inputs = golden_inputs(scope="guest")
    inputs["dyn12"] = guest_block(values=DYN12, age_s=10.0,
                                  producer="guest_routed_d12",
                                  label="DERIVED")
    inputs["her54_body"] = guest_block(
        values=BODY, age_s=10.0, producer="routed_quantum_band",
        semantics="her54_body_derived", label="DERIVED")
    guest = build_cond62(**inputs)
    assert guest["vector62"][12:18] == [0.0] * 6
    assert guest["receipt"]["blocks"]["her54_body"]["presence"] == "INVALID"

def test_training_routed_scope_and_body_summary_profile():
    from beastbox.cond62 import her54_body_summary, HER54_BODY_SUMMARY_CONTRACT
    routed = {"d12": DYN12, "d42": BODY + [0.0]*36,
              "mask12": [True]*12, "mask42": [True]*42, "receipts": []}
    legacy = from_routed(routed, scope="training", now=NOW)
    assert legacy["receipt"]["slots_12_17_semantics"] == "quantum_band_simulated"
    assert legacy["receipt"]["body_summary_status"] == "legacy_quantum_band_simulated"
    assert legacy["vector62"][12:18] == [float32(v) for v in BODY]
    for scope in ("guest", "training", "owner"):
        isolated = from_routed(routed, scope=scope, now=NOW, body_summary_only=True)
        assert isolated["vector62"][12:18] == [0.0]*6
        assert isolated["present_mask"][12:18] == [False]*6
        assert isolated["receipt"]["body_summary_profile"] == HER54_BODY_SUMMARY_CONTRACT
    state = DYN12 + BODY + [0.0]*36
    body = her54_body_summary(state, age_s=10.0,
        source="owner:onyxx_her54_output_condition54_12_17")
    canonical = build_cond62(scope="owner", now=NOW, her54_body=body, body_summary_only=True)
    train = from_training_row(state, body_summary_only=True, recorded_her54=state)
    assert canonical["vector62"][12:18] == train["vector62"][12:18]
    assert canonical["receipt"]["body_summary_status"] == "canonical_her54_body"
    assert canonical["present_mask"][12:18] == [True]*6
    assert canonical["vector62"][12] == 0.0  # present zero
    stale = build_cond62(scope="owner", now=NOW,
        her54_body={**body, "age_s": 901}, body_summary_only=True)
    assert stale["present_mask"][12:18] == [False]*6
    assert stale["slot_presence"][12:18] == ["STALE"]*6
    missing = from_training_row(state, body_summary_only=True)
    assert missing["vector62"][12:18] == [0.0]*6
    assert missing["present_mask"][12:18] == [False]*6


def test_future_spark_clock_cannot_be_renewed_into_fresh_zero_age():
    inputs = golden_inputs()
    inputs["spark"]["tick_at_epoch"] = NOW + 0.05
    bad = build_cond62(**inputs)
    assert bad["vector62"][18:54] == [0.0]*36
    assert bad["present_mask"][18:54] == [False]*36
    assert bad["slot_presence"][18:54] == ["INVALID"]*36

"""Capture the exact public numerical condition used by owner Talk.

Only completed, full-width owner Talk with public non-device Onyxx state
can contribute a recorded condition. The teacher may attach it to a
screened lesson about the exact same question, not to a rewritten prompt.
No new writer, no new lesson authority, no guest or private state export.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct

SCHEMA = "zeref-recorded-talk-condition/v1"
PUBLIC_SCHEMA = "zeref-recorded-talk-condition/v2"
BODY_SUMMARY_CONTRACT = "beastbox-her54-body-summary/v1"
SOURCE = "RECORDED public Onyxx Talk conditioning"
FIELDS = ("recorded_cond62", "recorded_cond62_mask", "recorded_cond_source")
SEMANTICS_CONTRACT = "beastbox-cond62-slots12-17/v1"
SEMANTICS = "her54_body_derived"
BODY_SOURCE = "owner:onyxx_her54_output_condition54_12_17"


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _valid_pair(vector, mask):
    return (
        isinstance(vector, list) and len(vector) == 62
        and isinstance(mask, list) and len(mask) == 62
        and all(type(m) is bool for m in mask) and any(mask)
        and all(type(v) in (float, int) and math.isfinite(v) and abs(v) <= 1
                and (m or v == 0) for v, m in zip(vector, mask))
    )


def _vector_sha(vector):
    return hashlib.sha256(struct.pack("<62f", *vector)).hexdigest()


def _mask_sha(mask):
    return hashlib.sha256(bytes(mask)).hexdigest()


def capture(decision, cond_receipt, senses, text, checkpoint_sha, profile):
    """Return explicit absence or a snapshot of the actual sent vector."""
    absent = {"schema": SCHEMA, "present": False}
    if profile != "chat" or not isinstance(senses, dict):
        return {**absent, "reason": "not_public_owner_chat"}
    labels = senses.get("labels")
    if (not isinstance(labels, list) or not labels
            or any(x not in ("DERIVED", "SIMULATED", "RECORDED-derived")
                   for x in labels)
            or senses.get("measured_values")
            or type(senses.get("tick")) is not int):
        return {**absent, "reason": "device_carried_or_unknown_source"}
    if not isinstance(decision, dict) or decision.get("present") is not True:
        return {**absent, "reason": "condition_not_sent"}
    receipt = (cond_receipt or {}).get("cond62") or {}
    vector, mask = decision.get("vector"), receipt.get("present_mask")
    dyn = (receipt.get("blocks") or {}).get("dyn12") or {}
    body = (receipt.get("blocks") or {}).get("her54_body") or {}
    if (receipt.get("schema") != "beastbox-cond62/v1"
            or receipt.get("scope") != "owner"
            or receipt.get("width") != 62 or decision.get("width_sent") != 62
            or receipt.get("slots_12_17_semantics") != SEMANTICS
            or receipt.get("slots_12_17_semantics_contract")
            != SEMANTICS_CONTRACT
            or body.get("semantics") != SEMANTICS
            or body.get("source") != BODY_SOURCE
            or dyn.get("source") != "owner:onyxx_cns_dyn12"
            or not _valid_pair(vector, mask)
            or receipt.get("vector_sha256") != _vector_sha(vector)):
        return {**absent, "reason": "unverified_public_condition"}
    return {"schema": SCHEMA, "present": True, "label": "RECORDED",
            "source": SOURCE, "tick": senses["tick"],
            "source_labels": list(labels), "question_sha256": _sha(text.strip()),
            "checkpoint_sha256": checkpoint_sha, "vector62": list(vector),
            "present_mask": list(mask), "vector_sha256": _vector_sha(vector),
            "mask_sha256": _mask_sha(mask),
            "slots_12_17_semantics": SEMANTICS,
            "slots_12_17_semantics_contract": SEMANTICS_CONTRACT}



def public_proof_valid(proof, vector, mask):
    """Validate additive strict v2 source and canonical body proof.

    v1 is historical compatibility only. New owner inference uses v2.
    The source hash is SHA256 of canonical JSON, not a provider signature.
    """
    if not isinstance(proof, dict):
        return False
    if proof.get("schema") == SCHEMA:
        return True
    source = proof.get("public_source_proof")
    if proof.get("schema") != PUBLIC_SCHEMA or not isinstance(source, dict):
        return False
    return (
        source.get("schema") == "zeref-public-onyxx-condition-source/v1"
        and source.get("scope") == "public_numeric_onyxx"
        and source.get("private_device_inputs") is False
        and source.get("chain_verified") is True
        and source.get("tick") == proof.get("tick")
        and isinstance(source.get("generated_at_utc"), str)
        and all(re.fullmatch(r"[0-9a-f]{64}", str(source.get(k))) is not None
                for k in ("record_canonical_json_sha256", "chain_head", "body_state_sha256"))
        and proof.get("body_summary_contract") == BODY_SUMMARY_CONTRACT
        and all(mask[:18])
        and proof.get("body_summary_vector_sha256")
            == hashlib.sha256(struct.pack("<6f", *vector[12:18])).hexdigest()
    )


def capture_public_turn(decision, cond_receipt, senses, text, checkpoint_sha, profile,
                        *, source_record, selected_condition_applied):
    """Strict owner path: bind exact selected turn, unfiltered source, and body.

    The live senses adapter can filter old MEASURED fields out of its
    display. Inspect the original public record, not that filtered
    view, before authorizing a reusable training condition.
    """
    absent = {"schema": PUBLIC_SCHEMA, "present": False}
    proof = capture(decision, cond_receipt, senses, text, checkpoint_sha, profile)
    if proof.get("present") is not True:
        return {**proof, "schema": PUBLIC_SCHEMA}
    if selected_condition_applied is not True:
        return {**absent, "reason": "selected_turn_condition_not_applied"}
    r = source_record
    if not isinstance(r, dict) or r.get("schema") != "zeref-onyxx-layer-cycle/v1" \
            or r.get("chain_verified") is not True \
            or r.get("tick") != proof.get("tick") \
            or not isinstance(r.get("generated_at_utc"), str):
        return {**absent, "reason": "public_source_record_unverified"}
    sensors = r.get("onyxx_sensors")
    simulation = r.get("sensor_simulation") or {}
    experiment = (r.get("experiment") or {}).get("inputs") or {}
    # No fresh or stale private device fields are exported, even if they
    # were stripped out of the displayed senses before capture.
    if (not isinstance(simulation, dict)
            or simulation.get("device_measurements") is not False
            or experiment.get("sensor_channels") != []
            or (sensors is not None and (not isinstance(sensors, dict)
                or any(sensors.get(k) for k in ("sight", "sound", "optin"))))):
        return {**absent, "reason": "original_source_device_or_unknown_inputs"}
    from beastbox.cond62 import vector_sha256, float32, HER54_BODY_SUMMARY_CONTRACT
    condition = (r.get("her54") or {}).get("output_condition54")
    dyn12 = ((r.get("cns") or {}).get("roles") or {}).get("dyn12")
    if not isinstance(condition, list) or len(condition) != 54 \
            or not isinstance(dyn12, list) or len(dyn12) != 12 \
            or any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1
                   for v in condition + dyn12):
        return {**absent, "reason": "original_her54_state_unverified"}
    carrier = (cond_receipt or {}).get("cond62") or {}
    body = (carrier.get("blocks") or {}).get("her54_body") or {}
    vector, mask = proof["vector62"], proof["present_mask"]
    state_sha = vector_sha256(condition)
    if (body.get("body_summary_contract") != HER54_BODY_SUMMARY_CONTRACT
            or body.get("body_summary_state_sha256") != state_sha
            or not all(mask[:18])
            or vector[:18] != [float32(v) for v in dyn12 + condition[12:18]]):
        return {**absent, "reason": "canonical_her54_body_unverified"}
    try:
        record_bytes = json.dumps(r, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError):
        return {**absent, "reason": "public_record_serialization_invalid"}
    proof.update(schema=PUBLIC_SCHEMA, body_summary_contract=BODY_SUMMARY_CONTRACT,
                 body_summary_vector_sha256=vector_sha256(vector[12:18]),
                 public_source_proof={
                     "schema": "zeref-public-onyxx-condition-source/v1",
                     "scope": "public_numeric_onyxx",
                     "private_device_inputs": False,
                     "chain_verified": True, "tick": r["tick"],
                     "chain_head": r.get("chain_head"),
                     "generated_at_utc": r["generated_at_utc"],
                     "record_canonical_json_sha256": hashlib.sha256(record_bytes).hexdigest(),
                     "body_state_sha256": state_sha})
    if not public_proof_valid(proof, vector, mask):
        return {**absent, "reason": "public_source_proof_invalid"}
    return proof

def attach(result, row):
    """Attach only to the exact screened question, never a rewritten lesson."""
    proof = result.get("recorded_condition") or {}
    if not isinstance(proof, dict):
        return {"present": False, "reason": "invalid_condition_proof"}
    if proof.get("present") is not True:
        return {"present": False, "reason": proof.get("reason", "no_recorded_turn")}
    if not isinstance(row.get("user"), str) or row["user"].strip() != str(result.get("cory") or "").strip():
        return {"present": False, "reason": "teacher_question_differs"}
    vector, mask = proof.get("vector62"), proof.get("present_mask")
    if not _valid_pair(vector, mask):
        return {"present": False, "reason": "invalid_condition"}
    carrier = (result.get("condition54") or {}).get("cond62") or {}
    if (result.get("release_asset_verified") is not True
            or proof.get("checkpoint_sha256") != result.get("checkpoint_sha256")
            or proof.get("vector_sha256") != carrier.get("vector_sha256")
            or proof.get("present_mask") != carrier.get("present_mask")
            or (carrier.get("body_summary_status") == "canonical_her54_body"
                and proof.get("schema") != PUBLIC_SCHEMA)
            or not public_proof_valid(proof, vector, mask)):
        return {"present": False, "reason": "producer_receipt_mismatch"}
    candidate = {**row, FIELDS[0]: vector, FIELDS[1]: mask, FIELDS[2]: SOURCE}
    candidate["provenance"] = {**row["provenance"],
                               "recorded_cond_proof": {k: v for k, v in proof.items()
                                                       if k not in ("vector62", "present_mask")}}
    if not valid_row(candidate):
        return {"present": False, "reason": "invalid_condition_proof"}
    row.update(candidate)
    return {"present": True, "width": 62, "mask_count": sum(mask),
            "slots_12_17_semantics": SEMANTICS,
            "slots_12_17_semantics_contract": SEMANTICS_CONTRACT,
            "vector_sha256": proof["vector_sha256"], "mask_sha256": proof["mask_sha256"],
            "label": "RECORDED", "lesson_label": "TAUGHT"}


def valid_row(row):
    """Legacy unconditioned rows stay valid; partial or tampered proof fails."""
    provenance = row.get("provenance") or {}
    if not any(k in row for k in FIELDS) and "recorded_cond_proof" not in provenance:
        return True
    proof = provenance.get("recorded_cond_proof") or {}
    vector, mask = row.get(FIELDS[0]), row.get(FIELDS[1])
    labels = proof.get("source_labels")
    return (
        proof.get("schema") in (SCHEMA, PUBLIC_SCHEMA) and proof.get("present") is True
        and proof.get("label") == "RECORDED"
        and row.get(FIELDS[2]) == SOURCE and proof.get("source") == SOURCE
        and isinstance(labels, list) and bool(labels)
        and all(x in ("DERIVED", "SIMULATED", "RECORDED-derived") for x in labels)
        and type(proof.get("tick")) is int
        and isinstance(row.get("user"), str)
        and proof.get("question_sha256") == _sha(row["user"].strip())
        and isinstance(proof.get("checkpoint_sha256"), str)
        and re.fullmatch(r"[0-9a-f]{64}", proof["checkpoint_sha256"]) is not None
        and proof["checkpoint_sha256"] == provenance.get("checkpoint_sha256")
        and proof.get("slots_12_17_semantics") == SEMANTICS
        and proof.get("slots_12_17_semantics_contract") == SEMANTICS_CONTRACT
        and _valid_pair(vector, mask)
        and proof.get("vector_sha256") == _vector_sha(vector)
        and proof.get("mask_sha256") == _mask_sha(mask)
        and public_proof_valid(proof, vector, mask)
    )


def preservable_exact_question(result):
    """Exact Cory question only when the recorded proof fully verifies.

    Returns None for any forged, stale, mismatched, or wrong-semantics
    proof, so the canonical teacher path runs unchanged and attach
    receipts the honest reason. Never forces owner text into a row
    that would admit without recorded fields.
    """
    if not isinstance(result, dict):
        return None
    proof = result.get("recorded_condition")
    cory = result.get("cory")
    if not isinstance(proof, dict) or not isinstance(cory, str):
        return None
    text = cory.strip()
    if not text:
        return None
    labels = proof.get("source_labels")
    vector, mask = proof.get("vector62"), proof.get("present_mask")
    carrier = (result.get("condition54") or {}).get("cond62") or {}
    checkpoint = proof.get("checkpoint_sha256")
    if not (
        proof.get("schema") in (SCHEMA, PUBLIC_SCHEMA) and proof.get("present") is True
        and proof.get("label") == "RECORDED"
        and proof.get("source") == SOURCE
        and proof.get("slots_12_17_semantics") == SEMANTICS
        and proof.get("slots_12_17_semantics_contract") == SEMANTICS_CONTRACT
        and type(proof.get("tick")) is int
        and isinstance(labels, list) and bool(labels)
        and all(x in ("DERIVED", "SIMULATED", "RECORDED-derived")
                for x in labels)
        and proof.get("question_sha256") == _sha(text)
        and isinstance(checkpoint, str)
        and re.fullmatch(r"[0-9a-f]{64}", checkpoint) is not None
        and checkpoint == result.get("checkpoint_sha256")
        and result.get("release_asset_verified") is True
        and _valid_pair(vector, mask)
        and proof.get("vector_sha256") == _vector_sha(vector)
        and proof.get("mask_sha256") == _mask_sha(mask)
        and carrier.get("vector_sha256") == proof.get("vector_sha256")
        and carrier.get("present_mask") == mask
        and (carrier.get("body_summary_status") != "canonical_her54_body"
             or proof.get("schema") == PUBLIC_SCHEMA)
        and public_proof_valid(proof, vector, mask)
    ):
        return None
    return text

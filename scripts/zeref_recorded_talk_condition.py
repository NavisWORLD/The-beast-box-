"""Capture the exact public numerical condition used by owner Talk.

Only completed, full-width owner Talk with public non-device Onyxx state
can contribute a recorded condition. The teacher may attach it to a
screened lesson about the exact same question, not to a rewritten prompt.
No new writer, no new lesson authority, no guest or private state export.
"""
from __future__ import annotations

import hashlib
import math
import re
import struct

SCHEMA = "zeref-recorded-talk-condition/v1"
SOURCE = "RECORDED public Onyxx Talk conditioning"
FIELDS = ("recorded_cond62", "recorded_cond62_mask", "recorded_cond_source")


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
    if (receipt.get("schema") != "beastbox-cond62/v1"
            or receipt.get("scope") != "owner"
            or receipt.get("width") != 62 or decision.get("width_sent") != 62
            or dyn.get("source") != "owner:onyxx_cns_dyn12"
            or not _valid_pair(vector, mask)
            or receipt.get("vector_sha256") != _vector_sha(vector)):
        return {**absent, "reason": "unverified_public_condition"}
    return {"schema": SCHEMA, "present": True, "label": "RECORDED",
            "source": SOURCE, "tick": senses["tick"],
            "source_labels": list(labels), "question_sha256": _sha(text.strip()),
            "checkpoint_sha256": checkpoint_sha, "vector62": list(vector),
            "present_mask": list(mask), "vector_sha256": _vector_sha(vector),
            "mask_sha256": _mask_sha(mask)}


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
            or proof.get("present_mask") != carrier.get("present_mask")):
        return {"present": False, "reason": "producer_receipt_mismatch"}
    candidate = {**row, FIELDS[0]: vector, FIELDS[1]: mask, FIELDS[2]: SOURCE}
    candidate["provenance"] = {**row["provenance"],
                               "recorded_cond_proof": {k: v for k, v in proof.items()
                                                       if k not in ("vector62", "present_mask")}}
    if not valid_row(candidate):
        return {"present": False, "reason": "invalid_condition_proof"}
    row.update(candidate)
    return {"present": True, "width": 62, "mask_count": sum(mask),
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
        proof.get("schema") == SCHEMA and proof.get("present") is True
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
        and _valid_pair(vector, mask)
        and proof.get("vector_sha256") == _vector_sha(vector)
        and proof.get("mask_sha256") == _mask_sha(mask)
    )

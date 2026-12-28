"""Recorded utterance conditioning is an indivisible, validated 62-wide row."""
from __future__ import annotations

import hashlib
import math
import re
import struct

SOURCE = "RECORDED public Onyxx Talk conditioning"
SEMANTICS_CONTRACT = "beastbox-cond62-slots12-17/v1"
SEMANTICS = "her54_body_derived"
LEGACY_SOURCES = {"RECORDED", "RECORDED talk cond62 receipt"}
FIELDS = ("recorded_cond62", "recorded_cond62_mask", "recorded_cond_source",
          "recorded_cond_proof", "recorded_cond_question_sha256")
SHA = re.compile(r"[0-9a-f]{64}")
BLOCKS = (("dyn12", 0, 12), ("her54", 12, 18), ("spark", 18, 54), ("step", 54, 62))


def has_recorded(row):
    return isinstance(row, dict) and any(k in row for k in FIELDS)


def recorded_cond62(row):
    if not has_recorded(row):
        return None
    source = row.get("recorded_cond_source")
    if not isinstance(source, str) or source not in LEGACY_SOURCES | {SOURCE}:
        return None
    vector, mask = row.get("recorded_cond62"), row.get("recorded_cond62_mask")
    if not isinstance(vector, (list, tuple)) or not isinstance(mask, (list, tuple)):
        return None
    if len(vector) != 62 or len(mask) != 62:
        return None
    if not all(type(m) is bool for m in mask):
        return None
    if not all(type(x) in (int, float) and -1 <= x <= 1 and math.isfinite(x)
               and (m or x == 0) for x, m in zip(vector, mask)):
        return None
    if not any(mask):
        return None
    proof_any = row.get("recorded_cond_proof")
    if isinstance(proof_any, dict) and (
            proof_any.get("slots_12_17_semantics") not in (None, SEMANTICS)
            or row.get("slots_12_17_semantics") not in (None, SEMANTICS)):
        return None
    if source == SOURCE:
        proof = row.get("recorded_cond_proof")
        if not isinstance(proof, dict):
            return None
        labels = proof.get("source_labels")
        question_sha = row.get("recorded_cond_question_sha256")
        if isinstance(row.get("user"), str):
            question_sha = hashlib.sha256(row["user"].strip().encode()).hexdigest()
        from zeref_recorded_talk_condition import public_proof_valid
        if not (
            proof.get("schema") in ("zeref-recorded-talk-condition/v1",
                                    "zeref-recorded-talk-condition/v2")
            and proof.get("present") is True and proof.get("label") == "RECORDED"
            and proof.get("source") == SOURCE and type(proof.get("tick")) is int
            and proof.get("slots_12_17_semantics") == SEMANTICS
            and proof.get("slots_12_17_semantics_contract")
            == SEMANTICS_CONTRACT
            and isinstance(labels, list) and labels
            and all(x in ("DERIVED", "SIMULATED", "RECORDED-derived") for x in labels)
            and SHA.fullmatch(str(proof.get("checkpoint_sha256")))
            and SHA.fullmatch(str(question_sha))
            and question_sha == proof.get("question_sha256")
            and proof.get("vector_sha256") == hashlib.sha256(struct.pack("<62f", *vector)).hexdigest()
            and proof.get("mask_sha256") == hashlib.sha256(bytes(mask)).hexdigest()
            and public_proof_valid(proof, vector, mask)
        ):
            return None
    return [float(x) for x in vector], list(mask)


def override_recorded(row, state, steps, dropped):
    """Return state/step after the old RNG draws, never splice recorded/virtual.

    Invalid claimed recordings are text-only. True zero with a present mask
    remains a recorded measurement. Non-recorded rows retain old draws.
    """
    if not has_recorded(row):
        return state, steps, None
    rec = recorded_cond62(row)
    if rec is None:
        return [0.] * 54, [0.] * 8, {"status": "invalid", "mask": [False] * 62}
    if dropped:
        return [0.] * 54, [0.] * 8, {"status": "dropped", "mask": [False] * 62}
    vector, mask = rec
    proof = row.get("recorded_cond_proof") or {}
    return vector[:54], vector[54:], {"status": "applied", "mask": mask,
        "slots_12_17_semantics": SEMANTICS,
        "slots_12_17_semantics_contract": SEMANTICS_CONTRACT,
        "verified_producer": row.get("recorded_cond_source") == SOURCE,
        "verified_public_source": (row.get("recorded_cond_source") == SOURCE
                                   and proof.get("schema") == "zeref-recorded-talk-condition/v2"),
        "vector_sha256": proof.get("vector_sha256"), "mask_sha256": proof.get("mask_sha256")}


def receipt_counts(receipts):
    counts = {"applied": 0, "dropped": 0, "invalid": 0, "present_counts": [0] * 62,
              "verified_producer_rows": 0, "verified_public_source_rows": 0,
              "verified_pairs": {},
              "slots_12_17_semantics": SEMANTICS,
              "slots_12_17_semantics_contract": SEMANTICS_CONTRACT,
              "semantics_mismatch_rows": 0}
    for receipt in receipts:
        if receipt is None:
            continue
        counts[receipt["status"]] += 1
        if receipt.get("slots_12_17_semantics") not in (None, SEMANTICS):
            counts["semantics_mismatch_rows"] += 1
        if receipt.get("verified_public_source"):
            counts["verified_public_source_rows"] += 1
        if receipt.get("verified_producer"):
            counts["verified_producer_rows"] += 1
            key = receipt["vector_sha256"] + ":" + receipt["mask_sha256"]
            counts["verified_pairs"][key] = counts["verified_pairs"].get(key, 0) + 1
        for i, m in enumerate(receipt["mask"]):
            counts["present_counts"][i] += int(m)
    counts["blocks"] = {name: sum(counts["present_counts"][lo:hi])
                        for name, lo, hi in BLOCKS}
    return counts

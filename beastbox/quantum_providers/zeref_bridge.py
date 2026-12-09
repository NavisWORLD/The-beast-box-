from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

from beastbox.quantum_providers.observation import verify_observation
from beastbox.state_family import StateFamily

BRIDGE_SCHEMA = "cosmos-zeref-provider-bridge-v1"
LEDGER_SCHEMA = "cosmos-zeref-git-memory-v1"
ZERO_SHA256 = "0" * 64


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def apply_observation_to_zeref(
    receipt: Mapping[str, Any],
    state_family: StateFamily,
    *,
    sequence: int,
) -> dict[str, Any]:
    """Explicitly apply a verified 12-value provider observation to a caller-owned state.

    This does not import into or run the canonical Zeref loop. The caller must
    opt in and provide the state object. Existing HER54 equations are untouched.
    """
    verified = verify_observation(receipt)
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
        raise ValueError("sequence must be a positive integer")
    vector = [float(value) for value in receipt["vector12"]]
    if len(vector) != 12 or any(not -1.0 <= value <= 1.0 for value in vector):
        raise ValueError("provider vector must be 12 bounded values")
    state = state_family.update(vector)
    if len(state["dyn12"]) != 12 or len(state["dyn42"]) != 42 or len(state["dyn54"]) != 54:
        raise RuntimeError("Zeref state dimensions changed")
    if state["dyn54"] != state["dyn12"] + state["dyn42"]:
        raise RuntimeError("dyn54 is not exact dyn12 plus dyn42")
    payload = {
        "schema": BRIDGE_SCHEMA,
        "sequence": sequence,
        "observation_receipt_sha256": verified["receipt_sha256"],
        "provider": verified["provider"],
        "shots": verified["shots"],
        "input_vector12_sha256": _sha256(vector),
        "state_step": state_family.step,
        "dyn12": list(state["dyn12"]),
        "dyn42": list(state["dyn42"]),
        "dyn54": list(state["dyn54"]),
        "state_sha256": _sha256({
            "dyn12": state["dyn12"],
            "dyn42": state["dyn42"],
            "dyn54": state["dyn54"],
        }),
        "claim_boundary": {
            "canonical_zeref_loop_modified": False,
            "her54_equations_modified": False,
            "hardware_source_class_declared": verified["provider"]["source_class"] == "hardware",
            "hardware_execution_independently_verified": False,
            "cross_provider_learning_proven": False,
            "quantum_advantage_proven": False,
        },
    }
    return {**payload, "record_sha256": _sha256(payload)}


def append_git_memory_record(path: str | Path, record: Mapping[str, Any]) -> dict[str, Any]:
    """Append a hash-chained record to a separate simulated Git-memory JSONL ledger."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        lines = [line for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        lines = []
    parent = ZERO_SHA256
    for line in lines:
        prior = json.loads(line)
        if prior.get("schema") != LEDGER_SCHEMA or prior.get("parent_sha256") != parent:
            raise ValueError("existing simulated Git-memory chain is invalid")
        payload = {key: value for key, value in prior.items() if key != "record_sha256"}
        if prior.get("record_sha256") != _sha256(payload):
            raise ValueError("existing simulated Git-memory record hash mismatch")
        parent = prior["record_sha256"]
    clean_record = dict(record)
    if clean_record.get("schema") != BRIDGE_SCHEMA:
        raise ValueError("record is not a COSMOS Zeref bridge record")
    payload = {
        "schema": LEDGER_SCHEMA,
        "sequence": len(lines) + 1,
        "parent_sha256": parent,
        "bridge_record": clean_record,
    }
    sealed = {**payload, "record_sha256": _sha256(payload)}
    encoded = _canonical(sealed) + b"\n"
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        with os.fdopen(descriptor, "ab", closefd=True) as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        raise
    return {"path": str(target), "sequence": sealed["sequence"], "parent_sha256": parent, "record_sha256": sealed["record_sha256"]}

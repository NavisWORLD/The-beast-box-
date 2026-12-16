#!/usr/bin/env python3
"""Extract the newest verified simulated QVM receipt from Zeref's diary.

Input is the complete append-only zeref-diary JSONL stream. Output is one
numbers-only CNS bridge receipt. Diary history and receipt hashes are checked
before the quantum role is allowed to consume the simulator features.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def digest(value: dict) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def verify_diary(lines):
    entries = []
    previous = None
    tick = 0
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError("invalid diary JSON at line %d" % line_number) from exc
        if not isinstance(entry, dict):
            raise ValueError("diary entry is not an object at line %d" % line_number)
        if entry.get("schema") != "zeref-diary/v1":
            raise ValueError("diary schema mismatch at line %d" % line_number)
        if entry.get("tick") != tick + 1:
            raise ValueError("diary tick gap at line %d" % line_number)
        if entry.get("prev_hash") != previous:
            raise ValueError("diary previous hash mismatch at line %d" % line_number)
        body = dict(entry)
        entry_hash = body.pop("hash", None)
        if not isinstance(entry_hash, str) or entry_hash != digest(body):
            raise ValueError("diary entry hash mismatch at line %d" % line_number)
        previous = entry["hash"]
        tick = entry["tick"]
        entries.append(entry)
    return entries


def qvm_receipt(entry):
    growth = entry.get("growth_source") or {}
    if (growth.get("kind") != "rigetti-qvm-simulated"
            or growth.get("simulated") is not True
            or growth.get("provider") != "azure-quantum/rigetti"
            or growth.get("target") != "rigetti.sim.qvm"):
        return None
    counts = growth.get("counts")
    shots = growth.get("shots")
    expected_job = "zeref-diary-tick-%d-%s" % (entry.get("tick", 0), entry.get("beast_id", ""))
    job_id = growth.get("job_id")
    if (not isinstance(counts, dict) or shots != 256
            or not isinstance(job_id, str) or not job_id.strip()
            or growth.get("job_name") != expected_job):
        return None
    if not counts or any(not isinstance(k, str) or len(k) != 3
                         or set(k) - {"0", "1"} for k in counts):
        return None
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0
           for v in counts.values()):
        return None
    if sum(counts.values()) != shots:
        return None
    counts_hash = digest(counts)
    counts_hash_field = growth.get("counts_sha256")
    quil_hash_field = growth.get("quil_sha256")
    def is_sha256(value):
        return (isinstance(value, str) and len(value) == 64
                and all(ch in "0123456789abcdef" for ch in value))

    if not is_sha256(counts_hash_field) or counts_hash != counts_hash_field:
        return None
    if not is_sha256(quil_hash_field):
        return None
    p = [sum(v for key, v in counts.items() if key[i] == "1") / shots
         for i in range(3)]
    odd = sum(v for key, v in counts.items()
              if key.count("1") % 2 == 1) / shots
    entropy = -sum((v / shots) * math.log2(v / shots)
                   for v in counts.values() if v) / 3.0
    ref = "zeref-diary:%d:%s" % (entry["tick"], entry["hash"])
    return {
        "schema": "zeref-qvm-cns-receipt/v1",
        "receipt_ref": ref,
        "source_tick": entry["tick"],
        "diary_entry_sha256": entry["hash"],
        "job_id": job_id,
        "target": growth["target"],
        "provider": growth["provider"],
        "simulated": True,
        "physical_hardware_execution": False,
        "shots": shots,
        "counts": {key: counts[key] for key in sorted(counts)},
        "counts_sha256": counts_hash,
        "quil_sha256": growth.get("quil_sha256"),
        "quantum_spark": [p[0], p[1], p[2], odd, entropy],
    }


def extract(lines):
    entries = verify_diary(lines)
    for entry in reversed(entries):
        receipt = qvm_receipt(entry)
        if receipt is not None:
            return receipt
    return None


def main():
    try:
        receipt = extract(sys.stdin)
    except ValueError as exc:
        sys.stderr.write("QVM diary bridge rejected: %s\n" % exc)
        return 2
    if receipt is not None:
        sys.stdout.write(json.dumps(receipt, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

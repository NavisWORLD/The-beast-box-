#!/usr/bin/env python3
"""Append and publish one verified Onyxx cycle without rewriting history."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def canonical_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value: dict) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def append_cycle(data_dir: Path, record: dict) -> dict:
    if not isinstance(record, dict):
        raise ValueError("cycle record must be an object")
    if record.get("schema") != "zeref-onyxx-layer-cycle/v1":
        raise ValueError("unexpected Onyxx cycle schema")
    if record.get("chain_verified") is not True:
        raise ValueError("source Appetite chain is not verified")
    tick = record.get("tick")
    chain_seq = record.get("chain_seq")
    chain_head = record.get("chain_head")
    if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
        raise ValueError("cycle tick must be a nonnegative integer")
    if isinstance(chain_seq, bool) or not isinstance(chain_seq, int) or chain_seq < 0:
        raise ValueError("source chain sequence must be a nonnegative integer")
    if not isinstance(chain_head, str) or len(chain_head) != 64:
        raise ValueError("source chain head must be a SHA-256 hex digest")
    try:
        int(chain_head, 16)
    except ValueError as exc:
        raise ValueError("source chain head is not hexadecimal") from exc

    data_dir.mkdir(parents=True, exist_ok=True)
    ledger = data_dir / "onyxx-cycles.jsonl"
    entries = []
    if ledger.exists():
        for line_no, line in enumerate(ledger.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"malformed ledger JSON at line {line_no}") from exc
            if not isinstance(entry, dict) or entry.get("schema") != "zeref-onyxx-ledger-entry/v1":
                raise ValueError(f"unsupported ledger entry at line {line_no}")
            seq = entry.get("seq")
            prev = entry.get("prev_hash")
            payload = entry.get("cycle")
            record_hash = entry.get("record_hash")
            if seq != len(entries) or prev != (entries[-1]["record_hash"] if entries else "genesis"):
                raise ValueError(f"broken ledger sequence or link at line {line_no}")
            expected = digest({"seq": seq, "prev_hash": prev, "cycle": payload})
            if record_hash != expected:
                raise ValueError(f"ledger hash mismatch at line {line_no}")
            if not isinstance(payload, dict):
                raise ValueError(f"missing cycle payload at line {line_no}")
            entries.append(entry)

    if entries:
        previous = entries[-1]["cycle"]
        previous_tick = previous.get("tick")
        previous_chain_seq = previous.get("chain_seq")
        if tick == previous_tick and chain_seq == previous_chain_seq and chain_head == previous.get("chain_head"):
            latest = data_dir / "onyxx-latest.json"
            latest.write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n",
                              encoding="utf-8")
            return {"status": "already_appended", "seq": entries[-1]["seq"],
                    "record_hash": entries[-1]["record_hash"]}
        if not isinstance(previous_tick, int) or tick <= previous_tick:
            raise ValueError("cycle tick must advance monotonically")
        if not isinstance(previous_chain_seq, int) or chain_seq <= previous_chain_seq:
            raise ValueError("source chain sequence must advance monotonically")

    seq = len(entries)
    prev_hash = entries[-1]["record_hash"] if entries else "genesis"
    hash_payload = {"seq": seq, "prev_hash": prev_hash, "cycle": record}
    record_hash = digest(hash_payload)
    entry = {
        "schema": "zeref-onyxx-ledger-entry/v1",
        "seq": seq,
        "prev_hash": prev_hash,
        "cycle": record,
        "record_hash": record_hash,
    }
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False) + "\n")

    latest = data_dir / "onyxx-latest.json"
    latest.write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n",
                      encoding="utf-8")
    return {"status": "appended", "seq": seq, "record_hash": record_hash}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True)
    parser.add_argument("--data-dir", required=True)
    args = parser.parse_args(argv)
    record = json.loads(Path(args.record).read_text(encoding="utf-8"))
    result = append_cycle(Path(args.data_dir), record)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

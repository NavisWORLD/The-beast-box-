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


def _base_record(record: dict) -> dict:
    return {key: value for key, value in record.items() if key != "onyxx_ledger"}


def _read_ledger(path: Path) -> list[dict]:
    entries = []
    if not path.exists():
        return entries
    previous_hash = "genesis"
    previous_tick = -1
    previous_chain_seq = -1
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"malformed ledger JSON at line {line_no}") from exc
        if not isinstance(record, dict) or record.get("schema") != "zeref-onyxx-layer-cycle/v1":
            raise ValueError(f"unsupported cycle record at line {line_no}")
        if record.get("chain_verified") is not True:
            raise ValueError(f"unverified source chain at line {line_no}")
        appetite = record.get("appetite")
        if appetite is not None and (
                not isinstance(appetite, dict)
                or appetite.get("chain_verified") is not True
                or appetite.get("chain_head") != record.get("chain_head")
                or appetite.get("chain_seq") != record.get("chain_seq")):
            raise ValueError(f"nested Appetite chain does not match cycle at line {line_no}")
        tick = record.get("tick")
        chain_seq = record.get("chain_seq")
        if isinstance(tick, bool) or not isinstance(tick, int) or tick <= previous_tick:
            raise ValueError(f"non-monotonic cycle tick at line {line_no}")
        if isinstance(chain_seq, bool) or not isinstance(chain_seq, int) or chain_seq <= previous_chain_seq:
            raise ValueError(f"non-monotonic source chain sequence at line {line_no}")
        record_hash = digest(_base_record(record))
        ledger_meta = record.get("onyxx_ledger")
        if ledger_meta is not None:
            if not isinstance(ledger_meta, dict):
                raise ValueError(f"invalid ledger metadata at line {line_no}")
            if ledger_meta.get("prev_hash") != previous_hash:
                raise ValueError(f"broken append-only link at line {line_no}")
            if ledger_meta.get("record_hash") != record_hash:
                raise ValueError(f"append-only record hash mismatch at line {line_no}")
        previous_hash = record_hash
        previous_tick = tick
        previous_chain_seq = chain_seq
        entries.append(record)
    return entries


def append_cycle(data_dir: Path, record: dict) -> dict:
    if not isinstance(record, dict):
        raise ValueError("cycle record must be an object")
    if record.get("schema") != "zeref-onyxx-layer-cycle/v1":
        raise ValueError("unexpected Onyxx cycle schema")
    if record.get("chain_verified") is not True:
        raise ValueError("source Appetite chain is not verified")
    appetite = record.get("appetite")
    if appetite is not None and (
            not isinstance(appetite, dict)
            or appetite.get("chain_verified") is not True
            or appetite.get("chain_head") != record.get("chain_head")
            or appetite.get("chain_seq") != record.get("chain_seq")):
        raise ValueError("nested Appetite chain does not match Onyxx cycle")
    tick = record.get("tick")
    chain_seq = record.get("chain_seq")
    chain_head = record.get("chain_head")
    if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
        raise ValueError("cycle tick must be a nonnegative integer")
    if isinstance(chain_seq, bool) or not isinstance(chain_seq, int) or chain_seq < 0:
        raise ValueError("source chain sequence must be a nonnegative integer")
    if not isinstance(chain_head, str) or len(chain_head) != 64:
        raise ValueError("source chain head must be a SHA-256 digest")
    try:
        int(chain_head, 16)
    except ValueError as exc:
        raise ValueError("source chain head is not hexadecimal") from exc

    data_dir.mkdir(parents=True, exist_ok=True)
    ledger = data_dir / "onyxx-cycles.jsonl"
    entries = _read_ledger(ledger)
    clean_record = _base_record(record)
    record_hash = digest(clean_record)
    if entries:
        previous = entries[-1]
        previous_hash = digest(_base_record(previous))
        if tick == previous["tick"] and chain_seq == previous["chain_seq"] and chain_head == previous["chain_head"]:
            (data_dir / "onyxx-latest.json").write_text(
                json.dumps(clean_record, sort_keys=True, indent=2, allow_nan=False) + "\n",
                encoding="utf-8")
            return {"status": "already_appended", "tick": tick,
                    "chain_seq": chain_seq, "record_hash": record_hash,
                    "prev_hash": previous.get("onyxx_ledger", {}).get("prev_hash", "genesis")}
        if tick <= previous["tick"]:
            raise ValueError("cycle tick must advance monotonically")
        if chain_seq <= previous["chain_seq"]:
            raise ValueError("source chain sequence must advance monotonically")
    else:
        previous_hash = "genesis"

    published = dict(clean_record)
    published["onyxx_ledger"] = {
        "prev_hash": previous_hash,
        "record_hash": record_hash,
        "format": "zeref-onyxx-ledger-link/v1",
    }
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(published, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False) + "\n")

    (data_dir / "onyxx-latest.json").write_text(
        json.dumps(clean_record, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8")
    return {"status": "appended", "tick": tick, "chain_seq": chain_seq,
            "record_hash": record_hash, "prev_hash": previous_hash}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True)
    parser.add_argument("--data-dir", required=True)
    args = parser.parse_args(argv)
    record = json.loads(Path(args.record).read_text(encoding="utf-8"))
    print(json.dumps(append_cycle(Path(args.data_dir), record), sort_keys=True))


if __name__ == "__main__":
    main()

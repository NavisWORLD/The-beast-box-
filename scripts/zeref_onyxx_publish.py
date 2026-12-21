#!/usr/bin/env python3
"""Append and publish one verified Onyxx cycle without rewriting history.

Ledger rotation: the active file stays bounded. When it reaches the rotate
threshold, the whole active file is renamed to an immutable segment file
(onyxx-cycles-<first>-<last>.jsonl), a manifest records every segment with
its byte size and SHA-256, and a fresh active file continues the same hash
chain from the archived head. Nothing is deleted or rewritten; total size
and record count are unbounded, the resident active file is bounded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

ACTIVE_NAME = "onyxx-cycles.jsonl"
MANIFEST_NAME = "onyxx-ledger-manifest.json"
MANIFEST_SCHEMA = "zeref-onyxx-ledger-manifest/v1"
# 512 KiB: well under the 1 MB Contents API read limit that the unrotated
# ledger already crossed, large enough that rotation is rare.
DEFAULT_ROTATE_BYTES = 524288


def canonical_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value: dict) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _base_record(record: dict) -> dict:
    return {key: value for key, value in record.items() if key != "onyxx_ledger"}


def _file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_ledger(path: Path, start_hash: str = "genesis",
                 start_tick: int = -1, start_chain_seq: int = -1) -> list[dict]:
    entries = []
    if not path.exists():
        return entries
    previous_hash = start_hash
    previous_tick = start_tick
    previous_chain_seq = start_chain_seq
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


def _empty_manifest() -> dict:
    return {"schema": MANIFEST_SCHEMA, "segments": []}


def _read_manifest(data_dir: Path) -> dict:
    path = data_dir / MANIFEST_NAME
    if not path.exists():
        return _empty_manifest()
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError("malformed Onyxx ledger manifest") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("unsupported Onyxx ledger manifest schema")
    segments = manifest.get("segments")
    if not isinstance(segments, list):
        raise ValueError("Onyxx ledger manifest segments must be a list")
    previous_head = "genesis"
    previous_last_tick = -1
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise ValueError(f"invalid ledger segment at index {index}")
        name = segment.get("file")
        if (not isinstance(name, str) or "/" in name or "\\" in name
                or not name.startswith("onyxx-cycles-") or not name.endswith(".jsonl")):
            raise ValueError(f"invalid ledger segment file at index {index}")
        for key in ("first_tick", "last_tick", "last_chain_seq", "records", "bytes"):
            value = segment.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"invalid ledger segment {key} at index {index}")
        if segment["first_tick"] <= previous_last_tick or segment["last_tick"] < segment["first_tick"]:
            raise ValueError(f"non-monotonic ledger segment ticks at index {index}")
        if segment.get("prev_head_hash") != previous_head:
            raise ValueError(f"broken ledger segment chain at index {index}")
        for key in ("sha256", "head_hash"):
            value = segment.get(key)
            if not isinstance(value, str) or len(value) != 64:
                raise ValueError(f"invalid ledger segment {key} at index {index}")
            try:
                int(value, 16)
            except ValueError as exc:
                raise ValueError(f"invalid ledger segment {key} at index {index}") from exc
        segment_path = data_dir / name
        if not segment_path.exists():
            raise ValueError(f"missing ledger segment file {name}")
        if segment_path.stat().st_size != segment["bytes"]:
            raise ValueError(f"ledger segment size mismatch for {name}")
        if _file_sha256(segment_path) != segment["sha256"]:
            raise ValueError(f"ledger segment hash mismatch for {name}")
        previous_head = segment["head_hash"]
        previous_last_tick = segment["last_tick"]
    return manifest


def _manifest_tail(manifest: dict) -> tuple[str, int, int]:
    segments = manifest["segments"]
    if not segments:
        return "genesis", -1, -1
    last = segments[-1]
    return last["head_hash"], last["last_tick"], last["last_chain_seq"]


def _write_manifest(data_dir: Path, manifest: dict, active_entries: list[dict],
                    rotate_bytes: int) -> dict:
    segments = manifest["segments"]
    active_path = data_dir / ACTIVE_NAME
    active_bytes = active_path.stat().st_size if active_path.exists() else 0
    segment_records = sum(s["records"] for s in segments)
    segment_bytes = sum(s["bytes"] for s in segments)
    if active_entries:
        head_hash = digest(_base_record(active_entries[-1]))
        last_tick = active_entries[-1]["tick"]
        last_chain_seq = active_entries[-1]["chain_seq"]
    else:
        head_hash, last_tick, last_chain_seq = _manifest_tail(manifest)
    published = {
        "schema": MANIFEST_SCHEMA,
        "active_file": ACTIVE_NAME,
        "rotate_bytes": rotate_bytes,
        "lifetime_ceiling": None,
        "segments": segments,
        "segment_count": len(segments),
        "active_records": len(active_entries),
        "active_bytes": active_bytes,
        "total_records": segment_records + len(active_entries),
        "total_bytes": segment_bytes + active_bytes,
        "head_hash": head_hash,
        "last_tick": last_tick if last_tick >= 0 else None,
        "last_chain_seq": last_chain_seq if last_chain_seq >= 0 else None,
    }
    tmp = data_dir / (MANIFEST_NAME + ".tmp")
    tmp.write_text(json.dumps(published, sort_keys=True, indent=2) + "\n",
                   encoding="utf-8")
    os.replace(tmp, data_dir / MANIFEST_NAME)
    return published


def _rotate(data_dir: Path, manifest: dict, active_entries: list[dict]) -> str:
    first_tick = active_entries[0]["tick"]
    last = active_entries[-1]
    name = f"onyxx-cycles-{first_tick:06d}-{last['tick']:06d}.jsonl"
    target = data_dir / name
    if target.exists():
        raise ValueError(f"ledger segment {name} already exists; refusing to rewrite")
    prev_head, _, _ = _manifest_tail(manifest)
    os.replace(data_dir / ACTIVE_NAME, target)
    manifest["segments"].append({
        "file": name,
        "first_tick": first_tick,
        "last_tick": last["tick"],
        "last_chain_seq": last["chain_seq"],
        "records": len(active_entries),
        "bytes": target.stat().st_size,
        "sha256": _file_sha256(target),
        "prev_head_hash": prev_head,
        "head_hash": digest(_base_record(last)),
    })
    return name


def append_cycle(data_dir: Path, record: dict,
                 rotate_bytes: int = DEFAULT_ROTATE_BYTES) -> dict:
    if isinstance(rotate_bytes, bool) or not isinstance(rotate_bytes, int) or rotate_bytes <= 0:
        raise ValueError("rotate threshold must be a positive integer")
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
    ledger = data_dir / ACTIVE_NAME
    manifest = _read_manifest(data_dir)
    tail_hash, tail_tick, tail_chain_seq = _manifest_tail(manifest)
    entries = _read_ledger(ledger, tail_hash, tail_tick, tail_chain_seq)
    clean_record = _base_record(record)
    record_hash = digest(clean_record)
    if entries:
        previous = entries[-1]
        previous_hash = digest(_base_record(previous))
        previous_tick = previous["tick"]
        previous_chain_seq = previous["chain_seq"]
    elif manifest["segments"]:
        previous = None
        previous_hash, previous_tick, previous_chain_seq = tail_hash, tail_tick, tail_chain_seq
    else:
        previous = None
        previous_hash, previous_tick, previous_chain_seq = "genesis", -1, -1
    if previous is None and manifest["segments"] and tick == previous_tick:
        # Retry of the last archived cycle after rotation emptied the
        # active file. The manifest tail alone cannot prove identity,
        # so read the segment tail record itself.
        segment_entries = _read_ledger(
            data_dir / manifest["segments"][-1]["file"],
            manifest["segments"][-1]["prev_head_hash"],
            manifest["segments"][-2]["last_tick"]
            if len(manifest["segments"]) > 1 else -1,
            manifest["segments"][-2]["last_chain_seq"]
            if len(manifest["segments"]) > 1 else -1)
        if segment_entries:
            previous = segment_entries[-1]
    if previous_tick >= 0:
        if (previous is not None and tick == previous_tick
                and chain_seq == previous_chain_seq
                and chain_head == previous["chain_head"]):
            # Exactly-once means the stored record wins. A retry whose
            # other fields differ is a fork, not a duplicate: refuse it
            # instead of returning a hash that is not in the ledger
            # and overwriting latest with an unappended variant.
            stored_hash = digest(_base_record(previous))
            if record_hash != stored_hash:
                raise ValueError(
                    "cycle tick already appended with different content")
            (data_dir / "onyxx-latest.json").write_text(
                json.dumps(_base_record(previous), sort_keys=True,
                           indent=2, allow_nan=False) + "\n",
                encoding="utf-8")
            published_manifest = _write_manifest(data_dir, manifest, entries, rotate_bytes)
            return {"status": "already_appended", "tick": tick,
                    "chain_seq": chain_seq, "record_hash": stored_hash,
                    "prev_hash": previous.get("onyxx_ledger", {}).get("prev_hash", tail_hash),
                    "rotated_segment": None,
                    "total_records": published_manifest["total_records"],
                    "total_bytes": published_manifest["total_bytes"],
                    "segment_count": published_manifest["segment_count"],
                    "active_bytes": published_manifest["active_bytes"]}
        if tick <= previous_tick:
            raise ValueError("cycle tick must advance monotonically")
        if chain_seq <= previous_chain_seq:
            raise ValueError("source chain sequence must advance monotonically")

    rotated_segment = None
    if entries and ledger.exists() and ledger.stat().st_size >= rotate_bytes:
        rotated_segment = _rotate(data_dir, manifest, entries)
        entries = []

    published = dict(clean_record)
    published["onyxx_ledger"] = {
        "prev_hash": previous_hash,
        "record_hash": record_hash,
        "format": "zeref-onyxx-ledger-link/v1",
    }
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(published, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False) + "\n")
    entries.append(published)

    (data_dir / "onyxx-latest.json").write_text(
        json.dumps(clean_record, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8")
    published_manifest = _write_manifest(data_dir, manifest, entries, rotate_bytes)
    return {"status": "appended", "tick": tick, "chain_seq": chain_seq,
            "record_hash": record_hash, "prev_hash": previous_hash,
            "rotated_segment": rotated_segment,
            "total_records": published_manifest["total_records"],
            "total_bytes": published_manifest["total_bytes"],
            "segment_count": published_manifest["segment_count"],
            "active_bytes": published_manifest["active_bytes"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--rotate-bytes", type=int, default=DEFAULT_ROTATE_BYTES)
    args = parser.parse_args(argv)
    record = json.loads(Path(args.record).read_text(encoding="utf-8"))
    print(json.dumps(append_cycle(Path(args.data_dir), record,
                                  rotate_bytes=args.rotate_bytes), sort_keys=True))


if __name__ == "__main__":
    main()

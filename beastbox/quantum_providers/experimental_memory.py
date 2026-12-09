from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Mapping

SCHEMA = "zeref-experimental-turn-v1"
ZERO_HASH = "0" * 64
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_WORD = re.compile(r"[a-z0-9]{2,}")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _hash(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _read_verified(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    previous = ZERO_HASH
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            raise ValueError("experimental ledger contains a blank record")
        row = json.loads(line)
        if not isinstance(row, dict) or row.get("schema") != SCHEMA:
            raise ValueError("experimental ledger schema mismatch")
        if row.get("sequence") != index or row.get("prev_hash") != previous:
            raise ValueError("experimental ledger chain sequence mismatch")
        payload = {key: value for key, value in row.items() if key != "entry_hash"}
        digest = row.get("entry_hash")
        if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None or _hash(payload) != digest:
            raise ValueError("experimental ledger entry hash mismatch")
        if row.get("canonical_memory_read") is not False or row.get("canonical_memory_write") is not False:
            raise ValueError("experimental record crossed canonical memory boundary")
        previous = digest
        rows.append(row)
    return rows


def append_experimental_turn(
    path: str | Path,
    *,
    prompt: str,
    primary_reply: str,
    observer_reflection: str,
    c54_hash: str,
) -> dict[str, Any]:
    """Append one isolated model-observation turn; this module has no canonical-store adapter."""
    if not isinstance(c54_hash, str) or _SHA256.fullmatch(c54_hash) is None:
        raise ValueError("c54_hash must be a lowercase SHA-256 digest")
    for name, value in (("prompt", prompt), ("primary_reply", primary_reply), ("observer_reflection", observer_reflection)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be non-empty text")
    target = Path(path)
    if target.is_symlink():
        raise ValueError("experimental ledger cannot be a symlink")
    if target.name == "zeref_session_context_v1":
        raise ValueError("experimental ledger path cannot name the canonical session store")
    rows = _read_verified(target)
    previous = rows[-1]["entry_hash"] if rows else ZERO_HASH
    payload = {
        "schema": SCHEMA,
        "sequence": len(rows) + 1,
        "prev_hash": previous,
        "prompt": prompt,
        "primary_reply": primary_reply,
        "observer_reflection": observer_reflection,
        "c54_hash": c54_hash,
        "canonical_untouched": "bb-deada969",
        "canonical_memory_read": False,
        "canonical_memory_write": False,
        "reflection_mode": "caller-supplied-observer-output",
    }
    entry = {**payload, "entry_hash": _hash(payload)}
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(entry, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return entry


def retrieve_experimental_turns(
    path: str | Path,
    *,
    query: str,
    c54_hash: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Verify the full chain, then rank prior turns by lexical overlap and exact c54 hash."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be non-empty text")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer in [1, 100]")
    if c54_hash is not None and (not isinstance(c54_hash, str) or _SHA256.fullmatch(c54_hash) is None):
        raise ValueError("c54_hash must be a lowercase SHA-256 digest")
    rows = _read_verified(Path(path))
    terms = set(_WORD.findall(query.lower()))
    ranked = []
    for row in rows:
        text = " ".join((row["prompt"], row["primary_reply"], row["observer_reflection"])).lower()
        overlap = len(terms.intersection(_WORD.findall(text)))
        state_match = bool(c54_hash and row["c54_hash"] == c54_hash)
        if overlap or state_match:
            ranked.append((int(state_match), overlap, row["sequence"], row))
    ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    matches = [item[3] for item in ranked[:limit]]
    return {
        "schema": "zeref-experimental-retrieval-v1",
        "ledger_entries_verified": len(rows),
        "matches": matches,
        "retrieval_count": len(matches),
        "canonical_untouched": "bb-deada969",
        "canonical_memory_read": False,
        "canonical_memory_write": False,
    }

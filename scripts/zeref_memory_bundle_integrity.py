"""Verify the exact canonical browser memory export before using owner lessons.

The owner supplies the independently approved device head. A hash chain alone
does not authenticate a person or grant permission to publish private memory.
No text or data leaves the local process.
"""
import hashlib
import json
import re

IDENTITY = "bb-deada969"
GENESIS = "0" * 64
HEX = re.compile(r"[0-9a-f]{64}\Z")
EVENT_KEYS = {
    "schema", "identity", "sequence", "previousHash", "timestamp",
    "type", "content", "metadata", "hash",
}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate memory JSON key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("invalid memory JSON number")


DECODER = json.JSONDecoder(object_pairs_hook=_pairs, parse_constant=_invalid_constant)


def _opaque_json_event(line):
    """Hash original JS canonical field bytes, not Python float reserialization.

    Browser stableJson sorts fields and emits compact JSON. Preserve raw nested
    values (including JavaScript numeric and Unicode formatting) while removing
    only the top-level hash member. All values are parsed with duplicate-key
    rejection. Noncanonical top-level layout fails closed.
    """
    if not line.startswith("{") or not line.endswith("}"):
        raise ValueError("invalid event layout")
    index = 1
    fields = {}
    raw = {}
    while index < len(line) - 1:
        start = index
        key, index = DECODER.raw_decode(line, index)
        if not isinstance(key, str) or key in fields or line[index:index+1] != ":":
            raise ValueError("invalid event key")
        value, index = DECODER.raw_decode(line, index + 1)
        fields[key] = value
        raw[key] = line[start:index]
        if line[index:index+1] == "}":
            break
        if line[index:index+1] != ",":
            raise ValueError("invalid event separator")
        index += 1
    if index != len(line) - 1 or set(fields) != EVENT_KEYS or list(fields) != sorted(fields):
        raise ValueError("unexpected event fields or noncanonical layout")
    payload = "{" + ",".join(raw[key] for key in fields if key != "hash") + "}"
    return fields, hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_owner_bundle(text, *, approved_head):
    """Return verified events; no partial recovery, no silently skipped events."""
    if not isinstance(approved_head, str) or not HEX.fullmatch(approved_head):
        raise ValueError("independently approved owner device head required")
    if not isinstance(text, str):
        raise ValueError("memory bundle must be text")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    # split on LF only: JavaScript permits embedded Unicode U+2028/U+2029.
    lines = [line.removesuffix("\r") for line in lines]
    if not lines or not lines[0]:
        raise ValueError("empty memory bundle")
    header = DECODER.decode(lines[0])
    if not isinstance(header, dict) or header.get("schema") != "zeref-git-memory-bundle-v1" or header.get("identity") != IDENTITY:
        raise ValueError("memory bundle identity or schema mismatch")
    if type(header.get("eventCount")) is not int or header["eventCount"] != len(lines) - 1 or header.get("head") != approved_head:
        raise ValueError("memory bundle count or approved head mismatch")
    previous = GENESIS
    events = []
    for sequence, line in enumerate(lines[1:], 1):
        row, digest = _opaque_json_event(line)
        if (row["schema"] != "zeref-memory-event-v1" or row["identity"] != IDENTITY
                or type(row["sequence"]) is not int or row["sequence"] != sequence
                or row["previousHash"] != previous or row["hash"] != digest
                or not isinstance(row["timestamp"], str) or not row["timestamp"]
                or not isinstance(row["type"], str)
                or not isinstance(row["content"], str) or not 0 < len(row["content"].encode("utf-8")) <= 65536
                or not isinstance(row["metadata"], dict)):
            raise ValueError(f"memory chain invalid at sequence {sequence}")
        previous = digest
        events.append(row)
    if previous != approved_head:
        raise ValueError("memory chain head differs from independently approved head")
    return events

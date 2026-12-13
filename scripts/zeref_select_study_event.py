#!/usr/bin/env python3
"""Select the newest complete, successful TAUGHT event for downstream loops.

Input is the append-only self-study ledger JSONL on stdin. Failed attempts
remain in the ledger for provenance but are never sent to Appetite or Onyxx.
"""
from __future__ import annotations
import json
import sys

entries = []
for line in sys.stdin:
    if not line.strip():
        continue
    try:
        entry = json.loads(line)
    except json.JSONDecodeError:
        continue
    row = entry.get("taught_row") or {}
    if (entry.get("status") == "studied"
            and isinstance(row, dict)
            and str(row.get("assistant") or "").strip()
            and str(entry.get("question") or "").strip()
            and str(entry.get("source_url") or "").strip()
            and entry.get("license") == "CC-BY-SA-4.0"
            and entry.get("hash")):
        entries.append(entry)

if entries:
    entry = entries[-1]
    row = entry["taught_row"]
    event = {
        "event_id": entry["hash"],
        "question": entry["question"],
        "narration": row["assistant"],
        "source": entry["source_url"],
        "license": entry["license"],
        "topic": entry.get("topic") or "",
        "confusion": entry.get("confusion_before"),
    }
    sys.stdout.write(json.dumps(event, sort_keys=True) + "\n")

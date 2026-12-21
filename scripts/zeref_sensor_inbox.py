#!/usr/bin/env python3
"""Sensor inbox: GitHub-native transport for browser sense summaries.

The browser producer (Pages onyxx-sender.mjs) computes numbers-only
summaries on device with explicit opt-in, but a static page cannot
write to a data branch and the bridge is down. Transport: the visitor
taps send, which opens a prefilled GitHub issue carrying the bounded
JSON payload; submitting it is the consent receipt. This script is
run by the sensor-inbox workflow on that issue: it extracts the
payload, validates it with the Onyxx layer's own validator (numbers
only, MEASURED/DERIVED labels, consent wins), and writes the inbox
wrapper the Onyxx workflow reads from the data branch.

Bounded: payload at most MAX_BYTES, one summary, no media, no strings
beyond schema and labels. Anything else is rejected whole and nothing
is written. Zero em dashes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zeref_onyxx_layer import validate_onyxx_sensors  # noqa: E402

SCHEMA = "zeref-sensor-inbox/v1"
TITLE_PREFIX = "zeref-sensors:"
MAX_BYTES = 4096
_FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def extract_payload(body: str) -> dict | None:
    if not isinstance(body, str) or len(body.encode("utf-8")) > MAX_BYTES * 4:
        return None
    match = _FENCE.search(body)
    raw = match.group(1) if match else body.strip()
    if len(raw.encode("utf-8")) > MAX_BYTES:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def build_inbox(body: str, now=None) -> dict | None:
    """Validate an issue body into the inbox wrapper, or None."""
    payload = extract_payload(body)
    if payload is None:
        return None
    summary = validate_onyxx_sensors(payload)
    if summary is None:
        return None
    # Consent is the receipt: at least one MEASURED channel must survive
    # the opt-in check. A world-only DERIVED payload, or numbers for a
    # channel the opt-in says is off, is not a sensor submission.
    if not (summary.get("sight") or summary.get("sound")):
        return None
    if now is None:
        now = datetime.now(timezone.utc)
    received_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    # Exactly-once identity is per submission, not per content: the same
    # numbers submitted again later are a new consent receipt and must
    # apply, while a replay of this same wrapper must not.
    canonical = json.dumps(
        {"received_at": received_at, "summary": summary}, sort_keys=True)
    return {
        "schema": SCHEMA,
        "received_at": received_at,
        "payload_sha256": hashlib.sha256(
            canonical.encode("utf-8")).hexdigest(),
        "summary": summary,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a sensor issue body into the inbox file.")
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    body = Path(args.body_file).read_text(encoding="utf-8", errors="replace")
    inbox = build_inbox(body)
    if inbox is None:
        print("sensor inbox: payload rejected, nothing written")
        return 3
    Path(args.out).write_text(
        json.dumps(inbox, indent=1, sort_keys=True), encoding="utf-8")
    print("sensor inbox: accepted sha %s" % inbox["payload_sha256"][:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

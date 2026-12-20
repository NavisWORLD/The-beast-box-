"""HER54 receipt freshness watchdog.

The live HER54 receipt is published to the Pages repo by a box-local
refresh loop. That loop is a single point of failure: if the box dies,
the receipt silently goes stale and the page can only label it STALE.
This checker runs on GitHub Actions instead, reads the published
receipt, and fails loudly when it is stale, not PASS, or its Spark
step stops advancing. It never writes the receipt and never invents
a fresher one. Labels stay honest: a failed check means STALE.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone

RECEIPT_URL = (
    "https://raw.githubusercontent.com/NavisWORLD/NavisWORLD/main/"
    "docs/live/zeref_pin_weights.json"
)
DEFAULT_MAX_AGE_S = 90 * 60


def parse_ts(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def check_receipt(receipt: dict, now: datetime, max_age_s: int = DEFAULT_MAX_AGE_S) -> dict:
    problems: list[str] = []
    generated = receipt.get("generated_at_utc")
    age_s = None
    if not generated:
        problems.append("missing generated_at_utc")
    else:
        age_s = (now - parse_ts(str(generated))).total_seconds()
        if age_s < -300:
            problems.append(f"generated_at_utc is {-age_s:.0f}s in the future")
        elif age_s > max_age_s:
            problems.append(f"receipt stale: age {age_s:.0f}s over limit {max_age_s}s")
    phase2 = (receipt.get("phase2") or {}).get("status")
    if phase2 != "PASS":
        problems.append(f"phase2 status is {phase2!r}, not PASS")
    step = receipt.get("spark_live_step")
    prev = receipt.get("spark_prev_step")
    if not isinstance(step, (int, float)):
        problems.append("missing spark_live_step")
    elif isinstance(prev, (int, float)) and step <= prev:
        problems.append(f"spark step not advancing: prev {prev} live {step}")
    return {
        "schema": "her54-receipt-freshness/v1",
        "ok": not problems,
        "age_s": None if age_s is None else round(age_s, 1),
        "max_age_s": max_age_s,
        "generated_at_utc": generated,
        "phase2_status": phase2,
        "spark_live_step": step,
        "spark_prev_step": prev,
        "problems": problems,
        "label": "FRESH" if not problems else "STALE",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=RECEIPT_URL)
    parser.add_argument("--max-age-s", type=int, default=DEFAULT_MAX_AGE_S)
    args = parser.parse_args(argv)
    request = urllib.request.Request(args.url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        receipt = json.load(response)
    result = check_receipt(receipt, datetime.now(timezone.utc), args.max_age_s)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

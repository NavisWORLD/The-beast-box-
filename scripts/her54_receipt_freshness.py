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
import os
import sys
import urllib.request
from datetime import datetime, timezone

RECEIPT_URL = (
    "https://raw.githubusercontent.com/NavisWORLD/NavisWORLD/main/"
    "docs/live/zeref_pin_weights.json"
)
DEFAULT_MAX_AGE_S = 90 * 60
RUNNER_SERVING_MAX_AGE_S = 480


def parse_ts(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("missing timezone")
    return stamp


def check_receipt(receipt: dict, now: datetime, max_age_s: int = DEFAULT_MAX_AGE_S,
                  checkpoint: dict | None = None) -> dict:
    problems: list[str] = []
    generated = receipt.get("generated_at_utc")
    age_s = None
    if not generated:
        problems.append("missing generated_at_utc")
    else:
        try:
            age_s = (now - parse_ts(str(generated))).total_seconds()
        except (ValueError, TypeError, AttributeError):
            problems.append("invalid generated_at_utc")
        if age_s is not None and age_s < 0:
            problems.append(f"generated_at_utc is {-age_s:.0f}s in the future")
        elif age_s is not None and age_s > max_age_s:
            problems.append(f"receipt stale: age {age_s:.0f}s over limit {max_age_s}s")
    phase2_body = receipt.get("phase2")
    phase2 = phase2_body.get("status") if isinstance(phase2_body, dict) else None
    if phase2 != "PASS":
        problems.append(f"phase2 status is {phase2!r}, not PASS")
    step = receipt.get("spark_live_step")
    prev = receipt.get("spark_prev_step")
    if type(step) is not int or not 0 < step < 2**53:
        problems.append("missing or invalid spark_live_step")
    elif isinstance(prev, (int, float)) and step <= prev:
        problems.append(f"spark step not advancing: prev {prev} live {step}")
    # HER54 verification cadence is separate from the trained cond62
    # runner cutoff. Never label an old step as serving-fresh merely
    # because its carrier measurement has not reached 90 minutes.
    runner_age = None
    try:
        step_at = datetime.fromisoformat(receipt["spark_live_step_at"].replace("Z", "+00:00"))
        generated_at = datetime.fromisoformat(str(generated).replace("Z", "+00:00"))
        if step_at.tzinfo and generated_at.tzinfo and step_at <= generated_at <= now:
            runner_age = (now - step_at).total_seconds()
    except (KeyError, TypeError, ValueError):
        pass
    runner_fresh = (phase2 == "PASS" and type(step) is int and step > 0
                    and runner_age is not None and 0 <= runner_age <= RUNNER_SERVING_MAX_AGE_S
                    and (not isinstance(prev, (int, float)) or step > prev))
    from re import fullmatch
    try:
        from scripts.zeref_spark_receipt_bridge import normalized_checkpoint, spark_receipt_from_her54, newer_checkpoint
    except ModuleNotFoundError:
        from zeref_spark_receipt_bridge import normalized_checkpoint, spark_receipt_from_her54, newer_checkpoint
    verified = normalized_checkpoint(checkpoint, now)
    transport = (verified or {}).get("transport") or {}
    if (transport.get("method") != "github_checkpoint_blob_verified"
            or not all(isinstance(transport.get(k), str) and fullmatch(p, transport[k])
                       for k,p in (("source_commit","[0-9a-f]{40}"), ("source_blob_sha","[0-9a-f]{40}"), ("source_bytes_sha256","[0-9a-f]{64}")))):
        verified = None
    if verified and type(step) is int and verified["live_step"] < step:
        verified = None  # never regress behind the carrier, even if it cannot serve
    selected = newer_checkpoint(spark_receipt_from_her54(receipt, now), verified)
    if selected and verified and selected is verified:
        runner_age = (now - parse_ts(selected["step_at"])).total_seconds()
        runner_fresh = phase2 == "PASS" and 0 <= runner_age <= RUNNER_SERVING_MAX_AGE_S
    return {
        "schema": "her54-receipt-freshness/v1",
        "runner_checkpoint_step": (verified or {}).get("live_step"),
        "runner_checkpoint_transport": verified is not None,
        "runner_checkpoint_age_s": None if verified is None else round(verified["age_s"], 1),
        "runner_serving_source": (selected or {}).get("source"),
        "runner_serving_step": (selected or {}).get("live_step"),
        "runner_serving_step_at": (selected or {}).get("step_at"),
        "runner_serving_transport": (selected or {}).get("transport"),
        "independent_checkpoint_status": ("FRESH" if verified and verified["fresh"] else "STALE" if verified else "UNAVAILABLE"),
        "runner_serving_age_s": runner_age,
        "runner_serving_max_age_s": RUNNER_SERVING_MAX_AGE_S,
        "runner_serving_fresh": runner_fresh,
        "runner_serving_status": ("FRESH" if runner_fresh else "ABSENT" if runner_age is None and not receipt.get("spark_live_step_at") else "INVALID" if runner_age is None or phase2 != "PASS" or type(step) is not int or step <= 0 else "STALE"),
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
    parser.add_argument("--require-runner-serving", action="store_true")
    args = parser.parse_args(argv)
    try:
        from scripts.zeref_spark_receipt_bridge import (
            fetch_public_receipt, fetch_checkpoint, newer_checkpoint, spark_receipt_from_her54)
    except ModuleNotFoundError:
        from zeref_spark_receipt_bridge import (
            fetch_public_receipt, fetch_checkpoint, newer_checkpoint, spark_receipt_from_her54)
    token = os.environ.get("GH_TOKEN")
    if args.url == RECEIPT_URL:
        receipt = fetch_public_receipt(token=token, raw_receipt=True, diagnostic_only=True)
    else:
        request = urllib.request.Request(args.url, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(request, timeout=30) as response:
            receipt = json.load(response)
    independent = fetch_checkpoint(token=token) if args.url == RECEIPT_URL else None
    now = datetime.now(timezone.utc)
    result = check_receipt(receipt or {}, now, args.max_age_s, checkpoint=independent)
    result["her54_transport"] = (receipt or {}).get("transport")
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["ok"] and (not args.require_runner_serving or result["runner_serving_fresh"]) else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Spark receipt bridge: production spark step without the local box.

The forever runner and brain injector live on one box; GitHub workflows
cannot read their files, so appetite spark_live was null and the Onyxx
injector field was unavailable in production. The HER54 receipt that is
published to the Pages repo (docs/live/zeref_pin_weights.json) already
carries the runner step the box observed (spark_live_step) and when
(spark_live_step_at). This bridge validates that receipt and turns it
into a labeled spark receipt both loops can consume.

Honesty rules: the step is exactly the published step, never advanced,
extrapolated, or invented. Age is computed at read time from the
published timestamp. Fresh means at most FRESH_S old; older is stale
and labeled stale. No condition54 vector rides this receipt, so
applied is False: it attests the live step, it does not blend state.
Fail-closed: anything malformed returns None. Zero em dashes.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "zeref-spark-receipt/v1"
SOURCE = "her54-receipt"
FRESH_S = 1800


def _parse_ts(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def spark_receipt_from_her54(receipt, now=None) -> dict | None:
    """Validate a HER54 receipt, return the spark receipt or None."""
    try:
        if not isinstance(receipt, dict):
            return None
        if receipt.get("schema") != "onyxx-her54-receipt/v1":
            return None
        phase2 = receipt.get("phase2") or {}
        if phase2.get("status") != "PASS":
            return None
        step = receipt.get("spark_live_step")
        if isinstance(step, bool) or not isinstance(step, int) or step < 0:
            return None
        step_at = _parse_ts(receipt.get("spark_live_step_at"))
        generated_at = _parse_ts(receipt.get("generated_at_utc"))
        if step_at is None or generated_at is None:
            return None
        if now is None:
            now = datetime.now(timezone.utc)
        age_s = max(0.0, (now - step_at).total_seconds())
        return {
            "schema": SCHEMA,
            "source": SOURCE,
            "live_step": step,
            "step": step,
            "step_at": receipt["spark_live_step_at"],
            "generated_at_utc": receipt["generated_at_utc"],
            "age_s": round(age_s, 1),
            "fresh": age_s <= FRESH_S,
            "stale": age_s > FRESH_S,
            "applied": False,
            "phase2_status": "PASS",
        }
    except Exception:
        return None


def read_spark_receipt(path, now=None) -> dict | None:
    """Read a HER54 receipt file or a normalized spark receipt file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    if isinstance(data, dict) and data.get("schema") == SCHEMA:
        # Recompute age from step_at so a stored receipt ages honestly.
        return spark_receipt_from_her54(
            {"schema": "onyxx-her54-receipt/v1",
             "phase2": {"status": data.get("phase2_status")},
             "spark_live_step": data.get("live_step"),
             "spark_live_step_at": data.get("step_at"),
             "generated_at_utc": data.get("generated_at_utc")}, now=now)
    return spark_receipt_from_her54(data, now=now)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize a HER54 receipt into a spark receipt.")
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    receipt = read_spark_receipt(args.receipt)
    if receipt is None:
        print("spark receipt unavailable: receipt missing or invalid")
        Path(args.out).write_text("", encoding="utf-8")
        return 0
    Path(args.out).write_text(
        json.dumps(receipt, indent=1, sort_keys=True), encoding="utf-8")
    print("spark receipt step %d age %.0fs fresh %s"
          % (receipt["live_step"], receipt["age_s"], receipt["fresh"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

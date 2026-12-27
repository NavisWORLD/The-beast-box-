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
RUNNER_SERVING_MAX_AGE_S = 480


def parse_ts(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def check_receipt(receipt: dict, now: datetime, max_age_s: int = DEFAULT_MAX_AGE_S,
                  checkpoint: dict | None = None) -> dict:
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
    # Independent runner checkpoint transport (PR 1520 design, deployed
    # 2026-12-27): the HER54 receipt publishes every 600s, so its embedded
    # step timestamp cannot satisfy the 480s runner-serving bound between
    # receipts. The box observer publishes the forever checkpoint counter
    # on its own branch every watchdog tick. When a checkpoint is supplied
    # it is the runner-serving proof: same 480s bound, step_at is the
    # checkpoint file time, and the step must not regress behind the
    # receipt. Without a checkpoint the receipt timestamp is used, so a
    # missing transport still fails closed once the receipt ages past 480s.
    checkpoint_age = None
    checkpoint_step = None
    if checkpoint is not None:
        checkpoint_step = checkpoint.get("live_step")
        try:
            checkpoint_at = parse_ts(str(checkpoint["step_at"]))
            if checkpoint_at <= now:
                checkpoint_age = (now - checkpoint_at).total_seconds()
        except (KeyError, TypeError, ValueError):
            checkpoint_age = None
        runner_age = checkpoint_age
        runner_fresh = (
            phase2 == "PASS" and type(checkpoint_step) is int
            and checkpoint_step > 0
            and checkpoint.get("source") == "forever-checkpoint"
            and checkpoint.get("label") == "RECORDED-derived"
            and checkpoint_age is not None
            and 0 <= checkpoint_age <= RUNNER_SERVING_MAX_AGE_S
            and (not isinstance(step, (int, float))
                 or checkpoint_step >= step))
    else:
        runner_fresh = (phase2 == "PASS" and type(step) is int and step > 0
                        and runner_age is not None and 0 <= runner_age <= RUNNER_SERVING_MAX_AGE_S
                        and (not isinstance(prev, (int, float)) or step > prev))
    return {
        "schema": "her54-receipt-freshness/v1",
        "runner_checkpoint_step": checkpoint_step,
        "runner_checkpoint_transport": checkpoint is not None,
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
    request = urllib.request.Request(args.url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        receipt = json.load(response)
    checkpoint = None
    if args.require_runner_serving:
        # Blob-verified independent checkpoint; None fails closed below.
        from zeref_spark_receipt_bridge import fetch_checkpoint
        checkpoint = fetch_checkpoint()
    result = check_receipt(receipt, datetime.now(timezone.utc), args.max_age_s,
                           checkpoint=checkpoint)
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0 if result["ok"] and (not args.require_runner_serving or result["runner_serving_fresh"]) else 1


if __name__ == "__main__":
    sys.exit(main())

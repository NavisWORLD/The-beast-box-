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
import base64
import hashlib
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "zeref-spark-receipt/v1"
SOURCE = "her54-receipt"
FRESH_S = 1800  # historical HER54 attestation bound, not cond62
MAX_BYTES = 262144
PUBLIC_REPO = "NavisWORLD/NavisWORLD"
PUBLIC_PATH = "docs/live/zeref_pin_weights.json"
API = "https://api.github.com/repos/" + PUBLIC_REPO
RAW = "https://raw.githubusercontent.com/" + PUBLIC_REPO + "/main/" + PUBLIC_PATH


def _parse_ts(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo is not None else None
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
        if isinstance(step, bool) or not isinstance(step, int) or not 0 < step <= 2**53 - 1:
            return None
        step_at = _parse_ts(receipt.get("spark_live_step_at"))
        generated_at = _parse_ts(receipt.get("generated_at_utc"))
        if step_at is None or generated_at is None:
            return None
        if now is None:
            now = datetime.now(timezone.utc)
        if not step_at <= generated_at <= now:
            return None
        age_s = (now - step_at).total_seconds()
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
        out = spark_receipt_from_her54(
            {"schema": "onyxx-her54-receipt/v1",
             "phase2": {"status": data.get("phase2_status")},
             "spark_live_step": data.get("live_step"),
             "spark_live_step_at": data.get("step_at"),
             "generated_at_utc": data.get("generated_at_utc")}, now=now)
        if out is not None and isinstance(data.get("transport"), dict):
            out["transport"] = data["transport"]
        return out
    return spark_receipt_from_her54(data, now=now)


def fetch_public_receipt(*, now=None, opener=None, token=None, raw_receipt=False):
    """Read the immutable current Pages receipt, avoiding a stale raw CDN tip.

    The Git ref and content blob are checked against the actual retrieved
    bytes. Fallback raw branch is explicitly unpinned; its original
    timestamp still governs age. No writes, no new credentials.
    """
    open_fn = opener or urllib.request.urlopen
    def get(url, limit, api=False):
        headers = {"Accept": "application/vnd.github+json" if api else "*/*",
                   "Cache-Control": "no-cache", "User-Agent": "zeref-runner-receipt"}
        if api and token:
            headers["Authorization"] = "Bearer " + token
        with open_fn(urllib.request.Request(url, headers=headers), timeout=10) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("receipt response too large")
        return data
    try:
        ref = json.loads(get(API + "/git/ref/heads/main", 65536, api=True))
        commit = ref["object"]["sha"]
        if ref["object"]["type"] != "commit" or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ValueError("invalid public main ref")
        file = json.loads(get(API + "/contents/" + PUBLIC_PATH + "?ref=" + commit,
                              MAX_BYTES * 2, api=True))
        if file.get("encoding") != "base64" or file.get("type") != "file":
            raise ValueError("unexpected receipt encoding")
        raw = base64.b64decode("".join(file["content"].split()), validate=True)
        if len(raw) > MAX_BYTES:
            raise ValueError("receipt too large")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        if blob != file.get("sha") or len(raw) != file.get("size"):
            raise ValueError("receipt blob mismatch")
        transport = {"method": "github_immutable_commit_blob_verified",
                     "source_commit": commit, "source_blob_sha": blob,
                     "source_bytes_sha256": hashlib.sha256(raw).hexdigest()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        try:
            raw = get(RAW, MAX_BYTES)
            transport = {"method": "raw_branch_fallback_unpinned",
                         "source_commit": None, "source_blob_sha": None,
                         "source_bytes_sha256": hashlib.sha256(raw).hexdigest()}
        except (OSError, ValueError, TypeError):
            return None
    try:
        document = json.loads(raw)
        normalized = spark_receipt_from_her54(document, now=now)
    except (ValueError, TypeError):
        return None
    if normalized is None:
        return None
    result = document if raw_receipt else normalized
    result["transport"] = transport
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Normalize a HER54 receipt into a spark receipt.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--receipt")
    source.add_argument("--fetch-public", action="store_true")
    parser.add_argument("--out", required=True)
    parser.add_argument("--raw", action="store_true", help="emit the validated original HER54 document plus transport proof")
    args = parser.parse_args(argv)
    if args.raw and not args.fetch_public:
        parser.error("--raw requires --fetch-public")
    receipt = (fetch_public_receipt(token=os.environ.get("GH_TOKEN"), raw_receipt=args.raw)
               if args.fetch_public else read_spark_receipt(args.receipt))
    if receipt is None:
        print("spark receipt unavailable: receipt missing or invalid")
        Path(args.out).write_text("", encoding="utf-8")
        return 0
    Path(args.out).write_text(
        json.dumps(receipt, indent=1, sort_keys=True), encoding="utf-8")
    if receipt.get("transport"):
        print("runner transport " + json.dumps(receipt["transport"], sort_keys=True))
    normalized = spark_receipt_from_her54(receipt) if args.raw else receipt
    print("spark receipt step %d age %.0fs fresh %s"
          % (normalized["live_step"], normalized["age_s"], normalized["fresh"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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


STEP_SCHEMA = "zeref-runner-checkpoint/v2"
LEGACY_STEP_SCHEMA = "zeref-runner-checkpoint/v1"
OBSERVED_STEP_SCHEMA = "zeref-runner-checkpoint-observed/v1"
STEP_REPO = "NavisWORLD/The-beast-box-"
STEP_BRANCH = "zeref-runner-heartbeat"
STEP_PATH = "zeref/runner-step.json"


def legacy_checkpoint_shape(data, now=None):
    """Legacy body only; no freshness assertion from its mtime alone."""
    if not isinstance(data, dict) or data.get("schema") != LEGACY_STEP_SCHEMA:
        return None
    at = _parse_ts(data.get("step_at"))
    generated = _parse_ts(data.get("generated_at_utc"))
    now = now or datetime.now(timezone.utc)
    if (not at or not generated or not at <= generated <= now
            or type(data.get("live_step")) is not int or not 0 < data["live_step"] < 2**53
            or data.get("source") != "forever-checkpoint" or data.get("label") != "RECORDED-derived"
            or not isinstance(data.get("state_sha256"), str)
            or not re.fullmatch("[0-9a-f]{64}", data["state_sha256"])):
        return None
    return data


def normalized_checkpoint(data, now=None):
    """Independent checkpoint attestation. Never manufacture a phase2 PASS."""
    if not isinstance(data, dict) or data.get("schema") not in (STEP_SCHEMA, OBSERVED_STEP_SCHEMA):
        return None
    observed = data["schema"] == OBSERVED_STEP_SCHEMA
    if observed:
        transport = data.get("transport")
        observed_at = _parse_ts(data.get("observed_checkpoint_at"))
        bound_at = _parse_ts(data.get("step_at"))
        generated_at = _parse_ts(data.get("generated_at_utc"))
        if (not isinstance(transport, dict) or transport.get("method") != "github_checkpoint_blob_verified"
                or not all(isinstance(transport.get(k), str) and re.fullmatch(p, transport[k])
                           for k,p in (("source_commit","[0-9a-f]{40}"), ("parent_commit","[0-9a-f]{40}"),
                                       ("source_blob_sha","[0-9a-f]{40}"), ("parent_blob_sha","[0-9a-f]{40}"),
                                       ("source_bytes_sha256","[0-9a-f]{64}"), ("parent_bytes_sha256","[0-9a-f]{64}")))
                or data.get("clock_source") != "prior_verified_observation"
                or not observed_at or not bound_at or not generated_at
                or not bound_at <= observed_at <= generated_at):
            return None
    t = data.get("live_step")
    at = _parse_ts(data.get("step_at"))
    stamp = _parse_ts(data.get("generated_at_utc"))
    now = now or datetime.now(timezone.utc)
    if (not at or not stamp or not at <= stamp <= now or type(t) is not int
            or not 0 < t < 2**53 or data.get("source") != "forever-checkpoint"
            or data.get("label") != "RECORDED-derived"
            or (not observed and data.get("clock_source") != "checkpoint_payload")
            or data.get("pin_scope") != "pin-independent-runner"
            or (not observed and (not isinstance(data.get("checkpoint_sha256"), str)
            or not re.fullmatch("[0-9a-f]{64}", data["checkpoint_sha256"])))
            or "parent_state_sha256" not in data
            or (data.get("parent_state_sha256") is not None and
                (not isinstance(data["parent_state_sha256"], str) or
                 not re.fullmatch("[0-9a-f]{64}", data["parent_state_sha256"])))
            or not isinstance(data.get("state_sha256"), str)
            or not re.fullmatch("[0-9a-f]{64}", data["state_sha256"])):
        return None
    age = (now - at).total_seconds()
    fields = ("schema", "live_step", "step_at", "source", "state_sha256", "generated_at_utc",
              "label", "clock_source", "checkpoint_sha256", "parent_state_sha256", "pin_scope",
              "observed_checkpoint_at", "transport")
    return {**{k: data[k] for k in fields if k in data}, "step": t,
            "age_s": age, "fresh": age <= 480, "stale": age > 480, "applied": False}


def newer_checkpoint(her, heartbeat):
    if not heartbeat:
        return her
    # A later observation of the same state is not a new checkpoint.
    # At equal step keep the independently verified clock even if it
    # is stale; the HER54 carrier's newer observation must not renew
    # the runner's TTL. A stale checkpoint at a different step does
    # not supersede the carrier: the 480s boundary still governs.
    if her and her["live_step"] == heartbeat["live_step"]:
        return heartbeat
    if not heartbeat["fresh"]:
        return her
    # A new independent observation must not move step or time backwards.
    if her and (her["live_step"] > heartbeat["live_step"]
                or _parse_ts(her["step_at"]) > _parse_ts(heartbeat.get("observed_checkpoint_at", heartbeat["step_at"]))):
        return her
    return heartbeat


def fetch_checkpoint(token=None, now=None, opener=urllib.request.urlopen):
    """Read only the exact current data branch commit, verify receipt bytes."""
    api = f"https://api.github.com/repos/{STEP_REPO}"
    headers = {"Cache-Control": "no-cache", "User-Agent": "zeref-runner-receipt"}
    if token:
        headers["Authorization"] = "Bearer " + token
    def get(url, cap):
        with opener(urllib.request.Request(url, headers=headers), timeout=5) as res:
            raw = res.read(cap + 1)
        if len(raw) > cap:
            raise ValueError("oversized receipt response")
        return json.loads(raw)
    try:
        ref = get(api + "/git/ref/heads/" + STEP_BRANCH, 16384)
        commit = ref["object"]["sha"]
        if ref["object"]["type"] != "commit" or not re.fullmatch("[0-9a-f]{40}", commit):
            return None
        def blob_at(sha_ref):
            body = get(api + "/contents/" + STEP_PATH + "?ref=" + sha_ref, 16384)
            if (body["type"] != "file" or body["encoding"] != "base64"
                    or body["path"] != STEP_PATH or not 0 < body["size"] <= 4096):
                raise ValueError("invalid checkpoint content metadata")
            raw = base64.b64decode("".join(body["content"].split()), validate=True)
            sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            if len(raw) != body["size"] or sha != body["sha"]:
                raise ValueError("checkpoint content hash mismatch")
            return json.loads(raw), sha, hashlib.sha256(raw).hexdigest()
        data, sha, digest = blob_at(commit)
        read_at = now or datetime.now(timezone.utc)
        transport = {"method": "github_checkpoint_blob_verified", "source_commit": commit,
                     "source_blob_sha": sha, "source_bytes_sha256": digest,
                     "read_at": read_at.isoformat()}
        if data.get("schema") == LEGACY_STEP_SCHEMA:
            current = legacy_checkpoint_shape(data, read_at)
            if current is None:
                return None
            parent_doc = get(api + "/git/commits/" + commit, 16384)
            parents = parent_doc.get("parents")
            if parent_doc.get("sha") != commit or not isinstance(parents,list) or len(parents)!=1:
                return None
            parent_commit = parents[0].get("sha")
            if not isinstance(parent_commit,str) or not re.fullmatch("[0-9a-f]{40}",parent_commit):
                return None
            prior, prior_blob, prior_digest = blob_at(parent_commit)
            prior = legacy_checkpoint_shape(prior, read_at)
            if not prior or (current["live_step"] <= prior["live_step"]
                    or current["state_sha256"] == prior["state_sha256"]
                    or not _parse_ts(prior["step_at"]) <= _parse_ts(prior["generated_at_utc"]) <= _parse_ts(current["step_at"])
                    or _parse_ts(current["generated_at_utc"]) <= _parse_ts(prior["generated_at_utc"])):
                return None
            # Previous verified observer time conservatively bounds when the
            # advancing checkpoint could have been made. No freshness from
            # a touched mtime or repeated step. This is not a v2 clock.
            transport.update(parent_commit=parent_commit,parent_blob_sha=prior_blob,parent_bytes_sha256=prior_digest)
            data = {**data,"schema":OBSERVED_STEP_SCHEMA,"observed_checkpoint_at":current["step_at"],
                    "step_at":prior["generated_at_utc"], "clock_source":"prior_verified_observation",
                    "parent_state_sha256":prior["state_sha256"],"pin_scope":"pin-independent-runner","transport":transport}
        result = normalized_checkpoint(data, read_at)
        if result:
            result["transport"] = transport
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None

def read_spark_receipt(path, now=None) -> dict | None:
    """Read a HER54 receipt file or a normalized spark receipt file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    if isinstance(data, dict) and data.get("schema") in (STEP_SCHEMA, OBSERVED_STEP_SCHEMA):
        out = normalized_checkpoint(data, now)
        if out is not None and isinstance(data.get("transport"), dict):
            out["transport"] = data["transport"]
        return out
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


def fetch_public_receipt(*, now=None, opener=None, token=None, raw_receipt=False,
                         diagnostic_only=False):
    """Read the immutable current Pages receipt, avoiding a stale raw CDN tip.

    The Git ref and content blob are checked against the actual retrieved
    bytes. Fallback raw branch is explicitly unpinned; its original
    timestamp still governs age. No writes, no new credentials.
    diagnostic_only is for watchdog raw carrier diagnostics, never serving.
    """
    if diagnostic_only and not raw_receipt:
        raise ValueError("diagnostic carrier requires raw_receipt")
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
    except OSError:
        # Only transport failure permits an unpinned historical fallback.
        # A negative integrity check never falls through to another source.
        try:
            raw = get(RAW, MAX_BYTES)
            transport = {"method": "raw_branch_fallback_unpinned",
                         "source_commit": None, "source_blob_sha": None,
                         "source_bytes_sha256": hashlib.sha256(raw).hexdigest()}
        except (OSError, ValueError, TypeError):
            return None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    try:
        document = json.loads(raw)
        normalized = spark_receipt_from_her54(document, now=now)
    except (ValueError, TypeError):
        return None
    if normalized is None:
        # The watchdog must distinguish a retrieved HER54 carrier with a
        # missing runner observation from a missing transport. This is never
        # a valid Spark receipt and must never reach a serving consumer.
        if (not diagnostic_only or not isinstance(document, dict)
                or document.get("schema") != "onyxx-her54-receipt/v1"):
            return None
        document["diagnostic_only"] = True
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
    if args.fetch_public and not args.raw:
        receipt = newer_checkpoint(receipt, fetch_checkpoint(token=os.environ.get("GH_TOKEN")))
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

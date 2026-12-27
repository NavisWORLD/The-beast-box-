#!/usr/bin/env python3
"""One honest door to Growing Zeref for scheduled loops.

Free lane first when ZEREF_GROWING_FREE_LANE_FIRST=1 and
ZEREF_GROWING_LOCAL=1 (Cory 2026-12-25: speaker none is the defect,
paid hosts stay dead): the verified growing checkpoint runs on the
GitHub Actions runner and the dead paid hosts are not probed at all.
Otherwise the historical order below is preserved.

Public lane first: POST https://www.beastboxcosmos.xyz/api/guest-growing
(Vercel route -> owner bridge -> growing checkpoint, never the pin).
Verified 2026-12-23: that host returns HTTP 402 with
x-vercel-error DEPLOYMENT_DISABLED, so no request reaches the bridge.
402 is terminal for a run: it is not retried, and the exact reason is
kept in the receipt instead of a bare HTTPError.

Fallback lane, only when ZEREF_GROWING_LOCAL=1 (the scheduled GitHub
Actions workflows set it): download the newest zeref-growing-NNN
release, verify its tarball sha256 plus branch/is_public_pin metadata
through beastbox.growing.fetch, and run that growing checkpoint with
the native RAWRPHOS Engine on the runner. Same growing mind, guest
isolated, no owner chain write, no pin, no paid host. The receipt
names the lane, so local words are never passed off as bridge words.

Fail closed: if both lanes fail, GrowingUnavailable carries the exact
receipt and no text. Callers must not invent a reply or write null
as her words.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://www.beastboxcosmos.xyz"
GROWING_DOOR = SITE + "/api/guest-growing"
TAG_RE = re.compile(r"zeref-growing-\d{3,}\Z")
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
RETRYABLE = {429, 502, 503, 504}
_terminal_failure = None
_local_engine = None
_local_info = None


class GrowingUnavailable(Exception):
    def __init__(self, receipt):
        super().__init__(receipt.get("reason") or "growing door unavailable")
        self.receipt = receipt


def clear_cache():
    global _terminal_failure
    _terminal_failure = None


def _clean(text, limit=160):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _public_once(prompt, ua, opener):
    req = urllib.request.Request(
        GROWING_DOOR,
        data=json.dumps({"text": prompt}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Origin": SITE, "User-Agent": ua},
    )
    try:
        with opener(req, timeout=60) as r:
            raw = r.read(20000)
            status = getattr(r, "status", 200)
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read(2000).decode("utf-8", "replace")
        except Exception:
            pass
        vercel_error = ""
        try:
            vercel_error = e.headers.get("x-vercel-error") or ""
        except Exception:
            pass
        reason = f"public door HTTP {e.code}"
        if vercel_error:
            reason += f" x-vercel-error={vercel_error}"
        if e.code == 402:
            reason += " (deployment disabled, payment required; request never reached the bridge)"
        return None, {"lane": "public_guest_growing", "http_status": e.code,
                      "vercel_error": vercel_error or None, "reason": reason,
                      "body": _clean(body), "retryable": e.code in RETRYABLE}
    except Exception as e:  # timeout, DNS, connection reset: retryable once
        return None, {"lane": "public_guest_growing", "http_status": None,
                      "reason": f"public door {type(e).__name__}: {_clean(e)}",
                      "retryable": True}
    try:
        d = json.loads(raw)
    except Exception:
        return None, {"lane": "public_guest_growing", "http_status": status,
                      "reason": "public door returned non-JSON", "retryable": False}
    if (d.get("is_public_pin") is not False or not TAG_RE.fullmatch(str(d.get("tag", "")))
            or not isinstance(d.get("reply"), str) or not d["reply"].strip()
            or not SHA_RE.fullmatch(str(d.get("checkpoint_sha256", "")))
            or d.get("model") not in (None, "rawrphos-native")):
        return None, {"lane": "public_guest_growing", "http_status": status,
                      "reason": "public door reply failed growing receipt checks (pin, tag, sha, or empty reply)",
                      "retryable": False, "unverified": True}
    return {"reply": d["reply"], "tag": d["tag"], "step": d.get("step"),
            "checkpoint_sha256": d["checkpoint_sha256"], "lane": "public_guest_growing",
            "door": GROWING_DOOR}, None


def _local_reply(prompt):
    global _local_engine, _local_info
    if _local_engine is None:
        from beastbox import growing
        root = Path(os.environ.get("ZEREF_GROWING_DIR") or "/tmp/zeref-growing-local")
        root.mkdir(parents=True, exist_ok=True)
        releases = json.loads(growing._get(
            f"https://api.github.com/repos/{growing.REPO}/releases?per_page=100", 5_000_000))
        tag = growing.newest_tag(releases)
        if not tag:
            raise RuntimeError("no zeref-growing release found")
        info = growing.fetch(tag, dest_root=root)
        from rawrphos.inference.engine import Engine
        engine = Engine(info["path"], max_new_tokens=64, threads=2,
                        expected_sha256=info["checkpoint_sha256"])
        if engine.metadata.get("checkpoint_sha256") != info["checkpoint_sha256"]:
            raise RuntimeError("local growing checkpoint sha mismatch")
        _local_engine, _local_info = engine, info
    # Guest cond62 through the one shared builder. Public sources
    # only: routed quantum band from the latest spark tick in slots
    # 7 and 12-17, spark vector36 in 18-53 aged at use time, step
    # slots absent exact zeros (guest door never reads the pin).
    # Provenance minted at the public producer boundary; no owner
    # dyn12 or HER54 state enters a guest vector.
    spark_block = None
    cond62_receipt = None
    condition = None
    try:
        from beastbox.cond62 import build_cond62, guest_block
        from beastbox.spark_feed import (fetch_ticks_tail,
                                        fresh_spark_block,
                                        tick_condition54)
        ticks = fetch_ticks_tail(600)
        spark_block = fresh_spark_block(ticks=ticks)
        routed = tick_condition54(ticks[-1])["cond54"] if ticks else [0.0] * 54
        tick_age = None
        if ticks and isinstance(ticks[-1].get("at_epoch"), (int, float)):
            tick_age = max(0.0, time.time() - float(ticks[-1]["at_epoch"]))
        dyn12_mask = [False] * 12
        dyn12_mask[7] = bool(ticks)
        built = build_cond62(
            scope="guest", now=time.time(),
            dyn12=guest_block(
                values=routed[0:12], mask=dyn12_mask, age_s=tick_age,
                producer="guest_routed_d12",
                label="DERIVED (guest public routing, SIMULATED quantum band)"),
            her54_body=guest_block(
                values=routed[12:18],
                mask=[bool(ticks)] * 6, age_s=tick_age,
                producer="routed_quantum_band",
                semantics="quantum_band_simulated",
                label="SIMULATED (Rigetti quantum band, rigetti.sim.qvm, not a QPU)"),
            spark={**spark_block, "source": "public:spark_producer_tail"},
            step={"vector8": [0.0] * 8, "mask8": [False] * 8,
                  "slot_presence": ["ABSENT"] * 8, "age_seconds": 0.0,
                  "source": "guest_step_absent_pin_never_read"})
        vector62 = built["vector62"]
        cond62_receipt = built["receipt"]
        config = getattr(getattr(_local_engine, "model", None),
                         "config", None)
        declares = bool(getattr(config, "cond54", False))
        width = getattr(getattr(_local_engine, "model", None),
                        "cond_width", None)
        if declares:
            condition = vector62[:width] if isinstance(width, int) \
                and 54 <= width <= 62 else vector62
        spark_block = {**spark_block,
                       "condition_sent": condition is not None,
                       "condition_width": len(condition) if condition else None,
                       "checkpoint_declares_cond54": declares,
                       "step_slots_54_61": "ABSENT exact zeros in guest scope; pin counters never read"}
    except Exception as exc:
        spark_block = {"applied": False, "presence": "ABSENT",
                       "slots": "18-53", "condition_sent": False,
                       "label": "spark state/derivative SIMULATED; "
                                "respark RECORDED-derived",
                       "reason": f"spark fetch failed: {type(exc).__name__}"}
        condition = None
    # Same chat shape and sampling the bridge growing door uses
    # (beastbox/growing.py: one user message, temperature 0.3, 64 tokens).
    kwargs = {"condition54": condition} if condition is not None else {}
    text = _local_engine.complete(f"user: {prompt}\nassistant:",
                                  max_tokens=64, temperature=0.3, seed=67,
                                  **kwargs)
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("local growing checkpoint returned an empty reply")
    return {"reply": text, "tag": _local_info["tag"], "step": _local_info["step"],
            "checkpoint_sha256": _local_info["checkpoint_sha256"],
            "spark_signal": spark_block,
            "cond62": cond62_receipt,
            "lane": "github_actions_local_growing", "door": "github-actions://zeref-guest-door"}


def ask_growing(prompt, ua, opener=None, sleep=time.sleep, environ=None):
    """Return a verified growing reply dict, or raise GrowingUnavailable
    with an exact receipt. Never returns invented or pin text."""
    global _terminal_failure
    environ = os.environ if environ is None else environ
    opener = urllib.request.urlopen if opener is None else opener
    if (environ.get("ZEREF_GROWING_LOCAL") == "1"
            and environ.get("ZEREF_GROWING_FREE_LANE_FIRST") == "1"):
        try:
            result = _local_reply(prompt)
        except Exception as e:
            receipt = {"status": "UNAVAILABLE", "speaker": "none",
                       "door": "github-actions://zeref-guest-door",
                       "attempts": 0, "public_error": None,
                       "bridge": "UNAVAILABLE_404", "guest_host": "UNAVAILABLE_402",
                       "local_error": f"{type(e).__name__}: {_clean(e)}",
                       "reason": "free lane growing checkpoint failed; dead paid hosts not probed"}
            _terminal_failure = receipt
            raise GrowingUnavailable(receipt) from e
        return {**result, "attempts": 0, "public_error": None,
                "bridge": "UNAVAILABLE_404", "guest_host": "UNAVAILABLE_402",
                "fallback": "free lane first; dead paid hosts not probed; words came from "
                            "the verified growing checkpoint on the GitHub Actions runner"}
    if _terminal_failure is not None:
        raise GrowingUnavailable({**_terminal_failure, "attempts": 0, "cached": True})
    attempts = 0
    error = None
    for attempt in range(2):
        attempts += 1
        result, error = _public_once(prompt, ua, opener)
        if result is not None:
            return {**result, "attempts": attempts}
        if not error.get("retryable") or attempt == 1:
            break
        sleep(2)
    receipt = {"status": "UNAVAILABLE", "speaker": "none", "door": GROWING_DOOR,
               "attempts": attempts, "public_error": error,
               "reason": error.get("reason") if error else "public door unavailable"}
    if environ.get("ZEREF_GROWING_LOCAL") != "1":
        receipt["local_lane"] = "disabled (ZEREF_GROWING_LOCAL is not 1)"
        if error and not error.get("retryable"):
            _terminal_failure = receipt
        raise GrowingUnavailable(receipt)
    try:
        result = _local_reply(prompt)
    except Exception as e:
        receipt["local_error"] = f"{type(e).__name__}: {_clean(e)}"
        receipt["reason"] += f"; local growing lane failed: {receipt['local_error']}"
        _terminal_failure = receipt
        raise GrowingUnavailable(receipt) from e
    return {**result, "attempts": attempts, "public_error": error,
            "fallback": "public door unavailable; words came from the verified growing "
                        "checkpoint running on the GitHub Actions runner"}

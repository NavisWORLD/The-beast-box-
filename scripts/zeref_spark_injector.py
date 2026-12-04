#!/usr/bin/env python3
"""The Spark Brain Injector: live, concurrent, autonomous injection.

The forever runner iterates F(N) = sin(P N + b) without end at the rho = 1
boundary (math doc sections 3, 10, 11). This injector runs CONCURRENTLY
with it on this box and injects the live Spark state into the brain's
condition, one tick every 60 seconds, forever. It is a window onto the
runner plus a persistent blended brain state; it is never a hand on the
runner, the pin, the Talk thread, or any training file.

Each tick, in order:

  1. Read the live checkpoint read-only through the bridge
     (scripts/zeref_spark_live_bridge.py). A missing file, malformed
     JSON, or failed validation means skip the tick and log it.
  2. Advance the Spark map one step from the live state at the live
     gain seed (bridge.derive_boost). The step is sin(rho * N), so the
     output is bounded in [-1, 1] by construction; it is validated
     anyway, and any violation skips the tick.
  3. Blend the output into the injector's persistent condition54 at
     SPARK_MIX 0.25, re-clamped to [-1, 1] (the same mix as
     world/spark_sensor.py in PR #1084). state12 is the first 12 slots
     of the blended condition54: 12D into 54D, one condition.
  4. Append a hash-chained receipt to injections.jsonl. The chain is
     the receipt: each receipt's prev is the prior receipt's hash, and
     the hash recomputes from the payload. No timestamps in any receipt:
     freshness is the receipt file's mtime, read at use time, never
     stored in the record.

The Appetite Loop heartbeat mode reads the newest receipt when it is
fresh (under 5 minutes old) and carries its Spark state as the stage-3
input, so the brain's condition is the injected condition. A stale or
missing receipt means spark_live null and the cycle proceeds as before.

Fail-closed everywhere: a bad tick is skipped and logged, never written.
The process never dies on a bad tick. No network. Zero em dashes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

try:
    import zeref_spark_live_bridge as _bridge
except Exception:  # pragma: no cover - sibling import by path
    _bridge = None

# ---------------------------------------------------------------- constants

SCHEMA = "zeref-spark-brain-injector/v1"
DIM = 54
DIM12 = 12
BOUND_TOL = 1e-9
SPARK_MIX = 0.25
INJECT_INTERVAL_S = 60
RECEIPT_FRESHNESS_S = 300

DEFAULT_RECEIPTS = (Path.home() / "workspace" / ".scratch"
                    / "spark-brain-injector" / "injections.jsonl")


# ---------------------------------------------------------------- hash helpers

def _canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _sha256_obj(value) -> str:
    return hashlib.sha256(
        _canonical_json(value).encode("utf-8")).hexdigest()


def _clamp(x: float) -> float:
    return min(1.0, max(-1.0, float(x)))


# ---------------------------------------------------------------- blending

def blend_condition54(condition54, n_next, mix: float = SPARK_MIX) -> list:
    """Blend one Spark step into condition54 at `mix`, re-clamped.

    blended[i] = clamp(condition54[i] + mix * n_next[i]). Both inputs
    must be 54 finite numbers; n_next must already satisfy the bound.
    """
    c54 = [float(x) for x in condition54]
    nxt = [float(x) for x in n_next]
    if len(c54) != DIM or len(nxt) != DIM:
        raise ValueError("blend needs 54-entry condition54 and n_next")
    if not all(math.isfinite(x) for x in c54 + nxt):
        raise ValueError("blend inputs must be finite")
    if max(abs(x) for x in nxt) > 1.0 + BOUND_TOL:
        raise ValueError("Spark step violates the bound")
    return [_clamp(c + float(mix) * n) for c, n in zip(c54, nxt)]


def _rms(xs) -> float:
    return math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else 0.0


# ---------------------------------------------------------------- receipts

def _validate_receipt_shape(receipt) -> dict | None:
    """Validate a parsed injection receipt, or return None.

    Accepts the written entry shape {"seq", "prev", "payload", "hash"}
    and the flat shape where the payload fields sit at top level; both
    normalize to {"seq", "prev", "hash", "payload"}. The payload needs
    a 54-entry condition54 of finite numbers inside [-1, 1], a 54-entry
    spark_n inside the bound, and an integer live_step >= 0.
    """
    try:
        if not isinstance(receipt, dict):
            return None
        seq = receipt.get("seq")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
            return None
        payload = receipt.get("payload")
        if payload is None:
            payload = receipt
        if not isinstance(payload, dict):
            return None
        live_step = payload.get("live_step")
        if (isinstance(live_step, bool) or not isinstance(live_step, int)
                or live_step < 0):
            return None
        c54 = payload.get("condition54")
        n_next = payload.get("spark_n")
        for vec in (c54, n_next):
            if not isinstance(vec, list) or len(vec) != DIM:
                return None
            for x in vec:
                if (isinstance(x, bool) or not isinstance(x, (int, float))
                        or not math.isfinite(float(x))
                        or abs(float(x)) > 1.0 + BOUND_TOL):
                    return None
        return {"seq": seq, "prev": receipt.get("prev"),
                "hash": receipt.get("hash"), "payload": payload}
    except (TypeError, ValueError, OverflowError):
        return None


def read_latest_receipt(receipts_path=None) -> tuple[dict | None, bool]:
    """Read the newest receipt, and whether it is fresh.

    Returns (receipt, fresh). Fresh means the receipt file's mtime is
    under RECEIPT_FRESHNESS_S old. A missing file, an empty file, a
    malformed last line, or a bad shape returns (None, False). Freshness
    comes from the file mtime, never from a stored timestamp: receipts
    carry no timestamps.
    """
    if receipts_path is None:
        receipts_path = DEFAULT_RECEIPTS
    path = Path(receipts_path)
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines()
                 if ln.strip()]
    except Exception:
        return None, False
    if not lines:
        return None, False
    try:
        receipt = json.loads(lines[-1])
    except Exception:
        return None, False
    receipt = _validate_receipt_shape(receipt)
    if receipt is None:
        return None, False
    try:
        age = time.time() - path.stat().st_mtime
    except Exception:
        return None, False
    return receipt, bool(age <= RECEIPT_FRESHNESS_S)


def resolve_injection_receipt(source) -> tuple[dict | None, bool]:
    """Resolve an injection-receipt argument to (receipt, fresh).

    None or False: no receipt. A path: the newest receipt on that file
    plus its mtime freshness. A dict: validated as a receipt, treated
    as fresh (the caller vouches for its age). Anything else: None.
    Never raises.
    """
    try:
        if source is None or source is False:
            return None, False
        if isinstance(source, (str, os.PathLike)):
            return read_latest_receipt(source)
        if isinstance(source, dict):
            receipt = _validate_receipt_shape(source)
            return (receipt, receipt is not None)
        return None, False
    except Exception:
        return None, False


def verify_receipts(receipts_path) -> tuple[bool, int | None]:
    """Recompute every receipt hash and prev link. Returns (ok, bad)."""
    path = Path(receipts_path)
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines()
                 if ln.strip()]
    except Exception:
        return False, 0
    prev = "genesis"
    for i, line in enumerate(lines):
        try:
            entry = json.loads(line)
        except Exception:
            return False, i
        if entry.get("seq") != i or entry.get("prev") != prev:
            return False, i
        want = _sha256_obj({"seq": entry["seq"], "prev": entry["prev"],
                            "payload": entry["payload"]})
        if entry.get("hash") != want:
            return False, i
        prev = entry["hash"]
    return True, None


# ---------------------------------------------------------------- one tick

def do_tick(receipts_path=None, live_state=None, state54=None,
            live_path=None) -> tuple[dict | None, list | None, str]:
    """Run one injection tick. Returns (receipt, blended54, note).

    live_state is a validated live checkpoint dict, or None to read it
    from live_path (or the bridge default). state54 is the injector's
    persistent condition54; None starts from zeros, and a receipts file
    resumes from its newest receipt. A skipped tick returns
    (None, state54-or-zeros, reason) and writes nothing.
    """
    if receipts_path is None:
        receipts_path = DEFAULT_RECEIPTS
    path = Path(receipts_path)

    if state54 is None:
        state54 = [0.0] * DIM
        latest, _fresh = read_latest_receipt(path)
        if latest is not None:
            state54 = [float(x) for x in latest["payload"]["condition54"]]

    if _bridge is None:
        return None, state54, "spark live bridge not importable"
    live = live_state
    if live is None:
        live = _bridge.read_live_spark_state(live_path)
    else:
        live = _bridge.validate_live_spark_state(live, source="caller")
    if live is None:
        return None, state54, "no valid live Spark state"
    try:
        boost = _bridge.derive_boost(live)
        n_next = boost["N_next"]
        if max(abs(x) for x in n_next) > 1.0 + BOUND_TOL:
            return None, state54, "Spark step violates the bound"
        blended = blend_condition54(state54, n_next, SPARK_MIX)
    except (ValueError, TypeError, OverflowError) as exc:
        return None, state54, "tick failed: %r" % (exc,)

    seq = 0
    prev = "genesis"
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines()
                 if ln.strip()]
        if lines:
            last = json.loads(lines[-1])
            seq = int(last["seq"]) + 1
            prev = last["hash"]
    except FileNotFoundError:
        pass
    except Exception as exc:
        return None, state54, "receipts unreadable: %r" % (exc,)

    payload = {
        "schema": SCHEMA,
        "live_step": int(live["step"]),
        "gain": float(boost["rho_estimate"]),
        "branch_value": float(boost["branch_value"]),
        "branch_sign": int(boost["branch_sign"]),
        "norm2": float(live["norm2"]),
        "max_abs": float(live["max_abs"]),
        "spark_max_abs": float(boost["max_nudge"]),
        "mix": SPARK_MIX,
        "state12_rms": _rms(blended[:DIM12]),
        "condition54_rms": _rms(blended),
        "condition54_max_abs": max(abs(x) for x in blended),
        "condition54": [float(x) for x in blended],
        "spark_n": [float(x) for x in n_next],
    }
    entry = {"seq": seq, "prev": prev, "payload": payload}
    entry["hash"] = _sha256_obj({"seq": seq, "prev": prev,
                                 "payload": payload})
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
    except Exception as exc:
        return None, state54, "receipt write failed: %r" % (exc,)
    return entry, blended, "injected"


# ---------------------------------------------------------------- the loop

def run_forever(receipts_path=None, interval: float = INJECT_INTERVAL_S,
                live_path=None, once: bool = False) -> int:
    """Inject every `interval` seconds until killed. Returns 0 on --once.

    A bad tick is logged and skipped; the loop never dies on one. Each
    tick prints one line: injected (with step, gain, norm, max) or
    skipped (with the reason). The launcher redirects stdout to the
    injector log.
    """
    state54 = None
    while True:
        receipt, state54, note = do_tick(
            receipts_path, state54=state54, live_path=live_path)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        if receipt is None:
            print("[%s] injector skip: %s" % (stamp, note), flush=True)
        else:
            p = receipt["payload"]
            print("[%s] injector tick seq=%d live_step=%d gain=%.6f "
                  "branch=%.6f norm2=%.6f max_abs=%.6f" %
                  (stamp, receipt["seq"], p["live_step"], p["gain"],
                   p["branch_value"], p["norm2"], p["max_abs"]), flush=True)
        if once:
            return 0 if receipt is not None else 2
        time.sleep(float(interval))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Inject the live Spark state into the brain's "
                    "condition, one tick every 60 seconds, forever.")
    parser.add_argument("--once", action="store_true",
                        help="run one tick and exit")
    parser.add_argument("--interval", type=float,
                        default=INJECT_INTERVAL_S,
                        help="seconds between ticks (default 60)")
    parser.add_argument("--receipts", default=str(DEFAULT_RECEIPTS),
                        help="receipts JSONL path")
    parser.add_argument("--live-state",
                        help="live Spark checkpoint JSON to read "
                             "(default: bridge default path)")
    args = parser.parse_args(argv)
    try:
        return run_forever(args.receipts, args.interval,
                           live_path=args.live_state, once=args.once)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

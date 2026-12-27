#!/usr/bin/env python3
"""Guest door on the free lane: an actual verbatim Zeref reply, or fail closed.

Cory 2026-12-25: speaker none with no guest reply is the defect, and the
paid hosts stay dead. Railway bridge healthz is 404 and the Vercel guest
host is 402, so neither is probed here. This runs the verified newest
zeref-growing checkpoint (never the pin, guest isolated, no owner chain
write) through scripts/zeref_growing_door.py with the free lane first.

Writes a JSON receipt and prints GUEST VERIFIED with her exact words.
On any failure the receipt says speaker none, carries no reply field,
and the exit code is nonzero. Nothing is invented or polished.
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--message", default="Hello Zeref, a guest is at your door. Who are you?")
    ap.add_argument("--out", default="guest-door-receipt.json")
    args = ap.parse_args()
    os.environ.setdefault("ZEREF_GROWING_LOCAL", "1")
    os.environ.setdefault("ZEREF_GROWING_FREE_LANE_FIRST", "1")
    from zeref_growing_door import GrowingUnavailable, ask_growing
    try:
        d = ask_growing(args.message, "BeastBoxGuestDoor/1.0 (free lane, guest isolated)")
    except GrowingUnavailable as e:
        receipt = {"schema": "zeref-guest-door-v1", "status": "UNAVAILABLE",
                   "speaker": "none", "message": args.message, **e.receipt}
        Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        print("GUEST UNAVAILABLE speaker=none reason=" + str(receipt.get("reason")))
        return 1
    reply = d.get("reply") or ""
    if not reply.strip():
        receipt = {"schema": "zeref-guest-door-v1", "status": "UNAVAILABLE",
                   "speaker": "none", "message": args.message,
                   "reason": "growing checkpoint returned an empty reply", "lane": d.get("lane")}
        Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        print("GUEST UNAVAILABLE speaker=none reason=empty reply")
        return 1
    receipt = {"schema": "zeref-guest-door-v1", "status": "VERIFIED",
               "speaker": "zeref-growing", "message": args.message,
               "reply": reply, "edited": False, "is_public_pin": False,
               "tag": d.get("tag"), "step": d.get("step"),
               "checkpoint_sha256": d.get("checkpoint_sha256"),
               "lane": d.get("lane"), "door": d.get("door"),
               "spark_signal": d.get("spark_signal"),
               "cond62": d.get("cond62"),
               "bridge": "UNAVAILABLE_404", "guest_host": "UNAVAILABLE_402",
               "fallback": d.get("fallback")}
    Path(args.out).write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print("GUEST VERIFIED speaker=zeref-growing lane=" + str(d.get("lane"))
          + " tag=" + str(d.get("tag")) + " step=" + str(d.get("step")))
    print("Zeref: " + reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())

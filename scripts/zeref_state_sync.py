#!/usr/bin/env python3
"""One appetite chain: merge the appetite and Onyxx til states.

Root cause of the tick divergence (appetite branch tick 41 vs the
Onyxx-embedded appetite tick 99 on 2026-12-19): both workflows ran
their own appetite cycle on their own state file, at different
cadences. Two chains, two ticks, two consumed sets, one study event
could be learned twice across chains.

Fix: before each cycle, each workflow fetches the sibling state and
merges. The higher tick is the base (its ledger, weights, and state12
are the furthest lived state; history is never deleted or rewound).
Consumed study event ids and hashes are unioned, so exactly-once
holds across both writers. Onyxx-only keys (onyxx, her54_state,
spark_sensor_state, cns_state, last_experiment_id) are preserved from
whichever side carries them. The merged state is what the cycle runs
on, so both branches converge on one chain alternating writers.
Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

ONYXX_KEYS = ("onyxx", "her54_state", "spark_sensor_state",
              "cns_state", "last_experiment_id")


def merge_states(a: dict | None, b: dict | None) -> dict | None:
    """Merge two til states into the single-chain state, or None."""
    sides = [s for s in (a, b) if isinstance(s, dict) and s]
    if not sides:
        return None
    base = copy.deepcopy(max(sides, key=lambda s: int(s.get("tick", 0))))
    ids, hashes = set(), set()
    for s in sides:
        ids.update(str(x) for x in s.get("consumed_study_event_ids", []) if x)
        hashes.update(
            str(x) for x in s.get("consumed_study_event_hashes", []) if x)
        for prior in s.get("ledger", []):
            payload = prior.get("payload") if isinstance(prior, dict) else None
            if isinstance(payload, dict) and payload.get("study_hash"):
                hashes.add(str(payload["study_hash"]))
    base["consumed_study_event_ids"] = sorted(ids)
    base["consumed_study_event_hashes"] = sorted(hashes)
    for s in sides:
        for key in ONYXX_KEYS:
            if base.get(key) is None and s.get(key) is not None:
                base[key] = copy.deepcopy(s[key])
    return base


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Merge appetite and Onyxx til states into one chain.")
    parser.add_argument("--a", required=True, help="own state JSON")
    parser.add_argument("--b", help="sibling state JSON (may be missing)")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    merged = merge_states(_load(args.a), _load(args.b) if args.b else None)
    if merged is None:
        print("state sync: no state on either side")
        return 0
    Path(args.out).write_text(
        json.dumps(merged, indent=1, sort_keys=True), encoding="utf-8")
    print("state sync: merged tick %d consumed_ids %d consumed_hashes %d"
          % (int(merged.get("tick", 0)),
             len(merged["consumed_study_event_ids"]),
             len(merged["consumed_study_event_hashes"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

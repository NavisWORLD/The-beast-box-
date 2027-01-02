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

Merge loss is receipted, never silent: if a lower tick side consumed a
study event the base side never saw, the union still marks it consumed
(exactly-once), but the base weights and ledger do not carry that side's
weight update. The merged state then carries merge_loss naming the
discarded study event hashes and ids with weight_update_applied False.
The state does not carry the event text, so replay is not possible here;
the receipt names the hash so the event can be replayed later from the
self-study ledger instead of being lost without a trace.
Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

ONYXX_KEYS = ("onyxx", "her54_state", "spark_sensor_state",
              "cns_state", "last_experiment_id")


def _consumed(side: dict) -> tuple[set, set]:
    """Consumed study event ids and hashes one side carries."""
    ids = {str(x) for x in side.get("consumed_study_event_ids", []) if x}
    hashes = {str(x) for x in side.get("consumed_study_event_hashes", []) if x}
    for prior in side.get("ledger", []):
        payload = prior.get("payload") if isinstance(prior, dict) else None
        if isinstance(payload, dict) and payload.get("study_hash"):
            hashes.add(str(payload["study_hash"]))
    return ids, hashes


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _anchor(side, tick):
    """Find the actual existing chain entry, without rewriting that chain."""
    rows = side.get("ledger") or []
    for entry in reversed(rows):
        payload = entry.get("payload") if isinstance(entry, dict) else None
        if isinstance(payload, dict) and payload.get("tick") == tick:
            try:
                expected = _digest({"seq": entry["seq"], "prev": entry["prev"], "payload": payload})
                if expected == entry.get("hash"):
                    return expected
            except (KeyError, ValueError, TypeError):
                return None
    return None


def _bundle(side):
    cns = side.get("cns_state") or {}
    mission = cns.get("mission") or {}
    controller = cns.get("controller") or {}
    tick, step = mission.get("current_step"), controller.get("step")
    if (cns.get("schema") != "zeref-cns-state/v1" or type(tick) is not int
            or type(step) is not int or not 0 < step <= tick <= int(side.get("tick", 0))
            or any(side.get(k) is None for k in ONYXX_KEYS)):
        return None
    anchor = _anchor(side, tick)
    if not anchor:
        return None
    try:
        bundle_sha = _digest({k: side[k] for k in ONYXX_KEYS})
    except (ValueError, TypeError):
        return None
    receipt = {"schema": "zeref-onyxx-continuity/v1", "cns_step": step,
               "cycle_tick": tick, "chain_head": anchor, "bundle_sha256": bundle_sha}
    saved = side.get("onyxx_continuity")
    if saved is not None and saved != receipt:
        return None
    return receipt


def stamp_onyxx_bundle(side):
    # This is called after all existing cycle outputs and experiment hash have
    # landed in the same state. No new model state or chain entry is created.
    side.pop("onyxx_continuity", None)
    receipt = _bundle(side)
    if receipt is None:
        raise ValueError("Onyxx bundle cannot be bound to its actual cycle")
    side["onyxx_continuity"] = receipt
    return receipt


def merge_states(a: dict | None, b: dict | None) -> dict | None:
    """Merge two til states into the single-chain state, or None."""
    sides = [s for s in (a, b) if isinstance(s, dict) and s]
    if not sides:
        return None
    base_side = max(sides, key=lambda s: int(s.get("tick", 0)))
    base = copy.deepcopy(base_side)
    ids, hashes = set(), set()
    for s in sides:
        side_ids, side_hashes = _consumed(s)
        ids.update(side_ids)
        hashes.update(side_hashes)
    base["consumed_study_event_ids"] = sorted(ids)
    base["consumed_study_event_hashes"] = sorted(hashes)
    base_ids, base_hashes = _consumed(base_side)
    base["merge_loss"] = {
        "discarded_study_event_hashes": sorted(hashes - base_hashes),
        "discarded_study_event_ids": sorted(ids - base_ids),
        "weight_update_applied": False,
        "base_tick": int(base_side.get("tick", 0)),
        "source_ticks": sorted(int(s.get("tick", 0)) for s in sides),
    }
    # Appetite can be the longer lived chain while carrying an older copy
    # of Onyxx's CNS/HER54/Spark bundle. Keep the latest coherent bundle
    # from the SAME chain, as a unit, rather than mixing individual epochs.
    candidates = []
    for side in sides:
        receipt = _bundle(side)
        if receipt and _anchor(base_side, receipt["cycle_tick"]) == receipt["chain_head"]:
            candidates.append((side, receipt))
    if candidates:
        latest, receipt = max(candidates, key=lambda item: (
            item[1]["cycle_tick"], item[1]["cns_step"], item[0].get("onyxx_continuity") is not None))
        for key in ONYXX_KEYS:
            base[key] = copy.deepcopy(latest[key])
        base["onyxx_continuity"] = receipt
        base["onyxx_sync"] = {"status": "coherent_existing_bundle",
                              "source_tick": int(latest.get("tick", 0)),
                              "cycle_tick": receipt["cycle_tick"],
                              "bundle_sha256": receipt["bundle_sha256"]}
    else:
        # Historical partial states retain their previous behavior. Do not
        # claim a verified bundle or import a stamped but invalid bundle.
        if any(s.get("onyxx_continuity") is not None for s in sides):
            base["onyxx_sync"] = {"status": "unverified_stamped_bundle_not_imported"}
        else:
            for side in sides:
                for key in ONYXX_KEYS:
                    if base.get(key) is None and side.get(key) is not None:
                        base[key] = copy.deepcopy(side[key])
            base["onyxx_sync"] = {"status": "legacy_partial_or_unanchored"}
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
    print("state sync: merged tick %d consumed_ids %d consumed_hashes %d "
          "merge_loss_hashes %s"
          % (int(merged.get("tick", 0)),
             len(merged["consumed_study_event_ids"]),
             len(merged["consumed_study_event_hashes"]),
             ",".join(merged["merge_loss"]["discarded_study_event_hashes"])
             or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

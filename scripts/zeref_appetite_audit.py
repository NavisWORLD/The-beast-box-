"""Audit a persisted appetite study transition and archive draw separation.

Inputs are immutable public state snapshots, a verified self-study ledger
and the pinned archive table. Never modifies the snapshots or the pin.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import zeref_appetite_loop as appetite
from zeref_select_study_event import (
    _event_for_entry, _valid_taught_entry, verified_entries,
)
from beastbox import spark_hebb


def audit(before, after, lesson, latest, table):
    if not all(appetite.verify_chain(s["ledger"])[0] for s in
               (before, after, latest)):
        raise ValueError("invalid appetite state chain")
    if (after["ledger"][:-1] != before["ledger"]
            or latest["ledger"][:len(after["ledger"])] != after["ledger"]
            or after["tick"] != before["tick"] + 1):
        raise ValueError("non-contiguous appetite transition")
    row = after["ledger"][-1]
    payload = row["payload"]
    h = payload["hebbian"]
    normalized = appetite.validate_study_event(lesson)
    if appetite._sha256_obj(normalized) != payload["study_hash"]:
        raise ValueError("study fingerprint mismatch")
    w_before, w_after = before["weights"], after["weights"]
    delta = appetite._weight_delta_norm(w_before, w_after)
    digest = appetite._sha256_obj(w_after)
    if (h["weights_sha256"] != digest or payload["weights_hash"] != digest
            or h["applied_delta_norm"] != delta or not h["applied"]
            or appetite._weight_frobenius_norm(w_before) != h["weight_norm_before"]
            or appetite._weight_frobenius_norm(w_after) != h["weight_norm_after"]):
        raise ValueError("persisted weight receipt mismatch")
    initial_pos = appetite.shuffled_position(row["seq"])
    draw = appetite.draw_spark(table, initial_pos)
    # Deterministically offset to a different real recorded position.
    # This control is a diagnostic permutation, not a new source measurement.
    shuffled_pos = (initial_pos + appetite.SHUFFLE_MULT) % appetite.TOTAL_SHOTS
    shuffled_draw = appetite.draw_spark(table, shuffled_pos)
    with patch.object(appetite, "shuffled_position", return_value=shuffled_pos):
        shuffled, shuffled_state = appetite.run_cycle(
            before, study_event=lesson, dice_table=table)
    correct, correct_state = appetite.run_cycle(before, study_event=lesson,
                                                dice_table=table)
    zero, zero_state = appetite.run_cycle(before, study_event=lesson)
    arms = {"correct": (correct, correct_state), "shuffled": (shuffled, shuffled_state),
            "absent": (zero, zero_state)}
    if any(s["weights"] != w_after for r, s in arms.values()):
        raise ValueError("historical transition replay mismatch")
    if any(r["condition54"] != payload["condition54"] for r, s in arms.values()):
        raise ValueError("historical condition replay mismatch")
    persisted = appetite._sha256_obj(latest["weights"]) == digest
    duplicate, duplicate_state = appetite.run_cycle(correct_state, study_event=lesson)
    if (duplicate["mode"] != "heartbeat" or duplicate["hebbian"]["applied"]
            or duplicate_state["weights"] != w_after):
        raise ValueError("duplicate event changed matrix")
    # Evaluate a rate-only candidate on the historical real event and before
    # matrix, through the same rule. Recorded-derived draw values are not
    # equivalent to the live Spark bridge. This is offline evidence only.
    candidate = {}
    baseline_weights = None
    for name, value in (("correct", draw), ("shuffled", shuffled_draw),
                        ("absent", None)):
        respark = None if value is None else value.get("respark")
        factor = (spark_hebb.spark_rate_factor(float(respark["value"]))
                  if respark is not None else 1.0)
        step = appetite.hebbian_step(payload["condition54"][:12], w_before,
                                     normalized["narration"], appetite.HEBB_DT,
                                     after["tick"], spark_factor=factor)
        if name == "absent":
            baseline_weights = step["weights"]
        candidate[name] = {"factor": factor,
                           "receipt": step["hebbian_receipt"],
                           "weights_sha256": appetite._sha256_obj(step["weights"])}
    if baseline_weights != w_after:
        raise ValueError("rate-only baseline does not reproduce historical weights")
    return {
        "schema": "zeref-appetite-persisted-audit/v1",
        "scope": "carried_lived_12x12_not_pin", "tick": after["tick"],
        "event_sha256": payload["study_hash"], "event_id": normalized["event_id"],
        "chain_head": row["hash"], "before_chain_head": row["prev"],
        "latest_tick": latest["tick"], "latest_chain_head": latest["ledger"][-1]["hash"],
        "before_weights_sha256": appetite._sha256_obj(w_before),
        "after_weights_sha256": digest,
        "latest_weights_sha256": appetite._sha256_obj(latest["weights"]),
        "retained_exact_at_latest": persisted, "independent_applied_delta": delta,
        "historical_receipt": h, "duplicate_update_applied": False,
        "current_archive_path": {name: {"drawn": r["spark"]["drawn"],
            "position": r["spark"].get("position"), "bit": r["spark"].get("bit"),
            "weight_input": False, "weights_sha256": appetite._sha256_obj(s["weights"]),
            "intended": r["hebbian"]["intended_delta_norm"],
            "applied": r["hebbian"]["applied_delta_norm"]} for name, (r, s) in arms.items()},
        "candidate_offline_only": candidate,
        "candidate_label": "RECORDED-derived respark rate modulation, not live measurement",
        "candidate_production_transform": False, "pinned_write": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "latest", "ledger", "table"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--event-id", required=True)
    args = parser.parse_args(argv)
    entries = verified_entries(args.ledger.read_text(encoding="utf-8").splitlines())
    matches = [e for e in entries if e["hash"] == args.event_id and _valid_taught_entry(e)]
    if len(matches) != 1:
        raise ValueError("expected one quality-admitted hash-verified study event")
    before, after, latest = [json.loads(p.read_bytes()) for p in
                             (args.before, args.after, args.latest)]
    result = audit(before, after, _event_for_entry(matches[0]), latest, args.table)
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

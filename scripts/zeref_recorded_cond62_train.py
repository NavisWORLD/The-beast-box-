"""Recorded utterance conditioning is an indivisible, validated 62-wide row."""
from __future__ import annotations

import math

SOURCE = "RECORDED public Onyxx Talk conditioning"
LEGACY_SOURCES = {"RECORDED", "RECORDED talk cond62 receipt"}
FIELDS = ("recorded_cond62", "recorded_cond62_mask", "recorded_cond_source")
BLOCKS = (("dyn12", 0, 12), ("her54", 12, 18), ("spark", 18, 54), ("step", 54, 62))


def has_recorded(row):
    return isinstance(row, dict) and any(k in row for k in FIELDS)


def recorded_cond62(row):
    if not has_recorded(row):
        return None
    source = row.get("recorded_cond_source")
    if not isinstance(source, str) or source not in LEGACY_SOURCES | {SOURCE}:
        return None
    vector, mask = row.get("recorded_cond62"), row.get("recorded_cond62_mask")
    if not isinstance(vector, (list, tuple)) or not isinstance(mask, (list, tuple)):
        return None
    if len(vector) != 62 or len(mask) != 62:
        return None
    if not all(type(m) is bool for m in mask):
        return None
    if not all(type(x) in (int, float) and -1 <= x <= 1 and math.isfinite(x)
               and (m or x == 0) for x, m in zip(vector, mask)):
        return None
    if not any(mask):
        return None
    return [float(x) for x in vector], list(mask)


def override_recorded(row, state, steps, dropped):
    """Return state/step after the old RNG draws, never splice recorded/virtual.

    Invalid claimed recordings are text-only. True zero with a present mask
    remains a recorded measurement. Non-recorded rows retain old draws.
    """
    if not has_recorded(row):
        return state, steps, None
    rec = recorded_cond62(row)
    if rec is None:
        return [0.] * 54, [0.] * 8, {"status": "invalid", "mask": [False] * 62}
    if dropped:
        return [0.] * 54, [0.] * 8, {"status": "dropped", "mask": [False] * 62}
    vector, mask = rec
    return vector[:54], vector[54:], {"status": "applied", "mask": mask}


def receipt_counts(receipts):
    counts = {"applied": 0, "dropped": 0, "invalid": 0, "present_counts": [0] * 62}
    for receipt in receipts:
        if receipt is None:
            continue
        counts[receipt["status"]] += 1
        for i, m in enumerate(receipt["mask"]):
            counts["present_counts"][i] += int(m)
    counts["blocks"] = {name: sum(counts["present_counts"][lo:hi])
                        for name, lo, hi in BLOCKS}
    return counts

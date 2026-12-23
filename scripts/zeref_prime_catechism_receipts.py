#!/usr/bin/env python3
"""Regenerate and check the prime-spectral receipt and catechism counters.

The prime receipt input is the recorded IBM jobs-per-device distribution
already on main in evidence/zeref-recorded-boom-001/respark/after.json
(label RECORDED-derived there, carried here as RECORDED with the source
named). Nothing is fetched and nothing is invented: --check recomputes
the receipt and the ledger counters from source files and fails if the
landed copies disagree.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from beastbox.catechism import counters, load_ledger, verify_chain  # noqa: E402
from world.prime_spectral_projection import conditioning_receipt  # noqa: E402

RECORDED_SOURCE = "evidence/zeref-recorded-boom-001/respark/after.json"
RECEIPT_PATH = ROOT / "evidence/zeref-prime-spectral/receipt.json"
LEDGER_PATH = ROOT / "evidence/zeref-catechism/ledger.jsonl"


def build_receipt() -> dict:
    after = json.loads((ROOT / RECORDED_SOURCE).read_text(encoding="utf-8"))
    jobs = after["spark"]["heart_seed_latest"]["jobs_per_device"]
    receipt = conditioning_receipt(
        jobs, label="RECORDED",
        source=RECORDED_SOURCE + " spark.heart_seed_latest.jobs_per_device",
    )
    receipt["input_counts"] = {key: jobs[key] for key in sorted(jobs)}
    receipt["input_label_note"] = after["spark"]["heart_seed_latest"]["label"]
    receipt["remaining_wire"] = (
        "condition54_prime is a receipt path only. Feeding it to the mouth "
        "means routing it through the cond54 bank in the training and "
        "serving path, which the respark lane owns; the gate stays "
        "unconditioned until that wire lands in its own reviewed change."
    )
    return receipt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail if landed receipt or ledger disagrees with source")
    parser.add_argument("--write", action="store_true",
                        help="write the regenerated receipt")
    args = parser.parse_args(argv)
    receipt = build_receipt()
    records = load_ledger(LEDGER_PATH)
    errors = verify_chain(records)
    summary = {"receipt_sha256": receipt["receipt_sha256"],
               "catechism_counters": counters(records),
               "ledger_errors": errors}
    print(json.dumps(summary, indent=2, sort_keys=True))
    if errors:
        return 1
    if args.write:
        RECEIPT_PATH.parent.mkdir(parents=True, exist_ok=True)
        RECEIPT_PATH.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8")
    if args.check:
        landed = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))
        # Float fields recompute within libm ulp tolerance across
        # platforms; identity fields and the receipt hash are exact.
        float_keys = {"probabilities", "phi54", "b0", "b_last", "N42",
                      "condition54_prime", "phi_max_abs", "b0_mean",
                      "b0_max_abs", "N_max_abs", "condition54_max_abs",
                      "hebbian_P_spectral_norm", "decay_half_life_steps"}
        disagrees = landed.keys() != receipt.keys()
        for key, value in receipt.items():
            other = landed.get(key)
            if key in float_keys:
                flat = value if isinstance(value, list) else [value]
                other_flat = other if isinstance(other, list) else [other]
                if len(flat) != len(other_flat) or any(
                        abs(float(a) - float(b)) > 1e-12
                        for a, b in zip(flat, other_flat)):
                    disagrees = True
            elif other != value:
                disagrees = True
        if disagrees:
            print("landed prime receipt disagrees with recomputation", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

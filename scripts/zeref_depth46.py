"""Diagnostic depth replay. Parameter sharing here is deliberate, not a trained control contest."""

import argparse
import json

import torch

from beastbox.zeref_loop46 import Route, macs
from scripts.zeref_loop46 import engine, load_sidecar, preflight


@torch.inference_mode()
def compare(base, loop, ids, targets, c, mask):
    rows = {}
    # The outer path always receives c. Ablations change only the halting input.
    variants = ["correct", "zero"]
    if len(c) > 1 and not torch.equal(c, c.roll(1, 0)):
        variants.append("shuffled")
    soft_h = None
    for name, k, mode in [
        ("current", None, "off"),
        ("ordinary", 1, "live"),
        ("fixed2", 2, "live"),
        ("fixed4", 4, "live"),
        ("soft", None, "fit"),
        ("adaptive", None, "live"),
    ]:
        for variant in variants if name in ("adaptive", "soft") else ["correct"]:
            runner = Route(base, loop, c, mask, mode, fixed=k, variant=variant)
            out = runner(ids, targets=targets)
            tape = runner.last
            n = ids.numel()
            row = {
                "nll": float(out["loss"]),
                "exec": runner.total_passes / n,
                "extra_dense_macs": macs(loop.d, runner.total_passes / n)
                if tape
                else 0,
            }
            if tape is not None:
                row["histogram"] = torch.bincount(tape.depth.flatten(), minlength=5)[
                    1:
                ].tolist()
                if mode == "fit":
                    row["expected"] = float(tape.expect().mean())
                    if variant == "correct":
                        soft_h = tape.h
                if name == "adaptive" and variant == "correct":
                    row["soft_hard_max_l2"] = float(
                        (soft_h - tape.h).norm(dim=-1).max()
                    )
            rows[name + "/" + variant] = row
    return rows


def diagnostic(e, loop):
    c = torch.zeros(1, 62)
    preflight(e.model, loop, c, c.bool())
    records = []
    for i in range(16):
        # Neutral synthetic language replay. No original recall prompts or answers.
        tokens = e.tokenizer.encode(
            f"user: Say the number {100 + i}.\nassistant: {100 + i}",
            add_bos=True,
            add_eos=True,
        )
        ids = torch.tensor([tokens])
        records.append(compare(e.model, loop, ids[:, :-1], ids[:, 1:], c, c.bool()))
    return {
        "type": "diagnostic, same sidecar, zero condition, mean per sequence",
        "sequences": len(records),
        "coupled_bound": loop.guard(),
        "condition_head_norm": float(loop.halt_w[-62:].detach().norm()),
        "output_frobenius": float(loop.w_out.detach().norm()),
        "max_soft_hard_l2": max(
            r["adaptive/correct"]["soft_hard_max_l2"] for r in records
        ),
        "mean_nll": {
            key: sum(row[key]["nll"] for row in records) / len(records)
            for key in records[0]
        },
        "mean_soft_depth": sum(row["soft/correct"]["expected"] for row in records)
        / len(records),
        "mean_executed": sum(row["adaptive/correct"]["exec"] for row in records)
        / len(records),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("sidecar")
    ap.add_argument("sha")
    args = ap.parse_args()
    print(
        json.dumps(
            diagnostic(engine(args.checkpoint), load_sidecar(args.sidecar, args.sha)),
            indent=2,
        )
    )

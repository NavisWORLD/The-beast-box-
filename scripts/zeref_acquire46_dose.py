"""Train-only optimization and dose sweep; no scored identity, answer or prompt enters fitting."""

import argparse
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, check
from scripts.zeref_acquire46 import evaluate, pair_cache, train_pair
from scripts.zeref_acquire46_arms import design_v2
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine


def run(e, directory, seed, count, doses, out_lr, core_lr, alpha):
    p = Path(directory)
    p.mkdir(exist_ok=False)
    journal = Chain(p / "events.jsonl")
    plan = design_v2(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    journal.append(
        {
            "stage": "locked",
            "pin": PIN,
            "seed": seed,
            "pairs": count,
            "doses": doses,
            "plan_sha": digest(canonical(plan)),
            "out_lr": out_lr,
            "core_lr": core_lr,
            "alpha": alpha,
            "optimizer": "AdamW with recurrence-only interior envelope projection",
            "tau": 0.75,
            "train_only_diagnostics": True,
            "test_not_opened": True,
        }
    )
    train = [pair_cache(e, x) for x in plan["train"]]
    torch.manual_seed(seed)
    loop = Loop46()
    core = []
    output = []
    for name, x in loop.named_parameters():
        (output if name in ("w_out", "halt_w", "halt_b") else core).append(x)
    opt = torch.optim.AdamW([{"params": output, "lr": out_lr}, {"params": core, "lr": core_lr}], weight_decay=0.0)
    opened = None
    step = 0
    rng = random.Random(seed + 1)
    measurements = {}
    for dose in range(1, doses + 1):
        order = list(range(count))
        rng.shuffle(order)
        for i in order:
            opened, row = train_pair(e, loop, train[i], opt, step, opened, None, alpha_max=alpha, project_guard=True)
            check(
                row["committed_writes"] == row["canonical_tokens"] and row["counterfactual_committed_writes"] == 0,
                "writes",
            )
            journal.append(dict(stage="train", dose=dose, pair=i, **row))
            step += 1
        if dose in (1, 4, 16, 64, doses):
            r = evaluate(e, loop, plan["train"], train, tau=0.75)
            measurements[str(dose)] = r
            journal.append(dict(stage="train_only_diagnostic", dose=dose, **r))
            print(
                "dose",
                dose,
                "margin",
                r["margin"],
                "NLL",
                r["nll"],
                "argmax",
                sum(sum(x) for x in r["teacher_forced_hits"]),
                "J",
                r["hist"],
                flush=True,
            )
    summary = {
        "pin": PIN,
        "measurement": "train-only, not independent recollection",
        "measurements": measurements,
        "test_not_opened": True,
        "production_changed": False,
        "steps": step,
    }
    head = journal.append(dict(stage="decision", **summary))
    summary.update(head=head, rows=journal.count)
    (p / "summary.json").write_bytes(canonical(summary))
    print("complete", head, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("output")
    ap.add_argument("--seed", required=True, type=int)
    ap.add_argument("--pairs", type=int, default=8)
    ap.add_argument("--doses", type=int, default=64)
    ap.add_argument("--out-lr", type=float, default=0.002)
    ap.add_argument("--core-lr", type=float, default=0.0001)
    ap.add_argument("--alpha", type=float, default=4.0)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.out_lr, a.core_lr, a.alpha)

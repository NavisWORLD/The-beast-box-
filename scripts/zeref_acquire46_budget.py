"""Train native loop46, freeze compute budget on dev, then test actual hard depth and halting-only cond62."""

import argparse
import random
from dataclasses import replace
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, check
from scripts.zeref_acquire46 import evaluate, train_pair
from scripts.zeref_acquire46_arms import condition_pair, design_v2
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, save_sidecar


def variants(rows):
    return {
        "correct": rows,
        "shuffled": [
            [
                replace(r, c=rows[(i + 1) % len(rows)][j].c, mask=rows[(i + 1) % len(rows)][j].mask)
                for j, r in enumerate(group)
            ]
            for i, group in enumerate(rows)
        ],
        "zero": [[replace(r, c=torch.zeros_like(r.c), mask=torch.zeros_like(r.mask)) for r in group] for group in rows],
    }


def run(e, directory, seed, count, doses, independent_fixed2=False):
    p = Path(directory)
    p.mkdir(exist_ok=False)
    journal = Chain(p / "events.jsonl")
    plan = design_v2(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    grid = [0.30, 0.40, 0.50, 0.60, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99]
    check(count % 2 == 0, "balanced simulation")
    journal.append(
        {
            "stage": "locked",
            "pin": PIN,
            "seed": seed,
            "doses": doses,
            "count": count,
            "plan_sha": digest(canonical(plan)),
            "target_mean_passes": 2.0,
            "tau_grid": grid,
            "match_tolerance": 0.05,
            "cond_label": "SIMULATED",
            "no_heldout_training": True,
            "base_state_identical_across_halting_ablations": True,
            "independent_fixed2": independent_fixed2,
        }
    )
    torch.manual_seed(seed)
    loop = Loop46()
    rng = random.Random(seed + 1)

    def data(split, key):
        return [condition_pair(e, x, 1.0 if i % 2 == 0 else -1.0, key) for i, x in enumerate(plan[split])]

    train = data("train", "lesson")
    dev = data("dev", "direct")
    opt = torch.optim.AdamW(
        [
            {"params": [x for n, x in loop.named_parameters() if n in ("w_out", "halt_w", "halt_b")], "lr": 0.002},
            {"params": [x for n, x in loop.named_parameters() if n not in ("w_out", "halt_w", "halt_b")], "lr": 0.0001},
        ],
        weight_decay=0.0,
    )
    opened = None
    step = 0
    for dose in range(1, doses + 1):
        order = list(range(count))
        rng.shuffle(order)
        for i in order:
            opened, row = train_pair(e, loop, train[i], opt, step, opened, None, alpha_max=4.0, project_guard=True)
            journal.append(dict(stage="train", arm="adaptive", pair=i, dose=dose, **row))
            step += 1
    # A randomized unseen identity cannot pass dev acquisition; beta remains zero.
    control_dev = evaluate(e, loop, plan["dev"], dev, tau=0.75)
    if (
        control_dev["margin"] >= 2.1972245773362196
        and sum(sum(x) for x in control_dev["teacher_forced_hits"]) / (2 * count) >= 0.8
    ):
        journal.append(
            {"stage": "dev_criterion_met", "note": "Requires separate registered beta training; no test selection."}
        )
    selected = {}
    dv = {}
    for name, rr in variants(dev).items():
        dv[name] = {str(t): evaluate(e, loop, plan["dev"], rr, tau=t) for t in grid}
        selected[name] = float(
            min(dv[name], key=lambda t: (abs(dv[name][t]["mean_passes"] - 2.0), dv[name][t]["nll"], float(t)))
        )
    fixed_control = None
    if independent_fixed2:
        torch.manual_seed(seed)
        fixed_control = Loop46()
        fixed_opt = torch.optim.AdamW(
            [
                {
                    "params": [x for n, x in fixed_control.named_parameters() if n in ("w_out", "halt_w", "halt_b")],
                    "lr": 0.002,
                },
                {
                    "params": [
                        x for n, x in fixed_control.named_parameters() if n not in ("w_out", "halt_w", "halt_b")
                    ],
                    "lr": 0.0001,
                },
            ],
            weight_decay=0.0,
        )
        fixed_rng = random.Random(seed + 1)
        fixed_opened = None
        fixed_step = 0
        for dose in range(1, doses + 1):
            order = list(range(count))
            fixed_rng.shuffle(order)
            for i in order:
                fixed_opened, row = train_pair(
                    e,
                    fixed_control,
                    train[i],
                    fixed_opt,
                    fixed_step,
                    fixed_opened,
                    None,
                    fixed=2,
                    alpha_max=4.0,
                    project_guard=True,
                )
                journal.append(dict(stage="train", arm="fixed2", pair=i, dose=dose, **row))
                fixed_step += 1
    journal.append(
        {
            "stage": "dev_frozen",
            "selected": selected,
            "dev_grid": dv,
            "condition_head_norm": float(loop.halt_w[-62:].detach().norm()),
        }
    )
    weights = save_sidecar(loop, p / "weights.pt", journal.head, step)
    test = data("test", "direct")
    # Same tau for all variants measures causal depth change; independently dev-locked
    # thresholds for matched-cost performance comparisons avoid choosing on test.
    same = {name: evaluate(e, loop, plan["test"], rr, tau=selected["correct"]) for name, rr in variants(test).items()}
    matched = {name: evaluate(e, loop, plan["test"], rr, tau=selected[name]) for name, rr in variants(test).items()}
    # The heldout fixed2 here uses same trained weights, not separately fit. The separate arms trial is the independent comparator.
    diagnostic_fixed = evaluate(e, loop, plan["test"], test, tau=selected["correct"], fixed=2)
    independent = (
        evaluate(e, fixed_control, plan["test"], test, tau=0.75, fixed=2) if fixed_control is not None else None
    )
    m = matched["correct"]
    match = all(abs(x["mean_passes"] - m["mean_passes"]) <= 0.05 for x in matched.values())
    depth_changes = any(x["hist"] != same["correct"]["hist"] for name, x in same.items() if name != "correct")
    summary = {
        "pin": PIN,
        "selected": selected,
        "same_tau": same,
        "matched_tau": matched,
        "matched_compute": match,
        "condition_depth_distribution_changed": depth_changes,
        "condition_useful": match
        and depth_changes
        and all(m["nll"] < x["nll"] for name, x in matched.items() if name != "correct"),
        "hard_variable_depth": sum(v > 0 for v in m["hist"]) > 1 and m["mean_passes"] < 4,
        "fixed2_same_weights_diagnostic": diagnostic_fixed,
        "fixed2_independently_fitted": independent,
        "independent_fixed2_matched_compute": independent is not None
        and abs(independent["mean_passes"] - m["mean_passes"]) <= 0.05,
        "weights_sha": weights,
        "cond_label": "SIMULATED",
        "production_changed": False,
        "independent_recollection": False,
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
    ap.add_argument("--pairs", default=8, type=int)
    ap.add_argument("--doses", default=16, type=int)
    ap.add_argument("--independent-fixed2", action="store_true")
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.independent_fixed2)

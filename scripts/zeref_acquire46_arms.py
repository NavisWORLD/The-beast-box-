"""Separately fitted compute/depth controls for native loop46. Experimental only."""

import argparse
import random
from dataclasses import replace
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

from beastbox.zeref_loop46 import Loop46, Tape, check, finite
from scripts.zeref_acquire46 import (
    cache_example,
    design,
    evaluate,
    pair_cache,
    swap_margin,
    train_pair,
    validate_design,
)
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine


class Ordinary46(nn.Module):
    """Independent ordinary residual MLP comparator, approximately equal parameter budget."""

    def __init__(self, d=256, budget=229191):
        super().__init__()
        self.d = d
        self.o = 1
        width = round((budget - d) / (2 * d + 1))
        self.width = width
        self.input = nn.Linear(d, width)
        self.w_out = nn.Parameter(torch.zeros(d, width))
        self.bias_out = nn.Parameter(torch.zeros(d))
        # Nonzero first projection makes it a trainable ordinary block, zero readout preserves identity.
        self.guard()

    def guard(self):
        for p in self.parameters():
            finite(p)
        return 0.0  # No repeated state matrix; spectral recurrence bound is not applicable.

    def forward(self, h, s, c, mask, **kwargs):
        x = F.gelu(self.input(h))
        out = h + F.linear(x, self.w_out, self.bias_out)
        shape = h.shape[:2]
        p = h.new_zeros(*shape, 4)
        p[..., 0] = 1
        depth = torch.ones(shape, device=h.device, dtype=torch.long)
        omega = h.new_zeros(*shape, 1)
        return Tape(
            out,
            s,
            omega,
            p,
            depth,
            ((out.flatten(0, 1), out.flatten(0, 1), s.flatten(0, 1), omega.flatten(0, 1)),),
            h.new_zeros(*shape, 4),
        )


def design_v2(seed, count):
    plan = design(seed, count)
    for pairs in plan.values():
        for pair in pairs:
            a, b = pair["members"]
            if pair["family"] == "similar-identities":
                old = b["identity"]
                new = a["identity"] + "B"
                for key in ("lesson", "direct", "paraphrase"):
                    b[key] = b[key].replace(old, new)
                b["identity"] = new
            if pair["family"] == "two-hop":
                for m in (a, b):
                    m["hop"] = "Hop" + m["identity"]
                facts = " ".join(
                    f"{m['identity']} reaches {m['hop']}. {m['hop']} leads to {m['answer']}." for m in (a, b)
                )
                for m in (a, b):
                    m["lesson"] = facts + f" What destination does {m['identity']} reach after two hops?"
                    m["direct"] = f"Which destination does {m['identity']} reach after two hops?"
                    m["paraphrase"] = f"Where does the two-link route from {m['identity']} end?"
    validate_design(plan)
    return plan


def fit(e, rows, arm, seed, doses, lr, journal, opt_name="sgd", alpha=1.0, gamma=0.5, label=None):
    torch.manual_seed(seed)
    loop = Ordinary46() if arm == "ordinary" else Loop46()
    k = {"ordinary": 1, "fixed1": 1, "fixed2": 2, "fixed4": 4}.get(arm)
    cls = torch.optim.SGD if opt_name == "sgd" else torch.optim.AdamW
    opt = cls(loop.parameters(), lr=lr)
    rng = random.Random(seed + 1)
    opened = None
    step = 0
    for dose in range(1, doses + 1):
        order = list(range(len(rows)))
        rng.shuffle(order)
        for i in order:
            opened, row = train_pair(e, loop, rows[i], opt, step, opened, None, fixed=k, alpha_max=alpha, gamma=gamma)
            journal.append(dict(stage="train_arm", arm=label or arm, optimizer=opt_name, dose=dose, pair=i, **row))
            step += 1
    return loop, k


def condition_pair(e, pair, value, key):
    # SIMULATED diagnostic only: slot 12 is synthetic family signal, not device or HER54 measurement.
    c = torch.zeros(1, 62)
    c[0, 12] = value
    m = torch.zeros_like(c, dtype=torch.bool)
    m[0, 12] = True
    a, b = pair["members"]
    pa, pb = a[key], b[key]
    return [
        cache_example(e, p, q, c, m)
        for p, q in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))
    ]


@torch.no_grad()
def condition_arms(e, loop, pairs, rows, tau):
    # Keep every cached native h/state unchanged. Change only the 62-wide halting input.
    n = len(rows)
    check(n % 2 == 0, "matched synthetic conditions")
    variants = {
        "correct": rows,
        "shuffled": [
            [replace(r, c=rows[(i + 1) % n][j].c, mask=rows[(i + 1) % n][j].mask) for j, r in enumerate(group)]
            for i, group in enumerate(rows)
        ],
        "zero": [[replace(r, c=torch.zeros_like(r.c), mask=torch.zeros_like(r.mask)) for r in group] for group in rows],
    }
    return {name: evaluate(e, loop, pairs, rr, tau=tau) for name, rr in variants.items()}


@torch.no_grad()
def bypass(e, pairs, rows):
    # Actual frozen native tail with no loop execution, no fabricated pass records.
    import time

    total = 0.0
    count = 0
    margins = []
    flags = []
    ns = 0
    for group in rows:
        losses = []
        hits = []
        for i, r in enumerate(group):
            start = time.perf_counter_ns()
            x, _, _ = e.model.hebbian(r.h)
            logits = F.linear(e.model.norm(x), e.model.token.weight)
            selected = r.target[0] != -100
            loss = float(F.cross_entropy(logits[0, selected].float(), r.target[0, selected], reduction="sum"))
            losses.append(loss)
            if i < 2:
                total += loss
                count += int(selected.sum())
                ns += time.perf_counter_ns() - start
                hits.append(bool((logits[0, selected].argmax(-1) == r.target[0, selected]).all()))
        margins.append(swap_margin(*losses))
        flags.append(hits)
    return {
        "nll": total / count,
        "supervised_tokens": count,
        "margin": sum(margins) / len(margins),
        "margins": margins,
        "teacher_forced_hits": flags,
        "hist": [0] * 4,
        "mean_passes": 0,
        "loop_dense_macs_per_token": 0,
        "peak_loop_cache_bytes": 0,
        "cached_tail_latency_ms": ns / 1e6,
    }


def run(e, directory, seed, count, doses, lr):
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
            "lr": lr,
            "plan_sha": digest(canonical(plan)),
            "arms": ["bypass", "ordinary", "fixed1", "fixed2", "fixed4", "adaptive", "ce_only", "adam", "conditioned"],
            "tau_grid": [0.5, 0.75, 0.875, 0.99],
            "cond_label": "SIMULATED",
            "heldout_never_trained": True,
        }
    )
    train = [pair_cache(e, x) for x in plan["train"]]
    dev = [pair_cache(e, x, "direct") for x in plan["dev"]]
    # All arms, initializations, and dev selections fixed before test access.
    fitted = {}
    selection = {}
    for name in ("bypass", "ordinary", "fixed1", "fixed2", "fixed4", "adaptive", "ce_only", "adam", "conditioned"):
        if name == "bypass":
            loop, k = Loop46(), 1
        elif name == "conditioned":
            condition_train = [
                condition_pair(e, x, 1.0 if i % 2 == 0 else -1.0, "lesson") for i, x in enumerate(plan["train"])
            ]
            loop, k = fit(e, condition_train, "adaptive", seed, doses, lr, journal, label=name)
        else:
            arm = "adaptive" if name in ("ce_only", "adam") else name
            loop, k = fit(
                e,
                train,
                arm,
                seed,
                doses,
                lr,
                journal,
                opt_name="adam" if name == "adam" else "sgd",
                alpha=0.0 if name == "ce_only" else 1.0,
                label=name,
            )
        # Fixed initial sidecar bypass is an exact logit identity; measured compute is zero extra.
        if name == "conditioned":
            dev_rows = [condition_pair(e, x, 1.0 if i % 2 == 0 else -1.0, "direct") for i, x in enumerate(plan["dev"])]
        else:
            dev_rows = dev
        grid = {
            str(t): bypass(e, plan["dev"], dev_rows)
            if name == "bypass"
            else evaluate(e, loop, plan["dev"], dev_rows, tau=t, fixed=k)
            for t in (0.5, 0.75, 0.875, 0.99)
        }
        tau = float(min(grid, key=lambda t: (grid[t]["nll"], grid[t]["mean_passes"], float(t))))
        fitted[name] = (loop, k, tau)
        selection[name] = {"tau": tau, "dev_grid": grid, "parameters": sum(v.numel() for v in loop.parameters())}
        print("fitted", name, "tau", tau, "dev NLL", grid[str(tau)]["nll"], flush=True)
    journal.append({"stage": "all_dev_frozen", "selection": selection})
    test = [pair_cache(e, x, "direct") for x in plan["test"]]
    out = {}
    for name, (loop, k, tau) in fitted.items():
        if name == "conditioned":
            rr = [condition_pair(e, x, 1.0 if i % 2 == 0 else -1.0, "direct") for i, x in enumerate(plan["test"])]
            out[name] = condition_arms(e, loop, plan["test"], rr, tau)
        elif name == "bypass":
            out[name] = bypass(e, plan["test"], test)
        else:
            result = evaluate(e, loop, plan["test"], test, tau=tau, fixed=k, journal=journal, stage="test_" + name)
            if name == "ordinary":
                result["loop_dense_macs_per_token"] = 2 * loop.d * loop.width
            out[name] = result
    adaptive = out["adaptive"]
    candidates = {k: v for k, v in out.items() if k in ("fixed1", "fixed2", "fixed4")}
    closest = min(candidates, key=lambda k: abs(candidates[k]["mean_passes"] - adaptive["mean_passes"]))
    delta = abs(candidates[closest]["mean_passes"] - adaptive["mean_passes"])
    summary = {
        "pin": PIN,
        "selection": selection,
        "heldout": out,
        "nearest_fixed_arm": closest,
        "executed_pass_delta": delta,
        "matched_compute": delta <= 0.05,
        "matched_nll_lower_observed": (
            delta <= 0.05 and adaptive["nll"] < candidates[closest]["nll"] and adaptive["nll"] < out["bypass"]["nll"]
        ),
        "adaptive_compute_demonstrated": sum(v > 0 for v in adaptive["hist"]) > 1 and adaptive["mean_passes"] < 4,
        "cond62_label": "SIMULATED",
        "no_production_change": True,
        "independent_recollection": "NOT_IDENTIFIABLE_WITHOUT_EXPOSURE",
        "remaining": [
            "last-layer/full tuning",
            "capacity sweep",
            "Hebbian assisted/frozen",
            "identity tokenization/answer overlap/context position factorial",
            "true production condition receipts",
            "full verbatim door/dictionary comparison",
        ],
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
    ap.add_argument("--doses", type=int, default=4)
    ap.add_argument("--lr", type=float, default=0.002)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.lr)

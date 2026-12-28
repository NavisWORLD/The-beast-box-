"""Isolated native fine-tuning bottleneck pilot; no production or held-out training."""

import argparse
import copy
import math
import random
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import Loop46, Route, check
from scripts.zeref_acquire46 import encode, evaluate, objective, pair_cache, swap_margin
from scripts.zeref_acquire46_arms import design_v2
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine


def native_rows(e, pair):
    a, b = pair["members"]
    pa, pb = a["lesson"], b["lesson"]
    return [encode(e, p, q) for p, q in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))]


def native_score(e, loop, encoded, soft, commit, tau=0.75):
    ids, y = encoded
    c = torch.zeros(1, 62)
    r = Route(e.model, loop, c, c.bool(), "fit" if soft else "fit_hard", tau=tau, commit_hebbian=commit)
    logits = r(ids, targets=y)["logits"]
    n = int((y != -100).sum())
    loss = F.cross_entropy(logits.float().flatten(0, 1), y.flatten(), ignore_index=-100, reduction="sum")
    return loss, n, r.last.expect().mean(), r.canonical_positions, r.total_passes, r.committed_writes


def fit_native(e, loop, rows, optimizer, step, opened, mode, normalize=False):
    optimizer.zero_grad(set_to_none=True)
    soft = [native_score(e, loop, r, True, i < 2) for i, r in enumerate(rows)]
    hard = [native_score(e, loop, r, False, False) for r in rows[:2]]
    ce = sum(x[0] for x in soft[:2]) / sum(x[1] for x in soft[:2])
    hard_ce = sum(x[0] for x in hard) / sum(x[1] for x in hard)
    m = swap_margin(*(x[0] / x[1] if normalize else x[0] for x in soft))
    core = [p for name, p in loop.named_parameters() if name not in ("w_out", "halt_w", "halt_b")]
    grads = torch.autograd.grad(ce, core, retain_graph=True, allow_unused=True)
    gn = math.sqrt(sum(float(g.detach().double().square().sum()) for g in grads if g is not None))
    if opened is None and loop.w_out.detach().norm() > 1e-8 and gn > 1e-10:
        opened = step
    alpha = 0.0 if opened is None else min(1.0, (step - opened) / 16.0)
    loss = objective(ce, m, (soft[0][2] + soft[1][2]) / 2, hard_ce, alpha=alpha, temperature=0.5, ponder=0.0, gamma=0.5)
    loss.backward()
    params = [p for g in optimizer.param_groups for p in g["params"]]
    trainable = sum(p.numel() for p in params)
    torch.nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
    grad_base = math.sqrt(
        sum(float(p.grad.detach().double().square().sum()) for p in e.model.parameters() if p.grad is not None)
    )
    optimizer.step()
    bound = loop.guard()
    check(sum(x[3] for x in soft[2:] + hard) == 0, "no counterfactual commits")
    return (
        opened,
        {
            "mode": mode,
            "step": step,
            "trainable": trainable,
            "ce": float(ce.detach()),
            "hard_ce": float(hard_ce.detach()),
            "margin": float(m.detach()),
            "loss": float(loss.detach()),
            "base_grad": grad_base,
            "core_grad": gn,
            "alpha": alpha,
            "beta": 0.0,
            "bound": bound,
            "committed_writes": sum(x[3] for x in soft),  # Legacy journal key: logical canonical positions.
            "persistent_writes": sum(x[5] for x in soft + hard),
            "canonical_tokens": sum(r[0].numel() for r in rows[:2]),
            "counterfactual_committed_writes": 0,
            "hard_executed": sum(x[4] for x in hard),
            "normalized_margin": normalize,
        },
    )


def restrict_capacity(loop, rank):
    """Freeze columns of the output projection by gradient mask, without changing shape."""
    mask = torch.zeros_like(loop.w_out)
    mask[:, :rank] = 1
    return loop.w_out.register_hook(lambda gradient: gradient * mask)


def run(e, directory, seed, count, doses):
    p = Path(directory)
    p.mkdir(exist_ok=False)
    journal = Chain(p / "events.jsonl")
    plan = design_v2(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    modes = ["frozen", "rank32", "last-layer", "full", "hebbian-assisted", "normalized-margin"]
    journal.append(
        {
            "stage": "locked",
            "pin": PIN,
            "seed": seed,
            "pairs": count,
            "doses": doses,
            "plan_sha": digest(canonical(plan)),
            "modes": modes,
            "base_lr": 0.0001,
            "sidecar_lr": 0.002,
            "never_scored_training": True,
        }
    )
    results = {}
    fitted = {}
    metadata = {}
    for mode in modes:
        torch.manual_seed(seed)
        local = copy.copy(e)
        local.model = copy.deepcopy(e.model).requires_grad_(False)
        if mode == "last-layer":
            local.model.blocks[-1].requires_grad_(True)
        elif mode == "full":
            local.model.requires_grad_(True)
        elif mode == "hebbian-assisted":
            local.model.hebbian.requires_grad_(True)
        loop = Loop46()
        hook = restrict_capacity(loop, 32) if mode == "rank32" else None
        base_params = [p for p in local.model.parameters() if p.requires_grad]
        opt = torch.optim.SGD([{"params": loop.parameters(), "lr": 0.002}, {"params": base_params, "lr": 0.0001}])
        rows = [native_rows(local, pair) for pair in plan["train"]]
        rng = random.Random(seed + 1)
        opened = None
        step = 0
        for dose in range(1, doses + 1):
            order = list(range(count))
            rng.shuffle(order)
            for i in order:
                opened, row = fit_native(
                    local, loop, rows[i], opt, step, opened, mode, normalize=mode == "normalized-margin"
                )
                journal.append(dict(stage="train", pair=i, dose=dose, **row))
                step += 1
        if hook is not None:
            hook.remove()
            check(not loop.w_out[:, 32:].detach().any(), "rank projection")
        delta = (
            sum(
                float((a.detach() - b.detach()).double().square().sum())
                for a, b in zip(local.model.parameters(), e.model.parameters())
            )
            ** 0.5
        )
        local.model.requires_grad_(False)
        fitted[mode] = (local, loop)
        metadata[mode] = {
            "base_parameter_delta_l2": delta,
            "trainable_base": sum(p.numel() for p in base_params),
            "active_output_columns": 32 if mode == "rank32" else 256,
        }
        print("fitted", mode, "base delta", delta, flush=True)
    # Fixed tau and all model weights before opening test split. No tuning on test.
    journal.append({"stage": "frozen", "tau": 0.75, "metadata": metadata})
    for mode, (local, loop) in fitted.items():
        test = [pair_cache(local, pair, "direct") for pair in plan["test"]]
        r = evaluate(local, loop, plan["test"], test, tau=0.75, journal=journal, stage="test_" + mode)
        # Same answer identities and held-out split, alternate prompt position and token segmentation.
        shifted = []
        separated = []
        token_overlap = []
        for pair in plan["test"]:
            a, b = pair["members"]
            pa, pb = a["direct"], b["direct"]
            pad = "A brief unrelated introduction about a neutral object. "
            from scripts.zeref_acquire46 import cache_example

            shifted.append(
                [
                    cache_example(local, pad + x, y)
                    for x, y in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))
                ]
            )

            def split_name(q, m):
                identity = m["identity"]
                return q.replace(identity, identity[:4] + " " + identity[4:])

            xa, xb = split_name(pa, a), split_name(pb, b)
            separated.append(
                [
                    cache_example(local, x, y)
                    for x, y in ((xa, a["answer"]), (xb, b["answer"]), (xa, b["answer"]), (xb, a["answer"]))
                ]
            )
            x = set(local.tokenizer.encode(" " + a["answer"]))
            y = set(local.tokenizer.encode(" " + b["answer"]))
            token_overlap.append(len(x & y) / max(1, len(x | y)))
        context = evaluate(local, loop, plan["test"], shifted, tau=0.75)
        tokenization = evaluate(local, loop, plan["test"], separated, tau=0.75)
        results[mode] = {
            "normal": r,
            "context_prefix": context,
            "identity_spacing": tokenization,
            "answer_token_jaccard": token_overlap,
            "mean_margin_high_overlap": sum(v for v, j in zip(r["margins"], token_overlap) if j >= 0.25)
            / max(1, sum(j >= 0.25 for j in token_overlap)),
            "high_overlap_count": sum(j >= 0.25 for j in token_overlap),
            "metadata": metadata[mode],
        }
    summary = {
        "pin": PIN,
        "results": results,
        "production_changed": False,
        "heldout_training": False,
        "limitations": "one-dose pilot; answer overlap stratified, not randomized causal; spacing changes visible identity form; cold mapping unidentifiable",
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
    ap.add_argument("--doses", default=1, type=int)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses)

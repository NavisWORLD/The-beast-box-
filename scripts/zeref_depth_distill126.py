"""Post-fit halt-only distillation. No extra inference projections or base updates."""

import argparse
from pathlib import Path

import torch
from torch.nn import functional as F
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import parameter_hash
from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import cache_example, tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_intent_transfer126 import PIN, SEED, curriculum, train
from scripts.zeref_loop46 import Chain, canonical, digest
from scripts.zeref_loop46_intent_depth import (
    plan,
    prepare,
    evaluate,
    generate,
    answer_budget,
)


@torch.no_grad()
def difficulty(e, loop, rows):
    # All probes are counterfactual. Slow readout features are targets only.
    probs = []
    for depth in (1, 2, 4):
        x = loop(rows[0], rows[1], rows[3], rows[3].bool(), fixed=depth).h
        logits = F.linear(e.model.norm(e.model.hebbian(x)[0]), e.model.token.weight)
        probs.append(logits.log_softmax(-1))
    a, b, d = probs
    margin = a.topk(2).values.diff(dim=-1).squeeze(-1).neg()
    entropy = -(a.exp() * a).sum(-1)
    divergence = (b.exp() * (b - a)).sum(-1).clamp_min(0)
    # Only train answers are used for the improvement measurement.
    y = rows[2]
    valid = y != -100
    advantage = torch.zeros_like(entropy)
    advantage[valid] = (d - a)[valid].gather(1, y[valid][:, None]).flatten()
    return entropy, margin, divergence, advantage


def target_depth(entropy, margin, kl, gain):
    check(
        all(torch.isfinite(x).all() for x in (entropy, margin, kl, gain)), "difficulty"
    )
    easy = (entropy < 2.5) & (margin > 1.0) & (kl < 0.1) & (gain <= 0.05)
    hard = (gain > 0.15) | ((entropy > 5.0) & (margin < 0.5) & (gain >= 0.0))
    return torch.where(hard, 4, torch.where(easy, 1, 2))


def distill(e, loop, cache, chain):
    from scripts.zeref_intent_transfer126 import padded_batch

    for n, p in loop.named_parameters():
        p.requires_grad_(n in ("halt_b", "halt_w"))
    opt = torch.optim.AdamW([loop.halt_w, loop.halt_b], lr=0.008, weight_decay=0.0)
    batches = []
    for i in range(0, len(cache), 8):
        batch = cache[i : i + 8]
        data = padded_batch(batch)
        probes = difficulty(e, loop, data)
        depth = target_depth(*probes)
        mask = (
            torch.arange(depth.size(1))[None, :]
            < torch.tensor([r.tokens for r in batch])[:, None]
        )
        batches.append((data, mask, depth))
        chain.append(
            dict(
                stage="targets",
                first=i,
                hist=torch.bincount(depth[mask], minlength=5)[1:].tolist(),
                means=[float(x[mask].mean()) for x in probes],
                counterfactual_writes=0,
            )
        )
    for epoch in range(8):
        for i, (data, mask, depth) in enumerate(batches):
            h, s, y, c = data
            opt.zero_grad(set_to_none=True)
            tape = loop(h, s, c, c.bool(), soft=True)
            # Optimize the actual cumulative threshold rule with a smooth
            # surrogate. Answer positions count twice. Padding never counts.
            cdf = tape.p.cumsum(-1)[..., :3]
            wanted = (depth[..., None] <= torch.arange(1, 4)).float()
            err = F.binary_cross_entropy_with_logits(
                (cdf - 0.70) * 12, wanted, reduction="none"
            ).mean(-1)
            weights = mask.float() * (1 + (y != -100).float())
            obj = (err * weights).sum() / weights.sum()
            obj.backward()
            torch.nn.utils.clip_grad_norm_(
                [loop.halt_w, loop.halt_b], 1.0, error_if_nonfinite=True
            )
            opt.step()
            chain.append(
                dict(
                    stage="halt_only",
                    epoch=epoch,
                    batch=i,
                    loss=obj.item(),
                    bound=loop.guard(),
                    committed=0,
                    counterfactual_writes=0,
                )
            )
    return loop


def run(checkpoint, out):
    out.mkdir(parents=True, exist_ok=False)
    chain = Chain(out / "events.jsonl")
    e = Engine(checkpoint, threads=1, expected_sha256=PIN)
    e.model.requires_grad_(False)
    base = parameter_hash(e.model)
    p = plan()
    rows = curriculum()
    # Reuse the historical #1599 benchmark, separate from new form probes.
    held = {r["prompt"].lower() for key in ("dev", "test") for b in p[key] for r in b}
    check(not held.intersection(r["user"].lower() for r in rows), "held-out overlap")
    chain.append(
        dict(
            stage="lock",
            pin=PIN,
            seed=SEED,
            plan=digest(canonical(p)),
            rows=digest(canonical(rows)),
            budget=2.0,
            live=False,
            benchmark="historical #1599, context present",
        )
    )
    cached = [cache_example(e, r["user"], r["assistant"]) for r in rows]
    dev = [prepare(e, b) for b in p["dev"]]
    loop = train(e, rows, cached, dev, "full", chain, 192)
    before = {n: v.detach().clone() for n, v in loop.named_parameters()}
    distill(e, loop, cached, chain)
    changed = {n for n, v in loop.named_parameters() if not torch.equal(v, before[n])}
    check(changed and changed <= set(["halt_w", "halt_b"]), "head isolation")
    with torch.no_grad():
        cdf = torch.cat(
            [
                tail(e, loop, r, soft=True)[2].p.cumsum(-1).reshape(-1, 4)[:, :3]
                for own, _, _ in dev
                for r in own
            ]
        )
        tau, j = choose_tau(cdf, 2.0)
    chain.append(dict(stage="freeze", tau=tau, dev_j=j, changed=sorted(changed)))
    cache = [prepare(e, b) for b in p["test"]]
    cap, _ = answer_budget(e, p)
    results = {}
    for name, fixed in [
        ("adaptive", None),
        ("fixed1", 1),
        ("fixed2", 2),
        ("fixed4", 4),
    ]:
        result = evaluate(e, loop, cache, p["test"], tau, fixed, chain, name, "test")
        result["generation"] = generate(
            e, loop, p["test"], tau, fixed, name, "decode", chain, cap
        )
        results[name] = result
        print(name, result["nll"], result["hist"], flush=True)
    check(parameter_hash(e.model) == base, "base changed")
    Chain(out / "events.jsonl", head=chain.head)
    summary = dict(
        pin=PIN,
        head=chain.head,
        rows=chain.count,
        dev_j=j,
        tau=tau,
        results=results,
        live=False,
        training_rows=len(cached),
        production_writes=0,
    )
    (out / "summary.json").write_bytes(canonical(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.checkpoint, args.out)

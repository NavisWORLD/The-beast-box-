"""Single-cohort shadow experiment only. Never batch owner and guest requests."""

import argparse
import random
import time
from pathlib import Path

import torch
from torch.nn import functional as F
from beastbox.zeref_loop46 import Loop46, check, macs
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import parameter_hash
from scripts.zeref_acquire46 import cache_example
from scripts.zeref_depth_distill126 import distill
from scripts.zeref_intent_transfer126 import (
    PIN,
    SEED,
    curriculum,
    losses,
    respond,
    TEST,
    norm,
)
from scripts.zeref_loop46 import Chain, canonical, digest
from scripts.zeref_loop46_intent_depth import (
    plan,
    prepare,
    projected_step,
    calibrate,
    evaluate,
    generate,
    answer_budget,
    intent_penalty,
)


def mixed(rows, cache, blocks, chain):
    torch.manual_seed(SEED)
    loop = Loop46()
    opt = torch.optim.AdamW(
        [
            dict(params=[loop.w_out], lr=0.001),
            dict(
                params=[p for n, p in loop.named_parameters() if n != "w_out"],
                lr=0.00012,
            ),
        ],
        weight_decay=0.0,
    )
    rng = random.Random(SEED)
    opened = None
    for step in range(192):
        k = step % len(blocks)
        ids = rng.sample(range(len(cache)), 2)
        own, wi, wt = blocks[k]
        support = own + [cache[i] for i in ids]
        opt.zero_grad(set_to_none=True)
        loss, n, _, _ = losses(rows, loop, support + wi + wt, True)
        hard, _, _, _ = losses(rows, loop, support, False)
        context = loss[:4].sum() / n[:4].sum()
        rehearsal = loss[4:6].sum() / n[4:6].sum()
        penalty, mi, mt = intent_penalty(loss[:4], loss[6:10], loss[10:])
        ce = context + 0.25 * rehearsal
        if opened is None and loop.w_out.detach().norm() > 1e-8:
            g = torch.autograd.grad(ce, loop.w_hh, retain_graph=True)[0]
            if g.norm() > 1e-10:
                opened = step
        alpha = 0.0 if opened is None else min(0.25, (step - opened) / 128)
        obj = ce + alpha * penalty + 0.5 * hard[:4].sum() / n[:4].sum()
        ok, projection, bound = projected_step(loop, opt, obj)
        check(ok, "proposal")
        chain.append(
            dict(
                stage="mixed",
                step=step,
                alpha=alpha,
                opened=opened,
                ids=ids,
                block=k,
                ce=context.item(),
                rehearsal=rehearsal.item(),
                mi=mi.item(),
                mt=mt.item(),
                bound=bound,
                projection=projection,
                committed=0,
                counterfactual_writes=0,
            )
        )
    return loop


@torch.no_grad()
def synchronized(base, loop, cache, tau, matched, chain):
    # Route only across concurrent independent streams at one position. Finish
    # routing the current position before consulting any later hidden states.
    outputs = [[] for r in cache]
    hist = torch.zeros(4, dtype=torch.long)
    started = time.perf_counter_ns()
    for t in range(max(r.tokens for r in cache)):
        ids = [i for i, r in enumerate(cache) if t < r.tokens]

        def take(key):
            return torch.cat([getattr(cache[i], key)[:, t : t + 1] for i in ids])

        c = torch.zeros(len(ids), 62)
        tape = loop(
            take("h"),
            take("state"),
            c,
            c.bool(),
            tau=tau,
            matched=matched,
            fixed=None if matched else 2,
        )
        check(tape.executed == 2 * len(ids) == sum(tape.active_counts), "execution")
        hist += torch.bincount(tape.depth.flatten(), minlength=5)[1:]
        for j, i in enumerate(ids):
            outputs[i].append(tape.h[j])
    elapsed = time.perf_counter_ns() - started
    # Only now read targets. One functional Hebbian scan per stream.
    nll = []
    counts = []
    for r, out in zip(cache, outputs):
        h = torch.cat(out)[None]
        x = base.hebbian(h)[0]
        valid = r.target != -100
        scores = F.linear(base.norm(x[valid]), base.token.weight)
        nll.append(F.cross_entropy(scores, r.target[valid], reduction="sum").item())
        counts.append(int(valid.sum()))
    record = dict(
        stage="synchronized",
        matched=matched,
        hist=hist.tolist(),
        macs_per_token=macs(loop.d, 2),
        nll=sum(nll) / sum(counts),
        losses=nll,
        counts=counts,
        loop_ns=elapsed,
        counterfactual_writes=0,
    )
    chain.append(record)
    return record


def run(checkpoint, out):
    out.mkdir(parents=True, exist_ok=False)
    chain = Chain(out / "events.jsonl")
    e = Engine(checkpoint, threads=1, expected_sha256=PIN)
    e.model.requires_grad_(False)
    base = parameter_hash(e.model)
    p = plan()
    rows = curriculum()
    forbidden = {
        norm(r[k])
        for split in ("dev", "test")
        for b in p[split]
        for r in b
        for k in ("prompt", "answer", "question")
    }
    check(
        not forbidden.intersection(
            norm(r[k]) for r in rows for k in ("user", "assistant")
        ),
        "collision",
    )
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
    blocks = [prepare(e, b) for b in p["train"]]
    loop = mixed(e.model, cached, blocks, chain)
    distill(e, loop, [r for own, _, _ in blocks for r in own] + cached, chain)
    tau, j = calibrate(e, loop, [prepare(e, b) for b in p["dev"]])
    chain.append(dict(stage="freeze", tau=tau, dev_j=j))
    cache = [prepare(e, b) for b in p["test"]]
    own = [r for block, _, _ in cache for r in block]
    pair = [synchronized(e.model, loop, own, tau, m, chain) for m in (False, True)]
    print([(x["nll"], x["hist"]) for x in pair], flush=True)
    results = {}
    cap, _ = answer_budget(e, p)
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
        print(
            name,
            result["nll"],
            result["hist"],
            result["generation"]["exact"],
            flush=True,
        )
    check(abs(results["fixed2"]["nll"] - pair[0]["nll"]) < 1e-4, "reference")
    form = respond(e, loop, TEST, "mixed_forms", tau, None, chain)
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
        synchronized=pair,
        form=form,
        production_writes=0,
    )
    (out / "summary.json").write_bytes(canonical(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.checkpoint, args.out)

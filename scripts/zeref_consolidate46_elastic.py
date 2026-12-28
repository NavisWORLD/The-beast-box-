"""Measured next corrective: sensitivity-weighted bounded proximal consolidation.

Prior exact support recall vanished by unrelated update 64 with every replay
fraction. Compare a disposable anchor at identical unrelated/replay counts.
Importance derives only from canonical support CE gradients, never query rows.
"""

import argparse
import copy
import json
import math
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import tail
from scripts.zeref_consolidate46 import Cache, ReplaySchedule, distractors, optimizer, score, support_pairs, train_step
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar


def importance(e, loop, cache, pairs):
    params = list(loop.named_parameters())
    f = {n: torch.zeros_like(p) for n, p in params}
    count = 0
    for a, b in pairs:
        for r in (a, b):
            for k in (0, 1):
                loss, n, *_ = tail(e, loop, cache.get(r["support"][k], r["answer"]), soft=True)
                g = torch.autograd.grad(loss / n, [p for _, p in params], allow_unused=True)
                for (name, _), v in zip(params, g):
                    if v is not None:
                        f[name] += v.detach().square()
                count += 1
    # Scale to [0,1] by tensor mean; zero-information coordinates unchanged.
    return {k: (v / (v.mean().clamp_min(1e-20) * count / count)).clamp(0, 1) for k, v in f.items()}, count


@torch.no_grad()
def proximal(loop, anchor, f, kappa, radius):
    params = dict(loop.named_parameters())
    before = {n: p.detach().clone() for n, p in params.items()}
    # Exact unconstrained minimizer of 1/2||theta-z||^2 + kappa/2 sum F_i(theta_i-anchor_i)^2.
    for n, p in params.items():
        p.copy_(anchor[n] + (p - anchor[n]) / (1 + kappa * f[n]))
    displacement = math.sqrt(sum(float((p - anchor[n]).double().square().sum()) for n, p in params.items()))
    factor = min(1.0, radius / max(displacement, 1e-30))
    for n, p in params.items():
        p.copy_(anchor[n] + factor * (p - anchor[n]))
    # Coupled guard still mandatory, no altered spectral limit. Reject only the
    # additional anchor operation if it would violate it; retain valid optimizer proposal.
    proposed = loop.bound()
    accepted = True
    try:
        bound = loop.guard()
    except ValueError:
        for n, p in params.items():
            p.copy_(before[n])
        bound = loop.guard()
        accepted = False
    final = math.sqrt(sum(float((p - anchor[n]).double().square().sum()) for n, p in params.items()))
    delta = math.sqrt(sum(float((p - before[n]).double().square().sum()) for n, p in params.items()))
    if accepted:
        check(final <= radius + 1e-6, "proximal trust radius")
    return dict(
        kappa=kappa,
        radius=radius,
        anchor_displacement_before_cap=displacement,
        anchor_displacement_after=final,
        proximal_delta=delta,
        projection=factor,
        tentative_bound=proposed,
        bound=bound,
        accepted=accepted,
    )


def run(e, source, output, steps, kappa, radius):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    (p / "plan.json").write_bytes(canonical(plan))
    lock = json.loads((source / "events.jsonl").open().readline())["event"]
    state = torch.load(source / "optimizer.pt", weights_only=True, map_location="cpu")
    sha = digest((source / "immediate.pt").read_bytes())
    check(state["sidecar_sha"] == sha, "source")
    loop = load_sidecar(source / "immediate.pt", sha)
    opt = optimizer(loop)
    opt.load_state_dict(copy.deepcopy(state["state"]))
    anchor = {k: v.detach().clone() for k, v in loop.named_parameters()}
    pairs = support_pairs(plan, "train") + support_pairs(plan, "test")
    cache = Cache(e)
    tau = next(
        json.loads(l)["event"]["tau"]
        for l in (source / "events.jsonl").open()
        if json.loads(l)["event"]["stage"] == "tau_frozen"
    )
    f, count = importance(e, loop, cache, pairs)
    step, opened = state["step"], state["opened"]
    seed = lock["seed"] + 3
    rng = random.Random(seed)
    replay_rng = random.Random(seed + 0x46)
    dis = distractors(plan, seed + 2)
    schedule = ReplaySchedule(len(pairs), "geometric")
    results = {}
    accepted = 0
    prox_ok = 0
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            source_sha=sha,
            optimizer_sha=digest((source / "optimizer.pt").read_bytes()),
            seed=seed,
            steps=steps,
            primary_unrelated_horizon=lock["maximum"],
            replay_fraction=0.25,
            kappa=kappa,
            trust_radius=radius,
            importance_canonical_rows=count,
            importance_stats={
                n: dict(mean=float(v.mean()), max=float(v.max()), nonzero=int(v.count_nonzero())) for n, v in f.items()
            },
            no_query_training=True,
        )
    )
    for i in range(1, steps + 1):
        pair = dis[rng.randrange(32, len(dis))] if rng.random() < 0.5 * i / lock["maximum"] else dis[rng.randrange(32)]
        opened, ok = train_step(e, loop, opt, cache, pair, 0, 0, step, opened, log, "elastic_wash", tau, alpha_max=0)
        step += 1
        accepted += ok
        r = proximal(loop, anchor, f, kappa, radius)
        prox_ok += r["accepted"]
        log.append(dict(stage="proximal", unrelated=i, **r))
        if i % 4 == 0:
            j, due, next_due, reps = schedule.select(i)
            a, b = pairs[j]
            ff, gg = replay_rng.randrange(len(a["support"])), replay_rng.randrange(len(b["support"]))
            opened, ok = train_step(e, loop, opt, cache, (a, b), ff, gg, step, opened, log, "elastic_replay", tau)
            step += 1
        if i in (64, 320, 640, 1280) or i == steps:
            results[str(i)] = {s: score(e, loop, cache, plan, s, log, f"elastic_{i}", tau) for s in ("train", "test")}
            print("elastic", i, accepted, prox_ok, flush=True)
    outsha = save_sidecar(loop, p / "delayed.pt", log.head, step)
    s = dict(
        pin=PIN,
        source_sha=sha,
        weights_sha=outsha,
        unrelated_accepted=accepted,
        proximal_accepted=prox_ok,
        results=results,
        production_changed=False,
    )
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(s))
    print("COMPLETE", log.count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--steps", type=int, default=320)
    p.add_argument("--kappa", type=float, default=4.0)
    p.add_argument("--radius", type=float, default=0.5)
    a = p.parse_args()
    check(0 < a.kappa <= 10 and 0 < a.radius <= 2, "bounded anchor parameters")
    run(engine(a.checkpoint), a.source, a.output, a.steps, a.kappa, a.radius)

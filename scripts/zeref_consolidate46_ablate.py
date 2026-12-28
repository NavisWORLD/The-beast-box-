"""Small matched-initialization ablations; no test support or score optimization."""

import argparse
import copy
import math
import random
import time
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, macs
from scripts.zeref_consolidate46 import Cache, audit_plan, design, fit, optimizer, support_pairs
from scripts.zeref_acquire46 import tail, swap_margin, encode
from scripts.zeref_acquire46_arms import Ordinary46
from scripts.zeref_acquire46_bottleneck import fit_native, restrict_capacity
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine


@torch.no_grad()
def measure(e, loop, cache, pairs, key="query", tau=0.75, fixed=None, log=None, arm=""):
    start = time.perf_counter_ns()
    total = 0.0
    n = 0
    hist = [0] * 4
    margins = []
    peak = 0
    hits = 0
    rows = 0
    for a, b in pairs:
        for k in range(3 if key == "query" else 1):
            r = cache.pair(a, b, k, k, form=key)
            out = [tail(e, loop, x, soft=False, tau=tau, fixed=fixed) for x in r]
            m = float(swap_margin(*(z[0] for z in out)))
            margins.append(m)
            for z, x in zip(out[:2], r[:2]):
                total += float(z[0])
                n += z[1]
                hh = torch.bincount(z[2].depth.flatten(), minlength=5)[1:].tolist()
                hist = [u + v for u, v in zip(hist, hh)]
                sel = x.target != -100
                hit = bool((z[3].argmax(-1)[sel] == x.target[sel]).all())
                hits += hit
                rows += 1
                stores = {
                    t.untyped_storage().data_ptr(): t.untyped_storage().nbytes() for row in z[2].cache for t in row
                }
                peak = max(peak, sum(stores.values()))
                if log:
                    log.append(
                        dict(
                            stage="ablation_row",
                            arm=arm,
                            identity=a["identity"] if x is r[0] else b["identity"],
                            form=k,
                            margin=m,
                            nll_sum=float(z[0]),
                            tokens=z[1],
                            teacher_forced_exact=hit,
                            hist=hh,
                        )
                    )
    mean = sum((i + 1) * v for i, v in enumerate(hist)) / sum(hist)
    return dict(
        nll=total / n,
        margin=sum(margins) / len(margins),
        teacher_forced_exact=[hits, rows],
        hist=hist,
        mean_j=mean,
        extra_macs_per_position=2 * loop.d * loop.width if isinstance(loop, Ordinary46) else macs(loop.d, mean),
        cached_tail_latency_ns=time.perf_counter_ns() - start,
        peak_loop_cache_bytes=peak,
    )


def calibration(e, loop, cache, pairs):
    with torch.no_grad():
        cdf = torch.cat(
            [
                tail(e, loop, cache.get(r["query"][0], r["answer"]), soft=True)[2].p.cumsum(-1).reshape(-1, 4)[:, :3]
                for a, b in pairs
                for r in (a, b)
            ]
        )
    return choose_tau(cdf)


def run(e, directory, seed, count, doses):
    p = Path(directory)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = design(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    audit_plan(plan, e.tokenizer)
    # Each short arm independent, equal pair-update budget, not equal training MACs.
    spec = [
        ("single", 1, 4, 0.5, None, None),
        ("forms2", 2, 4, 0.5, None, None),
        ("forms4", 4, 4, 0.5, None, None),
        ("multi", 8, 4, 0.5, None, None),
        ("alpha0", 8, 0, 0.5, None, None),
        ("alpha1", 8, 1, 0.5, None, None),
        ("temp025", 8, 4, 0.25, None, None),
        ("temp1", 8, 4, 1.0, None, None),
        ("rank64", 8, 4, 0.5, None, 64),
        ("fixed1", 8, 4, 0.5, 1, None),
        ("fixed2", 8, 4, 0.5, 2, None),
        ("fixed4", 8, 4, 0.5, 4, None),
        ("ordinary", 8, 4, 0.5, 1, None),
    ]
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            seed=seed,
            doses=doses,
            arms=spec,
            scope="train identity untrained forms only; cold dev calibration; no test support",
            matched_initialization=True,
            matched_training_compute=False,
        )
    )
    results = {}
    cache = Cache(e)
    train = support_pairs(plan, "train")
    dev = [tuple(x["members"]) for x in plan["dev"]]
    test = [tuple(x["members"]) for x in plan["test"]]
    for name, forms, alpha, temp, fixed, rank in spec:
        torch.manual_seed(seed)
        loop = Ordinary46() if name == "ordinary" else Loop46()
        opt = optimizer(loop)
        hook = restrict_capacity(loop, rank) if rank else None
        step, opened, accepted = fit(
            e,
            loop,
            opt,
            cache,
            train,
            doses,
            seed + 1,
            log,
            "fit_" + name,
            forms=forms,
            alpha=alpha,
            temperature=temp,
            fixed=fixed,
        )
        if hook:
            hook.remove()
        tau, devmean = (0.75, float(fixed)) if fixed else calibration(e, loop, cache, dev)
        results[name] = dict(
            steps=step,
            accepted=accepted,
            parameters=sum(x.numel() for x in loop.parameters()),
            tau=tau,
            predicted_dev_mean=devmean,
            train_transfer=measure(e, loop, cache, train, tau=tau, fixed=fixed, log=log, arm=name + "_transfer"),
            cold_test=measure(e, loop, cache, test, tau=tau, fixed=fixed, log=log, arm=name + "_cold"),
        )
        log.append(dict(stage="arm_result", arm=name, **results[name]))
        print("arm", name, results[name]["train_transfer"]["nll"], flush=True)
    # Native mutable-base diagnostics, disposable copies; no optimization on holdout.
    for mode in ("frozen", "hebbian-assisted", "last-layer", "full"):
        torch.manual_seed(seed)
        local = copy.copy(e)
        local.model = copy.deepcopy(e.model).requires_grad_(False)
        loop = Loop46()
        if mode == "hebbian-assisted":
            local.model.hebbian.requires_grad_(True)
        elif mode == "last-layer":
            local.model.blocks[-1].requires_grad_(True)
        elif mode == "full":
            local.model.requires_grad_(True)
        bp = [x for x in local.model.parameters() if x.requires_grad]
        opt = torch.optim.SGD([{"params": loop.parameters(), "lr": 0.002}, {"params": bp, "lr": 0.0001}])
        opened = None
        rng = random.Random(seed + 1)
        for step, (a, b) in enumerate(train):
            f, g = rng.randrange(8), rng.randrange(8)
            pa, pb = a["support"][f], b["support"][g]
            rows = [
                encode(local, p, y)
                for p, y in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))
            ]
            opened, row = fit_native(local, loop, rows, opt, step, opened, mode)
            log.append(
                dict(
                    stage="native_bottleneck",
                    arm=mode,
                    identity_a=a["identity"],
                    identity_b=b["identity"],
                    form_a=f,
                    form_b=g,
                    **row,
                )
            )
        base_delta = math.sqrt(
            sum(
                float((x.detach() - y.detach()).double().square().sum())
                for x, y in zip(local.model.parameters(), e.model.parameters())
            )
        )
        local.model.requires_grad_(False)
        cc = Cache(local)
        r = measure(local, loop, cc, train, log=log, arm=mode + "_native_transfer")
        results["native_" + mode] = dict(
            train_transfer=r, base_delta_l2=base_delta, base_trainable=sum(x.numel() for x in bp), steps=len(train)
        )
        log.append(dict(stage="native_result", arm=mode, **results["native_" + mode]))
        print("native", mode, base_delta, flush=True)
    s = dict(pin=PIN, results=results, production_changed=False, matched_training_compute=False)
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(s))
    print("COMPLETE", log.count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("output")
    p.add_argument("--seed", type=int, default=460153)
    p.add_argument("--pairs", type=int, default=8)
    p.add_argument("--doses", type=int, default=8)
    a = p.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses)

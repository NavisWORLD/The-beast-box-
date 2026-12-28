"""Matched-compute train-only continuation with bounded form-distribution JS."""

import argparse
import json
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import train_pair
from scripts.zeref_consolidate46 import Cache, optimizer, support_pairs, score
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar


def run(e, source, directory, seed, doses):
    source = Path(source)
    p = Path(directory)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    train = support_pairs(plan, "train")
    sha = digest((source / "train.pt").read_bytes())
    raw = torch.load(source / "train.pt", weights_only=True, map_location="cpu")
    check(raw["pin"] == PIN, "source pin")
    base_steps = raw["steps"]
    prior_opened = next(
        json.loads(l)["event"]["opened"]
        for l in (source / "events.jsonl").open()
        if json.loads(l)["event"].get("stage") == "multi_train" and json.loads(l)["event"].get("opened") is not None
    )
    tau = next(
        json.loads(l)["event"]["tau"]
        for l in (source / "events.jsonl").open()
        if json.loads(l)["event"]["stage"] == "tau_frozen"
    )
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            source_sha=sha,
            source_steps=base_steps,
            plan_sha=digest(canonical(plan)),
            seed=seed,
            doses=doses,
            arms=[0, 2],
            same_extra_forward_compute=True,
            tau=tau,
            train_only=True,
            query_prompts_never_optimized=True,
        )
    )
    cache = Cache(e)
    results = {}
    for coefficient in (0.0, 2.0):
        loop = load_sidecar(source / "train.pt", sha)
        opt = optimizer(loop)
        rng = random.Random(seed)
        step = base_steps
        opened = prior_opened
        label = "js_" + str(coefficient)
        accepted = 0
        for dose in range(doses):
            order = list(range(len(train)))
            rng.shuffle(order)
            for i in order:
                a, b = train[i]
                f, g = rng.randrange(8), rng.randrange(8)
                ff, gg = (f + rng.randrange(1, 8)) % 8, (g + rng.randrange(1, 8)) % 8
                alt = [cache.get(a["support"][ff], a["answer"]), cache.get(b["support"][gg], b["answer"])]
                opened, row = train_pair(
                    e,
                    loop,
                    cache.pair(a, b, f, g),
                    opt,
                    step,
                    opened,
                    None,
                    alpha_max=4,
                    project_guard=True,
                    tau=tau,
                    cross_form_rows=alt,
                    consistency_weight=coefficient,
                )
                accepted += row["accepted"]
                step += 1
                check(
                    row["cross_form_persistent_writes"] == row["counterfactual_committed_writes"] == 0,
                    "counterfactual state",
                )
                log.append(
                    dict(
                        stage="train",
                        arm=label,
                        identity_a=a["identity"],
                        identity_b=b["identity"],
                        forms=[f, g, ff, gg],
                        **row,
                    )
                )
            if dose + 1 in (1, 4, 16, doses):
                print(label, dose + 1, accepted, flush=True)
        result = score(e, loop, cache, plan, "train", log, label, tau)
        weights_sha = save_sidecar(loop, p / (label + ".pt"), log.head, step)
        results[label] = dict(accepted=accepted, result=result, weights_sha=weights_sha, steps=step)
    s = dict(pin=PIN, source_sha=sha, arms=results, production_changed=False)
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(s))
    print("COMPLETE", log.count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--seed", type=int, default=460701)
    p.add_argument("--doses", type=int, default=32)
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.seed, a.doses)

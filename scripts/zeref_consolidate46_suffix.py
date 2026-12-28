"""Corrective measured from native sequence-tail collapse after interference.
Auxiliary bounded continuation CE only on authorized support replay, not scores.
Identical unrelated/replay source sequence and matched update count to replay25.
"""

import argparse
import copy
import json
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_consolidate46 import Cache, ReplaySchedule, distractors, optimizer, score, support_pairs, train_step
from scripts.zeref_acquire46 import train_pair
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar


def run(e, source, output, steps):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    (p / "plan.json").write_bytes(canonical(plan))
    lock = json.loads((source / "events.jsonl").open().readline())["event"]
    st = torch.load(source / "optimizer.pt", weights_only=True, map_location="cpu")
    sha = digest((source / "immediate.pt").read_bytes())
    check(st["sidecar_sha"] == sha, "source")
    loop = load_sidecar(source / "immediate.pt", sha)
    opt = optimizer(loop)
    opt.load_state_dict(copy.deepcopy(st["state"]))
    pairs = support_pairs(plan, "train") + support_pairs(plan, "test")
    cache = Cache(e)
    tau = next(
        json.loads(l)["event"]["tau"]
        for l in (source / "events.jsonl").open()
        if json.loads(l)["event"]["stage"] == "tau_frozen"
    )
    seed = lock["seed"] + 3
    rng = random.Random(seed)
    replay_rng = random.Random(seed + 0x46)
    dis = distractors(plan, seed + 2)
    schedule = ReplaySchedule(len(pairs), "geometric")
    step, opened = st["step"], st["opened"]
    results = {}
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            plan_sha=digest(canonical(plan)),
            source_sha=sha,
            optimizer_sha=digest((source / "optimizer.pt").read_bytes()),
            steps=steps,
            suffix_weight=2,
            bounded_suffix_ce=20,
            replay_fraction=0.25,
            primary_unrelated_horizon=lock["maximum"],
            no_query_training=True,
        )
    )
    for i in range(1, steps + 1):
        pair = dis[rng.randrange(32, len(dis))] if rng.random() < 0.5 * i / lock["maximum"] else dis[rng.randrange(32)]
        opened, ok = train_step(e, loop, opt, cache, pair, 0, 0, step, opened, log, "suffix_wash", tau, alpha_max=0)
        step += 1
        if i % 4 == 0:
            j, _, _, _ = schedule.select(i)
            a, b = pairs[j]
            f, g = replay_rng.randrange(len(a["support"])), replay_rng.randrange(len(b["support"]))
            opened, row = train_pair(
                e,
                loop,
                cache.pair(a, b, f, g),
                opt,
                step,
                opened,
                None,
                alpha_max=4,
                tau=tau,
                project_guard=True,
                suffix_weight=2,
            )
            step += 1
            check(0 <= row["suffix_bounded_ce"] <= 20 and row["counterfactual_committed_writes"] == 0, "bounded suffix")
            log.append(
                dict(
                    stage="suffix_replay",
                    identity_a=a["identity"],
                    identity_b=b["identity"],
                    form_a=f,
                    form_b=g,
                    prompt_a=a["support"][f],
                    prompt_b=b["support"][g],
                    answer_a=a["answer"],
                    answer_b=b["answer"],
                    **row,
                )
            )
        if i in (64, 320, 640, 1280) or i == steps:
            results[str(i)] = {s: score(e, loop, cache, plan, s, log, f"suffix_{i}", tau) for s in ("train", "test")}
            print("suffix", i, flush=True)
    sha2 = save_sidecar(loop, p / "delayed.pt", log.head, step)
    s = dict(pin=PIN, source_sha=sha, weights_sha=sha2, results=results, production_changed=False)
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
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.steps)

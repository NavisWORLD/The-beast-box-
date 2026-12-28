"""Uniform versus spaced replay and token/context diagnostics on disposable weights."""

import argparse
import copy
import json
import math
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_consolidate46 import Cache, ReplaySchedule, distractors, support_pairs, optimizer, train_step
from scripts.zeref_consolidate46_ablate import measure
from scripts.zeref_acquire46 import tail
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar


def run(e, source, directory, seed, updates, timing="priority"):
    source = Path(source)
    p = Path(directory)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    train = support_pairs(plan, "train")
    support = support_pairs(plan, "test")
    base_sha = digest((source / "immediate.pt").read_bytes())
    state = torch.load(source / "optimizer.pt", weights_only=True, map_location="cpu")
    check(state["sidecar_sha"] == base_sha and state["pin"] == PIN, "optimizer provenance")
    tau = next(
        json.loads(l)["event"]["tau"]
        for l in (source / "events.jsonl").open()
        if json.loads(l)["event"]["stage"] == "tau_frozen"
    )
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            source_sha=base_sha,
            plan_sha=digest(canonical(plan)),
            seed=seed,
            updates=updates,
            replay_fraction=0.25,
            timing=timing,
            arms=["uniform", "geometric"],
            scope="short spacing ablation; authorized support replay; no query training",
        )
    )
    cache = Cache(e)
    results = {}
    pairs = train + support
    dis = distractors(plan, seed + 2)
    for spacing in ("uniform", "geometric"):
        loop = load_sidecar(source / "immediate.pt", base_sha)
        opt = optimizer(loop)
        opt.load_state_dict(copy.deepcopy(state["state"]))
        step, opened = state["step"], state["opened"]
        rng = random.Random(seed)
        schedule = ReplaySchedule(len(pairs), spacing)
        replays = 0
        accepted = 0
        slots = updates // 4
        calendar = (
            [math.ceil(updates * (k / slots) ** (2 if spacing == "geometric" else 1)) for k in range(1, slots + 1)]
            if timing == "calendar"
            else []
        )
        replay_index = 0
        for i in range(1, updates + 1):
            pair = dis[rng.randrange(32, len(dis))] if rng.random() < 0.5 * i / updates else dis[rng.randrange(32)]
            opened, ok = train_step(
                e, loop, opt, cache, pair, 0, 0, step, opened, log, spacing + "_wash", tau, alpha_max=0
            )
            step += 1
            accepted += ok
            for _ in range(calendar.count(i) if timing == "calendar" else int(i % 4 == 0)):
                if timing == "calendar":
                    index = replay_index % len(pairs)
                    due = i
                    next_due = (
                        calendar[replay_index + len(pairs)] if replay_index + len(pairs) < len(calendar) else None
                    )
                    dose = replay_index // len(pairs) + 1
                    replay_index += 1
                else:
                    index, due, next_due, dose = schedule.select(i)
                a, b = pairs[index]
                f, g = rng.randrange(len(a["support"])), rng.randrange(len(b["support"]))
                log.append(
                    dict(stage="schedule", arm=spacing, unrelated=i, pair=index, due=due, next_due=next_due, dose=dose)
                )
                opened, ok = train_step(
                    e, loop, opt, cache, pairs[index], f, g, step, opened, log, spacing + "_replay", tau
                )
                step += 1
                replays += ok
        results[spacing] = dict(
            wash_accepted=accepted,
            replay_accepted=replays,
            train_transfer=measure(e, loop, cache, train, tau=tau, log=log, arm=spacing + "_train"),
            test_support_transfer=measure(
                e, loop, cache, [tuple(q["members"]) for q in plan["test"]], tau=tau, log=log, arm=spacing + "_test"
            ),
        )
        log.append(dict(stage="result", arm=spacing, **results[spacing]))
        print(spacing, results[spacing]["train_transfer"]["nll"], flush=True)
    # Tokenization, answer overlap, and context position inference diagnostics.
    # Fixed candidate, no training, no choice based on held-out scores.
    loop = load_sidecar(source / "immediate.pt", base_sha)
    diagnostics = []
    with torch.no_grad():
        for a, b in train:
            for r, other in ((a, b), (b, a)):
                ident = r["identity"]
                spaced = ident[:4] + " " + ident[4:]
                own = set(e.tokenizer.encode(r["answer"]))
                wrong = set(e.tokenizer.encode(other["answer"]))
                overlap = len(own & wrong) / len(own | wrong)
                variants = {
                    "front": f"{ident}: state its {r['field']} value.",
                    "back": f"State the exact registered {r['field']} value; identifier {ident}.",
                    "space_alias": f"Spaces in identifiers are ignored. {spaced}: state its {r['field']} value.",
                }
                for name, prompt in variants.items():
                    x = tail(e, loop, cache.get(prompt, r["answer"]), soft=False, tau=tau)
                    y = tail(e, loop, cache.get(prompt, other["answer"]), soft=False, tau=tau)
                    row = dict(
                        stage="token_context",
                        identity=ident,
                        variant=name,
                        identity_tokens=len(e.tokenizer.encode(spaced if name == "space_alias" else ident)),
                        answer_token_overlap=overlap,
                        nll=float(x[0]) / x[1],
                        swap_margin=float(y[0] - x[0]),
                        prompt=prompt,
                    )
                    log.append(row)
                    diagnostics.append(row)
    s = dict(pin=PIN, source_sha=base_sha, results=results, diagnostic_rows=len(diagnostics), production_changed=False)
    log.append(dict(stage="decision", **s))
    s.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(s))
    print("COMPLETE", log.count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--seed", type=int, default=460173)
    p.add_argument("--updates", type=int, default=128)
    p.add_argument("--timing", choices=["priority", "calendar"], default="priority")
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.seed, a.updates, a.timing)

"""Fresh broad-form support confirmation with interleaved old-train rehearsal.
This arm is preregistered independently of the first exposure test and excludes
all earlier dev/test identities, answers and prompts from optimization.
"""

import argparse
import json
import random
from pathlib import Path

import torch

from scripts.zeref_acquire46 import train_pair, tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_consolidate46 import (
    Cache,
    design,
    ngrams,
    render,
    score,
    support_pairs,
    optimizer,
    train_step,
    audit_plan,
)
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar
from beastbox.zeref_loop46 import check

BROAD = (
    "File entry {id}. Supply its {field} value now.",
    "A visitor asks about a registered item named {id}; respond with the {field}.",
    "The attribute we need is {field}. Refer to identifier {id}. Enter the value.",
    "Among the records, look for {id}, then state that record’s {field}.",
    "Read back one stored datum concerning {id}, specifically the {field}.",
    "We were discussing an entry called {id}. Complete its {field}:",
    "Which value goes in the {field} column on the row marked {id}?",
    "{id} appears in a catalog. What single entry belongs in the {field} slot?",
)
NEW_QUERY = (
    "At the mention of {id}, report the associated {field}.",
    "Imagine a friend wants to know the {field} for {id}. What exact value would you give them?",
    "What does the {field} field contain on {id}’s record?",
)


def run(e, source, output, seed, count, doses, water):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    old = json.loads((source / "plan.json").read_bytes())
    plan = design(seed, count)
    for q in plan["test"]:
        for r in q["members"]:
            r["support"] = [render(x, r) for x in BROAD]
            r["query"] = [render(x, r) for x in NEW_QUERY]
    # Actual old and fresh split values and token sequences disjoint, even though
    # old train-only support is replayed under its own provenance.
    for field in ("identity", "answer"):
        a = {r[field] for pairs in old.values() for q in pairs for r in q["members"]}
        b = {r[field] for pairs in plan.values() for q in pairs for r in q["members"]}
        check(
            not a & b and not {tuple(e.tokenizer.encode(x)) for x in a} & {tuple(e.tokenizer.encode(x)) for x in b},
            "fresh split overlap",
        )
    max_overlap = max(
        len(ngrams(x, 3) & ngrams(y, 3)) / max(1, len(ngrams(x, 3) | ngrams(y, 3))) for x in BROAD for y in NEW_QUERY
    )
    check(max_overlap < 0.5, "template near duplicate")
    check(not set(BROAD) & set(NEW_QUERY), "template overlap")
    audit_plan(plan, e.tokenizer)
    (p / "plan.json").write_bytes(canonical(plan))
    sha = digest((source / "train.pt").read_bytes())
    loop = load_sidecar(source / "train.pt", sha)
    opt = optimizer(loop)
    cache = Cache(e)
    old_train = support_pairs(old, "train")
    support = support_pairs(plan, "test")
    rng = random.Random(seed + 1)
    step = 0
    opened = 0
    with torch.no_grad():
        cdf = torch.cat(
            [
                tail(e, loop, cache.get(r["query"][0], r["answer"]), soft=True)[2].p.cumsum(-1).reshape(-1, 4)[:, :3]
                for q in plan["dev"]
                for r in q["members"]
            ]
        )
        tau, pred = choose_tau(cdf)
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            source_sha=sha,
            source_plan_sha=digest(canonical(old)),
            plan_sha=digest(canonical(plan)),
            seed=seed,
            count=count,
            doses=doses,
            max_trigram_jaccard=max_overlap,
            old_new_identity_answer_token_intersections=0,
            tau=tau,
            dev_mean=pred,
            alpha=4,
            consistency_weight=2,
            rehearsal_fraction=0.25,
            unrelated_after=water,
            query_training=False,
        )
    )
    # Cold controls remain unexposed. Never use any previous scored identities.
    accepted = 0
    replay = 0
    for dose in range(doses):
        order = list(range(len(support)))
        rng.shuffle(order)
        for i in order:
            a, b = support[i]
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
                consistency_weight=2,
            )
            step += 1
            accepted += row["accepted"]
            check(
                row["cross_form_persistent_writes"] == row["counterfactual_committed_writes"] == 0,
                "counterfactual write",
            )
            log.append(
                dict(
                    stage="support_exposure",
                    identity_a=a["identity"],
                    identity_b=b["identity"],
                    forms=[f, g, ff, gg],
                    **row,
                )
            )
            if accepted % 4 == 0:
                aa, bb = old_train[replay % len(old_train)]
                u, v = rng.randrange(8), rng.randrange(8)
                opened, ok = train_step(
                    e, loop, opt, cache, (aa, bb), u, v, step, opened, log, "old_train_rehearsal", tau
                )
                step += 1
                replay += ok
        if dose + 1 in (1, 4, 16, 32, 64, doses):
            print("broad", dose + 1, accepted, replay, flush=True)
    immediate = score(e, loop, cache, plan, "test", log, "broad_immediate", tau)
    sha2 = save_sidecar(loop, p / "immediate.pt", log.head, step)
    # Short locked unrelated (64) plus replay, independent from primary 1280 study.
    from scripts.zeref_consolidate46 import ReplaySchedule, distractors

    schedule = ReplaySchedule(len(support), "geometric")
    dist = distractors(plan, seed + 2)
    n = 0
    rep = 0
    for i in range(1, water + 1):
        pair = dist[rng.randrange(32)]
        opened, ok = train_step(e, loop, opt, cache, pair, 0, 0, step, opened, log, "broad_wash", tau, alpha_max=0)
        n += ok
        step += 1
        if i % 4 == 0:
            j, _, _, _ = schedule.select(i)
            a, b = support[j]
            opened, ok = train_step(
                e, loop, opt, cache, (a, b), rng.randrange(8), rng.randrange(8), step, opened, log, "broad_replay", tau
            )
            rep += ok
            step += 1
    delayed = score(e, loop, cache, plan, "test", log, "broad_delayed", tau)
    sha3 = save_sidecar(loop, p / "delayed.pt", log.head, step)
    s = dict(
        pin=PIN,
        train_only_source_sha=sha,
        accepted_support=accepted,
        old_train_rehearsal=replay,
        unrelated_accepted=n,
        support_replay=rep,
        immediate=immediate,
        delayed=delayed,
        immediate_sha=sha2,
        delayed_sha=sha3,
        tau=tau,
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
    p.add_argument("--seed", type=int, default=460987)
    p.add_argument("--pairs", type=int, default=16)
    p.add_argument("--doses", type=int, default=64)
    p.add_argument("--wash", type=int, default=64)
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.seed, a.pairs, a.doses, a.wash)

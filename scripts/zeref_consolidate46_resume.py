"""Independent consolidation arm from the exact pre-wash sidecar and optimizer.
The unrelated budget, RNG, pair list, tau, support exposure and schedule are
identical to the locked primary protocol. Separate journals permit concurrent
free-CPU execution without changing the experiment or dropping any trial rows.
"""

import argparse
import json
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check
from scripts.zeref_consolidate46 import Cache, optimizer, support_pairs, wash
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar


def run(e, source, output, fraction):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    events = [json.loads(l) for l in (source / "events.jsonl").read_bytes().splitlines()]
    lock = events[0]["event"]
    check(lock["pin"] == PIN and fraction in lock["fractions"], "locked fraction")
    sha = digest((source / "immediate.pt").read_bytes())
    st = torch.load(source / "optimizer.pt", weights_only=True, map_location="cpu")
    check(st["pin"] == PIN and st["sidecar_sha"] == sha, "optimizer hash binding")
    loop = load_sidecar(source / "immediate.pt", sha)
    opt = optimizer(loop)
    opt.load_state_dict(st["state"])
    scope = {}
    for r in events:
        x = r["event"]
        if x["stage"] == "score" and x["eval_stage"] == "immediate":
            scope[x["split"]] = {k: v for k, v in x.items() if k not in ("stage", "eval_stage", "split")}
    check(set(scope) == {"train", "test"}, "completed immediate scores")
    tau = next(x["event"]["tau"] for x in events if x["event"]["stage"] == "tau_frozen")
    arm = "replay_" + str(fraction).replace(".", "p")
    (p / "plan.json").write_bytes(canonical(plan))
    log.append(
        dict(
            stage="locked_resume",
            pin=PIN,
            source_lock_sha=events[0]["sha"],
            plan_sha=digest(canonical(plan)),
            source_weight_sha=sha,
            source_optimizer_sha=digest((source / "optimizer.pt").read_bytes()),
            source_immediate=scope,
            fraction=fraction,
            tau=tau,
            seed=lock["seed"] + 3,
            maximum=lock["maximum"],
            arm=arm,
            exact_same_initialization=True,
            independent_replay_rng=True,
        )
    )
    scores, steps = wash(
        e,
        loop,
        opt,
        Cache(e),
        plan,
        support_pairs(plan, "train") + support_pairs(plan, "test"),
        st["step"],
        st["opened"],
        lock["seed"] + 3,
        log,
        arm,
        tau,
        fraction,
        "geometric",
        scope,
        lock["maximum"],
    )
    outsha = save_sidecar(loop, p / "delayed.pt", log.head, steps)
    s = dict(
        pin=PIN,
        source_sha=sha,
        source_optimizer_sha=digest((source / "optimizer.pt").read_bytes()),
        arm=arm,
        fraction=fraction,
        scores=scores,
        steps=steps,
        unrelated=lock["maximum"],
        sha=outsha,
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
    p.add_argument("--fraction", type=float, required=True)
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.fraction)

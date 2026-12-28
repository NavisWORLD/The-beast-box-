"""Replay the full chain and recompute the decision without trusting hit flags."""

import argparse
import json
import random
from pathlib import Path

from beastbox.zeref_loop46 import check
from scripts import zeref_recall46 as trial
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def audit(path, head):
    chain = Chain(path, head)
    summary = {}

    def require(condition):
        check(condition, "incomplete or inconsistent trial evidence")

    with Path(path).open("rb") as f:

        def take():
            row = json.loads(next(f))
            return row["event"]

        lock = take()
        seed = lock["seed"]
        design = trial.design(seed)
        require(
            lock
            == dict(
                pin=PIN,
                seed=seed,
                pairs=design,
                wash=trial.WASH,
                doses=trial.DOSES,
                version="transfer46/v1",
                script=digest(Path(trial.__file__).read_bytes()),
            )
        )

        def evaluate(stage):
            scores = {}
            writes = passes = 0
            hits = [[0, 0], [0, 0]]
            for pair in design:
                for i, item in enumerate(pair["members"]):
                    name = item["name"]
                    flags = []
                    for j, prompt in enumerate(trial.prompts(name)):
                        a = take()
                        require(
                            (
                                a["name"],
                                a["stage"],
                                a["prompt"],
                                a["speaker"],
                                a["mode"],
                            )
                            == (
                                name,
                                stage,
                                prompt,
                                "Zeref",
                                "off" if stage == "before" else "live",
                            )
                        )
                        require(digest(a["reply"].encode()) == a["reply_sha256"])
                        ok = a["reply"].strip() == item["code"]
                        require(ok is a["match"])
                        hits[int(i != pair["taught"])][j] += int(ok)
                        flags.append(ok)
                        writes += a["writes"]
                        passes += a["passes"]
                    scores[name] = flags
            summary[stage] = dict(
                taught_hits=hits[0], control_hits=hits[1], writes=writes, passes=passes
            )
            return scores

        before = evaluate("before")
        require(not any(any(a) for a in before.values()))
        rng = random.Random("order:" + str(seed))
        order = list(range(trial.N))
        steps = 0
        for epoch in range(trial.DOSES):
            rng.shuffle(order)
            for i in order:
                a = take()
                p = design[i]
                item = p["members"][p["taught"]]
                require(
                    (a["phase"], a["step"], a["epoch"], a["pair"])
                    == ("teach", steps, epoch, i)
                )
                require(
                    a["example"]
                    == digest(
                        canonical(
                            [
                                "Return the dock number for " + item["name"] + ".",
                                item["code"],
                            ]
                        )
                    )
                )
                if steps < 2 or steps + 1 == trial.N * trial.DOSES:
                    summary[str(steps)] = a
                steps += 1

        def checkpoint(stage):
            a = take()
            require(a["stage"] == stage and a["step"] == steps)
            summary[stage + "_sha256"] = a["sha"]

        checkpoint("immediate")
        immediate = evaluate("immediate")
        for _ in range(trial.WASH):
            a = take()
            x, y = rng.randrange(10), rng.randrange(10)
            require((a["phase"], a["step"]) == ("wash", steps))
            require(
                a["example"]
                == digest(canonical([f"What is {x} plus {y}?", str(x + y)]))
            )
            steps += 1
        summary[str(steps - 1)] = a
        checkpoint("delayed")
        delayed = evaluate("delayed")
        flags = []
        for pair in design:
            names = [
                pair["members"][i]["name"] for i in (pair["taught"], 1 - pair["taught"])
            ]
            flags.append([all(immediate[n] + delayed[n]) for n in names])
        result = trial.decide(flags)
        require(take() == dict(stage="decision", pairs=flags, **result))
        require(not f.read(1))
        return dict(
            checkpoint=PIN,
            seed=seed,
            decision=result,
            rows=chain.count,
            head=head,
            summary=summary,
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("events")
    ap.add_argument("head")
    args = ap.parse_args()
    print(json.dumps(audit(args.events, args.head), indent=2))

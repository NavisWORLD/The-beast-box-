"""Audit dev-only #1578 corrective pilots without claiming test transfer."""

import argparse, json, collections, re
from pathlib import Path
from beastbox.zeref_loop46 import check
from beastbox.zeref_loop46_generalize import guard_exposure
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine
from scripts.zeref_acquire46 import encode, paired_stats


def run(directory, checkpoint):
    p = Path(directory)
    e = engine(checkpoint)
    plan = json.loads((p / "plan.json").read_bytes())
    s = json.loads((p / "summary.json").read_bytes())
    c = Chain(p / "events.jsonl", s["head"])
    rows = [json.loads(l)["event"] for l in (p / "events.jsonl").read_bytes().splitlines()]
    check(c.count == s["rows"] and s["test_unopened"] and rows[0]["plan_sha"] == digest(canonical(plan)), "dev lock")
    check(digest((p / "dev.pt").read_bytes()) == s["weights_sha"], "dev weight hash")
    allowed = {v: m["answer"] for q in plan["train"] for m in q["members"] for v in m["prompts"].values()}
    allowed.update(
        {q["members"][q["taught"]]["prompts"]["statement"]: q["members"][q["taught"]]["answer"] for q in plan["dev"]}
    )
    test_prompts = {v for q in plan["test"] for m in q["members"] for v in m["prompts"].values()}
    test_ids = {m["identity"] for q in plan["test"] for m in q["members"]}
    binding = []
    writes = 0
    accepted = 0
    training = 0
    groups = collections.defaultdict(list)
    for r in rows:
        if r["stage"] == "train":
            tokens = 0
            for prompt in r["prompts"]:
                check(prompt not in test_prompts, "test prompt")
                if r["kind"] == "interference":
                    answer = str(int(re.search(r"What is (\d+) plus 19\?", prompt).group(1)) + 19)
                else:
                    answer = allowed[prompt]
                    binding.append(prompt)
                tokens += encode(e, prompt, answer)[0].numel()
            check(
                tokens == r["logical_canonical_positions"] == r["committed_writes"]
                and r["persistent_writes"] == r["counterfactual_committed_writes"] == 0,
                "canonical accounting",
            )
            writes += tokens
            accepted += r["accepted"]
            training += 1
        elif r["stage"] == "dev_only":
            member = next(m for m in plan["dev"][r["pair"]]["members"] if m["identity"] == r["identity"])
            check(
                r["identity"] not in test_ids
                and r["reply_sha256"] == digest(r["reply"].encode())
                and r["match"] == (r["reply"].strip() == member["answer"])
                and r["prompt"] == member["prompts"][r["form"]],
                "dev verbatim",
            )
            check(sum(r["executed_hist"]) == r["committed_writes"], "executed rows")
            groups[r["form"]].append(r)
    guard = guard_exposure(plan, binding)
    check(guard["clean"], "exposure guard")
    metrics = {}
    for f, rr in groups.items():
        check(len(rr) == 2 * len(plan["dev"]), "dev row completeness")
        flags = [
            (
                next(x["match"] for x in rr if x["pair"] == i and x["taught"]),
                next(x["match"] for x in rr if x["pair"] == i and not x["taught"]),
            )
            for i in range(len(plan["dev"]))
        ]
        check(s["dev_exact"][f] == [sum(a for a, b in flags), len(flags)], "dev exact")
        metrics[f] = paired_stats(flags, s["dev_margins"][f], 1578)
    return dict(
        pin=PIN,
        rows=c.count,
        head=c.head,
        dropped=0,
        train_rows=training,
        accepted=accepted,
        logical_positions=writes,
        sidecar_hash_verified=True,
        test_unopened=True,
        query_training_collisions=0,
        dev_metrics=metrics,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("checkpoint")
    a = p.parse_args()
    print(json.dumps(run(a.directory, a.checkpoint), indent=2))

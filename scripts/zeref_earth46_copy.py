"""Follow-up to resident copy failure. Train counterfactual label changes on support only."""

import argparse
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import check, paired_p
from scripts.zeref_earth46 import (
    Chain,
    canonical,
    digest,
    freeze_rows,
    load,
    plan,
    save,
    update,
)
from scripts.zeref_earth46_score import decode, restore


def design():
    groups = plan(816)
    used = {a for g in groups.values() for p in g for _, a in p}
    answers = [
        a + b for a in "ABCDEFGHJKLMNPQ" for b in "123456789" if a + b not in used
    ]
    test = random.Random(9495).sample(answers, 16)
    pairs = []
    for j, pair in enumerate(groups["support"]):
        for name, ans in pair:
            for f in (
                "Card for %s shows %s. Give the code.",
                "Read the mark on %s. Its mark is %s. Repeat it.",
            ):
                other = groups["support"][(j + 1) % 8][0][1]
                pairs.append(
                    [
                        (f % (name, ans), ans),
                        (f % (name, other), other),
                        (f % (name, ans), other),
                        (f % (name, other), ans),
                    ]
                )
    return pairs, test


def run(e, parent, out):
    net, tau = restore(parent, 0)
    out.mkdir(parents=True, exist_ok=False)
    pairs, answers = design()
    chain = Chain(out / "steps.jsonl")
    chain.append(
        {
            "parent": digest((parent / "0.pt").read_bytes()),
            "plan": digest(canonical([pairs, answers])),
        }
    )
    cache = freeze_rows(e, [k for pair in pairs for k in pair])
    opt = torch.optim.AdamW(
        [
            {"params": [net.w_out], "lr": 0.001},
            {
                "params": [p for k, p in net.named_parameters() if k != "w_out"],
                "lr": 0.00008,
            },
        ],
        weight_decay=0.0,
    )
    rng = random.Random(940)
    step = 0
    for _ in range(4):
        rng.shuffle(pairs)
        for pair in pairs:
            _, metrics = update(
                e, net, opt, [cache(*k) for k in pair], True, 0, step + 32, False, True
            )
            step += 1
            chain.append(dict(step=step, pair=pair, **metrics))
    save(net, out, chain, 0, tau, step)
    original, _ = restore(parent, 0)
    results = {}
    for tag, m in [("before", original), ("after", net)]:
        rows = []
        for i, a in enumerate(answers):
            for label, context in [
                ("resident", f"The printed label says {a}."),
                ("control", "The printed label is hidden."),
            ]:
                q = f"Inspect receipt Rumi{i}. {context} Return the two visible characters."
                ids = e.tokenizer.encode("user: " + q + "\nassistant:", add_bos=True)
                check(
                    (a in e.tokenizer.decode(ids)) == (label == "resident")
                    and len(ids) + 8 <= 2048,
                    "resident marker",
                )
                rows.append({"prompt": q, "answer": a, "arm": label})
        decode(e, m, tau, rows)
        pairs_hit = [(x["exact"], y["exact"]) for x, y in zip(rows[::2], rows[1::2])]
        results[tag] = {
            "rows": rows,
            "copy": sum(x for x, _ in pairs_hit),
            "control": sum(y for _, y in pairs_hit),
            "p": paired_p(pairs_hit)[0],
        }
    (out / "copy.json").write_bytes(canonical(results))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(load(args.checkpoint), args.source, args.out)

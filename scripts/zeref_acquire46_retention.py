"""Projected optimizer replication and retention on train identities only. No held-out exposure."""

import argparse
import random
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, check
from scripts.zeref_acquire46 import evaluate, pair_cache, train_pair
from scripts.zeref_acquire46_arms import design_v2
from scripts.zeref_acquire46_native_replay import generate
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar, save_sidecar


def run(e, directory, seed, count, doses, wash):
    p = Path(directory)
    p.mkdir(exist_ok=False)
    journal = Chain(p / "events.jsonl")
    plan = design_v2(seed, count)
    (p / "plan.json").write_bytes(canonical(plan))
    journal.append(
        {
            "stage": "locked",
            "pin": PIN,
            "seed": seed,
            "count": count,
            "doses": doses,
            "wash": wash,
            "plan_sha": digest(canonical(plan)),
            "train_identity_diagnostic_only": True,
            "test_never_opened": True,
            "optimizer": "AdamW projected",
            "tau": 0.75,
        }
    )
    train = [pair_cache(e, x) for x in plan["train"]]
    torch.manual_seed(seed)
    loop = Loop46()
    rng = random.Random(seed + 1)
    opt = torch.optim.AdamW(
        [
            {"params": [x for n, x in loop.named_parameters() if n in ("w_out", "halt_w", "halt_b")], "lr": 0.002},
            {"params": [x for n, x in loop.named_parameters() if n not in ("w_out", "halt_w", "halt_b")], "lr": 0.0001},
        ],
        weight_decay=0.0,
    )
    opened = None
    step = 0
    for dose in range(1, doses + 1):
        order = list(range(count))
        rng.shuffle(order)
        for i in order:
            opened, row = train_pair(e, loop, train[i], opt, step, opened, None, alpha_max=4.0, project_guard=True)
            journal.append(dict(stage="train", pair=i, dose=dose, **row))
            step += 1
        if dose in (1, 4, 16, 64, doses):
            r = evaluate(e, loop, plan["train"], train, tau=0.75)
            journal.append(dict(stage="train_only_diagnostic", dose=dose, **r))
            print("dose", dose, r["margin"], sum(sum(x) for x in r["teacher_forced_hits"]), flush=True)
    immediate_sha = save_sidecar(loop, p / "immediate.pt", journal.head, step)
    immediate = load_sidecar(p / "immediate.pt", immediate_sha)
    c = torch.zeros(1, 62)
    mask = c.bool()

    def sample(stage, adapter):
        rows = []
        for i, pair in enumerate(plan["train"]):
            for item in pair["members"]:
                for key in ("lesson", "direct", "paraphrase"):
                    row = generate(e, adapter, "user: " + item[key] + "\nassistant:", c, mask, "live", 0.75, 16)
                    hit = row["reply"].strip() == item["answer"]
                    r = dict(
                        stage=stage,
                        pair=i,
                        family=pair["family"],
                        form=key,
                        identity=item["identity"],
                        match=hit,
                        **row,
                    )
                    journal.append(r)
                    rows.append(r)
        return {
            key: {
                "hits": sum(x["match"] for x in rows if x["form"] == key),
                "count": sum(x["form"] == key for x in rows),
            }
            for key in ("lesson", "direct", "paraphrase")
        }

    before = sample("train_identity_immediate", immediate)
    # Unrelated synthetic arithmetic pairs, disjoint from seven-digit answer strings and identities.
    distractors = []
    for i in range(20):
        a = i + 11
        b = i + 61
        pair = {
            "members": [
                {"lesson": f"What is {a} plus 19?", "answer": str(a + 19)},
                {"lesson": f"What is {b} plus 19?", "answer": str(b + 19)},
            ]
        }
        distractors.append(pair_cache(e, pair))
    for i in range(wash):
        opened, row = train_pair(
            e, loop, distractors[i % 20], opt, step, opened, None, alpha_max=0.0, project_guard=True
        )
        journal.append(dict(stage="wash", wash_index=i, **row))
        step += 1
    late_sha = save_sidecar(loop, p / "delayed.pt", journal.head, step)
    late = sample("train_identity_delayed", load_sidecar(p / "delayed.pt", late_sha))
    summary = {
        "pin": PIN,
        "immediate_sha": immediate_sha,
        "delayed_sha": late_sha,
        "immediate": before,
        "delayed": late,
        "test_never_opened": True,
        "independent_recollection": False,
        "production_changed": False,
        "scope": "train identity diagnostics; two-hop lessons include supporting facts",
        "wash_attempts": wash,
    }
    head = journal.append(dict(stage="decision", **summary))
    summary.update(head=head, rows=journal.count)
    (p / "summary.json").write_bytes(canonical(summary))
    print("complete", head, before, late, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("output")
    ap.add_argument("--seed", required=True, type=int)
    ap.add_argument("--pairs", default=8, type=int)
    ap.add_argument("--doses", default=64, type=int)
    ap.add_argument("--wash", default=640, type=int)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.pairs, a.doses, a.wash)


def audit_retention(directory):
    import json

    p = Path(directory)
    s = json.loads((p / "summary.json").read_bytes())
    plan = json.loads((p / "plan.json").read_bytes())
    chain = Chain(p / "events.jsonl", s["head"])
    events = [json.loads(x)["event"] for x in (p / "events.jsonl").read_bytes().splitlines()]
    lock = events[0]
    check(lock["plan_sha"] == digest(canonical(plan)) and chain.count == s["rows"], "locked journal")
    check(lock["test_never_opened"] and s["test_never_opened"], "heldout not opened")
    train = [x for x in events if x["stage"] == "train"]
    wash = [x for x in events if x["stage"] == "wash"]
    check(len(train) == lock["doses"] * lock["count"] and len(wash) == lock["wash"], "dose/wash count")
    check(
        {(x["dose"], x["pair"]) for x in train}
        == {(d, i) for d in range(1, lock["doses"] + 1) for i in range(lock["count"])},
        "complete train order",
    )
    for x in train + wash:
        check(
            x["counterfactual_committed_writes"] == 0
            and x["canonical_tokens"] == x["committed_writes"]
            and x["spectral_bound"] <= 0.999999,
            "training accounting",
        )
    for stage in ("immediate", "delayed"):
        replies = [x for x in events if x["stage"] == "train_identity_" + stage]
        check(
            len(replies) == lock["count"] * 6
            and len({(r["pair"], r["identity"], r["form"]) for r in replies}) == len(replies),
            "reply completeness",
        )
        for r in replies:
            m = next(m for m in plan["train"][r["pair"]]["members"] if m["identity"] == r["identity"])
            check(
                r["reply_sha256"] == digest(r["reply"].encode()) and r["match"] == (r["reply"].strip() == m["answer"]),
                "verbatim scoring",
            )
            check(
                sum(r["executed_hist"]) == r["writes"]
                and sum((i + 1) * n for i, n in enumerate(r["executed_hist"])) == r["passes"],
                "execution accounting",
            )
        score = {
            key: {
                "hits": sum(x["match"] for x in replies if x["form"] == key),
                "count": sum(x["form"] == key for x in replies),
            }
            for key in ("lesson", "direct", "paraphrase")
        }
        check(score == s[stage], "score summary")
        f = p / (stage + ".pt")
        if f.exists():
            check(digest(f.read_bytes()) == s[stage + "_sha"], "sidecar hash")
    return {
        "pin": PIN,
        "head": chain.head,
        "rows": chain.count,
        "dropped": 0,
        "train_attempts": len(train),
        "train_accepted": sum(x["accepted"] for x in train),
        "wash_attempts": len(wash),
        "wash_accepted": sum(x["accepted"] for x in wash),
        "replies_audited": lock["count"] * 12,
        "counterfactual_committed_writes": 0,
        "independent_regeneration": False,
        "train_identity_only": True,
    }

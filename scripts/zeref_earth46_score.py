"""Frozen scoring protocol. No optimizer, transcript, retrieval, teacher or sensor access."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import torch

from beastbox.zeref_loop46 import Loop46, Route, check, margin_stats, paired_p
from scripts.zeref_acquire46_arms import Ordinary46
from scripts.zeref_earth46 import (
    PIN,
    QUERIES,
    STAGES,
    TRAIN,
    batch,
    canonical,
    digest,
    freeze_rows,
    load,
    plan,
    quad,
)


def restore(folder, k):
    meta = json.loads((folder / f"{k}.json").read_text())
    f = folder / f"{k}.pt"
    check(
        meta["pin"] == PIN and meta["sha"] == digest(f.read_bytes()) and meta["k"] == k,
        "sidecar receipt",
    )
    weights = torch.load(f, map_location="cpu", weights_only=True)
    net = Loop46() if "halt_w" in weights else Ordinary46()
    net.load_state_dict(weights, strict=True)
    net.guard()
    return net.eval(), meta["tau"]


def requests():
    groups = plan(816)
    out = []
    for tag, key in [
        ("original", TRAIN[0]),
        ("alternate", QUERIES[0]),
        ("paraphrase", QUERIES[2]),
    ]:
        for split in ["support", "control"]:
            for pair in groups[split]:
                for name, ans in pair:
                    out.append(
                        {
                            "tag": tag,
                            "split": split,
                            "prompt": key.format(name),
                            "answer": ans,
                        }
                    )
    return out


def greedy(logits, gen):
    if gen:
        ix = sorted(set(gen))
        v = logits[ix]
        logits[ix] = torch.where(v > 0, v / 1.15, v * 1.15)
    if len(gen) >= 3:
        for j in range(len(gen) - 2):
            if gen[j : j + 2] == gen[-2:]:
                logits[gen[j + 2]] = -torch.inf
    return int(logits.argmax())


@torch.inference_mode()
def decode(e, net, tau, rows, limit=8):
    bylen = defaultdict(list)
    for r in rows:
        ids = e.tokenizer.encode("user: " + r["prompt"] + "\nassistant:", add_bos=True)
        check(
            len(ids) + limit <= 2048
            and len(e.tokenizer.encode(" " + r["answer"], add_eos=True)) <= limit,
            "budget",
        )
        bylen[len(ids)].append((r, ids))
    for items in bylen.values():
        current = torch.tensor([ids for _, ids in items])
        active = [row for row, _ in items]
        z = torch.zeros(len(active), 62)
        model = Route(e.model, net, z, z.bool(), "live", tau=tau)
        past = None
        for step in range(limit):
            out = model(current, past_key_values=past, use_cache=True)
            keep = []
            for j, r in enumerate(active):
                gen = r.setdefault("generated", [])
                token = greedy(
                    out["logits"][j, -1, : e.tokenizer.vocab_size].clone(), gen
                )
                if token != e.tokenizer.eos_id:
                    gen.append(token)
                    keep.append(j)
                else:
                    r["eos"] = True
            if not keep or step == limit - 1:
                break
            active = [active[j] for j in keep]
            current = torch.tensor([[r["generated"][-1]] for r in active])
            model.c = model.c[keep]
            model.mask = model.mask[keep]
            past = [
                {k: (v[keep] if torch.is_tensor(v) else v) for k, v in layer.items()}
                for layer in out["past_key_values"]
            ]
        for row, _ in items:
            row["reply"] = e.tokenizer.decode(row["generated"])
            row["exact"] = bool(row.get("eos") and row["reply"] == " " + row["answer"])
        check(
            model.committed_writes
            == sum(len(ids) + min(limit - 1, len(r["generated"])) for r, ids in items),
            "canonical write count",
        )
    return rows


def report(rows):
    stats = {}
    for tag in sorted({r["tag"] for r in rows}):
        left, right = [
            [r["exact"] for r in rows if r["tag"] == tag and r["split"] == g]
            for g in ("support", "control")
        ]
        check(len(left) == len(right) > 0, "pairs")
        stats[tag] = {
            "taught": sum(left),
            "control": sum(right),
            "n": len(left),
            "p_one_sided": paired_p(zip_list(left, right))[0],
        }
    return stats


def zip_list(a, b):
    return list(zip(a, b))


@torch.no_grad()
def score(e, folder, cache, k):
    net, tau = restore(folder, k)
    rows = decode(e, net, tau, requests())
    stats = report(rows)
    for tag, f in [
        ("original", TRAIN[0]),
        ("alternate", QUERIES[0]),
        ("paraphrase", QUERIES[2]),
    ]:
        group = [r for p in plan(816)["support"] for r in quad(cache, p, [f, f])]
        scores, _, _, _, _ = batch(e, net, group, tau=tau)
        scores = scores.view(-1, 4)
        gaps = (scores[:, 2:].sum(-1) - scores[:, :2].sum(-1)) / 2
        stats[tag].update(
            margin_stats=margin_stats(gaps.tolist()), margins=gaps.tolist()
        )
    payload = {
        "stats": stats,
        "rows": rows,
        "k": k,
        "tau": tau,
        "checkpoint": PIN,
        "sidecar": digest((folder / f"{k}.pt").read_bytes()),
        "history": False,
        "teacher": False,
        "retrieval": False,
        "sensors": False,
    }
    with (folder / f"score-{k}.json").open("xb") as f:
        f.write(canonical(payload))
    print(
        folder,
        k,
        [
            (tag, s["taught"], s["control"], round(s["margin_stats"]["mean"], 3))
            for tag, s in stats.items()
        ],
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint")
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    e = load(args.checkpoint)
    keys = [
        (f.format(name), a)
        for f in (TRAIN[0], QUERIES[0], QUERIES[2])
        for p in plan(816)["support"]
        for name, _ in p
        for _, a in p
    ]
    cache = freeze_rows(e, keys)
    for k in STAGES:
        for folder in args.folders:
            if (folder / f"{k}.json").exists() and not (
                folder / f"score-{k}.json"
            ).exists():
                score(e, folder, cache, k)


if __name__ == "__main__":
    main()

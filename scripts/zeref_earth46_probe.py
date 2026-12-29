"""Cold holdout, support via transient fast state, contextual copy and native compute."""

import argparse
import copy
import statistics
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.guest_hebbian import assemble_messages
from beastbox.zeref_loop46 import Route, check, macs, paired_p
from scripts.zeref_earth46 import PIN, canonical, freeze_rows, load, plan
from scripts.zeref_earth46_score import decode, restore


def query(name):
    return f"Which label did the courier give {name}?"


def support(name, answer):
    return f"The courier provided {name} with label {answer}."


@torch.inference_mode()
def bench(e, net, tau, rows, mode):
    # Match against fixed2 at concurrent positions without pooling future tokens.
    samples = []
    losses = tokens = positions = peak = 0
    hist = torch.zeros(4, dtype=torch.long)
    for row in rows:
        h = row.h
        started = time.perf_counter_ns()
        if mode != "bypass":
            tape = net(
                h,
                row.state,
                row.c,
                row.mask,
                tau=tau,
                fixed={"fixed1": 1, "fixed2": 2, "fixed4": 4}.get(mode),
            )
            h = tape.h
            stores = {
                x.untyped_storage().data_ptr(): x.untyped_storage().nbytes()
                for slot in tape.cache
                for x in slot
            }
            peak = max(peak, sum(stores.values()))
            if mode != "ordinary":
                hist += torch.bincount(tape.depth.flatten(), minlength=5)[1:]
                check(tape.executed == int(tape.depth.sum()), "executed")
        x, _, _ = e.model.hebbian(h)
        logits = F.linear(e.model.norm(x), e.model.token.weight)
        samples.append(time.perf_counter_ns() - started)
        losses += float(
            F.cross_entropy(
                logits[0], row.target[0], ignore_index=-100, reduction="sum"
            )
        )
        tokens += int((row.target != -100).sum())
        positions += row.tokens
    j = float(hist @ torch.arange(1, 5, dtype=hist.dtype)) / positions
    cost = 2 * 256 * net.width if mode == "ordinary" else macs(256, j) if j else 0
    return {
        "nll": losses / tokens,
        "targets": tokens,
        "positions": positions,
        "hist": hist.tolist(),
        "mean_j": j,
        "extra_dense_macs": cost,
        "loop_cache_peak_bytes": peak,
        "median_boundary_through_head_ms": statistics.median(samples) / 1e6,
        "committed": 0,
        "parameters": 0
        if mode == "bypass"
        else sum(p.numel() for p in net.parameters()),
    }


@torch.inference_mode()
def matched(e, net, tau, rows):
    hist = torch.zeros(4, dtype=torch.long)
    totals = [0.0, 0.0]
    n = 0
    for pos in range(max(r.tokens for r in rows)):
        active = [(i, r) for i, r in enumerate(rows) if r.tokens > pos]
        h, s = [
            torch.cat([getattr(r, k)[:, pos : pos + 1] for _, r in active])
            for k in ("h", "state")
        ]
        idx = [i for i, _ in active]
        y = torch.cat([r.target[:, pos] for _, r in active])
        z = h.new_zeros(len(idx), 62)
        if pos == 0:
            banks = [h.new_zeros(len(rows), 32, 32) for _ in totals]
        for j in range(2):
            t = net(h, s, z, z.bool(), tau=tau, matched=j == 1, fixed=None if j else 2)
            check(t.executed == 2 * len(idx), "paired cost")
            if j:
                hist += torch.bincount(t.depth.flatten(), minlength=5)[1:]
            x, fast, _ = e.model.hebbian(t.h, banks[j][idx])
            banks[j][idx] = fast
            logits = F.linear(e.model.norm(x[:, 0]), e.model.token.weight)
            totals[j] += float(
                F.cross_entropy(logits, y, ignore_index=-100, reduction="sum")
            )
        n += int((y != -100).sum())
    return {
        "fixed2": totals[0] / n,
        "concurrent_budget": totals[1] / n,
        "hist": hist.tolist(),
        "extra_dense_macs": macs(256, 2),
        "single_user": False,
    }


@torch.inference_mode()
def independent(e, net, tau):
    # A support statement initializes a private fast matrix. Remove every KV and
    # state position before the question. Neither group gets conversation text.
    rows = []
    for split in ("novel", "cold"):
        for pair in plan(816)[split]:
            for name, a in pair:
                q = query(name)
                z = torch.zeros(1, 62)
                route = Route(e.model, net, z, z.bool(), "live", tau=tau)
                past = None
                count = 0
                if split == "novel":
                    ids = e.tokenizer.encode(
                        support(name, a), add_bos=True, add_eos=True
                    )
                    past = route(torch.tensor([ids]), use_cache=True)["past_key_values"]
                    for layer in past:
                        for key in ("key", "value"):
                            layer[key] = layer[key][:, :, :0, :].clone()
                        for key in ("key_mask", "state"):
                            layer[key] = layer[key][:, :0].clone()
                    count = len(ids)
                cur = e.tokenizer.encode("user: " + q + "\nassistant:", add_bos=True)
                count += len(cur)
                gen = []
                from scripts.zeref_earth46_score import greedy

                for _ in range(8):
                    out = route(
                        torch.tensor([cur]), past_key_values=past, use_cache=True
                    )
                    past = out["past_key_values"]
                    token = greedy(
                        out["logits"][0, -1, : e.tokenizer.vocab_size].clone(), gen
                    )
                    if token == e.tokenizer.eos_id:
                        break
                    gen.append(token)
                    cur = [token]
                check(
                    route.committed_writes == count + min(7, len(gen)),
                    "fast write count",
                )
                reply = e.tokenizer.decode(gen)
                rows.append(
                    {
                        "split": split,
                        "prompt": q,
                        "answer": a,
                        "reply": reply,
                        "exact": reply == " " + a and token == e.tokenizer.eos_id,
                        "writes": route.committed_writes,
                    }
                )
    pairs = list(zip([r["exact"] for r in rows[:12]], [r["exact"] for r in rows[12:]]))
    return {
        "taught": sum(x for x, _ in pairs),
        "control": sum(y for _, y in pairs),
        "p": paired_p(pairs)[0],
        "rows": rows,
    }


def run(e, folder, ordinary):
    net, tau = restore(folder, 0)
    mlp, _ = restore(ordinary, 0)
    keys = [
        (query(name), a)
        for group in ("novel", "cold")
        for p in plan(816)[group]
        for name, a in p
    ]
    cache = freeze_rows(e, keys)
    rows = [cache(*key) for key in keys]
    result = {"pin": PIN, "tau": tau}
    result["arms"] = {
        m: bench(e, mlp if m == "ordinary" else net, tau, rows, m)
        for m in ("bypass", "ordinary", "fixed1", "fixed2", "fixed4", "adaptive")
    }
    result["matched"] = matched(e, net, tau, rows)
    print(result, flush=True)
    result["independent"] = independent(e, net, tau)
    copy_rows = []
    for p in plan(816)["novel"]:
        for name, a in p:
            q = support(name, a) + " " + query(name)
            msg = assemble_messages({}, [], q)
            ids = e.tokenizer.encode(
                "user: " + msg[-1]["content"] + "\nassistant:", add_bos=True
            )
            check(
                a in e.tokenizer.decode(ids)
                and len(ids) + 8 <= 2048
                and msg[-1]["content"] == q,
                "target lost",
            )
            copy_rows.append(
                {"prompt": q, "answer": a, "resident": True, "fold_required": False}
            )
    result["copy"] = decode(e, net, tau, copy_rows)
    local = copy.copy(e)
    z = torch.zeros(1, 62)
    topic = []
    history = []
    for q in (
        "How does a caterpillar move?",
        "What does that caterpillar eat?",
        "What might the caterpillar become?",
    ):
        messages = assemble_messages({}, history, q)
        prompt = (
            "".join(m["role"] + ": " + m["content"] + "\n" for m in messages)
            + "assistant:"
        )
        local.model = Route(e.model, net, z, z.bool(), "live", tau=tau)
        start = time.perf_counter_ns()
        reply = local.complete(prompt, temperature=0, max_tokens=24)
        topic.append(
            {
                "question": q,
                "reply": reply,
                "ms": (time.perf_counter_ns() - start) / 1e6,
                "writes": local.model.committed_writes,
                "hist": local.model.executed_histogram,
            }
        )
        history = messages + [{"role": "assistant", "content": reply}]
    result["topic"] = topic
    with (folder / "probe.json").open("xb") as f:
        f.write(canonical(result))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("folder", type=Path)
    p.add_argument("ordinary", type=Path)
    args = p.parse_args()
    run(load(args.checkpoint), args.folder, args.ordinary)

"""Replay frozen budget candidate through the actual native Engine and audit held-out execution."""

import argparse
import copy
import json
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import Route, check, macs
from scripts.zeref_acquire46 import encode
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar


def generate(e, loop, prompt, c, mask, mode, tau, limit=24):
    local = copy.copy(e)
    route = Route(e.model, loop, c, mask, mode, tau=tau)
    local.model = route
    start = time.perf_counter_ns()
    reply = local.complete(prompt, max_tokens=limit, temperature=0, use_cache=True)
    elapsed = time.perf_counter_ns() - start
    return {
        "reply": reply,
        "reply_sha256": digest(reply.encode()),
        "writes": route.writes,
        "executed_hist": route.executed_histogram,
        "passes": route.total_passes,
        "latency_ns": elapsed,
        "loop_cache_bytes": route.peak_loop_cache_bytes,
        "extra_dense_macs": 0
        if not route.total_passes
        else macs(loop.d, route.total_passes / route.writes) * route.writes,
    }


def run(e, source, output):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    summary = json.loads((source / "summary.json").read_bytes())
    check(
        summary["pin"] == PIN and digest((source / "weights.pt").read_bytes()) == summary["weights_sha"],
        "frozen sidecar",
    )
    loop = load_sidecar(source / "weights.pt", summary["weights_sha"])
    tau = summary["selected"]["correct"]
    log.append(
        {
            "stage": "locked_replay",
            "pin": PIN,
            "source_head": summary["head"],
            "weights_sha": summary["weights_sha"],
            "tau": tau,
            "plan_sha": digest(canonical(plan)),
            "no_training": True,
            "cond_label": "SIMULATED",
        }
    )
    nll = 0.0
    n = 0
    hist = [0] * 4
    actual = []
    with torch.inference_mode():
        for i, pair in enumerate(plan["test"]):
            c = torch.zeros(1, 62)
            c[0, 12] = 1.0 if i % 2 == 0 else -1.0
            mask = c.bool()
            for member in pair["members"]:
                ids, y = encode(e, member["direct"], member["answer"])
                route = Route(e.model, loop, c, mask, "fit_hard", tau=tau, commit_hebbian=False)
                logits = route(ids, targets=y)["logits"]
                selected = y[0] != -100
                loss = float(F.cross_entropy(logits[0, selected].float(), y[0, selected], reduction="sum"))
                nll += loss
                n += int(selected.sum())
                hist = [a + b for a, b in zip(hist, route.executed_histogram)]
                log.append(
                    {
                        "stage": "full_native_score",
                        "pair": i,
                        "identity": member["identity"],
                        "nll_sum": loss,
                        "supervised_tokens": int(selected.sum()),
                        "histogram": route.executed_histogram,
                        "active_rows": route.last.active_counts,
                        "committed_writes": route.writes,
                    }
                )
                row = generate(e, loop, "user: " + member["direct"] + "\nassistant:", c, mask, "live", tau, 12)
                hit = row["reply"].strip() == member["answer"]
                actual.append(hit)
                log.append(
                    dict(
                        stage="full_native_verbatim",
                        pair=i,
                        identity=member["identity"],
                        prompt=member["direct"],
                        match=hit,
                        **row,
                    )
                )
    ref = summary["matched_tau"]["correct"]
    check(hist == ref["hist"] and abs(nll / n - ref["nll"]) < 1e-5, "full native score matches cached receipt")
    log.append(
        {
            "stage": "native_parity",
            "hist": hist,
            "nll": nll / n,
            "exact_depth_parity": True,
            "verbatim_hits": sum(actual),
            "verbatim_count": len(actual),
        }
    )
    # Separate report-only product probes, no sensors, retrieval, teacher model or training.
    from scripts.zeref_dictionary_recollection_probe import (
        admitted_dictionary_words,
        build_probe,
        load_entries,
        score_reply,
    )
    from scripts.zeref_served_shape import render_prompt, score_talk_copy_reply, talk_copy_probe_cases
    from scripts.zeref_talk_github import door_reply_score

    cases = talk_copy_probe_cases()
    c = torch.zeros(1, 62)
    m = c.bool()
    entries = load_entries(Path("evidence/zeref-dictionary-shelf/entries.jsonl"))
    admitted = admitted_dictionary_words(
        [
            json.loads(x)
            for x in Path("evidence/zeref-talk-lessons/dialogue.jsonl").read_text().splitlines()
            if x.strip()
        ]
    )
    dictionary = build_probe(entries, admitted, per_group=2)
    by = {x["word"]: x for x in entries}
    doors = [
        ("identity", "Who are you, and who are Cory and Emeth?"),
        ("senses", "What do you sense without any device signals?"),
        ("recall", "What was the secret word I told you?"),
        ("topic", "Let us talk about stars. What do you know about stars?"),
        ("topic", "Stay on the subject of stars. How do stars shine?"),
        ("topic", "Still on stars, what happens when they run out of fuel?"),
        ("question", "Ask me a question back."),
        ("self", "What are you, in your own words?"),
    ]
    board = {}
    for mode in ("off", "live"):
        copy_scores = []
        dict_scores = []
        door_checks = []
        history = []
        for idx, case in enumerate(cases):
            row = generate(e, loop, render_prompt(case["messages"]), c, m, mode, tau, 24)
            hit = bool(score_talk_copy_reply(case, row["reply"]))
            copy_scores.append(hit)
            log.append(
                dict(
                    stage="copy_fixture",
                    mode=mode,
                    index=idx,
                    kind=case["kind"],
                    synthetic_context_fixture=True,
                    hit=hit,
                    **row,
                )
            )
        for group in ("trained", "control"):
            for item in dictionary[group]:
                row = generate(e, loop, "user: " + item["question"] + "\nassistant:", c, m, mode, tau, 24)
                score = score_reply(by[item["word"]], row["reply"])
                dict_scores.append((group, score["hit"]))
                log.append(
                    dict(stage="dictionary_probe", mode=mode, group=group, word=item["word"], score=score, **row)
                )
        for idx, (kind, q) in enumerate(doors):
            if kind == "recall":
                history.append({"role": "user", "content": "The secret word is pinecone."})
            prompt = (
                "\n".join(x["role"] + ": " + x["content"] for x in history[-6:] + [{"role": "user", "content": q}])
                + "\nassistant:"
            )
            row = generate(e, loop, prompt, c, m, mode, tau, 24)
            score = door_reply_score(row["reply"], q, history)
            log.append(dict(stage="local_door_diagnostic", mode=mode, kind=kind, question=q, score=score, **row))
            door_checks.append(score)
            history.extend([{"role": "user", "content": q}, {"role": "assistant", "content": row["reply"]}])
        board[mode] = {
            "copy_hits": sum(copy_scores),
            "copy_count": len(copy_scores),
            "dictionary": {
                g: {
                    "hits": sum(hit for name, hit in dict_scores if name == g),
                    "count": sum(name == g for name, _ in dict_scores),
                }
                for g in ("trained", "control")
            },
            "dictionary_rows": dict_scores,
            "door_checks": door_checks,
            "not_graduation_run": True,
        }
    result = {
        "pin": PIN,
        "weights": summary["weights_sha"],
        "tau": tau,
        "native_histogram": hist,
        "native_nll": nll / n,
        "verbatim_hits": sum(actual),
        "verbatim_count": len(actual),
        "board": board,
        "production_changed": False,
        "not_wake_proof": True,
    }
    head = log.append(dict(stage="decision", **result))
    result.update(head=head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(result))
    print("complete", head, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("source")
    ap.add_argument("output")
    a = ap.parse_args()
    run(engine(a.checkpoint), a.source, a.output)


def audit_replay(directory, source):
    """Verify frozen sidecar provenance, exact scores, reply bytes and existing fixture scorers."""
    p = Path(directory)
    source = Path(source)
    s = json.loads((p / "summary.json").read_bytes())
    prior = json.loads((source / "summary.json").read_bytes())
    plan = json.loads((source / "plan.json").read_bytes())
    chain = Chain(p / "events.jsonl", s["head"])
    events = [json.loads(x)["event"] for x in (p / "events.jsonl").read_bytes().splitlines()]
    check(
        chain.count == s["rows"]
        and events[0]["source_head"] == prior["head"]
        and events[0]["weights_sha"] == prior["weights_sha"],
        "replay linkage",
    )
    check(events[0]["plan_sha"] == digest(canonical(plan)) and events[-1]["stage"] == "decision", "replay plan")
    from scripts.zeref_dictionary_recollection_probe import load_entries, score_reply
    from scripts.zeref_served_shape import score_talk_copy_reply, talk_copy_probe_cases
    from scripts.zeref_talk_github import door_reply_score

    cases = talk_copy_probe_cases()
    entries = {x["word"]: x for x in load_entries(Path("evidence/zeref-dictionary-shelf/entries.jsonl"))}
    score_rows = [x for x in events if x["stage"] == "full_native_score"]
    hist = [sum(x["histogram"][i] for x in score_rows) for i in range(4)]
    nll = sum(x["nll_sum"] for x in score_rows) / sum(x["supervised_tokens"] for x in score_rows)
    check(
        len(score_rows) == 2 * len(plan["test"])
        and hist == s["native_histogram"] == prior["matched_tau"]["correct"]["hist"],
        "native depth parity",
    )
    check(
        abs(nll - s["native_nll"]) < 1e-7 and abs(nll - prior["matched_tau"]["correct"]["nll"]) < 1e-5,
        "native score parity",
    )
    for x in score_rows:
        check(
            x["committed_writes"] == 0
            and sum(x["active_rows"]) == sum((i + 1) * n for i, n in enumerate(x["histogram"])),
            "physical active row count",
        )
    actual = [x for x in events if x["stage"] == "full_native_verbatim"]
    check(len(actual) == len(score_rows), "verbatim count")
    for x in events:
        if "reply_sha256" in x:
            check(digest(x["reply"].encode()) == x["reply_sha256"], "verbatim hash")
            if x["passes"]:
                check(
                    sum(x["executed_hist"]) == x["writes"]
                    and sum((i + 1) * n for i, n in enumerate(x["executed_hist"])) == x["passes"],
                    "verbatim execution accounting",
                )
        if x["stage"] == "copy_fixture":
            check(bool(score_talk_copy_reply(cases[x["index"]], x["reply"])) == x["hit"], "copy score")
        if x["stage"] == "dictionary_probe":
            check(score_reply(entries[x["word"]], x["reply"]) == x["score"], "dictionary score")
        if x["stage"] == "full_native_verbatim":
            item = next(m for m in plan["test"][x["pair"]]["members"] if m["identity"] == x["identity"])
            check(
                x["prompt"] == item["direct"] and x["match"] == (x["reply"].strip() == item["answer"]),
                "exact hit score",
            )
    for mode in ("off", "live"):
        history = []
        rows = [x for x in events if x["stage"] == "local_door_diagnostic" and x["mode"] == mode]
        check(len(rows) == 8, "door count")
        for x in rows:
            if x["kind"] == "recall":
                history.append({"role": "user", "content": "The secret word is pinecone."})
            check(door_reply_score(x["reply"], x["question"], history) == x["score"], "door score")
            history.extend([{"role": "user", "content": x["question"]}, {"role": "assistant", "content": x["reply"]}])
    return {
        "pin": PIN,
        "head": chain.head,
        "rows": chain.count,
        "dropped": 0,
        "exact_native_histogram": hist,
        "nll": nll,
        "verbatim_hits": sum(x["match"] for x in actual),
        "verbatim_count": len(actual),
        "existing_copy_dictionary_door_scorers_reverified": True,
        "independent_regeneration": False,
    }

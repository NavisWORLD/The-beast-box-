"""Frozen candidate native regression: depth, condition intervention, copy and door.
No live routing. Synthetic fixture and recorded browser source are not fresh senses.
"""

import argparse
import json
import re
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import check, macs
from scripts.zeref_acquire46 import encode, tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_acquire46_native_replay import generate
from scripts.zeref_consolidate46 import Cache
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, load_sidecar
from scripts.zeref_served_shape import render_prompt, score_talk_copy_reply, talk_copy_probe_cases
from scripts.zeref_browser_folded_copy import fixture
from scripts.zeref_talk_github import door_reply_score
from scripts.zeref_dictionary_recollection_probe import (
    admitted_dictionary_words,
    build_probe,
    load_entries,
    score_reply,
)


@torch.no_grad()
def native_score(e, loop, plan, split, log, tau, mode, fixed=None, variant="zero"):
    n = 0
    total = 0.0
    hist = [0] * 4
    peak = 0
    elapsed = 0
    positions = 0
    for p in plan[split]:
        for m in p["members"]:
            ids, y = encode(e, m["query"][0], m["answer"])
            z = torch.zeros(1, 62)
            cond = z.clone()
            # Change only halting input by calling loop directly at native boundary;
            # actual base condition remains all-zero. Route intervention is not used
            # here because each request has one row and shuffle needs more than one.
            sign = 1 if p["pair"] % 2 == 0 else -1
            if variant != "zero":
                cond[0, 12] = sign if variant == "correct" else -sign
            state = {}
            start = time.perf_counter_ns()

            def boundary(h, s):
                tape = loop(h, s, cond, cond.bool(), tau=tau, fixed=fixed)
                state["tape"] = tape
                return tape.h, {"label": "DERIVED", "loop46": "fit_hard"}

            logits = e.model(ids, condition54=z, loop46=None if mode == "off" else boundary)["logits"]
            dt = time.perf_counter_ns() - start
            elapsed += dt
            chosen = y != -100
            loss = float(F.cross_entropy(logits[chosen].float(), y[chosen], reduction="sum"))
            n += int(chosen.sum())
            total += loss
            positions += ids.numel()
            if mode == "off":
                hh = [0] * 4
                cache = 0
            else:
                t = state["tape"]
                hh = torch.bincount(t.depth.flatten(), minlength=5)[1:].tolist()
                check(sum((i + 1) * v for i, v in enumerate(hh)) == t.executed, "executed")
                storage = {x.untyped_storage().data_ptr(): x.untyped_storage().nbytes() for r in t.cache for x in r}
                cache = sum(storage.values())
                peak = max(peak, cache)
            hist = [a + b for a, b in zip(hist, hh)]
            log.append(
                dict(
                    stage="native_regression_score",
                    mode=mode,
                    fixed=fixed,
                    variant=variant,
                    condition_label="ABSENT" if variant == "zero" else "SIMULATED",
                    base_condition_fixed=True,
                    pair=p["pair"],
                    identity=m["identity"],
                    nll_sum=loss,
                    supervised_tokens=int(chosen.sum()),
                    positions=ids.numel(),
                    hist=hh,
                    latency_ns=dt,
                    loop_cache_bytes=cache,
                    persistent_writes=0,
                )
            )
    mean = sum((i + 1) * v for i, v in enumerate(hist)) / positions
    return dict(
        nll=total / n,
        mean_j=mean,
        hist=hist,
        positions=positions,
        extra_macs_per_position=0 if mode == "off" else macs(loop.d, mean),
        native_latency_ns=elapsed,
        peak_loop_cache_bytes=peak,
    )


def run(e, source, output, key):
    source = Path(source)
    p = Path(output)
    p.mkdir(exist_ok=False)
    log = Chain(p / "events.jsonl")
    plan = json.loads((source / "plan.json").read_bytes())
    s = json.loads((source / "summary.json").read_bytes()) if (source / "summary.json").exists() else None
    if key == "immediate":
        weight = source / "immediate.pt"
        sha = digest(weight.read_bytes())
        raw = torch.load(weight, weights_only=True, map_location="cpu")
        tau_event = next(
            json.loads(l)["event"]
            for l in (source / "events.jsonl").open()
            if json.loads(l)["event"]["stage"] == "tau_frozen"
        )
        tau = tau_event["tau"]
        check(raw["pin"] == PIN, "pin")
    else:
        check(s is not None and key in s["arms"], "completed replay")
        weight = source / (key + ".pt")
        sha = s["arms"][key]["sha"]
        tau = s["tau"]
    loop = load_sidecar(weight, sha)
    cache = Cache(e)
    log.append(
        dict(
            stage="locked",
            pin=PIN,
            candidate=key,
            weights_sha=sha,
            plan_sha=digest(canonical(plan)),
            original_tau=tau,
            no_training=True,
            not_wake_proof=True,
        )
    )
    with torch.no_grad():
        cdf = torch.cat(
            [
                tail(e, loop, cache.get(m["query"][0], m["answer"]), soft=True)[2].p.cumsum(-1).reshape(-1, 4)[:, :3]
                for q in plan["dev"]
                for m in q["members"]
            ]
        )
        newtau, pred = choose_tau(cdf)
    # Dev-only recalibration for the frozen checkpoint; primary threshold unchanged.
    log.append(
        dict(stage="dev_tau_frozen", tau=newtau, predicted_dev_mean=pred, target=2.0, never_selected_on_test=True)
    )
    board = {}
    for name, mode, fixed, t in [
        ("bypass", "off", None, newtau),
        ("fixed1", "live", 1, newtau),
        ("fixed2", "live", 2, newtau),
        ("fixed4", "live", 4, newtau),
        ("adaptive", "live", None, newtau),
        ("original_tau", "live", None, tau),
    ]:
        board[name] = native_score(e, loop, plan, "test", log, t, mode, fixed)
    for variant in ("correct", "shuffled", "zero"):
        board["cond_" + variant] = native_score(e, loop, plan, "test", log, newtau, "live", None, variant)
    board["matched_fixed2"] = dict(
        compute_tolerance=0.05,
        matched=abs(board["adaptive"]["mean_j"] - 2) <= 0.05,
        adaptive_better=board["adaptive"]["nll"] < board["fixed2"]["nll"],
    )
    c = torch.zeros(1, 62)
    m = c.bool()
    cases = talk_copy_probe_cases()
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
    folded = fixture()
    result = {}
    for mode in ("off", "live"):
        hits = []
        dict_hits = []
        fold_hits = []
        door = []
        history = []
        for i, case in enumerate(cases):
            prompt = render_prompt(case["messages"])
            row = generate(e, loop, prompt, c, m, mode, newtau, 24)
            hit = bool(score_talk_copy_reply(case, row["reply"]))
            hits.append(hit)
            log.append(
                dict(
                    stage="copy",
                    mode=mode,
                    index=i,
                    kind=case["kind"],
                    prompt_sha=digest(prompt.encode()),
                    prompt_tokens=len(e.tokenizer.encode(prompt, add_bos=True)),
                    context_source_present=all(x.lower() in prompt.lower() for x in case["expected"])
                    if isinstance(case["expected"], list)
                    else None,
                    hit=hit,
                    **row,
                )
            )
        for group in ("trained", "control"):
            for item in dictionary[group]:
                for kind, q in [
                    ("definition", item["question"]),
                    ("use", f"Use the word {item['word']} in a sentence."),
                ]:
                    row = generate(e, loop, "user: " + q + "\nassistant:", c, m, mode, newtau, 24)
                    result_score = (
                        score_reply(by[item["word"]], row["reply"])
                        if kind == "definition"
                        else {
                            "hit": bool(
                                re.search(r"(?<!\w)" + re.escape(item["word"]) + r"(?!\w)", row["reply"], re.I)
                            ),
                            "scope": "word present only, not verified semantic use",
                        }
                    )
                    dict_hits.append(dict(group=group, kind=kind, hit=result_score["hit"]))
                    log.append(
                        dict(
                            stage="dictionary",
                            mode=mode,
                            group=group,
                            kind=kind,
                            word=item["word"],
                            question=q,
                            score=result_score,
                            **row,
                        )
                    )
        for item in folded["heldout"]:
            for arm in ("positive", "control"):
                prompt = render_prompt(item[arm])
                word = item["word"]
                check(digest(prompt.encode()) == item[arm + "_prompt_sha256"], "folded source prompt hash")
                tokens = e.tokenizer.encode(prompt, add_bos=True)
                # Exact rendered fixture context, before decode. No claim about v2 if v1 is present.
                survives = bool(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", e.tokenizer.decode(tokens), re.I))
                row = generate(e, loop, prompt, c, m, mode, newtau, 24)
                hit = bool(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", row["reply"], re.I))
                fold_hits.append(dict(arm=arm, hit=hit, survives=survives))
                log.append(
                    dict(
                        stage="folded",
                        mode=mode,
                        fixture_schema=folded["schema"],
                        source_commit=folded["browser_commit"],
                        arm=arm,
                        word=word,
                        prompt_sha=digest(prompt.encode()),
                        prompt_tokens=len(tokens),
                        context_survives=survives,
                        hit=hit,
                        **row,
                    )
                )
                # Synthetic long-tail extension, not a new browser-produced fixture.
                # Keep the pinned folded source and final question unchanged.
                long = [dict(x) for x in item[arm]]
                filler = [
                    {"role": "user", "content": "Tell me about a quiet garden and the clouds above."},
                    {"role": "assistant", "content": "The garden is quiet today. Rawr."},
                ]
                while True:
                    candidate = long[:-1] + filler + long[-1:]
                    ct = e.tokenizer.encode(render_prompt(candidate), add_bos=True)
                    if len(ct) > 424:
                        break
                    long = candidate
                longprompt = render_prompt(long)
                lt = e.tokenizer.encode(longprompt, add_bos=True)
                present = bool(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", e.tokenizer.decode(lt), re.I))
                check(present == survives and len(lt) + 24 <= 448, "long context survival")
                lr = generate(e, loop, longprompt, c, m, mode, newtau, 24)
                lh = bool(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", lr["reply"], re.I))
                fold_hits.append(dict(arm=arm + "_long", hit=lh, survives=present))
                log.append(
                    dict(
                        stage="folded_long",
                        mode=mode,
                        arm=arm,
                        source_prompt_sha=digest(prompt.encode()),
                        word=word,
                        prompt_sha=digest(longprompt.encode()),
                        prompt_tokens=len(lt),
                        context_survives=present,
                        hit=lh,
                        synthetic_extension=True,
                        **lr,
                    )
                )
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
        for i, (kind, q) in enumerate(doors):
            if kind == "recall":
                history.append({"role": "user", "content": "The secret word is pinecone."})
            prompt = render_prompt(history[-6:] + [{"role": "user", "content": q}])
            row = generate(e, loop, prompt, c, m, mode, newtau, 24)
            ds = door_reply_score(row["reply"], q, history)
            door.append(ds)
            log.append(dict(stage="door", mode=mode, index=i, kind=kind, question=q, score=ds, **row))
            history.extend([{"role": "user", "content": q}, {"role": "assistant", "content": row["reply"]}])
        result[mode] = dict(
            copy_hits=sum(hits), copy_count=len(hits), dictionary=dict_hits, folded=fold_hits, door=door
        )
        print(mode, result[mode]["copy_hits"], flush=True)
    summary = dict(
        pin=PIN,
        weights_sha=sha,
        candidate=key,
        original_tau=tau,
        regression_tau=newtau,
        board=board,
        fixtures=result,
        actual_HER54="not requested or measured; absent in evaluation",
        production_changed=False,
        not_wake_proof=True,
    )
    log.append(dict(stage="decision", **summary))
    summary.update(head=log.head, rows=log.count)
    (p / "summary.json").write_bytes(canonical(summary))
    print("COMPLETE", log.count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("checkpoint")
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--key", default="immediate")
    a = p.parse_args()
    run(engine(a.checkpoint), a.source, a.output, a.key)

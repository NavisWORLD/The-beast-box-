import contextlib, io
import argparse, collections, itertools, json, re, statistics
from pathlib import Path
from scripts.zeref_loop46 import Chain, digest, engine, PIN
from scripts.zeref_acquire46 import encode, paired_stats
from scripts.zeref_generalize46_audit import audit
from beastbox.zeref_loop46_generalize import TRAIN_FORMS, SCORED_FORMS


def run(directory, checkpoint):
    p = Path(directory)
    e = engine(checkpoint)
    plan = json.loads((p / "plan.json").read_bytes())
    s = json.loads((p / "summary.json").read_bytes())
    rows = [json.loads(l)["event"] for l in (p / "events.jsonl").read_bytes().splitlines()]
    c = Chain(p / "events.jsonl", s["head"])
    assert c.count == s["rows"]
    with contextlib.redirect_stdout(io.StringIO()):
        audit(p)
    sets = {}
    allprompts = {}
    taught_prompts = set()
    control_ids = set()
    answer_len = []
    for name, pairs in plan.items():
        rr = [m for q in pairs for m in q["members"]]
        sets[name] = [
            {m["identity"] for m in rr},
            {m["answer"] for m in rr},
            {p for m in rr for p in m["prompts"].values()},
        ]
        sets[name] += [{tuple(e.tokenizer.encode(x)) for x in y} for y in sets[name]]
        for q in pairs:
            for j, m in enumerate(q["members"]):
                if name != "train" and j != q["taught"]:
                    control_ids.add(m["identity"])
                if name != "train" and j == q["taught"]:
                    taught_prompts.add(m["prompts"]["statement"])
                if name == "train" or (j == q["taught"] and name != "train"):
                    allprompts.update({x: m["answer"] for x in m["prompts"].values()})
                if name == "test":
                    answer_len.append(len(e.tokenizer.encode(" " + m["answer"], add_eos=True)))
    for a, b in itertools.combinations(sets, 2):
        assert not any(x & y for x, y in zip(sets[a], sets[b]))

    def ng(t, n=3):
        w = re.findall(r"\w+", t.lower())
        return set(zip(*(w[i:] for i in range(n))))

    near = []
    for k in ("alternate", "paraphrase"):
        for f, t in TRAIN_FORMS.items():
            a, b = ng(t), ng(SCORED_FORMS[k])
            near.append((f, k, len(a & b) / max(1, len(a | b))))
    fitting = 0
    canonical = 0
    counterfactual = 0
    exact_groups = collections.defaultdict(list)
    margins = {}
    latency = collections.defaultdict(list)
    cache_missing = 0
    for r in rows:
        if r["stage"] == "train":
            prompts = r["prompts"]
            expected = 0
            for x in prompts:
                if r["kind"] == "interference":
                    answer = str(int(re.search(r"What is (\d+) plus 19\?", x).group(1)) + 19)
                else:
                    answer = allprompts[x]
                expected += encode(e, x, answer)[0].numel()
            assert expected == r["committed_writes"] and r["counterfactual_committed_writes"] == 0
            if r["kind"] == "statement_only":
                assert (
                    r["taught_identity"] not in control_ids
                    and r["prompts"][0] in taught_prompts
                    and r["swap_answer_source"] == "train_pool"
                )
            assert r["counterfactual_forwards"] == (
                1 if r["kind"] == "interference" else 2 if r["kind"] == "statement_only" else 4 * len(r["forms"])
            )
            fitting += 1
            canonical += expected
            counterfactual += r["counterfactual_forwards"]
        elif r["stage"] in ("immediate", "delayed"):
            member = next(m for m in plan["test"][r["pair"]]["members"] if m["identity"] == r["identity"])
            assert (
                r["prompt"] == member["prompts"][r["form"]]
                and r["match"] == (r["reply"].strip() == member["answer"])
                and r["reply_sha256"] == digest(r["reply"].encode())
            )
            assert r["committed_writes"] == sum(r["executed_hist"]) and r["executed_passes"] == sum(
                (i + 1) * n for i, n in enumerate(r["executed_hist"])
            )
            assert r["counterfactual_committed_writes"] == 0
            exact_groups[r["stage"], r["arm"], r["form"]].append(r)
            latency[r["stage"], r["arm"]].append(r["latency_ns"])
            cache_missing += "cache_bytes" not in r and "loop_cache_bytes" not in r and "peak_loop_cache_bytes" not in r
        elif r["stage"] in ("immediate_teacher_forced", "delayed_teacher_forced"):
            margins[r["stage"].removesuffix("_teacher_forced"), r["arm"], r["form"]] = r
    results = {}
    for key, rr in exact_groups.items():
        assert len(rr) == 2 * len(plan["test"]) and len(set((x["identity"] for x in rr))) == len(rr)
        r = margins[key]
        flags = [
            (
                next(x["match"] for x in rr if x["pair"] == i and x["taught"]),
                next(x["match"] for x in rr if x["pair"] == i and not x["taught"]),
            )
            for i in range(len(plan["test"]))
        ]
        stats = paired_stats(flags, r["margins"], 1578)
        results["/".join(key)] = dict(
            taught=stats["taught"],
            control=stats["control"],
            n=stats["pairs"],
            p=stats["p_one_sided"],
            margin_mean=r["margin"],
            pair_cluster_bootstrap_ci95=stats["pair_clustered_ci95"],
            nll=r["nll"],
            J_hist=r["hist"],
            mean_J=r["mean_passes"],
            MACs=r["macs_per_token"],
        )
    weight = p / "adaptive_replay.pt"
    verified = digest(weight.read_bytes()) == s["weights_sha"] if weight.exists() else None
    assert verified is not False
    return dict(
        pin=PIN,
        head=c.head,
        rows=c.count,
        tokenized_disjoint=True,
        max_trigram_overlap=max(v for _, _, v in near),
        template_overlap_detail=near,
        canonical_positions_recomputed=canonical,
        optimizer_rows=fitting,
        counterfactual_forwards=counterfactual,
        exact_groups=results,
        latency_median_ns={"/".join(k): statistics.median(v) for k, v in latency.items()},
        missing_cache_measurement_rows=cache_missing,
        test_answer_token_lengths=answer_len,
        max_generation_tokens=s.get("generation_cap", 8),
        sidecar_hash_verified=verified,
        hosted_workflow=False if "smoke" in directory else None,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    p.add_argument("checkpoint")
    a = p.parse_args()
    print(json.dumps(run(a.directory, a.checkpoint), indent=2))

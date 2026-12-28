"""Validate locked consolidation evidence, including support-only exposure and replay."""

import argparse
import json
from pathlib import Path

from beastbox.zeref_loop46 import check
from scripts.zeref_consolidate46 import audit_plan, distractors, MILESTONES
from scripts.zeref_acquire46 import paired_stats
from scripts.zeref_loop46 import Chain, canonical, digest, PIN


def audit(directory):
    p = Path(directory)
    plan = json.loads((p / "plan.json").read_bytes())
    split = json.loads((p / "split-audit.json").read_bytes())
    summary = json.loads((p / "summary.json").read_bytes())
    chain = Chain(p / "events.jsonl", summary["head"])
    events = [json.loads(x)["event"] for x in (p / "events.jsonl").read_bytes().splitlines()]
    lock = events[0]
    check(
        lock["stage"] == "locked" and chain.count == summary["rows"] and lock["pin"] == PIN == summary["pin"], "chain"
    )
    check(lock["plan_sha"] == digest(canonical(plan)) and lock["audit_sha"] == digest(canonical(split)), "lock hashes")
    audit_plan(plan)
    check(split["token_sequence_intersections"] == 0, "tokenized split")
    maps = {s: {r["identity"]: r for pair in pairs for r in pair["members"]} for s, pairs in plan.items()}
    test_taught = {k: v for k, v in maps["test"].items() if v["taught"]}
    support = {**maps["train"], **test_taught}
    dist = {r["identity"]: r for pair in distractors(plan, lock["seed"] + 5) for r in pair}
    # wash seeds are seed+3, followed by seed+2 in distractors.
    query_prompts = {q for m in maps.values() for v in m.values() for q in v["query"]}
    seen = {}
    counts = {}
    steps = {}
    grouped = {}
    margin_rows = {}
    scores = {}
    milestones = {}
    schedule = []
    exposure = False
    calibrated = False
    for row in events:
        stage = row["stage"]
        if stage == "tau_frozen":
            check(not calibrated and not exposure, "tau frozen once before exposure")
            calibrated = True
        if "identity_a" in row:
            if stage == "multi_train":
                allowed = maps["train"]
                check(not calibrated, "pretraining after calibration")
            elif stage == "support_exposure":
                allowed = test_taught
                check(calibrated, "support before calibration")
                exposure = True
            elif stage.endswith("_wash"):
                allowed = dist
                check(exposure, "wash before exposure")
            elif stage.endswith("_replay"):
                allowed = support
                check(exposure, "replay before exposure")
            else:
                raise ValueError("unexpected fitting stage " + stage)
            for side in ("a", "b"):
                r = allowed[row["identity_" + side]]
                f = row["form_" + side]
                prompt = row["prompt_" + side]
                check(
                    r["taught"]
                    and prompt == r["support"][f]
                    and row["answer_" + side] == r["answer"]
                    and prompt not in query_prompts,
                    "fit source or query collision",
                )
            check(
                row["persistent_writes"] == 0
                and row["counterfactual_committed_writes"] == 0
                and row["logical_canonical_positions"] == row["canonical_tokens"]
                and row["spectral_bound"] <= 0.999999,
                "write/guard",
            )
            counts[stage] = counts.get(stage, 0) + 1
            seen[stage] = seen.get(stage, 0) + int(row["accepted"])
            steps.setdefault(stage, []).append(row["step"])
        elif stage == "reply":
            r = maps[row["split"]][row["identity"]]
            form = row["form"]
            exp = r["support"][0] if form == "original" else r["query"][("direct", "paraphrase", "third").index(form)]
            check(
                row["prompt"] == exp
                and (form != "original" or r["taught"])
                and row["answer"] == r["answer"]
                and row["taught"] == r["taught"],
                "reply provenance",
            )
            check(
                row["reply_sha256"] == digest(row["reply"].encode())
                and row["match"] == (row["reply"].strip() == r["answer"]),
                "reply score",
            )
            check(
                sum(row["executed_hist"]) == row["writes"]
                and sum((i + 1) * v for i, v in enumerate(row["executed_hist"])) == row["passes"],
                "native execution",
            )
            check(row["latency_ns"] >= 0 and row["loop_cache_bytes"] > 0, "native receipt")
            grouped.setdefault((row["eval_stage"], row["split"]), []).append(row)
        elif stage == "margin":
            check(abs(row["margin"] - (sum(row["swap_nll"]) - sum(row["own_nll"])) / 2) < 1e-4, "margin recompute")
            margin_rows.setdefault((row["eval_stage"], row["split"]), []).append(row)
        elif stage == "score":
            scores[(row["eval_stage"], row["split"])] = row
        elif stage == "wash_milestone":
            milestones.setdefault(row["arm"], []).append(row)
        elif stage == "replay_schedule":
            schedule.append(row)
    check(
        counts["multi_train"] == lock["doses"] * lock["count"]
        and counts["support_exposure"] == lock["exposure_doses"] * lock["count"] // 2,
        "fit completeness",
    )
    check(set(grouped) == set(scores) == set(margin_rows), "missing score groups")
    scored = 0
    output = {}
    for key, rows in grouped.items():
        phase, split_name = key
        check(len({(x["identity"], x["form"]) for x in rows}) == len(rows), "duplicate generation")
        check(
            len(rows) == len(maps[split_name]) * 3 + sum(v["taught"] for v in maps[split_name].values()),
            "missing generation",
        )
        scored += len(rows)
        s = scores[key]
        m = margin_rows[key]
        check(len(m) == lock["count"] * 3, "margin completeness")
        for form in ("original", "direct", "paraphrase", "third"):
            for group in ("taught", "control"):
                rr = [x for x in rows if x["form"] == form and x["taught"] == (group == "taught")]
                check(s["stats"][form][group] == [sum(x["match"] for x in rr), len(rr)], "aggregate score")
            if form != "original" and split_name != "train":
                f = ("direct", "paraphrase", "third").index(form)
                rr = [x for x in rows if x["form"] == form]
                flags = [
                    (
                        next(x["match"] for x in rr if x["pair"] == i and x["taught"]),
                        next(x["match"] for x in rr if x["pair"] == i and not x["taught"]),
                    )
                    for i in range(lock["count"])
                ]
                check(
                    s["stats"][form]["paired"] == paired_stats(flags, [x["margin"] for x in m if x["form"] == f], 112),
                    "paired score",
                )
        check(abs(s["mean_margin"] - sum(x["margin"] for x in m) / len(m)) < 1e-6, "mean margin")
        output[phase + "/" + split_name] = {k: s["stats"][k] for k in ("original", "direct", "paraphrase", "third")}
    for arm, a in summary["arms"].items():
        n = lock["maximum"]
        check(
            counts[arm + "_wash"] == n and counts.get(arm + "_replay", 0) == int(n * a["fraction"]),
            "wash/replay completeness",
        )
        check(
            [x["unrelated"] for x in milestones[arm]] == sorted(set([i for i in MILESTONES if 0 < i <= n] + [n])),
            "milestones",
        )
        check(len([x for x in schedule if x["arm"] == arm]) == counts.get(arm + "_replay", 0), "spacing count")

        # First observed half-life bound, not interpolated.
        def hits(n, form):
            return a["scores"][str(n)]["test"]["stats"][form]["taught"][0]

        a["half_life"] = {}
        for form in ("original", "direct", "paraphrase"):
            initial = hits(0, form)
            t = (
                next(
                    (int(k) for k in sorted(a["scores"], key=int) if int(k) > 0 and hits(int(k), form) <= initial / 2),
                    None,
                )
                if initial
                else None
            )
            a["half_life"][form] = {
                "first_observed_at_or_below_half": t,
                "right_censored_at": n if initial and t is None else None,
                "undefined_zero_immediate": initial == 0,
            }
    hashes = {
        "train.pt": summary["train_sha"],
        "immediate.pt": summary["immediate_sha"],
        "optimizer.pt": summary["optimizer_sha"],
        **{a + ".pt": v["sha"] for a, v in summary["arms"].items()},
    }
    checked = {k: digest((p / k).read_bytes()) == v for k, v in hashes.items() if (p / k).exists()}
    check(all(checked.values()), "artifact hashes")
    check(events[-1]["stage"] == "decision" and events[-1]["pin"] == PIN, "decision")
    return dict(
        pin=PIN,
        head=chain.head,
        rows=chain.count,
        dropped=0,
        scored_replies=scored,
        train_attempts=counts,
        train_accepted=seen,
        sidecar_hashes=hashes,
        local_hash_verification=checked,
        query_training_collisions=0,
        counterfactual_persistent_writes=0,
        scores=output,
        interference_half_life={a: v["half_life"] for a, v in summary["arms"].items()},
        independent_regeneration=False,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory")
    a = p.parse_args()
    print(json.dumps(audit(a.directory), indent=2))

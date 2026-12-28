"""Audit the locked acquisition pilot from immutable journal and plan; no model or scorer calls."""

import argparse
import json
import math
from pathlib import Path

from beastbox.zeref_loop46 import check
from scripts.zeref_acquire46 import paired_stats, validate_design
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def audit(directory):
    p = Path(directory)
    plan = json.loads((p / "plan.json").read_bytes())
    validate_design(plan)
    summary = json.loads((p / "summary.json").read_bytes())
    chain = Chain(p / "events.jsonl", summary["head"])
    events = [json.loads(row)["event"] for row in (p / "events.jsonl").read_bytes().splitlines()]
    lock = events[0]
    check(lock["stage"] == "locked" and lock["pin"] == PIN and lock["plan_sha"] == digest(canonical(plan)), "plan lock")
    check(chain.count == summary["rows"] and events[-1]["stage"] == "decision", "decision or row count")
    doses, count, wash = lock["doses"], lock["count"], lock["wash"]
    train = [r for r in events if r["stage"] == "train"]
    wash_rows = [r for r in events if r["stage"] == "wash"]
    check(len(train) == doses * count and len(wash_rows) == wash, "dose or wash count")
    seen = {(r["dose"], r["pair"]) for r in train}
    check(seen == {(d, i) for d in range(1, doses + 1) for i in range(count)}, "missing or duplicate train pair")
    for i, r in enumerate(train):
        check(
            r["step"] == i
            and r["split"] == "train"
            and r["committed_writes"] == r["canonical_tokens"]
            and r["counterfactual_committed_writes"] == 0
            and sum(r["hard_hist"]) == r["canonical_tokens"],
            "training row integrity",
        )
        check(r["alpha"] == 0 if r["opened"] is None else r["alpha"] >= 0, "alpha opening")
        check(math.isfinite(r["loss"]) and r["spectral_bound"] <= 0.999999, "finite capped receipt")
    for i, r in enumerate(wash_rows):
        check(r["step"] == i and r["counterfactual_committed_writes"] == 0, "wash accounting")
    tau_rows = [r for r in events if r["stage"] == "tau_frozen"]
    check(len(tau_rows) == 1, "tau lock")
    tau = tau_rows[0]
    check(
        tau["tau"]
        == summary["tau"]
        == float(
            min(tau["dev_grid"], key=lambda t: (tau["dev_grid"][t]["nll"], tau["dev_grid"][t]["mean_passes"], float(t)))
        ),
        "dev tau selection",
    )
    scored = {}
    for stage in ("cold_verbatim_immediate", "cold_verbatim_delayed"):
        rows = [r for r in events if r["stage"] == stage]
        check(len(rows) == count * 4, "verbatim reply count")
        keys = set()
        results = {}
        for r in rows:
            k = (r["pair"], r["identity"], r["form"])
            check(k not in keys, "duplicate reply")
            keys.add(k)
            matching = [m for m in plan["test"][r["pair"]]["members"] if m["identity"] == r["identity"]]
            check(len(matching) == 1, "wrong test member")
            item = matching[0]
            check(
                r["prompt"] == item[r["form"]]
                and r["reply_sha256"] == digest(r["reply"].encode())
                and r["match"] == (r["reply"].strip() == item["answer"]),
                "score recompute",
            )
            check(
                sum(r["executed_hist"]) == r["writes"]
                and sum((j + 1) * n for j, n in enumerate(r["executed_hist"])) == r["executed_passes"],
                "hard execution receipt",
            )
            results[k] = r["match"]
        scored[stage] = [
            [[results[(i, m["identity"], f)] for f in ("direct", "paraphrase")] for m in pair["members"]]
            for i, pair in enumerate(plan["test"])
        ]
    check(
        scored["cold_verbatim_immediate"] == summary["actual_immediate"]
        and scored["cold_verbatim_delayed"] == summary["actual_delayed"],
        "summary score mismatch",
    )
    for tag in ("cold_immediate", "cold_paraphrase", "cold_delayed", "grounded_transfer"):
        rows = [r for r in events if r["stage"] == tag]
        check(len(rows) == count and {r["pair"] for r in rows} == set(range(count)), "score row count")
        for r in rows:
            a, b, c, d = r["nlls"]
            check(abs((c + d - a - b) / 2 - r["margin"]) < 1e-5, "swap margin recompute")
        check(abs(sum(r["margin"] for r in rows) / count - summary[tag]["margin"]) < 1e-7, "aggregate margin")
    flags = [
        (all(row[pair["taught"]]), all(row[1 - pair["taught"]]))
        for row, pair in zip(summary["actual_immediate"], plan["test"])
    ]
    check(
        paired_stats(flags, summary["cold_immediate"]["margins"], lock["seed"]) == summary["randomized_cold_labels"],
        "paired recompute",
    )
    check(
        summary["independent_recollection"] == "NOT_IDENTIFIABLE_WITHOUT_EXPOSURE"
        and not summary["live_routing_earned"],
        "no unsupported claims",
    )
    # If local sidecars are present, verify them as well. Archived evidence can omit model binaries.
    weights = {}
    for name in ("immediate", "delayed"):
        f = p / (name + ".pt")
        weights[name] = "NOT_INCLUDED"
        if f.exists():
            check(digest(f.read_bytes()) == summary[name + "_sha"], "sidecar hash")
            weights[name] = "VERIFIED"
    return {
        "pin": PIN,
        "verified_rows": chain.count,
        "dropped": 0,
        "train_rows": len(train),
        "wash_rows": len(wash_rows),
        "train_accepted": sum(r["accepted"] for r in train),
        "wash_accepted": sum(r["accepted"] for r in wash_rows),
        "committed_training_positions": sum(r["committed_writes"] for r in train),
        "counterfactual_committed_writes": sum(r["counterfactual_committed_writes"] for r in train + wash_rows),
        "sidecars": weights,
        "head": chain.head,
        "score_audited": True,
        "independent_regeneration": False,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    a = ap.parse_args()
    print(json.dumps(audit(a.directory), indent=2))

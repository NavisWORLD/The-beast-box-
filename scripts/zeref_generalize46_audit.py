"""Evidence audit for the loop46 generalizable binding corrective.

Recomputes from the locked plan and the hash-chained journal: split
disjointness, authorized exposure guard over every journaled binding
training prompt, Hebbian write accounting, verbatim reply hashes,
per-form exact counts, preregistered verdicts, compute-matched inputs
and cond62 label separation. A summary that disagrees with the journal
fails the audit.
"""

import argparse
import json
from pathlib import Path

from beastbox.zeref_loop46 import check
from beastbox.zeref_loop46_generalize import (
    SCORED_FORMS,
    audit_disjoint,
    evaluate_generalization,
    guard_exposure,
)
from scripts.zeref_loop46 import PIN, Chain, canonical, digest


def audit(directory):
    path = Path(directory)
    summary = json.loads((path / "summary.json").read_bytes())
    plan = json.loads((path / "plan.json").read_bytes())
    journal = Chain(path / "events.jsonl", head=summary["head"])
    check(journal.count == summary["rows"], "journal row count")
    events = [json.loads(line)["event"]
              for line in (path / "events.jsonl").read_bytes().splitlines()]
    locked = events[0]
    check(locked["stage"] == "locked", "first event locks the plan")
    check(locked["plan_sha"] == digest(canonical(plan)), "plan hash")
    check(locked["pin"] == PIN == summary["pin"], "pin")
    check(summary["production_pin_changed"] is False, "pin unchanged")
    check(summary["live_routing_earned"] is False, "no live routing claim")
    cap, lengths = locked["generation_cap"], locked["answer_tokens"]
    expected_ids = {m["identity"] for q in plan["test"] for m in q["members"]}
    check(set(lengths) == expected_ids and min(lengths.values()) > 0, "locked answer tokens")
    check(cap == summary["generation_cap"] == max(12, max(lengths.values()) + 1), "locked generation cap")
    weight = path / "adaptive_replay.pt"
    check(weight.is_file() and digest(weight.read_bytes()) == summary["weights_sha"], "sidecar bytes")
    disjoint = audit_disjoint(plan)
    check(disjoint == locked["disjoint_audit"], "disjoint audit recompute")

    training_prompts = []
    committed = counterfactual = accepted = train_rows = 0
    for event in events:
        if event["stage"] == "train":
            train_rows += 1
            if event["kind"] != "interference":
                training_prompts += event["prompts"]
            check(event["counterfactual_committed_writes"] == 0,
                  "counterfactual branch committed a Hebbian write")
            check(event["committed_writes"] == event["logical_canonical_positions"] > 0 and event["persistent_writes"] == 0, "canonical recurrence versus durable write")
            check(event["spectral_bound"] <= 0.999999, "guard bound")
            committed += event["committed_writes"]
            counterfactual += event["counterfactual_forwards"]
            accepted += bool(event["accepted"])
    guard = guard_exposure(plan, training_prompts)
    check(guard["clean"], "exposure guard")

    def counts(stage, arm):
        out, flags = {}, {}
        for form in SCORED_FORMS:
            rows = [e for e in events
                    if e["stage"] == stage and e["arm"] == arm and e["form"] == form]
            check(len(rows) == 2 * len(plan["test"]), f"missing scoring rows {stage} {arm} {form}")
            check(len({(r["pair"], r["identity"]) for r in rows}) == len(rows), "duplicate scoring rows")
            for row in rows:
                check(row["reply_sha256"] == digest(row["reply"].encode()),
                      "verbatim reply hash")
                check(row["counterfactual_committed_writes"] == 0,
                      "scoring counterfactual write")
                pair = plan["test"][row["pair"]]
                member = next(m for m in pair["members"] if m["identity"] == row["identity"])
                check(row["prompt"] == member["prompts"][form] and row["taught"] == (member == pair["members"][pair["taught"]]) and row["match"] == (row["reply"].strip() == member["answer"]), "verbatim score recompute")
                check(row["generation_cap"] == cap and row["answer_tokens"] == lengths[row["identity"]] < cap, "answer budget")
                check(sum(row["executed_hist"]) == row["committed_writes"] and sum((i+1)*n for i,n in enumerate(row["executed_hist"])) == row["executed_passes"], "actual executed rows")
                check(row["loop_cache_bytes"] > 0 and row["latency_ns"] > 0, "native cache and latency")
            taught = [r for r in rows if r["taught"]]
            control = [r for r in rows if not r["taught"]]
            check(len(taught) == len(control), "paired scoring rows")
            out[form] = (sum(r["match"] for r in taught), len(taught))
            by_pair = {}
            for row in rows:
                by_pair.setdefault(row["pair"], {})[row["taught"]] = row["match"]
            flags[form] = [(by_pair[i][True], by_pair[i][False])
                           for i in sorted(by_pair)]
        return out, flags

    immediate, flags = counts("immediate", "adaptive")
    delayed, _ = counts("delayed", "adaptive_replay")
    noreplay, _ = counts("delayed", "adaptive_noreplay")
    fixed2, _ = counts("immediate", "fixed2")
    fixed2_late, _ = counts("delayed", "fixed2_replay")
    check({f: list(v) for f,v in fixed2.items()} == summary["fixed2_immediate"] and {f: list(v) for f,v in fixed2_late.items()} == summary["delayed_fixed2_replay"], "fixed2 counts recompute")
    check({f: list(v) for f, v in immediate.items()} == summary["immediate"],
          "immediate counts recompute")
    check({f: list(v) for f, v in delayed.items()} == summary["delayed_replay"],
          "delayed replay counts recompute")
    check({f: list(v) for f, v in noreplay.items()} == summary["delayed_noreplay"],
          "delayed no-replay counts recompute")
    margins = {}
    for form in SCORED_FORMS:
        rows = [e for e in events
                if e["stage"] == "immediate_teacher_forced"
                and e["arm"] == "adaptive" and e["form"] == form]
        check(len(rows) == 1, "teacher-forced margin rows")
        margins[form] = rows[0]["margins"]
    verdict = evaluate_generalization(immediate, delayed, margins, flags)
    check(verdict["targets_met"] == summary["verdict"]["targets_met"],
          "verdict recompute")
    check(verdict["growth_blocker"] is False, "targets are measurements")

    cond62 = summary["cond62"]
    check(cond62["real_absent"]["label"] == "ABSENT", "real cond62 label")
    for name in ("synthetic_correct", "synthetic_shuffled", "synthetic_zero"):
        check(cond62[name]["label"] == "SIMULATED", "synthetic cond62 label")
    matched = summary["compute_matched"]
    check(abs(matched["fixed2_mean_passes"] - 2.0) < 1e-9, "fixed2 passes")
    if matched["adaptive_better"]:
        check(matched["compute_matched"], "adaptive claim needs matched compute")
        check(matched["adaptive_nll"] < matched["fixed2_nll"], "adaptive NLL")

    report = dict(
        schema="zeref-loop46-generalize-audit/v1", pin=PIN,
        head=summary["head"], rows=journal.count, train_rows=train_rows,
        accepted=accepted, committed_writes=committed,
        counterfactual_forwards=counterfactual,
        counterfactual_committed_writes=0, disjoint_audit=disjoint,
        exposure_guard=guard,
        immediate={f: list(v) for f, v in immediate.items()},
        delayed_replay={f: list(v) for f, v in delayed.items()},
        delayed_noreplay={f: list(v) for f, v in noreplay.items()},
        all_targets_met=verdict["all_targets_met"], generation_cap=cap, sidecar_hash_verified=True, dropped=0)
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    audit(ap.parse_args().directory)
